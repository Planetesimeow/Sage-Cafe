"""Promotion, demotion and upgrade behavior using recorded first submissions."""
from contextlib import closing
from itertools import count
import json
import sqlite3
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from practice_engine import bank


class DifficultyTests(unittest.TestCase):
    def setUp(self):
        self.db = bank.open_bank(':memory:')
        self.addCleanup(self.db.close)
        self.ids = count()

    def attempt(self, skill, level, correct, *, track='eju', submit=True, legacy=False):
        key = str(next(self.ids))
        item = dict(track=track, skill=skill, level=level, passage='Fixture text',
                    question=key, topic='fixture', pattern='fixture', options=['first', 'second', 'third', 'fourth'], answer_index=0)
        review = {'blind_review': {'evidence': [], 'choice_notes_zh': ['说明'] * 4}}
        self.db.execute("INSERT INTO items VALUES(?,?,?,?,?,?,'approved',?,?)",
                        (key,track,skill,level,json.dumps(item),'test',json.dumps(review),bank.now()))
        view = bank.show_item(self.db,'guest',key,item,level)
        if legacy:
            self.db.execute('UPDATE exposures SET target_level=NULL WHERE item_id=?',(key,))
        if submit:
            displayed = view['options'].index(item['options'][0 if correct else 1])
            bank.answer(self.db,'guest',key,displayed)
            bank.answer(self.db,'guest',key,displayed)
        return key

    def level(self, skill='detail', track='eju'):
        return bank.target(self.db,'guest',track,skill)['level']

    def test_subject_starts_at_one_and_transfers_to_sparse_topics(self):
        self.attempt('detail',1,True,submit=False)
        self.attempt('detail',1,True)
        self.assertEqual(self.level('inference'),1)
        self.attempt('inference',1,True)
        self.assertEqual(self.level(),2)
        self.assertEqual(self.level('inference'),2)
        self.assertEqual(self.level('detail','toefl'),1)

    def test_challenge_requires_five_and_two_errors_lower_the_next_item(self):
        self.attempt('detail',1,True)
        self.attempt('detail',1,False)
        self.attempt('detail',1,True)
        self.assertEqual(self.level(),1)
        self.attempt('detail',1,True)
        for correct in [True,False,True,True]:
            self.attempt('detail',2,correct)
            self.assertEqual(self.level(),2)
        self.attempt('detail',2,True)
        self.assertEqual(self.level(),3)
        for served,expected in [(3,3),(3,2),(2,2),(2,1)]:
            self.attempt('detail',served,False)
            self.assertEqual(self.level(),expected)

    def test_topic_with_evidence_keeps_its_own_level(self):
        for _ in range(2):
            self.attempt('real-income',1,True,track='eju-general')
        for _ in range(2):
            self.attempt('population',2,False,track='eju-general')
        self.assertEqual(self.level('population','eju-general'),1)
        self.assertEqual(self.level('real-income','eju-general'),2)
        self.assertEqual(self.level('institutions','eju-general'),1)

    def test_legacy_first_answers_carry_forward_across_score_edits(self):
        for _ in range(2):
            self.attempt('detail',2,True,legacy=True)
        self.assertEqual(self.level(),2)
        bank.set_score(self.db,'guest','eju-reading-200',200,'2026-01-01')
        self.assertEqual(self.level(),2)
        for _ in range(3):
            self.attempt('detail',1,True,legacy=True)
        self.assertEqual(self.level(),2)
        self.assertTrue(all(row['learner_level'] is None for row in bank.calibration(self.db)))
        self.attempt('detail',3,True)
        observed = [row for row in bank.calibration(self.db) if row['learner_level'] is not None]
        self.assertEqual([(row['level'],row['learner_level']) for row in observed],[(3,2)])

    def test_unfinished_old_request_adopts_current_level_and_operation(self):
        key = 'old-inflight'
        self.db.execute("""INSERT INTO generation_requests(learner,request_id,track,skill,level,theme,operation)
                           VALUES('guest',?,'toefl','detail',3,'old theme','old advanced operation')""",(key,))
        plan = bank.claim_request(self.db,'guest','toefl','detail',key,'worker')
        self.assertEqual(plan['level'],1)
        self.assertNotEqual(plan['operation'],'old advanced operation')
        self.assertEqual(self.db.execute("SELECT level FROM generation_requests WHERE request_id=?",(key,)).fetchone()[0],1)

    def test_level_change_during_generation_does_not_expose_stale_item(self):
        self.attempt('detail',1,True)
        item = dict(track='eju',skill='detail',level=1,passage='New material',question='Q',
                    options=['a','b','c','d'],answer_index=0,topic='topic',pattern='pattern')
        def assessed(*args,**kwargs):
            self.attempt('detail',1,True)
            return {'reasons':[], 'reference_ids':[], 'blind_review':{'text_kind':'practical'}}
        with patch.object(bank,'write_item',return_value=item), patch.object(bank,'fresh_references',return_value=[]), \
                patch.object(bank,'assess_candidate',side_effect=assessed):
            result=bank.next_question(self.db,'guest','eju','detail',request_id='pending-item',
                                      client_factory=lambda **kw:SimpleNamespace(calls=[]))
        self.assertEqual(result['status'],'unavailable')
        self.assertEqual(self.db.execute('SELECT count(*) FROM exposures WHERE answered IS NULL').fetchone()[0],0)
        self.assertEqual(self.level(),2)
        resumed=bank.claim_request(self.db,'guest','eju','detail','pending-item','next worker')
        self.assertEqual(resumed['level'],2)

    def test_old_sqlite_gains_nullable_delivery_target_idempotently(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'practice.sqlite3'
            with closing(sqlite3.connect(path)) as old:
                old.execute("""CREATE TABLE exposures(learner TEXT,item_id TEXT,shown TEXT,band INTEGER,
                            option_order TEXT,choice INTEGER,answered TEXT,PRIMARY KEY(learner,item_id))""")
                old.execute("INSERT INTO exposures VALUES('old','q','2026-01-01',3,'[0,1,2,3]',0,'2026-01-01')")
                old.commit()
            for _ in range(2):
                with closing(bank.open_bank(path)) as upgraded:
                    row = upgraded.execute('SELECT band,choice,target_level FROM exposures').fetchone()
                    self.assertEqual(tuple(row),(3,0,None))


class ItemCalibrationTests(unittest.TestCase):
    def setUp(self):
        self.db = bank.open_bank(':memory:')
        self.addCleanup(self.db.close)
        self.users = count()

    def publish(self, key, level):
        item = dict(track='toefl', skill='detail', level=level, passage='Fixture', question=key,
                    options=['yes','no','maybe','other'], answer_index=0)
        review = {'blind_review': {'evidence': [], 'choice_notes_zh':['说明']*4}}
        self.db.execute("INSERT INTO items VALUES(?,?,?,?,?,?,'approved',?,?)",
                        (key,'toefl','detail',level,json.dumps(item),'fixture',json.dumps(review),bank.now()))

    def vote(self, key, served, correct, *, who=None, target=None):
        who = who or f'account:user-{next(self.users)}:personal.2028'
        self.db.execute("""INSERT INTO exposures(learner,item_id,shown,band,target_level,option_order)
                           VALUES(?,?,?,?,?,?)""",(who,key,bank.now(),served,served if target is None else target,'[0,1,2,3]'))
        bank.answer(self.db,who,key,0 if correct else 1)
        return who

    def state(self, key):
        return tuple(self.db.execute("SELECT level,samples,correct,batches FROM item_difficulty WHERE item_id=?",(key,)).fetchone())

    def test_exact_boundaries_and_nonoverlapping_batches(self):
        for wins, expected in [(12,3),(13,2),(26,2),(27,1)]:
            key = str(wins)
            self.publish(key,2)
            for i in range(29):
                self.vote(key,2,i<wins)
            self.assertEqual(self.state(key),(2,29,wins,0))
            self.vote(key,2,False)
            self.assertEqual(self.state(key),(expected,0,0,1))
            row = self.db.execute("SELECT level,serving_level FROM practice_items WHERE id=?",(key,)).fetchone()
            self.assertEqual(tuple(row),(2,expected))
        # Newly claimed basic item; two batches at its current level, respecting the floor.
        for _ in range(30):
            self.vote('27',1,True)
        self.assertEqual(self.state('27'),(1,0,0,2))
        for _ in range(30):
            self.vote('27',1,False)
        self.assertEqual(self.state('27'),(2,0,0,3))
        for _ in range(30):
            self.vote('12',3,False)
        self.assertEqual(self.state('12'),(3,0,0,2))

    def test_only_one_on_level_first_vote_per_identity(self):
        key = 'unique-voters'
        self.publish(key,1)
        who = self.vote(key,1,True)
        bank.answer(self.db,who,key,0)
        self.vote(key,1,True,who=who.replace('2028','2027'))
        self.vote(key,1,True,who='account:demo-owner:demo.2028')
        self.vote(key,1,True,target=2)
        self.vote(key,2,True)
        self.db.execute("""INSERT INTO exposures(learner,item_id,shown,band,option_order)
                           VALUES('legacy',?,?,1,'[0,1,2,3]')""",(key,bank.now()))
        bank.answer(self.db,'legacy',key,0)
        self.assertEqual(self.state(key),(1,1,1,0))
        self.assertEqual(self.db.execute('SELECT count(*) FROM item_difficulty_voters').fetchone()[0],1)
