from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from sage_cafe import cafe_handbook as hb
from sage_cafe import cafe_exam_news as exam_news
from sage_cafe import shiori_daily
from sage_cafe.cafe_routine import CafeRoutine, office
from cafe_server import connection, prepare_database, request_progress, run_action, ROOT
from practice_engine import bank
from practice_engine.deepseek import ServiceError


def tokyo(s):
    return datetime.fromisoformat(s).replace(tzinfo=hb.TOKYO)


class RoutineTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/'practice.sqlite3'
        prepare_database(self.path)
        self.db=connection(self.path);self.addCleanup(self.db.close)
        office(self.db,ROOT)
        self.scope='personal.2028';self.user='test:'+self.scope
        self.now=tokyo('2026-12-07T04:00:00')
        self.raw={'year':2028,'schools':[],'tasks':[],'region':'cn','range':['toefl'],'scores':{},'examChoices':[]}
        def down(*args,**kwargs):raise ServiceError('simulated unavailable')
        self.mock=patch.object(bank,'Flash',side_effect=down);self.mock.start();self.addCleanup(self.mock.stop)
        self.r=CafeRoutine(self.path,None,run_action,request_progress,clock=lambda:self.now,call=down)

    def sync(self,user=None,rev=0):
        return self.r.wake(self.db,user or self.user,self.scope,'sync',{'snapshot':self.raw,'revision':rev})
    def board(self,**kwargs):
        return self.r.wake(self.db,self.user,self.scope,'board',kwargs)

    def test_clock_exam_and_http_connections_can_turn_over_together(self):
        self.sync()
        exam=exam_news.ExamNews(self.path)
        sources=(self.r.connect,exam.connect,lambda:connection(self.path))
        def visit(index):
            with closing(sources[index%len(sources)]()) as db:
                self.assertEqual(db.execute('PRAGMA foreign_keys').fetchone()[0],1)
                if index%len(sources)==0:
                    hb.queue(db,'note',self.user,'concurrency-check')
                return hb.handbook(db,self.user)['year']
        with ThreadPoolExecutor(max_workers=8) as workers:
            self.assertEqual(list(workers.map(visit,range(180))),[2028]*180)
        self.assertEqual(self.db.execute("SELECT count(*) FROM cafe_jobs WHERE slot='concurrency-check'").fetchone()[0],1)

    def test_sync_is_idempotent_edits_and_deletions_do_not_resurrect(self):
        self.raw['tasks']=[{'id':'a','title':'核对证件','due':'2026-12-07'}];self.raw['notes']='private field'
        self.assertEqual(self.sync()['revision'],1);self.assertEqual(self.sync()['revision'],1)
        self.assertIn('核对证件',self.r.wake(self.db,self.user,self.scope,'daily',{})['note'])
        self.raw['tasks']=[]
        self.assertEqual(self.sync()['status'],'conflict')
        self.assertEqual(self.sync(rev=1)['revision'],2)
        self.assertNotIn('private field',hb.packed(hb.handbook(self.db,self.user)))
        self.assertNotIn('核对证件',self.r.wake(self.db,self.user,self.scope,'daily',{})['note'])
        self.assertEqual(self.r.wake(self.db,'other',self.scope,'daily',{})['status'],'needs_sync')

    def test_unanswered_survives_four_restart_then_only_next_cycle_or_deliberate_extra(self):
        self.sync()
        view=self.board();rid=view['request_id'];self.assertTrue(self.r.execute_one('question'))
        waiting=self.board();self.assertEqual(waiting['status'],'ready');self.assertEqual(waiting['source'],'reviewed_reserve')
        self.assertNotIn('correct_option',waiting);self.assertNotIn('result',waiting)
        self.assertEqual(self.board(mode='more',after=rid)['request_id'],rid)
        self.now=tokyo('2026-12-08T04:00:09');self.r.plan(self.db,self.now)
        self.assertEqual(self.board()['item_id'],waiting['item_id'])
        self.r=CafeRoutine(self.path,None,run_action,request_progress,clock=lambda:self.now,call=lambda *args:None)
        self.now=tokyo('2026-12-08T10:00:00')
        with patch.object(bank,'now',return_value=self.now.isoformat()):
            run_action(self.db,'answer',self.user,{'item_id':waiting['item_id'],'choice':0})
        self.assertEqual(self.board()['request_id'],rid);self.assertIn('result',self.board())
        self.now=tokyo('2026-12-09T03:59:59');self.assertEqual(self.board()['request_id'],rid)
        self.now+=timedelta(seconds=1)
        other=self.board()['request_id'];self.assertNotEqual(other,rid)
        self.assertEqual(self.board(mode='more',after=rid)['request_id'],other)

    def test_simultaneous_tabs_and_reference_delivery_in_two_handbooks(self):
        self.sync();self.sync('another')
        book=hb.handbook(self.db,self.user)
        def open_one(_):
            with closing(connection(self.path)) as conn:return hb.reserve_board(conn,self.user,book,self.now)
        with ThreadPoolExecutor(max_workers=4) as pool:keys=set(pool.map(open_one,range(10)))
        self.assertEqual(len(keys),1)
        for _ in range(2):self.assertTrue(self.r.execute_one('question'))
        first=self.board()
        second=self.r.wake(self.db,'another',self.scope,'board',{})
        self.assertEqual((first['status'],second['status']),('ready','ready'))
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM exposures').fetchone()[0],2)
        run_action(self.db,'answer',self.user,{'item_id':first['item_id'],'choice':1})
        self.assertNotIn('result',self.r.wake(self.db,'another',self.scope,'board',{}))

    def test_week_and_daily_clock_and_offline_note_retry(self):
        self.now=tokyo('2026-12-07T02:59:59');self.sync()
        self.r.plan(self.db,self.now)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM cafe_jobs WHERE kind='news'").fetchone()[0],0)
        self.now+=timedelta(seconds=1);self.r.plan(self.db,self.now)
        self.r.plan(self.db,self.now)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM cafe_jobs WHERE kind='news'").fetchone()[0],4)
        self.now=tokyo('2026-12-07T04:00:00');self.r.plan(self.db,self.now)
        self.r.execute_one('note');self.r.execute_one('note')
        day=self.r.wake(self.db,self.user,self.scope,'daily',{})
        self.assertEqual((day['day'],day['quality'],len(day['greetings'])),('2026-12-07','local',7))
        self.assertFalse(self.r.execute_one('note'))
        tries=self.db.execute("SELECT tries FROM cafe_jobs WHERE kind='note' AND slot='2026-12-07'").fetchone()[0]
        self.assertEqual(tries,1)

    def test_daily_job_serves_scene_descriptions_with_the_greetings(self):
        calls = []
        def generate(system, payload):
            calls.append(payload)
            return {'note': '窗边的小桌替你留着呢。',
                    'greetings': {k: [shiori_daily.STOCK[k][0]] for k in shiori_daily.SCENES},
                    'descriptions': {k: [scene] for k, scene in shiori_daily.SCENES.items()}}
        self.r.call = generate
        self.sync()
        self.assertTrue(self.r.execute_one('note'))
        self.assertFalse(self.r.execute_one('note'))
        self.raw['tasks'] = [{'id':'a','title':'还书','due':'2026-12-07'}]
        self.sync(rev=1)
        card = self.r.wake(self.db, self.user, self.scope, 'daily', {})
        self.assertEqual(card['descriptions']['morning'], [shiori_daily.SCENES['morning']])
        self.assertEqual(card['quality'], 'ai')
        self.assertIn('还书', card['note'])
        self.assertEqual(len(calls), 1)
        self.now += timedelta(days=1)
        self.r.plan(self.db, self.now)
        self.r.execute_one('note')
        self.assertEqual(calls[-1]['上期场景描述'], card['descriptions'])

    def test_pinned_topic_without_a_reviewed_reserve_keeps_the_request(self):
        from practice_engine.items import skills_for
        available={row[0] for row in self.db.execute("SELECT DISTINCT skill FROM items WHERE track='eju-general' AND state='approved'")}
        topic=next(skill for skill in skills_for('eju-general') if skill not in available)
        self.raw['range']=['eju-general']
        self.raw['practiceFocus']={'track':'eju-general','skill':topic}
        self.sync()
        self.assertEqual(hb.handbook(self.db,self.user)['practiceFocus']['skill'],topic)
        first=self.board()
        self.assertEqual(first['skill'],topic)
        self.assertTrue(self.r.execute_one('question'))
        held=self.board()
        self.assertEqual((held['status'],held['request_id'],held['skill']),('retry_later',first['request_id'],topic))
        self.now+=timedelta(days=1)
        self.r.plan(self.db,self.now)
        recovered=self.board()
        self.assertEqual(recovered['request_id'],first['request_id'])
        self.assertEqual(self.db.execute('SELECT count(*) FROM exposures').fetchone()[0],0)

    def test_exam_correction_needs_owner_and_new_session_announced_once(self):
        old={'id':'eju-jp-2027-1','date':'2027-06-20','close':'2027-03-11','source':'https://www.jasso.go.jp/'}
        changed={**old,'close':'2027-03-12'};more={**old,'id':'eju-jp-2027-2','date':'2027-11-14'}
        rows=exam_news.apply_edition(self.db,'eju-jp',[old],[changed,more],self.now)
        self.assertTrue(rows[0]['reviewPending']);self.assertEqual(rows[0]['close'],old['close'])
        key=self.db.execute('SELECT id FROM exam_revisions').fetchone()[0]
        exam_news.decide(self.db,key,True,self.now)
        actual=exam_news.ExamNews(self.path).visible({'eju-jp':{'rows':rows}})
        self.assertEqual(actual['eju-jp']['rows'][0]['close'],changed['close'])
        exam_news.apply_edition(self.db,'eju-jp',rows,[changed,more],self.now)
        self.assertEqual(len(exam_news.news_for(self.db,['eju-jp'],'2026-12-01')),2)
