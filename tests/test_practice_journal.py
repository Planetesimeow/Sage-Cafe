import json
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path

from cafe_server import connection, prepare_database, run_action
from practice_engine import bank, journal
from practice_engine.items import Invalid


class PracticeJournalTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path=Path(folder.name)/'existing.sqlite3'
        # A learner who used the original bank has exposures predating any journal tables.
        with closing(bank.open_bank(path)):
            pass
        prepare_database(path)
        self.db=connection(path)
        self.addCleanup(self.db.close)
        self.learner='cafe:test:personal.2028'
        self.other='cafe:test:demo.2028'

    def first(self,track,correct,when,learner=None):
        learner=learner or self.learner
        row=self.db.execute("SELECT * FROM items WHERE track=? AND state='approved' "
                            "AND id NOT IN (SELECT item_id FROM exposures WHERE learner=?) LIMIT 1",
                            (track,learner)).fetchone()
        item=json.loads(row['body'])
        view=bank.show_item(self.db,learner,row['id'],item,row['level'])
        key=view['options'].index(item['options'][item['answer_index']])
        if correct is not None:
            bank.answer(self.db,learner,row['id'],key if correct else (key+1)%4)
            self.db.execute('UPDATE exposures SET answered=? WHERE learner=? AND item_id=?',(when,learner,row['id']))
        return row['id'],key

    def test_legacy_mistakes_and_review_have_independent_option_order_and_identity(self):
        wrong,key=self.first('eju',False,'2026-12-01T10:00:00+00:00')
        good,_=self.first('toefl',True,'2026-12-02T10:00:00+00:00')
        unseen,_=self.first('eju',None,None)
        self.assertEqual(run_action(self.db,'mistakes',self.learner,{})['total'],1)
        self.assertEqual(run_action(self.db,'mistakes',self.learner,{'track':'toefl'})['total'],0)
        for who,item in [(self.other,wrong),(self.learner,good),(self.learner,unseen)]:
            with self.assertRaises(Invalid):
                run_action(self.db,'mistake',who,{'item_id':item})
        first=run_action(self.db,'mistake',self.learner,{'item_id':wrong})
        self.assertEqual(first['first_choice'],(key+1)%4)
        self.assertEqual(first['result']['correct_option'],'ABCD'[key])
        retry={'item_id':wrong,'attempt_id':'retry-test-1','choice':key}
        result=run_action(self.db,'review',self.learner,retry)
        self.assertTrue(result['correct'])
        self.assertEqual([t[0] for t in result['choice_notes_zh']],list('ABCD'))
        self.assertEqual(run_action(self.db,'review',self.learner,retry),result)
        for who,choice in [(self.learner,(key+1)%4),(self.other,key)]:
            with self.assertRaises(Invalid):
                run_action(self.db,'review',who,{**retry,'choice':choice})
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM practice_reviews').fetchone()[0],1)
        detail=journal.mistake(self.db,self.learner,wrong)
        self.assertEqual(detail['first_choice'],first['first_choice'])
        self.assertEqual(detail['latest_review']['choice'],key)
        self.assertTrue(journal.mistakes(self.db,self.learner)['entries'][0]['review_correct'])
        later=run_action(self.db,'review',self.learner,{**retry,'attempt_id':'retry-test-2','choice':(key+2)%4})
        self.assertFalse(later['correct'])
        self.assertFalse(journal.mistakes(self.db,self.learner)['entries'][0]['review_correct'])
        self.assertEqual(sum(s['correct'] for s in journal.performance(self.db,self.learner,0)['subjects']),1)

    def test_japan_day_boundary_no_attempts_and_skipped_questions(self):
        self.first('eju',True,'2026-11-30T15:00:00+00:00')  # Dec 1 in Japan.
        self.first('eju',False,'2026-11-30T14:59:59+00:00')
        self.first('toefl',True,'2026-12-06T23:00:00+00:00')
        self.first('toefl',None,None)
        self.first('toefl',True,'2026-12-06T23:55:00+00:00',self.other)
        week=journal.performance(self.db,self.learner,7,date(2026,12,7))
        counted={r['track']:(r['correct'],r['attempts']) for r in week['subjects']}
        self.assertEqual(counted,{'eju':(1,1),'eju-general':(0,0),'toefl':(1,1)})
        self.assertEqual([r['attempts'] for r in week['week']],[1,0,0,0,0,0,1])
        month=journal.performance(self.db,self.learner,30,date(2026,12,7))
        self.assertEqual(sum(r['attempts'] for r in month['subjects']),3)
        self.assertEqual(journal.mistakes(self.db,self.other)['total'],0)
        with self.assertRaises(Invalid):
            run_action(self.db,'performance',self.learner,{'days':-1})

    def test_book_pagination_contains_every_reviewed_item_once(self):
        for _ in range(6):
            self.first('eju',False,'2026-12-02T10:00:00+00:00')
        first=journal.mistakes(self.db,self.learner,page=1)
        last=journal.mistakes(self.db,self.learner,page=90)
        ids=[r['item_id'] for r in first['entries']+last['entries']]
        self.assertEqual((first['total'],first['pages'],last['page'],len(set(ids))),(6,2,2,6))
        with self.assertRaises(Invalid):
            journal.mistakes(self.db,self.learner,track='anything')


if __name__=='__main__':
    unittest.main()
