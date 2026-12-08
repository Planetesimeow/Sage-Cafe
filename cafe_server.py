"""Run the café locally or behind a cloud HTTPS endpoint."""
import argparse
from contextlib import ExitStack, closing
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re
from socketserver import ThreadingMixIn
import time
import webbrowser
from urllib.parse import urlsplit
from wsgiref.simple_server import WSGIServer, make_server

from sage_cafe import __version__, cafe_accounts
from sage_cafe import cafe_monitor as monitor
from sage_cafe import cafe_reviews as reviews
from sage_cafe.cafe_web import CafeWeb, SERVICE, origin_value
from sage_cafe.exam_calendar import ExamCalendar
from sage_cafe.cafe_exam_news import ExamNews
from sage_cafe.cafe_db import connection
from sage_cafe import cafe_handbook as hb
from sage_cafe.cafe_routine import CafeRoutine, office
from practice_engine import bank, journal, library
from practice_engine.items import Invalid, compact, skills_for

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / 'public'
SEEDS = ROOT / 'practice_engine' / 'reference-items.jsonl'


def prepare_database(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(bank.open_bank(path)) as db:
        db.execute('PRAGMA journal_mode = WAL')
        journal.setup(db)
        hb.setup(db)
        cafe_accounts.setup(db)
        monitor.setup(db)
        reviews.setup(db)
        with bank.transaction(db), SEEDS.open(encoding='utf-8') as stream:
            for line in stream:
                row = json.loads(line)
                row['body'] = compact(row['body'])
                row['review'] = compact(row['review']) if row['review'] is not None else None
                db.execute('INSERT OR IGNORE INTO items(id,track,skill,level,body,source,state,review,created) '
                           'VALUES(:id,:track,:skill,:level,:body,:source,:state,:review,:created)', row)
            library.load_starters(db)


def checked_id(value, pattern):
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise Invalid('练习标识不正确，请重新打开小黑板。')
    return value


def request_progress(db, learner, request_id):
    cached=db.execute('''SELECT i.track,i.skill,e.band AS level,i.id AS item_id,i.body,e.choice,e.option_order,f.source
        FROM cafe_reserve_items f JOIN items i ON i.id=f.item_id JOIN exposures e ON e.learner=f.learner AND e.item_id=i.id
        WHERE f.learner=? AND f.request_id=?''',(learner,request_id)).fetchone()
    row = cached or db.execute('''SELECT r.track,r.skill,COALESCE(e.band,r.level) AS level,r.item_id,r.owner,r.lease_until,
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
    """Accept score records from older clients without using them to select a question."""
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
    database=db.execute('PRAGMA database_list').fetchone()[2]
    observer=monitor.observe(database,'stock' if preparing else 'question')
    result = bank.next_question(db,learner,track,skill,request_id=request_id,prepare_only=preparing,
                                client_factory=lambda **options: bank.Flash(observer=observer,**options),
                                prepare_new=(lambda: prepare_scores(db,learner,track,data['scores']))
                                if not preparing and 'scores' in data else None)
    if result['status']=='prepared':
        if preparing:return result
        raise Invalid('这道题还没放到小黑板上。')
    if result['status']=='ready':
        return request_progress(db,learner,request_id)
    reply = {'status':result['status'],'request_id':request_id}
    if result['status']=='unavailable':
        reasons = ' '.join(result.get('generation_failures',[]))
        failure=re.search(r'HTTP (\d{3})',reasons)
        status=int(failure[1]) if failure else None
        reason=monitor.http_reason(status) if status else ('credentials' if '密钥' in reasons else 'unavailable')
        if database:
            monitor.safe_write(database,lambda out: monitor.error(out,'jobs','stock' if preparing else 'question',
                reason,level='warning',http=status))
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


class LocalServer(ThreadingMixIn,WSGIServer):
    daemon_threads=True
    request_queue_size=128


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version',action='version',version=f'鼠尾草咖啡厅 {__version__}')
    parser.add_argument('--port',type=int,default=None)
    parser.add_argument('--db',type=Path,default=Path(os.environ.get('CAFE_PRACTICE_DB',ROOT/'var/practice.sqlite3')))
    parser.add_argument('--open',action='store_true',help='在浏览器打开本机咖啡厅')
    parser.add_argument('--cloud',action='store_true',help='使用正式 WSGI 服务并要求登录')
    parser.add_argument('--no-jobs',action='store_true',help='验收时暂停联网任务和自动命题')
    args=parser.parse_args()
    cloud=args.cloud or bool(os.environ.get('CAFE_PUBLIC_ORIGIN'))
    port=args.port if args.port is not None else int(os.environ.get('PORT','8080' if cloud else '53628'))
    origin=None
    if cloud:
        if not os.environ.get('CAFE_PUBLIC_ORIGIN'):parser.error('云端模式需要 CAFE_PUBLIC_ORIGIN。')
        origin=origin_value(os.environ['CAFE_PUBLIC_ORIGIN'])
        try:
            from waitress import create_server
        except ImportError:
            parser.error('云端模式需要安装 requirements-cloud.txt 中的依赖。')
    database=args.db.expanduser().resolve()
    with ExitStack() as lifetime:
        calendar=ExamCalendar(PUBLIC/'exam-calendar-seed.js',database.with_suffix('.exam-calendar.json'))
        def exam_failure(operation,exc,retry_at):
            reason,status=monitor.diagnostic(exc)
            monitor.safe_write(database,lambda db: monitor.error(db,'exams',operation,reason,http=status,retry_at=retry_at,exc=exc))
        calendar.on_error=exam_failure
        routine=CafeRoutine(database,calendar,run_action,request_progress)
        app=CafeWeb(ROOT,database,calendar,routine,run_action,public_origin=origin)
        if cloud:
            options={}
            proxy=os.environ.get('CAFE_TRUSTED_PROXY')
            if proxy:
                options={'trusted_proxy':proxy,'trusted_proxy_count':1,'trusted_proxy_headers':{'x-forwarded-for'}}
            loopback=urlsplit(origin).hostname in ('localhost','127.0.0.1','::1')
            bind=os.environ.get('CAFE_BIND_HOST','127.0.0.1' if loopback else '0.0.0.0')
            server=create_server(app,host=bind,port=port,threads=8,max_request_body_size=16_000_000,
                                 max_request_header_size=32768,**options)
            lifetime.callback(server.close)
            run=server.run
            url=origin+'/'
        else:
            try:
                server=make_server('127.0.0.1',port,app,server_class=LocalServer)
            except OSError:
                if args.open:
                    try:
                        with closing(HTTPConnection('127.0.0.1',port,timeout=2)) as conn:
                            conn.request('GET','/api/practice/session')
                            if json.load(conn.getresponse()).get('service')==SERVICE:
                                webbrowser.open(f'http://127.0.0.1:{port}/?view=practice')
                                return
                    except (ValueError,OSError):
                        pass
                raise
            lifetime.enter_context(server)
            run=server.serve_forever
            url=f'http://127.0.0.1:{server.server_port}/?view=practice'
        prepare_database(database)
        anchor=lifetime.enter_context(closing(connection(database)))
        office(anchor,ROOT)
        calendar.news=ExamNews(database)
        if not args.no_jobs:
            calendar.start()
            routine.start()
            lifetime.callback(calendar.stopped.set)
            lifetime.callback(routine.stopped.set)
        print(f'鼠尾草咖啡厅已开门。{url}',flush=True)
        if args.open:webbrowser.open(url)
        try:run()
        except KeyboardInterrupt:pass


if __name__=='__main__':
    main()
