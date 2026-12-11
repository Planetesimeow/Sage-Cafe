"""The café's Tokyo clock. Work survives process restarts and browser closures."""
from contextlib import closing
from datetime import date, datetime, timedelta
from functools import partial
import hashlib
import json
import logging
import threading

from . import cafe_accounts
from . import cafe_handbook as hb
from . import cafe_exam_news
from . import cafe_monitor as monitor
from . import cafe_reviews as reviews
from . import cafe_stock
from admissions import intake_evidence
from . import shiori_daily
from . import study_journal
from . import weekly_sources
from .cafe_db import connection
from .cafe_editorial import EditorialError, call_json, extract_news
from practice_engine import bank, journal

EXAM_SOURCES={
    'eju-jp':['https://www.jasso.go.jp/ryugaku/eju/about/eju_guide/index.html'],
    'jlpt-jp':['https://info.jees-jlpt.jp/'],
    'toefl-jp':['https://www.toefl-ibt.jp/test_takers/toefl_ibt/centers_dates.html','https://www.toefl-ibt.jp/test_takers/toefl_ibt/faq2.html'],
    'toefl-cn':['https://www.sina.cn/media/2516912343','https://news.neea.cn/TOEFL/1/TOEFL_D65FA3139CD64041B3336898B5BBBB8E.html'],
}


def office(db,root):
    intake_evidence.setup(db,root)
    weekly_sources.setup(db)
    cafe_exam_news.setup(db)
    from .exam_calendar import SEED_PREFIX
    seed=(root/'public/exam-calendar-seed.js').read_text(encoding='utf-8').strip()
    feeds=json.loads(seed.removeprefix(SEED_PREFIX).rstrip(';'))['feeds']
    for key,item in feeds.items():
        day=datetime.fromisoformat(item['verifiedAt']).astimezone(hb.TOKYO).date().isoformat()
        db.execute('INSERT OR IGNORE INTO cafe_exam_baseline VALUES(?,?)',(key,day))


