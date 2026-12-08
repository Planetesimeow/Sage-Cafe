from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
import json
import re
import unittest

from sage_cafe import cafe_accounts
from sage_cafe import cafe_handbook as hb
from sage_cafe import cafe_monitor as monitor
from sage_cafe import cafe_stock
from sage_cafe.cafe_db import connection
from sage_cafe.cafe_routine import CafeRoutine, office
from cafe_server import ROOT, prepare_database, request_progress, run_action
from sage_cafe.cafe_web import CafeWeb, origin_value


def notebook(title=None):
    tasks=[{'id':'task-1','title':title,'due':'2028-01-10'}] if title else []
    return {'version':1,'entryYear':2028,'schools':[],'exams':[],'tasks':tasks,'prefs':{}}


def payload(title,rev=0):
    doc=notebook(title)
    return {'book':'personal.2028','bookRevision':rev,'document':doc,
            'snapshot':{'year':2028,'tasks':doc['tasks'],'range':['eju']},'revision':0}


class AccountsTest(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db=Path(temp.name)/'cafe.sqlite3'
        prepare_database(self.db)
        with closing(connection(self.db)) as db:
            office(db,ROOT)
        self.routine=CafeRoutine(self.db,None,run_action,request_progress)
        self.app=CafeWeb(ROOT,self.db,None,self.routine,run_action,public_origin='https://cafe.example.test')
        self.password='a small cup of sage'

    def call(self,path,*,method='GET',body=None,token='',identity=None,origin='https://cafe.example.test',host='cafe.example.test',app=None,etag=None):
        raw=b'';mime=''
        if body is not None:
            is_form=path.startswith('/account/')
            raw=(urlencode(body) if is_form else json.dumps(body)).encode()
            mime='application/x-www-form-urlencoded' if is_form else 'application/json'
            method='POST'
        path,_,query=path.partition('?')
        env={'REQUEST_METHOD':method,'PATH_INFO':path,'QUERY_STRING':query,'HTTP_HOST':host,'SERVER_PORT':'53628','HTTP_ORIGIN':origin,
             'REMOTE_ADDR':'127.0.0.1','HTTP_COOKIE':token,'CONTENT_LENGTH':str(len(raw)),'CONTENT_TYPE':mime,'wsgi.input':BytesIO(raw)}
        if identity is not None:env['HTTP_X_CAFE_ACCOUNT']=identity
        if etag is not None:env['HTTP_IF_NONE_MATCH']=etag
        info=[]
        content=b''.join((app or self.app)(env,lambda status,headers:info.extend((int(status[:3]),dict(headers)))))
        return info[0],info[1],content

    def session(self,name='小鹿考生',mode='register'):
        status,headers,_=self.call('/account/'+mode,body={'username':name,'password':self.password})
        self.assertEqual(status,303)
        cookie=headers['Set-Cookie'].split(';')[0]
        status,headers,page=self.call('/',token=cookie)
        self.assertEqual(status,200)
        boot=json.loads(re.search(rb'id="cafe-account-data">(.*?)</script>',page).group(1))
        self.assertIn('no-store',headers['Cache-Control'])
        return cookie,boot['id'],boot['books']

    def test_artwork_urls_from_pages_scripts_and_styles_are_cacheable(self):
        token,_,_=self.session()
        for path,image in [('/','crest.svg'),('/account/login','scene-morning.webp'),
                           ('/cafe-opening.js','opening-morning-bg.webp'),
                           ('/island-scenes.js','shiori-morning-1.webp'),
                           ('/cafe-encounter.css','scene-blue.webp')]:
            with self.subTest(path=path):
                status,headers,source=self.call(path,token=token if path=='/' else '')
                self.assertEqual(status,200)
                original=(ROOT/'public/assets'/image).read_bytes()
                url='assets/'+image+'?v='+sha256(original).hexdigest()
                self.assertIn(url.encode(),source)
                self.assertNotIn('immutable',headers['Cache-Control'])
                status,headers,body=self.call('/'+url)
                self.assertEqual((status,body),(200,original))
                self.assertEqual(headers['Cache-Control'],'public, max-age=31536000, immutable')
                self.assertEqual(self.call('/'+url,method='HEAD'),(200,headers,b''))

    def test_artwork_replacement_updates_only_its_url_and_validators(self):
        public=self.db.parent.resolve()/'public'
        (public/'assets').mkdir(parents=True)
        self.app.public=public
        image=public/'assets/pose.webp'
        image.write_bytes(b'old')
        (public/'assets/other.webp').write_bytes(b'same')
        (public/'scene.js').write_text("const refs=['assets/pose.webp','assets/other.webp'];")
        def urls():
            return re.findall(r"'([^']+)'",self.call('/scene.js')[2].decode())
        before,other=urls()
        legacy='/assets/pose.webp'
        _,headers,_=self.call(legacy)
        self.assertEqual(headers['Cache-Control'],'no-cache')
        status,validated,body=self.call(legacy,etag='"different", W/'+headers['ETag'])
        self.assertEqual((status,validated['ETag'],body),(304,headers['ETag'],b''))
        image.write_bytes(b'new')
        current,unchanged=urls()
        self.assertNotEqual(current,before)
        self.assertEqual(unchanged,other)
        for path in (legacy,'/'+before):
            status,response,body=self.call(path,etag=headers['ETag'])
            self.assertEqual((status,response['Cache-Control'],body),(200,'no-cache',b'new'))
        self.assertIn('immutable',self.call('/'+current)[1]['Cache-Control'])

    def test_monitor_requires_explicit_access_on_each_request_and_logs_safe_server_errors(self):
        from unittest.mock import patch
        guest=CafeWeb(ROOT,self.db,None,self.routine,run_action)
        self.assertEqual(self.call('/admin/monitor',host='localhost:53628',app=guest)[1]['Location'],'/account/login')
        self.assertEqual(self.call('/api/admin/monitor')[0],403)
        operator,_,_=self.session('CafeOperator')
        student,_,_=self.session('CafeLearner')
        self.assertNotIn(b'/admin/monitor',self.call('/account',token=operator)[2])
        with closing(connection(self.db)) as db:
            monitor.access(db,'cafeoperator',True)
        self.assertIn(b'/admin/monitor',self.call('/account',token=operator)[2])
        for path in ('/admin/monitor','/api/admin/monitor'):
            self.assertEqual(self.call(path,token=student)[0],403)
        with patch.object(self.app,'home',side_effect=RuntimeError('private detail or credential')):
            self.assertEqual(self.call('/',token=student)[0],500)
        status,headers,raw=self.call('/admin/monitor?days=1&source=web',token=operator)
        self.assertEqual(status,200)
        self.assertIn('no-store',headers['Cache-Control'])
        self.assertIn('错误日志'.encode(),raw)
        report=json.loads(self.call('/api/admin/monitor?days=1&source=web',token=operator)[2])
        self.assertEqual((report['errors']['rows'][0]['http'],report['activity']['active']),(500,2))
        self.assertRegex(report['errors']['rows'][0]['location'],r'^sage_cafe/cafe_web\.py:[1-9][0-9]*$')
        self.assertNotIn(b'private detail',raw)
        self.assertEqual(self.call('/api/admin/monitor?days=999',token=operator)[0],400)
        self.assertEqual(self.call('/admin/monitor',method='POST',token=operator)[0],405)
        self.assertEqual(self.call('/templates/monitor.html',token=student)[0],404)
        with closing(connection(self.db)) as db:monitor.access(db,'cafeoperator',False)
        self.assertEqual(self.call('/api/admin/monitor',token=operator)[0],403)
        self.assertNotIn(b'/admin/monitor',self.call('/account',token=operator)[2])

    def test_cloud_registration_sessions_and_local_guest_are_distinct(self):
        self.assertEqual(self.call('/')[1]['Location'],'/account/login')
        self.assertEqual(self.call('/api/practice/session')[0],401)
        self.assertEqual(self.call('/healthz',host='127.0.0.1')[0],200)
        self.assertEqual(self.call('/account/register',host='invalid.test')[0],403)
        x=self.call('/account/register',body={'username':'FirstGuest','password':self.password},origin='https://unrelated.test')
        self.assertEqual(x[0],403)
        guest_app=CafeWeb(ROOT,self.db,None,self.routine,run_action)
        self.assertIn('sage_practice_session=',self.call('/api/practice/session',host='localhost:53628',app=guest_app)[1]['Set-Cookie'])
        a,uid,_=self.session()
        self.assertEqual(self.call('/api/practice/stock',token=a,identity='guest',body={'book':'personal.2028'})[0],401)
        self.assertEqual(self.call('/api/practice/stock',token=a,body={'book':'personal.2028'})[0],401)
        self.assertEqual(self.call('/api/practice/stock',token=a,identity=uid,body={'book':'demo.2028'})[0],400)
        self.assertEqual(self.call('/api/practice/next',token=a,identity=uid,body={'book':'personal.2028'})[0],404)
        res=self.call('/account/login',body={'username':'小鹿考生','password':'a different passphrase'})
        self.assertEqual(res[0],401)
        newer,same,_=self.session(mode='login')
        self.assertEqual(same,uid)
        self.assertNotEqual(newer,a)
        self.assertEqual(self.call('/account/logout',body={'account':uid},token=a)[0],303)
        self.assertEqual(self.call('/api/practice/session',token=a)[0],401)
        self.assertEqual(self.call('/api/practice/session',token=newer,identity=uid)[0],200)

    def test_versioned_notebook_is_durable_and_owner_bound(self):
        a,aid,_=self.session()
        b,bid,_=self.session('另一位考生')
        def sync(token,identity,data):
            status,_,body=self.call('/api/practice/sync',token=token,identity=identity,body=data)
            self.assertEqual(status,200);return json.loads(body)
        first=sync(a,aid,payload('报名提醒'))
        self.assertEqual(first['bookRevision'],1)
        self.assertEqual(sync(a,aid,payload('报名提醒'))['bookRevision'],1)
        second=sync(a,aid,payload('预约面试',1))
        self.assertEqual(second['bookRevision'],2)
        outdated=sync(a,aid,payload('另一项修改',1))
        self.assertEqual((outdated['status'],outdated['document']['tasks'][0]['title']),('book_conflict','预约面试'))
        self.assertEqual(self.call('/api/practice/sync',token=b,identity=aid,body=payload('错位'))[0],401)
        self.assertEqual(self.call('/api/practice/sync',token=a,identity=aid,body={**payload('无效'),'snapshot':{'year':2027}})[0],400)
        self.assertEqual(self.call('/api/practice/book-version',token=b,identity=bid,body={'book':'personal.2028','bookRevision':0})[2],
                         b'{"status": "current", "bookRevision": 0}')
        prepare_database(self.db)
        _,same,books=self.session(mode='login')
        self.assertEqual(same,aid);self.assertEqual(books['personal.2028']['document']['tasks'][0]['title'],'预约面试')
        with closing(connection(self.db)) as db:
            self.assertEqual(hb.handbook(db,'account:'+aid+':personal.2028')['tasks'][0]['title'],'预约面试')
            self.assertIsNone(hb.handbook(db,'account:'+bid+':personal.2028'))
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0],'ok')

    def test_second_device_resumes_the_same_board_and_another_account_cannot_submit_it(self):
        token,uid,_=self.session()
        other,oid,_=self.session('看书的小鹿')
        book=payload(None)
        book['snapshot'].update(range=['toefl'],practiceFocus={'track':'toefl','skill':'detail'})
        self.assertEqual(self.call('/api/practice/sync',token=token,identity=uid,body=book)[0],200)
        owner='account:'+uid+':personal.2028'
        with closing(connection(self.db)) as db:
            cafe_stock.schedule(db,owner,'2026-12-07')
            cafe_stock.fill_step(db,owner,'2026-12-07')
        def api(action,t,i,body):
            status,_,raw=self.call('/api/practice/'+action,token=t,identity=i,body={'book':'personal.2028',**body})
            return status,json.loads(raw)
        status,q=api('board',token,uid,{})
        self.assertEqual((status,q['source']),(200,'night_stock'))
        second,identity,_=self.session(mode='login')
        self.assertEqual(api('board',second,identity,{})[1]['item_id'],q['item_id'])
        self.assertEqual(api('answer',other,oid,{'item_id':q['item_id'],'choice':0})[0],400)
        self.assertEqual(api('answer',second,identity,{'item_id':q['item_id'],'choice':0})[0],200)
        self.assertIn('result',api('board',token,uid,{})[1])
        self.assertEqual(sum(s['attempts'] for s in api('performance',other,oid,{'days':7})[1]['subjects']),0)

    def test_simultaneous_edits_and_password_reset(self):
        a,uid,_=self.session('CafeReader')
        with ThreadPoolExecutor(max_workers=2) as pool:
            def change(title):
                return json.loads(self.call('/api/practice/sync',token=a,identity=uid,body=payload(title))[2])['status']
            self.assertCountEqual(pool.map(change,['练习日语','准备面试']),['synced','book_conflict'])
        with closing(connection(self.db)) as db:
            row=db.execute('SELECT salt,password_hash FROM cafe_accounts WHERE id=?',(uid,)).fetchone()
            self.assertNotEqual(row['password_hash'],self.password.encode())
            self.assertEqual(len(row['salt']),16)
            cafe_accounts.reset_password(db,'cAfErEaDer','a new and private password')
        self.assertEqual(self.call('/api/practice/session',token=a,identity=uid)[0],401)
        self.assertEqual(self.call('/account/login',body={'username':'CafeReader','password':self.password})[0],401)
        self.assertEqual(origin_value('https://Cafe.Example.test:443/'),'https://cafe.example.test')
        for origin in ['http://cafe.example.test','https://user@cafe.example.test','https://cafe.example.test/path']:
            with self.assertRaises(ValueError):origin_value(origin)

    def test_form_validation_throttling_and_secure_cookie(self):
        form={'username':'StudyBird','password':self.password}
        status,headers,_=self.call('/account/register',body=form)
        self.assertEqual(status,303)
        for flag in ('HttpOnly','Secure','SameSite=Lax','Path=/'):
            self.assertIn(flag,headers['Set-Cookie'])
        self.assertEqual(self.call('/account/register',body={**form,'username':'studybird'})[0],409)
        self.assertEqual(self.call('/account/register',body={'username':'Seabird','password':'short'})[0],400)
        with closing(connection(self.db)) as db:
            for _ in range(12):
                cafe_accounts.allow_attempt(db,'login','127.0.0.1','studybird')
        self.assertEqual(self.call('/account/login',body=form)[0],429)
