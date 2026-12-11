"""Server-side handbook projection, daily blackboard and durable café work queue."""
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import re
import time
from uuid import uuid4
from zoneinfo import ZoneInfo

from . import cafe_stock
from practice_engine import bank
from practice_engine.items import Invalid, skills_for

TOKYO = ZoneInfo('Asia/Tokyo')
TRACKS = ('eju','eju-general','toefl')
EXAMS = ('eju-jp','jlpt-jp','toefl-jp','toefl-cn')


def local_now():
    return datetime.now(TOKYO)


def service_day(now):
    return (now.astimezone(TOKYO)-timedelta(hours=4)).date().isoformat()


def weekly_slot(now):
    local = now.astimezone(TOKYO)
    monday = (local-timedelta(days=local.weekday())).replace(hour=3,minute=0,second=0,microsecond=0)
    return monday if local>=monday else monday-timedelta(days=7)


def packed(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))


def setup(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS cafe_handbooks(
            learner TEXT PRIMARY KEY, scope TEXT NOT NULL, snapshot TEXT NOT NULL,
            revision INTEGER NOT NULL, updated TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS cafe_boards(
            learner TEXT PRIMARY KEY, request_id TEXT NOT NULL, cycle TEXT NOT NULL,
            track TEXT NOT NULL, skill TEXT, scores TEXT NOT NULL, pinned_skill INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS cafe_reserve_items(
            learner TEXT NOT NULL, request_id TEXT NOT NULL, item_id TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT 'reviewed_reserve',
            PRIMARY KEY(learner,request_id), FOREIGN KEY(learner,item_id) REFERENCES exposures(learner,item_id));
        CREATE TABLE IF NOT EXISTS study_sessions(
            owner TEXT NOT NULL, id TEXT NOT NULL, start INTEGER NOT NULL, end INTEGER,
            revision INTEGER NOT NULL, PRIMARY KEY(owner,id), CHECK(end IS NULL OR end>=start));
        CREATE UNIQUE INDEX IF NOT EXISTS study_open ON study_sessions(owner) WHERE end IS NULL;
        CREATE INDEX IF NOT EXISTS study_time ON study_sessions(owner,start);
        CREATE TABLE IF NOT EXISTS cafe_memos(
            learner TEXT NOT NULL, day TEXT NOT NULL, body TEXT NOT NULL, facts_hash TEXT NOT NULL,
            PRIMARY KEY(learner,day));
        CREATE TABLE IF NOT EXISTS cafe_jobs(
            kind TEXT NOT NULL, owner_key TEXT NOT NULL, slot TEXT NOT NULL,
            state TEXT NOT NULL DEFAULT 'queued', tries INTEGER NOT NULL DEFAULT 0, next_at REAL NOT NULL DEFAULT 0,
            lease_until REAL NOT NULL DEFAULT 0, token TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '',
            PRIMARY KEY(kind,owner_key,slot));
        CREATE INDEX IF NOT EXISTS due_cafe_jobs ON cafe_jobs(kind,state,next_at);
    """)
    if 'source' not in {row[1] for row in db.execute('PRAGMA table_info(cafe_reserve_items)')}:
        db.execute("ALTER TABLE cafe_reserve_items ADD COLUMN source TEXT NOT NULL DEFAULT 'reviewed_reserve'")
        db.execute("UPDATE cafe_reserve_items SET source='night_stock' WHERE request_id LIKE 'shelf-%'")
    cafe_stock.setup(db)


def text(v,limit):
    return v.strip()[:limit] if isinstance(v,str) else ''


def array(obj,key,max_size):
    value=obj.get(key,[])
    if not isinstance(value,list) or len(value)>max_size:
        raise Invalid('手帐同步内容超出范围。')
    return value


def valid_date(value):
    try:
        return isinstance(value,str) and date.fromisoformat(value).isoformat()==value
    except ValueError:
        return False


def clean_snapshot(raw,scope):
    if not isinstance(raw,dict) or type(raw.get('year')) is not int or raw['year'] not in (2027,2028):
        raise Invalid('请确认手帐的入学年度。')
    if '.' in scope and scope.rsplit('.',1)[1]!=str(raw['year']):
        raise Invalid('手帐年度不一致。')
    schools=[]
    for item in array(raw,'schools',4000):
        if not isinstance(item,dict):raise Invalid('志望资料格式有误。')
        school,program=text(item.get('school'),120),text(item.get('program'),150)
        if not school or not program:continue
        routes=[]
        for route in array(item,'routes',60):
            if isinstance(route,str):route={'name':route}
            if isinstance(route,dict) and text(route.get('name'),140):
                pair={'name':text(route['name'],140),'round':text(route.get('round'),100)}
                if pair not in routes:routes.append(pair)
        schools.append({'school':school,'program':program,'routes':routes,'follow':item.get('follow') is True})
    tasks=[]
    for item in array(raw,'tasks',64000):
        if not isinstance(item,dict):raise Invalid('待办格式有误。')
        if valid_date(item.get('due')) and text(item.get('title'),180):
            tasks.append({'id':text(item.get('id'),180),'due':item['due'],'title':text(item['title'],180),'scope':text(item.get('scope'),120)})
    ranges=[t for t in TRACKS if t in array(raw,'range',3)]
    focus={}
    chosen=raw.get('practiceFocus')
    if isinstance(chosen,dict) and len(ranges)==1 and chosen.get('track')==ranges[0]:
        skill=chosen.get('skill')
        if isinstance(skill,str) and skill in skills_for(ranges[0]):
            focus={'track':ranges[0],'skill':skill}
    scores={}
    raw_scores=raw.get('scores',{})
    if not isinstance(raw_scores,dict):raise Invalid('成绩格式有误。')
    for track in TRACKS:
        rows=[]
        for item in array(raw_scores,track,4):
            if not isinstance(item,dict):raise Invalid('成绩格式有误。')
            scale=item.get('scale')
            spec=bank.SCALES.get(scale) if isinstance(scale,str) else None
            value=item.get('value')
            if not spec or spec[0]!=track or type(value) not in (int,float) or not spec[1]<=value<=spec[2] or (value-spec[1])%spec[3] or not valid_date(item.get('date')):
                raise Invalid('成绩与分制不符。')
            rows.append({'scale':scale,'value':value,'date':item['date']})
        scores[track]=rows
    watched={}
    for e in array(raw,'examChoices',1500):
        if isinstance(e,dict) and re.fullmatch(r'(?:eju|jlpt|toefl)-(?:jp|cn)-[\da-z-]{4,24}',text(e.get('id'),80)) and e.get('status') in ('watch','booked','skip'):
            watched[e['id']]=e['status']
    return {'year':raw['year'],'schools':sorted(schools,key=lambda x:(x['school'],x['program'],packed(x['routes']))),
            'tasks':sorted(tasks,key=lambda x:(x['due'],x['id'],x['title'])),'range':ranges or list(TRACKS),'practiceFocus':focus,'scores':scores,
            'region':'cn' if raw.get('region')=='cn' else 'jp','examChoices':watched}


def sync(db,learner,scope,raw,expected,now):
    snapshot=clean_snapshot(raw,scope)
    if type(expected) is not int or expected<0:raise Invalid('手帐版本无效。')
    with bank.transaction(db):
        return write_snapshot(db,learner,scope,snapshot,expected,now)


def write_snapshot(db,learner,scope,snapshot,expected,now):
    """Update the scheduler's view inside the caller's transaction."""
    body=packed(snapshot)
    previous=db.execute('SELECT revision,snapshot FROM cafe_handbooks WHERE learner=?',(learner,)).fetchone()
    rev=previous['revision'] if previous else 0
    if previous and previous['snapshot']==body:return {'status':'synced','revision':rev}
    if expected is not None and expected!=rev:return {'status':'conflict','revision':rev}
    db.execute("""INSERT INTO cafe_handbooks VALUES(?,?,?,?,?) ON CONFLICT(learner) DO UPDATE
               SET snapshot=excluded.snapshot,revision=excluded.revision,updated=excluded.updated""",
               (learner,scope,body,rev+1,now.isoformat()))
    cafe_stock.sync_scores(db,learner,snapshot)
    return {'status':'synced','revision':rev+1}


def handbook(db,learner):
    row=db.execute('SELECT snapshot FROM cafe_handbooks WHERE learner=?',(learner,)).fetchone()
    return json.loads(row[0]) if row else None


def selected_scopes(snapshot):
    schools={}
    if snapshot['year']==2028:
        for s in snapshot['schools']:
            routes=schools.setdefault(s['school'],{}).setdefault(s['program'],[])
            routes.extend(r for r in s['routes'] if r not in routes)
    exams={'eju-jp','jlpt-jp','toefl-'+snapshot['region']}
    exams.update('-'.join(k.split('-')[:2]) for k,v in snapshot['examChoices'].items() if v!='skip')
    return schools,sorted(exams)


def queue(db,kind,owner,slot):
    db.execute('INSERT OR IGNORE INTO cafe_jobs(kind,owner_key,slot) VALUES(?,?,?)',(kind,owner,slot))


def take_job(db,kind,now):
    clock=now.timestamp()
    with bank.transaction(db):
        row=db.execute("""SELECT * FROM cafe_jobs WHERE kind=? AND
            ((state IN ('queued','retry') AND next_at<=?) OR (state='running' AND lease_until<=?))
            ORDER BY next_at, rowid LIMIT 1""",(kind,clock,clock)).fetchone()
        if not row:return None
        job=dict(row);job['token']=uuid4().hex;job['tries']+=1
        db.execute("""UPDATE cafe_jobs SET state='running',tries=?,token=?,lease_until=?
                   WHERE kind=? AND owner_key=? AND slot=?""",
                   (job['tries'],job['token'],clock+1800,kind,job['owner_key'],job['slot']))
        return job


def finish_job(db,job,now,error='',delay=None,again=False):
    if again:
        db.execute("""UPDATE cafe_jobs SET state='queued',tries=0,next_at=?,lease_until=0,token='',error=''
            WHERE kind=? AND owner_key=? AND slot=? AND token=?""",(now.timestamp(),job['kind'],job['owner_key'],job['slot'],job['token']))
        return
    waits=(60,300,1800,7200,21600)
    wait=waits[min(len(waits)-1,job['tries']-1)] if delay is None else delay
    retry_at=now.timestamp()+wait if error else 0
    updated=db.execute("""UPDATE cafe_jobs SET state=?,next_at=?,lease_until=0,token='',error=?
               WHERE kind=? AND owner_key=? AND slot=? AND token=?""",
               ('retry' if error else 'done',retry_at,text(error,170),
                job['kind'],job['owner_key'],job['slot'],job['token']))
    return retry_at if error and updated.rowcount else None


def previous_exposure(db,learner,key):
    return db.execute("""SELECT e.choice,e.answered,e.shown,e.item_id FROM exposures e WHERE e.learner=? AND e.item_id=COALESCE(
        (SELECT item_id FROM cafe_reserve_items WHERE learner=? AND request_id=?),
        (SELECT item_id FROM generation_requests WHERE learner=? AND request_id=?))""",(learner,learner,key,learner,key)).fetchone()


def serve_waiting_stock(db,learner,board,snapshot):
    """Fulfil a waiting board under its existing request ID before paying for a new item."""
    key=board['request_id']
    writing=db.execute('SELECT 1 FROM generation_requests WHERE learner=? AND request_id=? AND owner IS NOT NULL AND lease_until>?',
                       (learner,key,time.time())).fetchone()
    if writing:return False
    track=board['track']
    focus={'track':track,'skill':board['skill']} if board['pinned_skill'] else {}
    item=cafe_stock.take(db,learner,{**snapshot,'range':[track],'practiceFocus':focus},key)
    if item is None:return False
    db.execute('UPDATE cafe_boards SET skill=? WHERE learner=? AND request_id=?',(item['skill'],learner,key))
    return True


def reserve_board(db,learner,snapshot,now,more_after='',pref=None):
    cycle=service_day(now)
    with bank.transaction(db):
        row=db.execute('SELECT * FROM cafe_boards WHERE learner=?',(learner,)).fetchone()
        if row is None:
            old=db.execute("""SELECT request_id,track,skill FROM generation_requests WHERE learner=?
                AND request_id NOT GLOB 'stock-*' AND prepared_item_id IS NULL ORDER BY rowid DESC LIMIT 1""",(learner,)).fetchone()
            if old:
                prior=previous_exposure(db,learner,old['request_id'])
                old_day=service_day(datetime.fromisoformat(prior['shown'])) if prior else cycle
                db.execute('INSERT INTO cafe_boards VALUES(?,?,?,?,?,?,0)',(learner,old['request_id'],old_day,old['track'],old['skill'],'[]'))
                row=db.execute('SELECT * FROM cafe_boards WHERE learner=?',(learner,)).fetchone()
        if row:
            key=row['request_id']; exposure=previous_exposure(db,learner,key)
            solved=exposure is not None and exposure['choice'] is not None
            solved_today=solved and service_day(datetime.fromisoformat(exposure['answered']))>=cycle
            if not solved or (more_after!=key and (row['cycle']>=cycle or solved_today)):
                if row['cycle']<cycle:db.execute('UPDATE cafe_boards SET cycle=? WHERE learner=?',(cycle,learner))
                if exposure is None:
                    running=db.execute("""SELECT 1 FROM cafe_jobs WHERE kind='question' AND owner_key=? AND slot=?
                        AND state='running' AND lease_until>?""",(learner,key,now.timestamp())).fetchone()
                    if not running and serve_waiting_stock(db,learner,row,snapshot):
                        db.execute("""UPDATE cafe_jobs SET state='done',token='',error='',next_at=0,lease_until=0
                            WHERE kind='question' AND owner_key=? AND slot=?""",(learner,key))
                    else:
                        queue(db,'question',learner,key)
                return key
        pref=pref if isinstance(pref,dict) else snapshot.get('practiceFocus',{})
        track_range=snapshot['range']
        focus=pref if len(track_range)==1 and pref.get('track')==track_range[0] and isinstance(pref.get('skill'),str) and pref['skill'] in skills_for(track_range[0]) else {}
        shelf_key='shelf-'+uuid4().hex
        prepared=cafe_stock.take(db,learner,{**snapshot,'practiceFocus':focus},shelf_key)
        if prepared is not None:
            track=prepared['track']
            db.execute('INSERT OR REPLACE INTO cafe_boards VALUES(?,?,?,?,?,?,?)',
                (learner,shelf_key,cycle,track,prepared['skill'],'[]',int(bool(focus))))
            return shelf_key
        key='board-'+uuid4().hex
        digest=int(hashlib.sha256(key.encode()).hexdigest(),16)
        track=snapshot['range'][digest%len(snapshot['range'])]
        wished=pref.get('skill') if len(snapshot['range'])==1 and track==pref.get('track') else None
        pinned=isinstance(wished,str) and wished in skills_for(track)
        skill=wished if pinned else (None if track=='eju-general' else tuple(skills_for(track))[(digest>>16)%len(skills_for(track))])
        db.execute('INSERT OR REPLACE INTO cafe_boards VALUES(?,?,?,?,?,?,?)',
                   (learner,key,cycle,track,skill,'[]',int(pinned)))
        queue(db,'question',learner,key)
    return key


def reviewed_reserve(db,learner,board):
    """Commit an unseen, approved item together with its original engine exposure."""
    with bank.transaction(db):
        key=board['request_id']
        if previous_exposure(db,learner,key):return True
        req=db.execute('SELECT skill,level,owner,lease_until FROM generation_requests WHERE learner=? AND request_id=?',(learner,key)).fetchone()
        if req and req['owner'] and req['lease_until']>time.time():return False
        track=board['track'];skill=req['skill'] if req else board['skill']
        eligible=[skill] if skill else list(skills_for(track))
        if not board['pinned_skill']:eligible.extend(s for s in skills_for(track) if s not in eligible)
        levels=bank.target_levels(db,learner,track)
        for sk in eligible:
            band=levels[sk]
            candidate=db.execute(f"""SELECT i.* FROM practice_items i WHERE {cafe_stock.REVIEWED} AND i.track=? AND i.skill=? AND i.serving_level=?
                AND NOT EXISTS(SELECT 1 FROM exposures e WHERE e.learner=? AND e.item_id=i.id)
                ORDER BY i.created DESC,i.id LIMIT 1""",(track,sk,band,learner)).fetchone()
            if not candidate:continue
            bank.show_item(db,learner,candidate['id'],json.loads(candidate['body']),band)
            db.execute('INSERT INTO cafe_reserve_items(learner,request_id,item_id) VALUES(?,?,?)',(learner,key,candidate['id']))
            db.execute('DELETE FROM cafe_question_stock WHERE learner=? AND item_id=?',(learner,candidate['id']))
            return True
    return False
