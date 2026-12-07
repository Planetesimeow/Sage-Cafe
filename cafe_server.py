"""Serve the café and its integrated adaptive practice engine on loopback."""
import argparse
from contextlib import ExitStack, closing
from datetime import date
from functools import partial
import hashlib
from http import HTTPStatus
from http.client import HTTPConnection
from http.cookies import CookieError, SimpleCookie
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time
import webbrowser
from urllib.parse import urlsplit

from exam_calendar import ExamCalendar
from cafe_exam_news import ExamNews
from cafe_db import connection
import cafe_handbook as hb
from cafe_routine import CafeRoutine, office
from practice_engine import bank, journal
from practice_engine.items import Invalid, compact, skills_for

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / 'public'
SEEDS = ROOT / 'practice_engine' / 'reference-items.jsonl'
SERVICE = 'sage-cafe-practice-v1'
COOKIE = 'sage_practice_session'


def prepare_database(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(bank.open_bank(path)) as db:
        db.execute('PRAGMA journal_mode = WAL')
        journal.setup(db)
        hb.setup(db)
        with bank.transaction(db), SEEDS.open(encoding='utf-8') as stream:
            for line in stream:
                row = json.loads(line)
                row['body'] = compact(row['body'])
                row['review'] = compact(row['review']) if row['review'] is not None else None
                db.execute('INSERT OR IGNORE INTO items(id,track,skill,level,body,source,state,review,created) '
                           'VALUES(:id,:track,:skill,:level,:body,:source,:state,:review,:created)', row)


def checked_id(value, pattern):
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise Invalid('练习标识不正确，请重新打开小黑板。')
    return value


def request_progress(db, learner, request_id):
    cached=db.execute('''SELECT i.track,i.skill,i.level,i.id AS item_id,i.body,e.choice,e.option_order,f.source
        FROM cafe_reserve_items f JOIN items i ON i.id=f.item_id JOIN exposures e ON e.learner=f.learner AND e.item_id=i.id
        WHERE f.learner=? AND f.request_id=?''',(learner,request_id)).fetchone()
    row = cached or db.execute('''SELECT r.track,r.skill,r.level,r.item_id,r.owner,r.lease_until,
                      e.option_order,e.choice,i.body
                      FROM generation_requests r
                      LEFT JOIN exposures e ON e.learner=r.learner AND e.item_id=r.item_id
                      LEFT JOIN items i ON i.id=e.item_id
                      WHERE r.learner=? AND r.request_id=?''', (learner,request_id)).fetchone()
    if row is None:
        return {'status':'missing','request_id':request_id}
    if not row['item_id']:
        status = 'in_progress' if row['owner'] and row['lease_until'] > time.time() else 'unavailable'
        return {'status':status,'request_id':request_id}
    order = json.loads(row['option_order'])
    view = bank.student_view(json.loads(row['body']), row['item_id'], row['level'], order)
    skill = row['skill']
    title = journal.skill_title(row['track'],skill)
    view.update(status='ready',request_id=request_id,track=row['track'],skill=skill,skill_label=title)
    if cached:view['source']=cached['source']
    if row['choice'] is not None:
        displayed = order.index(row['choice'])
        view['selected'] = displayed
        view['result'] = bank.answer(db,learner,row['item_id'],displayed)
    return view


def prepare_scores(db, learner, track, scores):
    """Replace this subject's priors within the new request's reservation transaction."""
    if not isinstance(scores,list) or len(scores)>4:
        raise Invalid('成绩格式不正确。')
    db.execute('DELETE FROM scores WHERE learner=? AND track=?',(learner,track))
    for score in scores:
        if not isinstance(score,dict):
            raise Invalid('成绩格式不正确。')
        scale = score.get('scale')
        if not isinstance(scale,str) or scale not in bank.SCALES or bank.SCALES[scale][0]!=track:
            raise Invalid('分项成绩和所选科目不符。')
        if type(score.get('value')) not in (int,float) or not isinstance(score.get('date'),str):
            raise Invalid('成绩需要分数和考试日期。')
        bank.set_score(db,learner,scale,score['value'],score['date'])


def run_action(db, action, learner, data):
    if action in ('mistakes','mistake','performance'):
        # All pages and counts in this response see the same committed first answers.
        with db:
            db.execute('BEGIN')
            if action=='mistakes':
                return journal.mistakes(db,learner,data.get('track'),data.get('page',1))
            if action=='performance':
                return journal.performance(db,learner,data.get('days',7))
            item=checked_id(data.get('item_id'),r'[a-f0-9]{64}')
            return journal.mistake(db,learner,item)
    if action in ('answer','review'):
        item = checked_id(data.get('item_id'),r'[a-f0-9]{64}')
        if action=='review':
            attempt=checked_id(data.get('attempt_id'),r'[a-zA-Z0-9_-]{8,100}')
            return journal.review(db,learner,item,attempt,data.get('choice'))
        return bank.answer(db,learner,item,data.get('choice'))
    request_id = checked_id(data.get('request_id'),r'[a-zA-Z0-9_-]{8,100}')
    if action=='status':
        return request_progress(db,learner,request_id)
    track,skill = data.get('track'),data.get('skill')
    if track not in ('eju','toefl','eju-general') or not (
        isinstance(skill,str) and skill in skills_for(track) or skill is None and track=='eju-general'
    ):
        raise Invalid('请选择可用的练习科目和考点。')
    if action=='next' and db.execute('SELECT 1 FROM cafe_reserve_items WHERE learner=? AND request_id=?',
                                     (learner,request_id)).fetchone():
        return request_progress(db,learner,request_id)
    preparing=action=='prepare'
    result = bank.next_question(db,learner,track,skill,request_id=request_id,prepare_only=preparing,
                                prepare_new=None if preparing else lambda: prepare_scores(db,learner,track,data.get('scores',[])))
    if result['status']=='prepared':
        if preparing:return result
        raise Invalid('这道题还没放到小黑板上。')
    if result['status']=='ready':
        return request_progress(db,learner,request_id)
    reply = {'status':result['status'],'request_id':request_id}
    if result['status']=='unavailable':
        reasons = ' '.join(result.get('generation_failures',[]))
        if any(code in reasons for code in ('HTTP 401','HTTP 402','HTTP 403','密钥')):reply['retryAfter']=21600
        elif 'HTTP 429' in reasons:reply['retryAfter']=300
        if '密钥' in reasons:
            reply['message']='出题服务的 DeepSeek 密钥还未就绪。'
        elif 'HTTP 429' in reasons:
            reply['message']='出题服务现在有点忙。过一会儿可以接着试。'
        elif 'HTTP 40' in reasons:
            reply['message']='模型服务暂未接受这次请求，请检查出题服务配置。'
        else:
            reply['message']='这道题这次没有准备好。可以再试一次。'
    return reply


class CafeHTTPServer(ThreadingHTTPServer):
    request_queue_size = 128


class CafeHandler(SimpleHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'SageCafe'

    def json_reply(self,payload,status=200,cookie=None):
        body=json.dumps(payload,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        # Early rejections may leave an unread POST body on a persistent connection.
        if self.command=='POST' and status>=400:
            self.close_connection=True
            self.send_header('Connection','close')
        if cookie:
            self.send_header('Set-Cookie',f'{COOKIE}={cookie}; Path=/api/practice/; HttpOnly; SameSite=Strict; Max-Age=31536000')
        self.end_headers()
        if self.command!='HEAD':
            self.wfile.write(body)

    def local_request(self):
        port=self.server.server_port
        host=self.headers.get('Host','')
        if host not in (f'127.0.0.1:{port}',f'localhost:{port}'):
            self.json_reply({},403)
            return False
        if self.command=='POST' and (self.headers.get('Origin')!='http://'+host or self.headers.get('Sec-Fetch-Site')=='cross-site'):
            self.json_reply({},403)
            return False
        return True

    def session_token(self):
        cookies=SimpleCookie()
        try:
            cookies.load(self.headers.get('Cookie',''))
        except CookieError:
            return None
        token=cookies.get(COOKIE)
        return token.value if token and re.fullmatch(r'[A-Za-z0-9_-]{43}',token.value) else None

    def do_GET(self):
        if not self.local_request():
            return
        path=urlsplit(self.path).path
        if path=='/api/practice/session':
            new_token=None if self.session_token() else secrets.token_urlsafe(32)
            self.json_reply({'service':SERVICE,'today':hb.local_now().date().isoformat(),'general_topics':skills_for('eju-general')},cookie=new_token)
        elif path=='/api/exam-calendar':
            self.json_reply(self.server.exam_calendar.snapshot())
        elif path in ('/','/index.html'):
            marker='<meta name="cafe-practice-api" content="v1">'
            shell=(PUBLIC/'index.html').read_text(encoding='utf-8').replace('</head>',marker+'</head>',1).encode()
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length',str(len(shell)))
            self.send_header('Cache-Control','no-cache')
            self.end_headers()
            if self.command!='HEAD':
                self.wfile.write(shell)
        elif path.startswith('/api/'):
            self.json_reply({},404)
        else:
            resource=Path(self.translate_path(self.path)).resolve()
            if not resource.is_relative_to(PUBLIC) or not resource.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
            elif self.command=='HEAD':
                super().do_HEAD()
            else:
                super().do_GET()

    do_HEAD=do_GET

    def do_POST(self):
        if not self.local_request():
            return
        path=urlsplit(self.path).path
        if path not in ('/api/practice/next','/api/practice/status','/api/practice/answer',
                        '/api/practice/mistakes','/api/practice/mistake','/api/practice/review','/api/practice/performance',
                        '/api/practice/sync','/api/practice/board','/api/practice/daily','/api/practice/stock'):
            self.json_reply({},404)
            return
        token=self.session_token()
        if not token:
            self.json_reply({'message':'请重新连接练习手帐。'},401)
            return
        try:
            length=int(self.headers.get('Content-Length','0'))
            if self.headers.get_content_type()!='application/json' or not 0 < length <= (16_000_000 if path=='/api/practice/sync' else 8192):
                self.json_reply({},400)
                return
            data=json.loads(self.rfile.read(length))
            if not isinstance(data,dict):
                raise Invalid('请求格式有误。')
            scope=checked_id(data.get('book'),r'(?:personal|demo)(?:\.20\d{2})?')
            learner='cafe:'+hashlib.sha256(token.encode()).hexdigest()+':'+scope
            with closing(connection(self.server.database)) as db:
                action=path.rsplit('/',1)[1]
                if action in ('sync','board','daily','stock'):
                    result=self.server.routine.wake(db,learner,scope,action,data)
                else:
                    result=run_action(db,action,learner,data)
        except (ValueError,UnicodeError) as exc:
            message='这份答案已经记录，可以刷新查看。' if 'first answer' in str(exc) else '练习请求与当前手帐不匹配。'
            self.json_reply({'message':message},400)
            return
        except (sqlite3.Error,OSError):
            self.json_reply({'message':'练习本暂时打不开。请保留这道题，稍后重试。'},503)
            return
        try:
            self.json_reply(result,202 if result.get('status')=='in_progress' else 200)
        except (ConnectionError,BrokenPipeError):
            pass  # The engine committed the result, even if the browser reloaded.


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=53628)
    parser.add_argument('--db',type=Path,default=Path(os.environ.get('CAFE_PRACTICE_DB',ROOT/'var/practice.sqlite3')))
    parser.add_argument('--open',action='store_true',help='在浏览器打开小黑板')
    args=parser.parse_args()
    try:
        server=CafeHTTPServer(('127.0.0.1',args.port),partial(CafeHandler,directory=str(PUBLIC)))
    except OSError:
        if args.open:
            try:
                with closing(HTTPConnection('127.0.0.1',args.port,timeout=2)) as conn:
                    conn.request('GET','/api/practice/session')
                    if json.load(conn.getresponse()).get('service')==SERVICE:
                        webbrowser.open(f'http://127.0.0.1:{args.port}/?view=practice')
                        return
            except (ValueError,OSError):
                pass
        raise
    with server, ExitStack() as lifetime:
        server.database=args.db.expanduser().resolve()
        prepare_database(server.database)
        server.exam_calendar=ExamCalendar(PUBLIC/'exam-calendar-seed.js', server.database.with_suffix('.exam-calendar.json'))
        # Keep the WAL open between requests. The anchor holds no transaction.
        anchor=lifetime.enter_context(closing(connection(server.database)))
        office(anchor,ROOT)
        server.exam_calendar.news=ExamNews(server.database)
        server.routine=CafeRoutine(server.database,server.exam_calendar,run_action,request_progress)
        server.exam_calendar.start()
        server.routine.start()
        url=f'http://127.0.0.1:{server.server_port}/?view=practice'
        print(f'鼠尾草咖啡厅已开门。{url}',flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.routine.stopped.set()
            server.exam_calendar.stopped.set()

if __name__=='__main__':
    main()
