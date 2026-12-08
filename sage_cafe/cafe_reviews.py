"""Private review queue for admissions notices and official exam timetable revisions."""
from hashlib import sha256
import hmac
import json
import zlib

from . import cafe_accounts as accounts
from . import cafe_exam_news as exams
from . import weekly_sources as news
from practice_engine import bank

PAGE_SIZE = 20
DOMAINS = {'all':'全部','school':'大学招生','exam':'考试'}
STATES = {'pending':'待复核','published':'已采纳','approved':'已采纳','rejected':'已驳回','superseded':'已被替代'}


def setup(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS cafe_reviewers(
            account TEXT PRIMARY KEY REFERENCES cafe_accounts(id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS cafe_review_decisions(
            kind TEXT NOT NULL, item TEXT NOT NULL, decision TEXT NOT NULL,
            via TEXT NOT NULL, actor TEXT REFERENCES cafe_accounts(id) ON DELETE SET NULL,
            decided TEXT NOT NULL, note TEXT NOT NULL, PRIMARY KEY(kind,item));
        CREATE INDEX IF NOT EXISTS cafe_review_decision_kind ON cafe_review_decisions(kind);
    """)


def allowed(db, user):
    return bool(user and db.execute('SELECT 1 FROM cafe_reviewers WHERE account=?',(user['id'],)).fetchone())


def access(db, name, grant):
    row=db.execute('SELECT id FROM cafe_accounts WHERE login=?',(accounts.username(name).casefold(),)).fetchone()
    if not row:
        raise accounts.AccountError('找不到这个已注册账户。',404)
    if grant:
        db.execute('INSERT OR IGNORE INTO cafe_reviewers VALUES(?)',(row[0],))
    else:
        db.execute('DELETE FROM cafe_reviewers WHERE account=?',(row[0],))


def issuer(db, scope):
    if scope in exams.NAMES:
        return exams.NAMES[scope]
    row=db.execute('SELECT issuer_ja FROM intake_scopes WHERE entry_year=2028 AND scope_id=?',(scope,)).fetchone()
    return row[0] if row and row[0] else scope


def exam_title(before,proposed):
    sitting={'am':'上午场','pm':'下午场'}.get(before.get('slot'),'')
    if not sitting and before.get('round') in (1,2):
        sitting='第一回' if before['round']==1 else '第二回'
    change='场次撤回' if not proposed else ('考试改期' if proposed['date']!=before['date'] else '报名时间调整')
    return ' · '.join(x for x in (before['date'],sitting,change) if x)


def queue(db, domain, history, page):
    exam_keys=tuple(sorted(exams.NAMES))
    placeholders=','.join('?' for _ in exam_keys)
    notice_state="(n.decision_at IS NOT NULL OR n.state='rejected')" if history else "n.state='pending'"
    exam_state="e.state IN ('approved','rejected')" if history else "e.state='pending'"
    parts=[]
    args=[]
    condition=''
    if domain!='all':
        condition=f' AND n.scope {"NOT IN" if domain=="school" else "IN"} ({placeholders})'
        args.extend(exam_keys)
    parts.append(f"""SELECT 'notice' kind,n.id,n.scope,n.title,NULL proposed,n.state,n.reason,
        COALESCE(d.decided,n.decision_at,n.noticed) stamp FROM weekly_news n
        LEFT JOIN cafe_review_decisions d ON d.kind='notice' AND d.item=n.id WHERE {notice_state}{condition}""")
    if domain!='school':
        parts.append(f"""SELECT 'exam' kind,e.id,e.scope,e.before title,e.proposed,e.state,'' reason,
            COALESCE(d.decided,e.noticed) stamp FROM exam_revisions e
            LEFT JOIN cafe_review_decisions d ON d.kind='exam' AND d.item=e.id WHERE {exam_state}""")
    union=' UNION ALL '.join(parts)
    count=db.execute('SELECT COUNT(*) FROM ('+union+')',args).fetchone()[0]
    pages=max(1,(count+PAGE_SIZE-1)//PAGE_SIZE)
    page=min(page,pages)
    rows=[dict(r) for r in db.execute('SELECT * FROM ('+union+') ORDER BY date(stamp,\'+9 hours\') DESC, stamp DESC, kind,id LIMIT ? OFFSET ?',
                                     (*args,PAGE_SIZE,(page-1)*PAGE_SIZE))]
    names={scope:issuer(db,scope) for scope in {row['scope'] for row in rows}}
    for row in rows:
        row['issuer']=names[row['scope']]
        if row['kind']=='exam':row['title']=exam_title(json.loads(row['title']),json.loads(row['proposed']))
    return rows,count,page,pages


def notice(db,key):
    row=db.execute("""SELECT n.*,o.digest AS source_digest FROM weekly_news n
        LEFT JOIN weekly_origins o ON o.news_id=n.id WHERE n.id=?""",(key,)).fetchone()
    if row is None:
        return None
    item=dict(row)
    if item['state']=='pending' and item['kind']=='stop':
        item['eligible_event']=0
    for field in ('program_ids','scope_quotes'):
        item[field]=json.loads(item[field])
    return item


def detail(db,kind,key):
    if kind=='notice':
        item=notice(db,key)
    else:
        row=db.execute('SELECT * FROM exam_revisions WHERE id=?',(key,)).fetchone()
        item=dict(row) if row else None
    if item is None:
        raise accounts.AccountError('找不到这项复核记录。',404)
    prior=None
    peers=[]
    other_sources=[]
    if kind=='notice':
        if item['replaces']:
            prior=notice(db,item['replaces'])
        if item['event_id']:
            other_sources=[{k:r[k] for k in ('id','url','title','quote','date','time','all_programs','program_ids','route','round')}
                           for r in news.related_published(db,item) if r['id'] not in (key,item['replaces'])]
            for source in other_sources:source['program_ids']=json.loads(source['program_ids'])
        peers=[dict(r) for r in db.execute("""SELECT id,title,date,time FROM weekly_news
            WHERE state='pending' AND id!=? AND ((replaces=? AND replaces IS NOT NULL)
              OR (?=1 AND eligible_event=1 AND event_id=? AND event_id!='')) ORDER BY id""",
            (key,item['replaces'],item['eligible_event'],item['event_id']))]
        editions=[r for r in (item,prior,*other_sources) if r]
        ids={pid for r in editions for pid in r['program_ids']}
        programs={}
        if ids:
            programs={r['program_id']:' · '.join(dict.fromkeys(x for x in (r['faculty_ja'],r['department_ja'],r['major_ja']) if x))
                      for r in db.execute("""SELECT program_id,faculty_ja,department_ja,major_ja FROM intake_programs
                         WHERE entry_year=2028 AND scope_id=?""",(item['scope'],)) if r['program_id'] in ids}
        for edition in editions:
            edition['programs']=[programs.get(pid) or pid for pid in edition['program_ids']]
    else:
        item['before']=json.loads(item['before'])
        item['proposed']=json.loads(item['proposed'])
    audit=db.execute("""SELECT d.*,a.name FROM cafe_review_decisions d LEFT JOIN cafe_accounts a ON a.id=d.actor
                        WHERE d.kind=? AND d.item=?""",(kind,key)).fetchone()
    version=sha256(json.dumps([item,prior,peers,other_sources],sort_keys=True,ensure_ascii=True,separators=(',',':')).encode()).hexdigest()
    return {'kind':kind,'item':item,'issuer':issuer(db,item['scope']),'prior':prior,'peers':peers,
            'other_sources':other_sources,'audit':dict(audit) if audit else None,'version':version}


def proof(session, kind, key, version):
    return hmac.new(session.encode(),f'cafe-review/{kind}/{key}/{version}'.encode(),'sha256').hexdigest()


def exam_version(db):
    latest=db.execute("SELECT item FROM cafe_review_decisions WHERE kind='exam' ORDER BY rowid DESC LIMIT 1").fetchone()
    return sha256(latest[0].encode()).hexdigest() if latest else 'initial'


def archive(db,kind,key,which):
    if kind!='notice':
        raise accounts.AccountError('这个场次通过主办方的原链接核对。',404)
    item=notice(db,key)
    if item and which=='previous':
        item=notice(db,item['replaces']) if item['replaces'] else None
    row=None
    if item and item['source_digest']:
        row=db.execute("""SELECT body_zlib FROM weekly_versions WHERE scope=? AND url=? AND digest=?""",
                       (item['scope'],item['url'],item['source_digest'])).fetchone()
    if row:
        try:
            inflater=zlib.decompressobj()
            data=inflater.decompress(row[0],1_200_001)
            if inflater.eof and len(data)<=1_200_000 and sha256(data).hexdigest()==item['source_digest']:
                return data.decode('utf-8')
        except (zlib.error,UnicodeError):
            pass
    raise accounts.AccountError('该版本的原文存档暂不可用，请打开官方来源。',404)


def decide(db,kind,key,approve,now,*,user=None,session=None,local_test=False,version=None,note=''):
    target=('published' if kind=='notice' else 'approved') if approve else 'rejected'
    if len(note)>400:
        raise accounts.AccountError('复核备注最多 400 字。')
    with bank.transaction(db):
        if user is not None:
            current=accounts.session(db,session,allow_local_test=local_test)
            if not current or current['id']!=user['id'] or not allowed(db,current):
                raise accounts.AccountError('需要变更复核权限。',403)
        record=detail(db,kind,key)
        item=record['item']
        if item['state']==target:
            return False
        if item['state']!='pending' or version is not None and version!=record['version']:
            raise accounts.AccountError('这项变更已有更新，请重新查看原文和当前状态。',409)
        try:
            if kind=='notice':
                news.decide(db,key,approve,now)
            else:
                exams.apply_decision(db,key,approve,now)
        except ValueError as exc:
            raise accounts.AccountError(str(exc),409) from exc
        db.execute("""INSERT INTO cafe_review_decisions(kind,item,decision,via,actor,decided,note)
                      VALUES(?,?,?,?,?,?,?)""",(kind,key,'approve' if approve else 'reject','web' if user else 'cli',
                      user['id'] if user else None,now.isoformat(timespec='seconds'),note.strip()))
    return True
