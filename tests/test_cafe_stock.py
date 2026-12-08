from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from sage_cafe import cafe_handbook as hb
from sage_cafe import cafe_stock as stock
from sage_cafe.cafe_routine import CafeRoutine
from cafe_server import connection, prepare_database, request_progress, run_action
from practice_engine import bank, journal


class StockTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/'cafe.sqlite3'
        prepare_database(self.path)
        self.db=connection(self.path)
        self.addCleanup(self.db.close)
        self.clock=datetime(2026,12,8,4,tzinfo=hb.TOKYO)
        self.scope='personal.2028'
        self.learner='guest'
        self.raw={'year':2028,'range':['toefl'],'practiceFocus':{'track':'toefl','skill':'detail'}}
        self.night_calls=[]
        self.live_calls=[]
        self.r=CafeRoutine(self.path,None,self.practice,request_progress,clock=lambda:self.clock)
        self.update()
        self.addCleanup(patch.stopall)
        patch.object(bank,'now',side_effect=lambda:self.clock.isoformat()).start()

    def update(self,rev=0):
        return hb.sync(self.db,self.learner,self.scope,self.raw,rev,self.clock)

    def practice(self,db,action,owner,data):
        if action!='prepare':
            self.live_calls.append(data['request_id'])
            return {'status':'unavailable'}
        self.night_calls.append(data['request_id'])
        key=sha256(data['request_id'].encode()).hexdigest()
        sample=db.execute("SELECT * FROM items WHERE track='toefl' AND state='approved' LIMIT 1").fetchone()
        body,review=json.loads(sample['body']),json.loads(sample['review'])
        level=bank.target(db,owner,data['track'],data['skill'])['level']
        review['published_level']=level
        body.update(track=data['track'],skill=data['skill'],level=level)
        body['question']+=key[:8]
        db.execute("""INSERT OR IGNORE INTO items VALUES(?,?,?,?,?,?,?,?,?)""",
            (key,data['track'],data['skill'],level,hb.packed(body),'test model','approved',hb.packed(review),self.clock.isoformat()))
        return {'status':'prepared','item_id':key}

    def topup(self):
        stock.schedule(self.db,self.learner,hb.service_day(self.clock))
        for _ in range(15):
            if not self.r.execute_one('stock'):return
        self.fail('the nightly job failed to finish')

    def count(self):
        return self.r.wake(self.db,self.learner,self.scope,'stock',{})['ready']

    def board(self,after=''):
        return self.r.wake(self.db,self.learner,self.scope,'board',{'mode':'more' if after else 'open','after':after})

    def answer(self,q,correct=False):
        item=json.loads(self.db.execute('SELECT body FROM items WHERE id=?',(q['item_id'],)).fetchone()[0])
        index=q['options'].index(item['options'][item['answer_index']])
        return run_action(self.db,'answer',self.learner,{'item_id':q['item_id'],'choice':index if correct else (index+1)%4})

    def test_ten_including_held_board_then_only_the_missing_slots(self):
        self.topup()
        self.assertEqual(self.count(),10)
        self.assertEqual(self.db.execute('SELECT count(*) FROM exposures').fetchone()[0],0)
        self.assertEqual(journal.performance(self.db,self.learner,7)['subjects'][0]['attempts'],0)
        first=self.board()
        self.assertEqual((first['source'],self.count()),('night_stock',10))
        self.assertNotIn('correct_option',first)
        current_calls=len(self.night_calls)
        for _ in range(3):
            self.answer(first)
            first=self.board(first['request_id'])
        self.assertEqual(self.count(),7)
        self.topup()
        self.assertEqual((self.count(),len(self.night_calls)),(7,current_calls))
        self.clock+=timedelta(days=1)
        self.topup()
        self.assertEqual((self.count(),self.board()['item_id']),(10,first['item_id']))
        self.assertLessEqual(len(self.night_calls)-current_calls,3)
        after_topup=len(self.night_calls)
        self.clock+=timedelta(days=1)
        self.topup()
        self.assertEqual(len(self.night_calls),after_topup)

    def test_promotion_bypasses_stale_shelf_and_replenishes_at_new_level(self):
        self.topup()
        first=self.board()
        self.answer(first,correct=True)
        second=self.board(first['request_id'])
        self.assertEqual([first['level'],second['level']],[1,1])
        self.answer(second,correct=True)
        self.assertEqual(self.count(),0)
        waiting=self.board(second['request_id'])
        self.assertEqual(waiting['status'],'in_progress')
        self.assertTrue(self.r.execute_one('question'))
        promoted=self.board()
        self.assertEqual((promoted['level'],promoted['source']),(2,'reviewed_reserve'))
        exposure=self.db.execute('SELECT band,target_level FROM exposures WHERE learner=? AND item_id=?',
                                 (self.learner,promoted['item_id'])).fetchone()
        self.assertEqual(tuple(exposure),(2,2))
        self.clock+=timedelta(days=1)
        self.topup()
        self.assertEqual(self.count(),10)
        self.assertEqual({row['level'] for row in stock.shelf(self.db,self.learner,hb.handbook(self.db,self.learner))},{2})

    def test_reclassified_reference_is_served_at_new_band_and_open_board_stays_fixed(self):
        seed=self.db.execute("""SELECT i.* FROM items i WHERE i.track='toefl' AND i.skill='detail'
            AND i.level=2 AND """+stock.REVIEWED+" LIMIT 1").fetchone()
        item_id=seed['id']
        correct=json.loads(seed['body'])['answer_index']
        for n in range(30):
            other=f'account:cohort-{n}:personal.2028'
            self.db.execute("""INSERT INTO exposures(learner,item_id,shown,band,target_level,option_order)
                               VALUES(?,?,?,2,2,'[0,1,2,3]')""",(other,item_id,bank.now()))
            bank.answer(self.db,other,item_id,correct)
        book=hb.handbook(self.db,self.learner)
        day=hb.service_day(self.clock)
        stock.schedule(self.db,self.learner,day)
        self.db.execute('INSERT INTO cafe_question_stock VALUES(?,?)',(self.learner,item_id))
        self.assertEqual([r['level'] for r in stock.shelf(self.db,self.learner,book)],[1])
        q=self.board()
        self.assertEqual((q['item_id'],q['level'],q['source']),(item_id,1,'night_stock'))
        for n in range(30):
            other=f'account:second-{n}:personal.2028'
            self.db.execute("""INSERT INTO exposures(learner,item_id,shown,band,target_level,option_order)
                               VALUES(?,?,?,1,1,'[0,1,2,3]')""",(other,item_id,bank.now()))
            bank.answer(self.db,other,item_id,(correct+1)%4)
        self.assertEqual(self.db.execute('SELECT serving_level FROM practice_items WHERE id=?',(item_id,)).fetchone()[0],2)
        self.assertEqual(self.board()['level'],1)
        self.answer(q,correct=True)
        self.assertEqual(self.db.execute('SELECT samples FROM item_difficulty WHERE item_id=?',(item_id,)).fetchone()[0],0)

    def test_overnight_stock_serves_a_paused_request_without_a_daytime_retry(self):
        waiting=self.board()
        self.db.execute("UPDATE cafe_jobs SET state='retry',next_at=? WHERE kind='question'",
                        ((self.clock+timedelta(days=1)).timestamp(),))
        self.topup()
        self.assertEqual(self.count(),10)
        self.clock=self.clock.replace(hour=12)
        recovered=self.board()
        self.assertEqual((recovered['request_id'],recovered['source'],self.count()),
                         (waiting['request_id'],'night_stock',10))
        self.assertFalse(self.r.execute_one('question'))
        self.assertEqual(self.live_calls,[])
        with patch.object(bank,'next_question',side_effect=AssertionError('already served')):
            duplicate=run_action(self.db,'next',self.learner,{'request_id':waiting['request_id'],'track':'toefl','skill':'detail'})
        self.assertEqual(duplicate['item_id'],recovered['item_id'])

    def test_queued_question_worker_checks_new_stock_before_contacting_provider(self):
        waiting=self.board()
        self.topup()
        self.assertTrue(self.r.execute_one('question'))
        recovered=request_progress(self.db,self.learner,waiting['request_id'])
        self.assertEqual((recovered['source'],self.count(),self.live_calls),('night_stock',10,[]))

    def test_tenth_answer_then_one_live_request_and_concurrent_tabs(self):
        self.topup()
        self.clock=self.clock.replace(hour=12)
        q=self.board();keys=set()
        for index in range(10):
            self.assertEqual(q['source'],'night_stock')
            self.assertNotIn(q['item_id'],keys);keys.add(q['item_id'])
            self.answer(q)
            self.assertEqual(self.count(),9-index)
            if index!=9:q=self.board(q['request_id'])
        def next_tab(_):
            with closing(connection(self.path)) as db:
                return self.r.wake(db,self.learner,self.scope,'board',{'mode':'more','after':q['request_id']})['request_id']
        with ThreadPoolExecutor(max_workers=4) as pool:
            requests=set(pool.map(next_tab,range(8)))
        self.assertEqual(len(requests),1)
        self.assertTrue(self.r.execute_one('question'))
        self.assertEqual(self.live_calls,list(requests))
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM exposures WHERE answered IS NOT NULL').fetchone()[0],10)

    def test_multiple_handbooks_reuse_approved_work_and_pinned_subject_changes(self):
        self.topup(); model_calls=len(self.night_calls)
        other='second'
        hb.sync(self.db,other,self.scope,self.raw,0,self.clock)
        stock.schedule(self.db,other,hb.service_day(self.clock))
        while self.r.execute_one('stock'):pass
        self.assertEqual(len(self.night_calls),model_calls)
        self.assertEqual(self.r.wake(self.db,other,self.scope,'stock',{})['ready'],10)
        held=self.board()
        self.raw['range']=['eju-general'];self.raw['practiceFocus']={'track':'eju-general','skill':'population-change'}
        self.update(1)
        self.assertEqual(self.board()['item_id'],held['item_id'])
        self.assertEqual(self.count(),1)
        self.answer(held)
        new=self.board(held['request_id'])
        self.assertEqual((new['track'],new['skill']),('eju-general','population-change'))
        self.assertEqual(self.r.wake(self.db,other,self.scope,'stock',{})['ready'],10)

    def test_restarts_respect_quota_and_outage_stops_at_end_of_window(self):
        # This outage fixture starts with an empty reusable pool for the pinned topic.
        self.db.execute("UPDATE items SET state='draft' WHERE track='eju-general' AND skill='population-change'")
        self.raw['range']=['eju-general'];self.raw['practiceFocus']={'track':'eju-general','skill':'population-change'}
        self.update(1)
        stock.schedule(self.db,self.learner,hb.service_day(self.clock))
        self.r.execute_one('stock')
        self.assertEqual(self.count(),1)
        requests=[]
        def down(_db,_action,_owner,data):
            requests.append(data['request_id'])
            return {'status':'unavailable','retryAfter':300}
        self.r=CafeRoutine(self.path,None,down,request_progress,clock=lambda:self.clock)
        self.r.execute_one('stock')
        self.assertFalse(self.r.execute_one('stock'))
        self.clock+=timedelta(minutes=5)
        self.r.execute_one('stock')
        self.clock=self.clock.replace(hour=7)
        self.assertFalse(self.r.execute_one('stock'))
        self.assertEqual(self.count(),1)
        self.assertEqual(len(requests),2)
        self.assertEqual(requests[0],requests[1])

    def test_empty_shelf_does_not_schedule_bulk_on_a_daytime_wake_or_for_demo(self):
        from sage_cafe.cafe_routine import office
        from cafe_server import ROOT
        office(self.db,ROOT)
        hb.sync(self.db,'demo-owner','demo.2028',self.raw,0,self.clock)
        for hour,minute in [(3,59),(12,0),(23,59)]:
            self.clock=self.clock.replace(hour=hour,minute=minute)
            self.r.plan(self.db,self.clock)
        self.assertEqual(self.db.execute("SELECT count(*) FROM cafe_jobs WHERE kind IN ('stock','question')").fetchone()[0],0)
        self.clock=self.clock.replace(hour=4,minute=0)
        self.r.plan(self.db,self.clock)
        self.assertEqual([tuple(r) for r in self.db.execute('SELECT learner,remaining FROM cafe_stock_nights')],[('guest',10)])

    def test_real_engine_can_prepare_reviewed_item_without_creating_an_exposure(self):
        # Simulate the provider at the author/reviewer boundary using a real reference exercise.
        seed=self.db.execute("SELECT * FROM items WHERE state='approved' AND track='toefl' AND skill='detail' AND level=1 AND json_extract(body,'$.level')=1 LIMIT 1").fetchone()
        self.db.execute('DELETE FROM items WHERE id=?',(seed['id'],))
        item=json.loads(seed['body']);review=json.loads(seed['review'])
        def verdict(_client,_item,_refs,**kw):
            out={**review,'reasons':[],'reference_ids':[]}
            out['blind_review']={**review['blind_review'],'text_kind':kw['allowed_kinds'][0]}
            return out
        with patch.object(bank,'write_item',return_value=item) as writer,patch.object(bank,'fresh_references',return_value=[]),patch.object(bank,'assess_candidate',side_effect=verdict) as checker:
            args={'request_id':'stock-test-fixture','client_factory':lambda **_:SimpleNamespace(calls=[]),'prepare_only':True}
            first=bank.next_question(self.db,self.learner,'toefl','detail',**args)
            second=bank.next_question(self.db,self.learner,'toefl','detail',**args)
        self.assertEqual(first,second)
        self.assertEqual(first['status'],'prepared')
        self.assertEqual((writer.call_count,checker.call_count),(1,1))
        self.assertEqual(self.db.execute('SELECT count(*) FROM exposures').fetchone()[0],0)
        with self.assertRaises(ValueError):bank.answer(self.db,self.learner,first['item_id'],0)