class CafeRoutine:
    def __init__(self,database,calendar,practice,status,*,call=None,clock=hb.local_now):
        self.database=database
        self.calendar=calendar
        self.practice=practice
        self.progress=status
        self.call=call
        self.clock=clock
        self.stopped=threading.Event()

    def connect(self):
        return connection(self.database)

    def editor(self,purpose,stage):
        return self.call or partial(call_json,observer=monitor.observe(self.database,purpose),stage=stage)

    def source_failed(self,scope,host,exc,retry,attempt):
        operation=scope if scope in EXAM_SOURCES else 'admissions'
        reason,status=monitor.diagnostic(exc)
        monitor.safe_write(self.database,lambda db: monitor.error(db,'sources',operation,reason,host=host,
            http=status,level='warning',retry_at=datetime.fromisoformat(retry).timestamp(),attempt=attempt,exc=exc))

    def eligible_sources(self,db,books):
        scopes={k:set() for k in EXAM_SOURCES}
        for book in books:
            schools,_=hb.selected_scopes(book)
            for key,programs in schools.items():scopes.setdefault(key,set()).update(programs)
        return scopes

    def plan(self,db,now):
        rows=db.execute('SELECT learner,scope,snapshot FROM cafe_handbooks').fetchall()
        books={r['learner']:json.loads(r['snapshot']) for r in rows}
        day=hb.service_day(now)
        local=now.astimezone(hb.TOKYO)
        for row in rows:
            learner=row['learner']
            hb.queue(db,'note',learner,day)
            if cafe_stock.refill_window(local) and row['scope'].split('.')[0]=='personal':
                cafe_stock.schedule(db,learner,day)
        scopes=self.eligible_sources(db,books.values())
        monday=hb.weekly_slot(now)
        # On the first Monday before opening, the previous week's round is already past.
        if not (local.weekday()==0 and local.hour<3):
            weekly=monday.date().isoformat()
            hb.queue(db,'exams','official',weekly)
            for scope in scopes:hb.queue(db,'news',scope,'week-'+weekly)
        for scope,stamp in weekly_sources.retry_slots(db,now).items():
            if scope in scopes:hb.queue(db,'news',scope,'retry-'+stamp)
        if local.hour>=3:
            today=local.date().isoformat()
            near=set()
            for book in books.values():
                schools,_=hb.selected_scopes(book)
                dates=[(e.get('scope'),e.get('date')) for e in weekly_sources.calendar_for(db,schools)]
                dates.extend((t.get('scope'),t['due']) for t in book['tasks'])
                for scope,due in dates:
                    if scope in schools and hb.valid_date(due) and 0<=(date.fromisoformat(due)-local.date()).days<=14:near.add(scope)
            if local.weekday()!=0:
                for scope in near:hb.queue(db,'news',scope,'near-'+today)

    def facts(self,db,learner,book,day):
        schools,exams=hb.selected_scopes(book)
        since=(date.fromisoformat(day)-timedelta(days=6)).isoformat()
        selectable=weekly_sources.available_routes(db,schools)
        following={(s['school'],s['program']) for s in book['schools'] if s.get('follow')}
        ask=[]
        for entry in selectable:
            pick=schools[entry['scope']][entry['program_id']]
            if pick:
                if len(entry['options'])>1:ask.append({**entry,'selected':list(pick)})
                continue
            if len(entry['options'])==1 and (entry['scope'],entry['program_id']) in following:
                pick.extend(entry['options'])
            else:ask.append(entry)
        news=weekly_sources.news_for(db,schools,exams,since)+cafe_exam_news.news_for(db,exams,since)
        news.sort(key=lambda x:x.get('noticed') or x.get('published') or '',reverse=True)
        calendar=weekly_sources.calendar_for(db,schools)
        tasks=[{'title':t['title'],'due':day} for t in book['tasks'] if t['due']==day]
        for e in calendar:
            if e.get('date')==day:tasks.append({'title':e['title'],'due':day})
        snapshots=self.calendar.snapshot()['feeds'] if self.calendar else {}
        for scope in exams:
            for r in snapshots.get(scope,{}).get('rows',[]):
                if r.get('reviewPending'):continue
                flag=book['examChoices'].get(r['id'])
                if flag=='skip':continue
                labels={'open':'开始报名','close':'报名截止','regular':'常规报名截止','date':'考试'}
                for field,label in labels.items():
                    relevant=(flag=='booked' if field=='date' else flag!='booked' and (flag=='watch' or not scope.startswith('toefl-')))
                    if relevant and r.get(field)==day:
                        name={'eju-jp':'日本 EJU','jlpt-jp':'日本 JLPT N1','toefl-jp':'日本托福','toefl-cn':'中国大陆托福'}[scope]
                        session={'am':'上午场','pm':'下午场'}.get(r.get('slot'),'')
                        timing=r.get(field+'Time','')
                        tasks.append({'title':name+session+label+(' '+timing+(' 北京时间' if scope.endswith('-cn') else ' 日本时间') if timing else ''),'due':day})
        unique=list({t['title']:t for t in tasks}.values())
        stats=journal.performance(db,learner,7,today=date.fromisoformat(day))
        recent=stats['subjects']
        inputs={'day':day,'tasks':unique,'practice':{'attempts':sum(row['attempts'] for row in recent),'correct':sum(row['correct'] for row in recent),'subjects':recent},'news':news}
        inputs['study']=study_journal.bookmark_facts(db,learner,day)
        return inputs,calendar,ask

    def memo(self,db,learner,book,day):
        data,events,choices=self.facts(db,learner,book,day)
        fingerprint=hashlib.sha256(hb.packed(data).encode()).hexdigest()
        row=db.execute('SELECT * FROM cafe_memos WHERE learner=? AND day=?',(learner,day)).fetchone()
        if not row:
            body=shiori_daily.build(data)
            db.execute('INSERT OR IGNORE INTO cafe_memos VALUES(?,?,?,?)',(learner,day,hb.packed(body),fingerprint))
            row=db.execute('SELECT * FROM cafe_memos WHERE learner=? AND day=?',(learner,day)).fetchone()
        body=json.loads(row['body'])
        if row['facts_hash']!=fingerprint:body=shiori_daily.recompose(data,body)
        return {**body,'day':day,'news':data['news'],'events':events,'routeChoices':choices,
                'examReviewVersion':reviews.exam_version(db)}

    def wake(self,db,learner,scope,action,data,*,account=None):
        now=self.clock()
        if action=='sync':
            if account:
                result=cafe_accounts.sync(db,account,learner,scope,data,now)
            else:
                result=hb.sync(db,learner,scope,data.get('snapshot'),data.get('revision'),now)
            if result['status']=='synced':
                book=hb.handbook(db,learner)
                hb.queue(db,'note',learner,hb.service_day(now))
                hb.reserve_board(db,learner,book,now,pref=data.get('preference'))
            return result
        book=hb.handbook(db,learner)
        if not book:return {'status':'needs_sync','revision':0}
        if action=='stock':
            with db:
                db.execute('BEGIN')
                return cafe_stock.inventory(db,learner,book)
        if action=='daily':
            return self.memo(db,learner,book,hb.service_day(now))
        if action=='board':
            key=hb.reserve_board(db,learner,book,now,data.get('after','') if data.get('mode')=='more' else '',data.get('preference'))
            view=self.progress(db,learner,key)
            if view['status']=='ready':return view
            job=db.execute("SELECT state,next_at FROM cafe_jobs WHERE kind='question' AND owner_key=? AND slot=?",(learner,key)).fetchone()
            row=db.execute('SELECT track,skill FROM cafe_boards WHERE learner=?',(learner,)).fetchone()
            if job and job['state']=='retry' and job['next_at']>now.timestamp():
                return {'status':'retry_later','request_id':key,'track':row['track'],'skill':row['skill'],'retryAt':job['next_at'],
                        'message':'这道题还在准备中，栞会再试一次。'}
            return {'status':'in_progress','request_id':key,'track':row['track'],'skill':row['skill']}
        raise ValueError('unknown handbook action')

    def run(self,db,job,now):
        owner,slot=job['owner_key'],job['slot']
        if job['kind']=='exams':
            if slot==hb.weekly_slot(now).date().isoformat() and self.calendar:self.calendar.refresh_due(force=True)
            return
        if job['kind']=='news':
            if slot.startswith('retry-'):
                if weekly_sources.retry_slots(db,now).get(owner)!=slot[6:]:return
            elif slot not in ('week-'+hb.weekly_slot(now).date().isoformat(),'near-'+now.astimezone(hb.TOKYO).date().isoformat()):return
            books=[json.loads(r[0]) for r in db.execute('SELECT snapshot FROM cafe_handbooks')]
            all_scopes=self.eligible_sources(db,books)
            if owner not in all_scopes:return
            urls=EXAM_SOURCES.get(owner) or intake_evidence.school_sources(db,owner,all_scopes[owner])
            if not urls:return
            call=self.editor('exam_news' if owner in EXAM_SOURCES else 'admissions','extract')
            def extract(scope,url,content):
                return extract_news(db,call,scope,url,content)
            weekly_sources.collect(db,{owner:urls},now,extract=extract,on_error=self.source_failed)
            return
        book=hb.handbook(db,owner)
        if not book:return
        if job['kind']=='stock':
            if slot!=hb.service_day(now) or not cafe_stock.refill_window(now.astimezone(hb.TOKYO)):return
            step=cafe_stock.fill_step(db,owner,slot)
            if not isinstance(step,dict):return step
            result=self.practice(db,'prepare',owner,step)
            if result['status']=='prepared':
                return cafe_stock.store_prepared(db,owner,slot,step['remaining'],result['item_id'])
            if result['status']=='in_progress':raise EditorialError('这一道正在审题',60)
            delay=86400 if job['tries']>=2 else max(300,result.get('retryAfter',0))
            raise EditorialError('这道库存题暂未备好',delay)
        if job['kind']=='note':
            if slot!=hb.service_day(now):return
            data,_,_=self.facts(db,owner,book,slot)
            fingerprint=hashlib.sha256(hb.packed(data).encode()).hexdigest()
            prior=db.execute('SELECT body FROM cafe_memos WHERE learner=? AND day=?',(owner,slot)).fetchone()
            if prior and json.loads(prior[0]).get('quality')=='ai':return
            previous=[]
            previous_descriptions={}
            for entry in db.execute('SELECT body FROM cafe_memos WHERE learner=? AND day<? ORDER BY day DESC LIMIT 3',(owner,slot)):
                value=json.loads(entry[0]);previous.append(value['note'].splitlines()[0])
                previous.extend(line for lines in value['greetings'].values() for line in lines)
                for period, lines in shiori_daily.read_descriptions(value.get('descriptions')).items():
                    previous_descriptions.setdefault(period, lines)
            data['previous']=previous[:48]
            data['previous_descriptions']=previous_descriptions
            failures=[]
            call=self.editor('note','compose')
            def compose(system,payload):
                try:return call(system,payload)
                except Exception as exc:
                    failures.append(exc)
                    raise
            memo=shiori_daily.build(data,compose)
            db.execute("""INSERT INTO cafe_memos VALUES(?,?,?,?) ON CONFLICT(learner,day)
                       DO UPDATE SET body=excluded.body,facts_hash=excluded.facts_hash
                       WHERE json_extract(cafe_memos.body,'$.quality')!='ai'""",(owner,slot,hb.packed(memo),fingerprint))
            if memo['quality']!='ai':raise (failures[0] if failures else EditorialError('台词未通过核对'))
            return
        with bank.transaction(db):
            board=db.execute('SELECT * FROM cafe_boards WHERE learner=? AND request_id=?',(owner,slot)).fetchone()
            if not board or hb.previous_exposure(db,owner,slot) or hb.serve_waiting_stock(db,owner,board,book):return
        result=self.practice(db,'next',owner,{'request_id':slot,'track':board['track'],'skill':board['skill']})
        if result['status']=='ready':return
        if result['status']=='in_progress':raise EditorialError('出题引擎正在核对',30)
        if hb.reviewed_reserve(db,owner,board):return
        raise EditorialError('出题服务暂不可用，同科目暂缺可用备用题',result.get('retryAfter'))

    def execute_one(self,kind,now=None):
        now=now or self.clock()
        if kind=='stock' and not cafe_stock.refill_window(now.astimezone(hb.TOKYO)):return False
        with closing(self.connect()) as db:
            job=hb.take_job(db,kind,now)
            if not job:return False
            try:again=self.run(db,job,now)
            except Exception as exc:
                message=str(exc) if isinstance(exc,EditorialError) else type(exc).__name__
                retry=hb.finish_job(db,job,self.clock(),message,getattr(exc,'delay',None))
                if retry is not None:
                    reason,status=monitor.diagnostic(exc)
                    monitor.safe_write(self.database,lambda out: monitor.error(out,'jobs',kind,reason,http=status,
                        level='warning',retry_at=retry,attempt=job['tries'],exc=exc))
                logging.warning('Café %s will retry (%s)',kind,message)
            else:hb.finish_job(db,job,self.clock(),again=again is True)
        return True

    def start(self):
        def planner():
            while not self.stopped.is_set():
                try:
                    with closing(self.connect()) as db:
                        monitor.prune(db)
                        self.plan(db,self.clock())
                except Exception as exc:
                    self.worker_failed('planner',exc)
                now=self.clock()
                self.stopped.wait(max(.25,15-now.second%15-now.microsecond/1e6))
        def worker(kind):
            while not self.stopped.is_set():
                try:
                    if self.execute_one(kind):continue
                except Exception as exc:self.worker_failed(kind,exc)
                self.stopped.wait(1.5)
        threading.Thread(target=planner,daemon=True,name='cafe-clock').start()
        for kind in ('note','question','question','stock','exams','news','news'):
            threading.Thread(target=worker,args=(kind,),daemon=True,name='cafe-'+kind).start()

    def worker_failed(self,kind,exc):
        reason,status=monitor.diagnostic(exc)
        monitor.safe_write(self.database,lambda db: monitor.error(db,'jobs',kind,reason,http=status,exc=exc))
        logging.error('Café worker delayed (%s, %s)',kind,reason)
