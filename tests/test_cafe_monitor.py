import json
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from sage_cafe import cafe_monitor as m
from sage_cafe import weekly_sources
from sage_cafe.cafe_db import connection
from sage_cafe.cafe_editorial import EditorialError, call_json
from sage_cafe.cafe_routine import CafeRoutine
from cafe_server import prepare_database, request_progress, run_action
from practice_engine import bank, journal
from practice_engine.deepseek import Flash


def stamp(iso):
    return int(datetime.fromisoformat(iso).timestamp())


def response(code, data):
    conn = Mock()
    res = conn.getresponse.return_value
    res.status = code
    res.getheader.return_value = ''
    res.read.return_value = json.dumps(data).encode()
    return conn


class MonitorTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)/'cafe.sqlite3'
        prepare_database(self.path)
        self.db = connection(self.path)
        self.addCleanup(self.db.close)

    def test_cny_tariffs_cache_and_japanese_day_boundary(self):
        for when,band in [('2026-12-07T09:59:59+09:00','off_peak'),('2026-12-07T10:00:00+09:00','peak'),
                          ('2026-12-07T13:00:00+09:00','off_peak'),('2026-12-07T15:00:00+09:00','peak'),
                          ('2026-12-07T19:00:00+09:00','off_peak'),('2027-02-08T10:00:00+08:00','off_peak'),
                          ('2027-01-31T10:00:00+08:00','off_peak'),('2030-01-07T10:00:00+08:00',None)]:
            self.assertEqual(m.price_band(stamp(when)),band,when)
        before = stamp('2026-12-07T23:59:59+09:00')
        self.db.execute('UPDATE ops_meta SET started=?',(before-86400,))
        capture = m.observe(self.path,'stock')
        for t in (before,before+1):
            capture(stage='write',model='DeepSeek-V4.1-Flash-1017',at=t,outcome='ok',status=200,
                    usage={'input_tokens':10000,'input_tokens_details':{'cached_tokens':5000},'output_tokens':1000})
        for model,usage in [('other-model',{'prompt_tokens':0,'completion_tokens':0}),
                            ('deepseek-flash',{'prompt_tokens':100,'completion_tokens':5}),('deepseek-flash',None)]:
            capture(stage='integrity',model=model,at=before+1,outcome='ok',status=200,usage=usage)
        today = m.report(self.db,1,now=before+2)['ai']
        self.assertEqual((today['calls'],today['priced'],today['cost_units']),(4,1,910000))
        self.assertEqual(m.report(self.db,7,now=before+2)['ai']['calls'],5)
        self.assertEqual(m.token_counts({'prompt_tokens':50,'prompt_cache_miss_tokens':45,'completion_tokens':0}),(50,5,0))
        self.assertEqual(m.token_counts({'prompt_tokens':4,'prompt_cache_hit_tokens':8,'completion_tokens':1}),(4,None,1))

    def test_real_request_paths_capture_retries_bad_content_and_missing_usage(self):
        cohort = {'input_tokens':120,'output_tokens':15,'input_tokens_details':{'cached_tokens':20}}
        valid = {'model':'deepseek-flash','status':'completed','usage':cohort,
                 'output':[{'type':'message','content':[{'type':'output_text','text':'{}'}]}]}
        clipped = {**valid,'status':'incomplete'}
        chat = {'choices':[{'finish_reason':'stop','message':{'content':'{}'}}],
                'usage':{'prompt_tokens':120,'completion_tokens':15,'prompt_cache_hit_tokens':20}}
        connections = [response(200,clipped),response(200,valid),response(429,{}),response(200,chat),
                       response(200,{**chat,'choices':[{'finish_reason':'stop','message':{'content':'bad private content'}}]})]
        with patch('practice_engine.deepseek.read_key',return_value='not-a-real-key'), patch('sage_cafe.cafe_editorial.read_key',return_value='not-a-real-key'), \
             patch('http.client.HTTPSConnection',side_effect=connections):
            flash = Flash(max_calls=2,observer=m.observe(self.path,'question'))
            self.assertEqual(flash.ask('integrity','private material',{}),{})
            for expected in ('failure','success','failure'):
                if expected=='success':
                    self.assertEqual(call_json('private material',{},observer=m.observe(self.path,'note')),{})
                else:
                    with self.assertRaises(EditorialError):call_json('private material',{},observer=m.observe(self.path,'note'))
        report = m.report(self.db)
        ai = report['ai']
        self.assertEqual((ai['calls'],ai['priced'],ai['failed'],ai['cached'],ai['input_tokens'],ai['output_tokens']),(5,4,3,80,480,60))
        self.assertCountEqual([r['reason'] for r in report['errors']['rows']],['incomplete','limits','format'])
        self.assertNotIn('private',json.dumps(report))

    def test_parallel_calls_reuse_and_duplicate_actions(self):
        owner = '1'*32
        self.db.execute('INSERT INTO cafe_accounts VALUES(?,?,?,?,?)',(owner,'reader','Reader',b'',b''))
        self.db.execute("INSERT INTO cafe_account_books VALUES(?,'personal',1,'{}')",(owner,))
        self.db.execute("UPDATE cafe_account_books SET document='{}' WHERE account=?",(owner,))
        self.db.execute("UPDATE cafe_account_books SET document='{\"edited\":true}' WHERE account=?",(owner,))
        for _ in range(2):m.visit(self.db,owner)
        row = self.db.execute("SELECT * FROM items WHERE state='approved' LIMIT 1").fetchone()
        item = json.loads(row['body'])
        for who in ('account:'+owner+':personal','account:'+owner+':personal.2028','cafe:guest:demo.2028'):
            view = bank.show_item(self.db,who,row['id'],item,row['level'])
            right = view['options'].index(item['options'][item['answer_index']])
            wrong = (right+1)%4
            for _ in range(2):
                bank.answer(self.db,who,row['id'],wrong)
                journal.review(self.db,who,row['id'],'review-same',right)
            self.db.execute("INSERT INTO cafe_reserve_items VALUES(?,?,?,'night_stock')",(who,'same-request',row['id']))
        stats = m.report(self.db)
        self.assertEqual(tuple(stats['activity'][k] for k in ('active','edit','visit','signup','answer','review')),(1,1,1,1,2,2))
        self.assertEqual((stats['ai']['calls'],stats['ai']['served']['night_stock']),(0,3))
        callback=m.observe(self.path,'stock')
        def write(stage):
            callback(stage=stage,model='deepseek-flash',at=time.time(),status=200,outcome='ok',
                     usage={'input_tokens':0,'output_tokens':1})
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(write,['integrity','write','blind_review','localize']*3))
        self.assertEqual(m.report(self.db)['ai']['calls'],12)

    def test_source_failure_sanitization_paging_and_retention(self):
        routine = CafeRoutine(self.path,None,run_action,request_progress)
        now = datetime.now(m.TOKYO)
        url='https://www.jasso.go.jp/ryugaku/eju/about/eju_guide/index.html'
        def unavailable(_):raise TimeoutError('private raw content')
        result=weekly_sources.collect(self.db,{'eju-jp':[url]},now,fetch=unavailable,on_error=routine.source_failed)
        self.assertEqual(result['failed'],1)
        for _ in range(23):m.error(self.db,'web','practice','unexpected',http=500)
        logs=m.report(self.db,source='sources',level='warning')['errors']
        entry=logs['rows'][0]
        self.assertEqual((entry['reason'],entry['host'],entry['attempt']),('timeout','www.jasso.go.jp',1))
        self.assertGreater(entry['retry_at'],int(now.timestamp()))
        self.assertNotIn('private',str(entry))
        self.assertEqual(len(m.report(self.db,source='web',page=2)['errors']['rows']),3)
        future=now+timedelta(days=91)
        m.prune(self.db,future.timestamp())
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM ops_errors').fetchone()[0],0)
        self.assertEqual(self.db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
