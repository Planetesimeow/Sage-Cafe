"""Shared HTTP application for the local café and its single-instance cloud service."""
from contextlib import closing
from hashlib import sha256
from html import escape
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
import json
import logging
import mimetypes
from pathlib import Path
import re
import secrets
import sqlite3
from string import Template
from urllib.parse import parse_qs, urlsplit

from . import cafe_accounts as accounts
from . import cafe_artwork as artwork
from . import study_journal
from . import cafe_handbook as hb
from . import cafe_monitor as monitor
from . import cafe_monitor_view as monitor_view
from . import cafe_reviews as reviews
from . import cafe_review_view as review_view
from .cafe_db import connection
from practice_engine.items import Invalid, skills_for

SERVICE = 'sage-cafe-practice-v1'
GUEST = 'sage_practice_session'
SESSION = 'sage_cafe_account'
PRIVATE = [('Cache-Control','no-store'),('Vary','Cookie')]
ACTIONS = {'answer','review','status','mistake','mistakes','performance','sync','daily','board','stock','next','book-version','study'}


def origin_value(value):
    u=urlsplit(value)
    try:
        host,port=u.hostname,u.port
    except ValueError:
        raise ValueError('CAFE_PUBLIC_ORIGIN 需要完整站点地址。') from None
    if (not host or u.username is not None or u.password is not None or u.query or u.fragment
            or u.path not in ('','/') or u.scheme not in ('https','http')
            or not re.fullmatch(r'[a-zA-Z0-9.\-:\[\]]+',u.netloc)
            or u.scheme=='http' and host not in ('localhost','127.0.0.1','::1')):
        raise ValueError('CAFE_PUBLIC_ORIGIN 需要 HTTPS 站点地址；本机预演可用 HTTP 回环地址。')
    authority=f'[{host}]' if ':' in host else host
    default=443 if u.scheme=='https' else 80
    if port is not None and port!=default:authority+=f':{port}'
    return u.scheme+'://'+authority


def cookie(env,name):
    jar=SimpleCookie()
    try:
        jar.load(env.get('HTTP_COOKIE',''))
    except CookieError:
        return None
    token=jar[name].value if name in jar else ''
    return token if re.fullmatch(r'[A-Za-z0-9_-]{43}',token) else None


def reply(status, body=b'', mime='text/plain; charset=utf-8', headers=()):
    if isinstance(body,str):
        body=body.encode()
    return status,[('Content-Type',mime),('Content-Length',str(len(body))),*headers],[body]


def api(data,status=200,headers=()):
    return reply(status,json.dumps(data,ensure_ascii=False),'application/json; charset=utf-8',PRIVATE+list(headers))


def redirect(path,headers=()):
    return reply(303,headers=[*PRIVATE,('Location',path),*headers])


def read_body(env, mime, limit):
    if env.get('CONTENT_TYPE','').split(';')[0].strip().lower()!=mime:
        raise accounts.AccountError('请求格式有误。',415)
    length=int(env.get('CONTENT_LENGTH') or '0')
    if not 0<length<=limit:
        raise accounts.AccountError('请求内容大小不合适。',413)
    value=env['wsgi.input'].read(length)
    if len(value)!=length:
        raise ValueError('incomplete body')
    return value.decode('utf-8')


