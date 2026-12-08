"""Exercise review decisions through the café's HTTP entry points with an isolated catalog."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from io import BytesIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import urlencode, urlsplit

from sage_cafe import cafe_accounts as accounts
from sage_cafe import cafe_exam_news as exams
from sage_cafe import cafe_handbook as hb
from sage_cafe import cafe_monitor as monitor
from sage_cafe import cafe_reviews as reviews
from sage_cafe.cafe_db import connection
from sage_cafe.cafe_routine import CafeRoutine, office
from cafe_server import ROOT, prepare_database, request_progress, run_action
from sage_cafe.cafe_web import CafeWeb
from sage_cafe.exam_calendar import ExamCalendar
from sage_cafe import weekly_sources as news
from test_weekly_sources import SCOPE, PROGRAM, ROUTE, NOTICE, SCOPE_QUOTE, candidate, guide, html, moment, quote


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'review.sqlite3'
        prepare_database(self.path)
        self.db=connection(self.path)
        self.addCleanup(self.db.close)
        office(self.db,ROOT)
        self.calendar=ExamCalendar(ROOT/'public/exam-calendar-seed.js',self.path.with_suffix('.exam.json'),providers={})
        self.calendar.news=exams.ExamNews(self.path)
        self.routine=CafeRoutine(self.path,self.calendar,run_action,request_progress,clock=lambda:moment(21))
        self.app=CafeWeb(ROOT,self.path,self.calendar,self.routine,run_action,public_origin='https://cafe.example.test')
        self.password='a test passphrase for reviewers'
        self.token=self.account('ReviewDesk',reviewer=True)
        self.selected={SCOPE:{PROGRAM:[ROUTE]}}

    def call(self,url,token='',form=None,*,local=False,origin=None):
        parts=urlsplit(url)
        raw=urlencode(form).encode() if form is not None else b''
        host='localhost:53628' if local else 'cafe.example.test'
        env={'PATH_INFO':parts.path,'QUERY_STRING':parts.query,'REQUEST_METHOD':'POST' if form is not None else 'GET',
             'HTTP_HOST':host,'SERVER_PORT':'53628','HTTP_COOKIE':token,'REMOTE_ADDR':'127.0.0.1',
             'HTTP_ORIGIN':origin or (('http://' if local else 'https://')+host),
             'CONTENT_TYPE':'application/x-www-form-urlencoded','CONTENT_LENGTH':str(len(raw)),'wsgi.input':BytesIO(raw)}
        app=CafeWeb(ROOT,self.path,self.calendar,self.routine,run_action) if local else self.app
        headers=[]
        payload=b''.join(app(env,lambda status,attrs:headers.extend((int(status[:3]),dict(attrs))))).decode()
        return headers[0],headers[1],payload

    def account(self,name,reviewer=False):
        status,headers,_=self.call('/account/register',form={'username':name,'password':self.password})
        self.assertEqual(status,303)
        if reviewer:reviews.access(self.db,name,True)
        return headers['Set-Cookie'].split(';')[0]

    def collect(self,day,proposed,url=NOTICE,withdraw=False):
        body=html('<p>'+SCOPE_QUOTE+'。出願要項は改めてお知らせします。</p>') if withdraw else guide(proposed)
        if day==14:body=html('<p>'+SCOPE_QUOTE+'</p><p>'+quote(proposed)+'</p>','2026-12-12')
        result=news.collect(self.db,{SCOPE:[url]},moment(day),fetch=lambda _:body,
                            extract=lambda *_:[] if withdraw else [candidate(proposed)],force=True)
        self.assertEqual(result['failed'],0)

    def school_revision(self):
        self.collect(14,20)
        old=news.calendar_for(self.db,self.selected)
        self.assertEqual(len(old),1)
        self.collect(16,18)
        return old[0],news.pending_reviews(self.db)[0]['id']

    def form(self,path,token=None,decision='approve',note=''):
        status,_,page=self.call(path,token or self.token)
        self.assertEqual(status,200)
        fields=dict(re.findall(r'type="hidden" name="(version|proof)" value="([0-9a-f]{64})"',page))
        self.assertEqual(set(fields),{'proof','version'})
        return {**fields,'decision':decision,'note':note}

    def test_evidence_queue_audit_and_real_handbook_projection(self):
        old,key=self.school_revision()
        url='/admin/reviews/notice/'+key
        status,headers,page=self.call('/admin/reviews?domain=school',self.token)
        self.assertEqual(status,200)
        self.assertIn('no-store',headers['Cache-Control'])
        self.assertIn('北海道大学',page)
        self.assertNotIn(url,self.call('/admin/reviews?domain=exam',self.token)[2])
        _,_,page=self.call(url,self.token)
        self.assertIn('人文科学科',page)
        self.assertIn(quote(20),self.call(url+'/source/previous',self.token)[2])
        self.assertIn(quote(18),self.call(url+'/source/current',self.token)[2])
        self.assertIn('2028-01-20',page)
        self.assertIn('2028-01-18',page)
        book=hb.clean_snapshot({'year':2028,'range':['eju'],'schools':[{'school':SCOPE,'program':PROGRAM,'routes':[ROUTE]}]},'personal.2028')
        memo=lambda:self.routine.memo(self.db,'test-review',book,'2026-12-21')
        self.assertEqual(memo()['events'],[])
        data=self.form(url,note='内用复核备注 <校方>')
        self.assertEqual(self.call(url,self.token,data)[0],303)
        self.assertEqual(self.call(url,self.token,{**data,'note':'second submission'})[0],303)
        self.assertEqual(self.call(url,self.token,{**data,'decision':'reject'})[0],409)
        self.assertEqual([(e['event_id'],e['date']) for e in memo()['events']],[(old['event_id'],'2028-01-18')])
        self.assertNotIn('内用',json.dumps(memo(),ensure_ascii=False))
        self.assertEqual(news.calendar_for(self.db,{SCOPE:{PROGRAM:['另一条路线']}}),[])
        self.assertNotIn(url,self.call('/admin/reviews',self.token)[2])
        self.assertIn(url,self.call('/admin/reviews?view=history',self.token)[2])
        history=self.call(url,self.token)[2]
        self.assertIn('ReviewDesk',history)
        self.assertIn('&lt;校方&gt;',history)
        self.assertNotIn('second submission',history)

    def test_source_disappearance_competing_proposals_and_stale_forms(self):
        old,key=self.school_revision()
        url='/admin/reviews/notice/'+key
        prior_form=self.form(url)
        self.collect(17,19)
        latest=next(r for r in news.pending_reviews(self.db) if r['id']!=key)
        self.assertEqual(self.call(url,self.token,prior_form)[0],409)
        self.assertIn(latest['id'],self.call(url,self.token)[2])
        newer='/admin/reviews/notice/'+latest['id']
        self.assertEqual(self.call(newer,self.token,self.form(newer))[0],303)
        self.assertEqual(self.call(url,self.token,prior_form)[0],409)
        self.assertEqual(news.calendar_for(self.db,self.selected)[0]['date'],'2028-01-19')
        self.collect(20,0,withdraw=True)
        gone='/admin/reviews/notice/'+news.pending_reviews(self.db)[0]['id']
        self.assertIn('新版资料已找不到',self.call(gone,self.token)[2])
        self.assertEqual(news.calendar_for(self.db,self.selected),[])
        self.assertEqual(self.call(gone,self.token,self.form(gone,decision='reject'))[0],303)
        self.assertEqual(news.calendar_for(self.db,self.selected)[0]['event_id'],old['event_id'])

    def test_faculty_exception_preserves_dates_for_other_wishes(self):
        common=SCOPE_QUOTE.replace('文学部 人文科学科','全学部')
        whole={**candidate(20),'program_ids':[],'all_programs':True,'scope_quote':common}
        first=html('<p>'+common+'</p><p>'+quote(20)+'</p>','2026-12-12')
        news.collect(self.db,{SCOPE:[NOTICE]},moment(14),fetch=lambda _:first,extract=lambda *_:[whole])
        other=self.db.execute('SELECT program_id FROM intake_programs WHERE scope_id=? AND program_id!=? LIMIT 1',(SCOPE,PROGRAM)).fetchone()[0]
        def dates(pids):
            return {r['date'] for r in news.calendar_for(self.db,{SCOPE:{pid:[ROUTE] for pid in pids}})}
        self.assertEqual(dates([other]),{'2028-01-20'})
        specific=NOTICE+'-faculty'
        narrow=html('<p>'+SCOPE_QUOTE+'</p><p>'+quote(18)+'</p>','2026-12-15')
        news.collect(self.db,{SCOPE:[specific]},moment(16),fetch=lambda _:narrow,extract=lambda *_:[candidate(18)])
        self.assertEqual(dates([other]),{'2028-01-20'})
        self.assertEqual(dates([PROGRAM]),set())
        self.assertEqual([r['program_id'] for r in news.available_routes(self.db,{SCOPE:{other:[],PROGRAM:[]}})],[other])
        key=news.pending_reviews(self.db)[0]['id']
        url='/admin/reviews/notice/'+key
        self.assertIn('全校适用',self.call(url,self.token)[2])
        self.assertEqual(self.call(url,self.token,self.form(url))[0],303)
        self.assertEqual(dates([PROGRAM]),{'2028-01-18'})
        self.assertEqual(dates([PROGRAM,other]),{'2028-01-18','2028-01-20'})
        self.collect(20,19,url=specific)
        new='/admin/reviews/notice/'+news.pending_reviews(self.db)[0]['id']
        self.assertEqual(self.call(new,self.token,self.form(new))[0],303)
        self.assertEqual(dates([PROGRAM]),{'2028-01-19'})
        self.assertEqual(dates([other]),{'2028-01-20'})

    def test_confirmed_suspension_with_an_old_deadline_does_not_schedule_it_again(self):
        self.collect(14,20)
        text=quote(20)+' この選抜の募集を停止します。'
        body=html('<p>'+SCOPE_QUOTE+'</p><p>'+text+'</p>')
        raw={**candidate(20),'quote':text,'kind':'stop','title':'该路线停招'}
        news.collect(self.db,{SCOPE:[NOTICE]},moment(18),fetch=lambda _:body,extract=lambda *_:[raw],force=True)
        key=news.pending_reviews(self.db)[0]['id']
        # A pending proposal written by an older collector must be safe to review as well.
        self.db.execute('UPDATE weekly_news SET eligible_event=1 WHERE id=?',(key,))
        url='/admin/reviews/notice/'+key
        self.assertEqual(self.call(url,self.token,self.form(url))[0],303)
        self.assertEqual(news.calendar_for(self.db,self.selected),[])
        self.assertEqual(news.news_for(self.db,self.selected,[],'2026-12-01')[0]['kind'],'stop')

    def test_permissions_proof_and_local_test_account_exclusion_in_cloud(self):
        _,key=self.school_revision()
        url='/admin/reviews/notice/'+key
        student=self.account('OnlyStudent')
        monitor.access(self.db,'onlystudent',True)
        self.assertNotIn('/admin/reviews',self.call('/account',student)[2])
        self.assertNotIn('/admin/reviews',self.call('/admin/monitor',student)[2])
        for route in ('/admin/reviews',url,url+'/source/current'):
            self.assertEqual(self.call(route)[1]['Location'],'/account/login')
            self.assertEqual(self.call(route,student)[0],403)
        form=self.form(url)
        self.assertEqual(self.call(url,self.token,form,origin='https://other.example.test')[0],403)
        self.assertEqual(self.call(url,self.token,{**form,'proof':'0'*64})[0],403)
        second=self.account('OtherDesk',True)
        self.assertEqual(self.call(url,second,form)[0],403)
        reviews.access(self.db,'ReviewDesk',False)
        self.assertEqual(self.call(url,self.token,form)[0],403)
        self.assertEqual(len(news.pending_reviews(self.db)),1)
        accounts.create_local_test(self.db,'LocalFixture','cup')
        reviews.access(self.db,'LocalFixture',True)
        login={'username':'LocalFixture','password':'cup'}
        status,headers,_=self.call('/account/login',form=login,local=True)
        self.assertEqual(status,303)
        local_cookie=headers['Set-Cookie'].split(';')[0]
        self.assertEqual(self.call(url,local_cookie,local=True)[0],200)
        self.assertEqual(self.call('/account/login',form=login)[0],401)
        self.assertEqual(self.call(url,local_cookie)[0],303)
        self.assertEqual(self.call('/account/register',form={'username':'ShortPass','password':'cup'},local=True)[0],400)

    def test_exam_decision_competition_and_persisted_calendar(self):
        scope='eju-jp'
        source=self.calendar.snapshot()['feeds'][scope]['rows']
        old=source[-1]
        new={**old,'close':(date.fromisoformat(old['close'])+timedelta(days=1)).isoformat()}
        self.calendar.providers[scope]=lambda *_:[*source[:-1],new]
        self.calendar.refresh_one(scope)
        key=self.db.execute("SELECT id FROM exam_revisions WHERE state='pending'").fetchone()[0]
        url='/admin/reviews/exam/'+key
        self.assertIn(url,self.call('/admin/reviews?domain=exam',self.token)[2])
        self.assertIn(old['close'],self.call(url,self.token)[2])
        self.assertIn(new['close'],self.call(url,self.token)[2])
        def current():return json.loads(self.call('/api/exam-calendar')[2])['feeds'][scope]['rows'][-1]
        self.assertTrue(current()['reviewPending'])
        other=self.account('SecondExamReader',True)
        yes=self.form(url); no=self.form(url,other,'reject')
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda args:self.call(url,*args)[0],[(self.token,yes),(other,no)]))
        self.assertCountEqual(results,[303,409])
        winner=results[0]==303
        self.assertEqual(current()['close'],new['close'] if winner else old['close'])
        self.assertFalse(current().get('reviewPending'))
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM cafe_review_decisions WHERE item=?',(key,)).fetchone()[0],1)
        self.assertNotEqual(reviews.exam_version(self.db),'initial')
        replay=ExamCalendar(ROOT/'public/exam-calendar-seed.js',self.path.with_suffix('.exam.json'),providers={})
        replay.news=exams.ExamNews(self.path)
        self.assertEqual(replay.snapshot()['feeds'][scope]['rows'][-1],current())

    def test_reappearing_exam_withdrawal_has_new_decision_identity(self):
        scope='toefl-cn'
        rows=self.calendar.snapshot()['feeds'][scope]['rows']
        def replace(items):
            self.calendar.providers[scope]=lambda *_:items
            self.calendar.refresh_one(scope)
        replace(rows[:-1])
        first=self.db.execute("SELECT id FROM exam_revisions WHERE state='pending'").fetchone()[0]
        url='/admin/reviews/exam/'+first
        stale=self.form(url)
        replace(rows)
        replace(rows[:-1])
        new=self.db.execute("SELECT id FROM exam_revisions WHERE state='pending'").fetchone()[0]
        self.assertNotEqual(first,new)
        self.assertEqual(self.call(url,self.token,stale)[0],409)
        url='/admin/reviews/exam/'+new
        self.assertIn('北京时间',self.call(url,self.token)[2])
        self.assertEqual(self.call(url,self.token,self.form(url))[0],303)
        self.assertNotIn(rows[-1]['id'],[r['id'] for r in self.calendar.snapshot()['feeds'][scope]['rows']])