class CafeWeb:
    def __init__(self,root,database,calendar,routine,practice,*,public_origin=None):
        self.root=Path(root)
        self.public=self.root/'public'
        self.database=database
        self.calendar=calendar
        self.routine=routine
        self.practice=practice
        self.origin=origin_value(public_origin) if public_origin else None

    def page_template(self,name):
        text=(self.root/'sage_cafe/templates'/name).read_text(encoding='utf-8')
        return Template(artwork.version_urls(self.public,text))

    def __call__(self,env,start_response):
        path=env.get('PATH_INFO') or '/'
        method=env['REQUEST_METHOD']
        try:
            status,headers,body=self.route(env,method,path)
        except accounts.AccountError as exc:
            status,headers,body=api({'message':str(exc)},exc.status)
        except (ValueError,UnicodeError,RecursionError,OverflowError):
            status,headers,body=api({'message':'请求与这本手帐不匹配，请重新打开。'},400)
        except (sqlite3.Error,OSError) as exc:
            self.record_failure(path,exc,503)
            status,headers,body=api({'message':'暂时没能打开手帐，请稍后再试。'},503)
        except Exception as exc:
            self.record_failure(path,exc,500)
            status,headers,body=api({'message':'咖啡厅暂时遇到一点问题，请稍后再试。'},500)
        headers.extend([('X-Content-Type-Options','nosniff'),('Referrer-Policy','same-origin'),
                        ('X-Frame-Options','DENY'),('Content-Security-Policy',
                        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                        "font-src 'self' data:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")])
        if self.origin and self.origin.startswith('https://'):
            headers.append(('Strict-Transport-Security','max-age=31536000'))
        start_response(f'{status} {HTTPStatus(status).phrase}',headers)
        if method=='HEAD':
            if hasattr(body,'close'):
                body.close()
            return []
        return body

    def record_failure(self,path,exc,status):
        if path=='/admin/reviews' or path.startswith('/admin/reviews/'): operation='reviews'
        elif path.startswith(('/admin/','/api/admin/')): operation='monitor'
        elif path.startswith('/api/practice/'): operation='practice'
        elif path.startswith('/account'): operation='account'
        elif path in ('/','/index.html'): operation='home'
        else: operation='request'
        reason,_=monitor.diagnostic(exc)
        logging.error('Café HTTP %s (%s, %s, %s)',status,operation,reason,monitor.location(exc))
        monitor.safe_write(self.database,lambda db: monitor.error(db,'web',operation,reason,http=status,exc=exc))

    def route(self,env,method,path):
        if path=='/healthz' and method in ('GET','HEAD'):
            return api({'status':'ok'})
        host=env.get('HTTP_HOST','').lower()
        if self.origin:
            origin=self.origin
            upstream=urlsplit(origin)
            valid_host=host==upstream.netloc or (upstream.port is None and
                        host==upstream.netloc+(':443' if upstream.scheme=='https' else ':80'))
        else:
            port=env['SERVER_PORT']
            valid_host=host in (f'127.0.0.1:{port}',f'localhost:{port}')
            origin='http://'+host
        if not valid_host or (method=='POST' and (env.get('HTTP_ORIGIN')!=origin or env.get('HTTP_SEC_FETCH_SITE')=='cross-site')):
            return api({'message':'请从咖啡厅自己的页面操作。'},403)
        if method not in ('GET','HEAD','POST'):
            return api({},405)
        if path=='/api/exam-calendar' and method in ('GET','HEAD'):
            return api(self.calendar.snapshot())
        dynamic=path in ('/','/index.html','/account','/admin/monitor','/admin/reviews') or path.startswith(('/account/','/api/','/admin/reviews/'))
        if not dynamic:
            return self.static(env,path) if method in ('GET','HEAD') else api({},405)

        with closing(connection(self.database)) as db:
            token=cookie(env,SESSION)
            local_test=not self.origin and env.get('REMOTE_ADDR') in ('127.0.0.1','::1')
            user=accounts.session(db,token,allow_local_test=local_test)
            if path=='/admin/reviews' or path.startswith('/admin/reviews/'):
                return self.review_page(env,db,path,method,user,token,local_test)
            if path in ('/admin/monitor','/api/admin/monitor'):
                return self.monitor_page(env,db,path,method,user)
            if path=='/account' or path.startswith('/account/'):
                return self.account_page(env,db,path,method,user,token,local_test)
            if path in ('/','/index.html') and method in ('GET','HEAD'):
                if self.origin and not user:
                    return redirect('/account/login')
                home=self.home(db,user)
                if user and method=='GET':monitor.visit(db,user['id'])
                return home
            if not path.startswith('/api/practice/'):
                return api({},404)
            return self.practice_api(env,db,method,path.removeprefix('/api/practice/'),user)

    def monitor_page(self,env,db,path,method,user):
        if not user and path=='/admin/monitor':
            return redirect('/account/login')
        with db:
            db.execute('BEGIN')
            if not monitor.reader(db,user):
                return api({'message':'需要运营查看权限。'},403)
            if method not in ('GET','HEAD'):
                return api({},405)
            query=parse_qs(env.get('QUERY_STRING',''),max_num_fields=6)
            days=query.get('days',['7'])[0]
            source=query.get('source',[''])[0]
            level=query.get('level',[''])[0]
            page=query.get('page',['1'])[0]
            if (days not in ('1','7','30') or source and source not in monitor.SOURCES
                    or level and level not in monitor.LEVELS or not re.fullmatch(r'[1-9][0-9]{0,7}',page)):
                return api({'message':'监控筛选条件无效。'},400)
            data=monitor.report(db,int(days),source=source,level=level,page=int(page))
            can_review=reviews.allowed(db,user)
        if path=='/api/admin/monitor':
            return api(data)
        html=monitor_view.render(self.page_template('monitor.html'),data,source,level,can_review)
        return reply(200,html,'text/html; charset=utf-8',PRIVATE)

    def review_page(self,env,db,path,method,user,token,local_test):
        if not user and method in ('GET','HEAD'):
            return redirect('/account/login')
        if not reviews.allowed(db,user):
            return api({'message':'需要变更复核权限。'},403)
        can_monitor=monitor.reader(db,user)
        if path==review_view.ROOT:
            if method=='POST':return api({},405)
            query=parse_qs(env.get('QUERY_STRING',''),max_num_fields=3)
            domain=query.get('domain',['all'])[0]
            view=query.get('view',['pending'])[0]
            page=query.get('page',['1'])[0]
            if domain not in reviews.DOMAINS or view not in ('pending','history') or not re.fullmatch(r'[1-9][0-9]{0,7}',page):
                raise accounts.AccountError('复核筛选条件无效。')
            history=view=='history'
            with db:
                db.execute('BEGIN')
                listing=reviews.queue(db,domain,history,int(page))
            html=review_view.queue(self.page_template('reviews.html'),listing,domain,history,can_monitor)
            return reply(200,html,'text/html; charset=utf-8',PRIVATE)
        match=re.fullmatch(r'/admin/reviews/(notice|exam)/([a-f0-9]{32}|[a-f0-9]{64})(?:/source/(current|previous))?',path)
        if not match:return api({},404)
        kind,key,which=match.groups()
        if which:
            if method=='POST':return api({},405)
            return reply(200,reviews.archive(db,kind,key,which),headers=PRIVATE)
        status,message=200,''
        if method=='POST':
            fields=parse_qs(read_body(env,'application/x-www-form-urlencoded',6500),keep_blank_values=True,max_num_fields=4)
            if any(len(v)!=1 for v in fields.values()):
                raise accounts.AccountError('复核表单无效。')
            version=fields.get('version',[''])[0]
            proof=fields.get('proof',[''])[0]
            if (not re.fullmatch(r'[a-f0-9]{64}',version) or not re.fullmatch(r'[a-f0-9]{64}',proof)
                    or not secrets.compare_digest(proof,reviews.proof(token,kind,key,version))):
                raise accounts.AccountError('请从当前账户重新打开这项复核。',403)
            decision=fields.get('decision',[''])[0]
            if decision not in ('approve','reject'):raise accounts.AccountError('请选择复核决定。')
            try:
                reviews.decide(db,kind,key,decision=='approve',hb.local_now(),user=user,session=token,local_test=local_test,
                               version=version,note=fields.get('note',[''])[0])
            except accounts.AccountError as exc:
                if exc.status!=409:raise
                status,message=409,str(exc)
            else:return redirect(path)
        with db:
            db.execute('BEGIN')
            record=reviews.detail(db,kind,key)
        html=review_view.detail(self.page_template('reviews.html'),record,token,can_monitor,message)
        return reply(status,html,'text/html; charset=utf-8',PRIVATE)

    def static(self,env,path):
        try:
            resource=(self.public/path.lstrip('/')).resolve()
            if not resource.is_relative_to(self.public) or not resource.is_file():
                return api({},404)
        except (ValueError,OSError):
            return api({},404)
        # HTML is always rendered with the correct account context.
        if resource.suffix.lower()=='.html':
            return api({},404)
        mime=mimetypes.guess_type(resource.name)[0] or 'application/octet-stream'
        if resource.parent==self.public/'assets' and resource.suffix in artwork.IMAGE_SUFFIXES:
            return artwork.image_response(resource,env,mime)
        if resource.suffix in ('.css','.js'):
            source=artwork.source_with_artwork(resource,artwork.file_signature(resource))
            if source is not None:
                return reply(200,artwork.version_urls(self.public,source),mime,[('Cache-Control','no-cache')])
        headers=[('Content-Type',mime),
                 ('Content-Length',str(resource.stat().st_size)),('Cache-Control','no-cache')]
        if env['REQUEST_METHOD']=='HEAD':
            return 200,headers,[]
        stream=resource.open('rb')
        from wsgiref.util import FileWrapper
        return 200,headers,env.get('wsgi.file_wrapper',FileWrapper)(stream,65536)

    def session_cookie(self,token,age):
        secure='; Secure' if self.origin and self.origin.startswith('https://') else ''
        return ('Set-Cookie',f'{SESSION}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={age}{secure}')

    def account_page(self,env,db,path,method,user,token,local_test):
        mode=path.removeprefix('/account/');error='';status=200;name=''
        if path=='/account':
            if method=='POST':return api({},405)
            mode='profile' if user else 'login'
        if mode not in ('login','register','logout','profile'):
            return api({},404)
        if method=='POST':
            fields=parse_qs(read_body(env,'application/x-www-form-urlencoded',8192),max_num_fields=5)
            if mode=='logout':
                if not user or fields.get('account',[''])[0]!=user['id']:
                    return api({'message':'登录状态已变更，请重新打开账户页。'},409)
                accounts.forget(db,token)
                return redirect('/account/login',[self.session_cookie('',0)])
            if mode not in ('login','register'):return api({},405)
            if user:return redirect('/account')
            name=fields.get('username',[''])[0]
            try:
                token=accounts.sign_in(db,mode,name,fields.get('password',[''])[0],env.get('REMOTE_ADDR','local'),token,
                                       allow_local_test=local_test)
            except accounts.AccountError as exc:
                error,status=str(exc),exc.status
            else:
                return redirect('/',[self.session_cookie(token,accounts.SESSION_SECONDS)])
        if mode=='logout':return api({},405)
        if user:
            if mode!='profile':return redirect('/account')
            title='我的账户'
            intro='这本手帐属于 '+user['name']+'。'
            controls=('<p><a class="account-primary" href="/#desk">回到我的手帐</a></p>'
                      '<form method="post" action="/account/logout"><input type="hidden" name="account" value="'+user['id']+'">'
                      '<button class="account-secondary" type="submit">退出登录</button></form>')
            if monitor.reader(db,user):
                controls+='<p class="account-switch"><a href="/admin/monitor">打开运营监控</a></p>'
            if reviews.allowed(db,user):
                controls+='<p class="account-switch"><a href="/admin/reviews">招生与考试复核</a></p>'
        else:
            if mode=='profile':return redirect('/account/login')
            joining=mode=='register'
            title='注册咖啡厅账户' if joining else '登录咖啡厅'
            intro='给手帐起个名字吧，栞会替你收好。' if joining else '回来啦。登录后就能接着上次那一页。'
            password_hint='<small>至少 12 个字符，也可以用一句话。</small>' if joining else ''
            controls=('<form method="post" action="/account/'+mode+'"><label>用户名<input name="username" '
                      'autocomplete="username" required maxlength="32" value="'+escape(name,quote=True)+'"></label>'
                      '<label>密码<input type="password" name="password" required maxlength="128" autocomplete="'+
                      ('new-password" minlength="12' if joining else 'current-password')+'">'+password_hint+'</label>'
                      '<button type="submit">'+('注册并打开手帐' if joining else '登录')+'</button></form>'
                      '<p class="account-switch">'+('<a href="/account/login">已有账户，去登录</a>' if joining else
                      '<a href="/account/register">第一次来？注册一个账户</a>')+'</p>')
            if not self.origin:
                controls+='<p class="account-switch"><a href="/#desk">打开本机访客手帐</a></p>'
        html=self.page_template('account.html').substitute(principal=user['id'] if user else 'guest',title=escape(title),intro=escape(intro),controls=controls,
              error='<p class="account-error" role="alert">'+escape(error)+'</p>' if error else '')
        return reply(status,html,'text/html; charset=utf-8',PRIVATE)

    def home(self,db,user):
        boot=''
        if user:
            data=json.dumps({'id':user['id'],'books':accounts.books(db,user['id'])},ensure_ascii=True,
                            separators=(',',':'),allow_nan=False).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
            boot='<script type="application/json" id="cafe-account-data">'+data+'</script>'
        marker='<meta name="cafe-practice-api" content="v1"><meta name="cafe-principal" content="'+(user['id'] if user else 'guest')+'">'+boot
        source=(self.public/'index.html').read_text(encoding='utf-8')
        html=artwork.version_urls(self.public,source).replace('<!--cafe-account-data-->',marker)
        label='我的账户' if user else '登录 / 注册'
        html=html.replace('<!--cafe-account-link-->','<a href="/account" class="storage-button account-link">'+label+'</a>')
        return reply(200,html,'text/html; charset=utf-8',PRIVATE)

    def practice_api(self,env,db,method,action,user):
        owner=user['id'] if user else None
        expected=env.get('HTTP_X_CAFE_ACCOUNT')
        if self.origin and not owner or (expected and expected!=(owner or 'guest')):
            return api({'status':'account_changed','message':'登录状态已变化，请重新打开手帐。'},401)
        guest=cookie(env,GUEST)
        if action=='session' and method in ('GET','HEAD'):
            headers=[]
            if not owner and not guest:
                headers=[('Set-Cookie',f'{GUEST}={secrets.token_urlsafe(32)}; Path=/api/practice/; HttpOnly; SameSite=Strict; Max-Age=31536000')]
            return api({'service':SERVICE,'today':hb.local_now().date().isoformat(),'general_topics':skills_for('eju-general')},headers=headers)
        if method!='POST' or action not in ACTIONS:return api({},404)
        if owner and expected!=owner:return api({'status':'account_changed','message':'请重新打开当前账户的手帐。'},401)
        if not owner and not guest:return api({'message':'请重新连接练习手帐。'},401)
        if owner and action=='next':return api({},404)
        limit=16_000_000 if action=='sync' else 8192
        data=json.loads(read_body(env,'application/json',limit))
        if not isinstance(data,dict):raise Invalid('手帐请求无效。')
        scope=data.get('book')
        if owner:
            if not isinstance(scope,str) or scope not in accounts.BOOK_YEARS:raise Invalid('个人手帐年度无效。')
            learner='account:'+owner+':'+scope
        else:
            if not isinstance(scope,str) or not re.fullmatch(r'(?:personal|demo)(?:\.20\d{2})?',scope):
                raise Invalid('本机手帐年度无效。')
            learner='cafe:'+sha256(guest.encode()).hexdigest()+':'+scope
        if action=='study':
            return api(study_journal.handle(db,learner,data,self.routine.clock()))
        if action=='book-version':
            if not owner:return api({},404)
            row=db.execute('SELECT revision FROM cafe_account_books WHERE account=? AND scope=?',(owner,scope)).fetchone()
            revision=row[0] if row else 0
            if revision==data.get('bookRevision'):return api({'status':'current','bookRevision':revision})
            row=db.execute('SELECT revision,document FROM cafe_account_books WHERE account=? AND scope=?',(owner,scope)).fetchone()
            return api({'status':'book_conflict','bookRevision':row['revision'] if row else 0,
                        'document':json.loads(row['document']) if row else None})
        if action in ('sync','board','daily','stock'):
            response=self.routine.wake(db,learner,scope,action,data,account=owner)
        else:
            response=self.practice(db,action,learner,data)
        return api(response,202 if response.get('status')=='in_progress' else 200)
