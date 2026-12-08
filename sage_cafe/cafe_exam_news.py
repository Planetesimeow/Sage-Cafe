"""Changes to already advertised exam dates stay visible for an owner decision."""
from contextlib import closing
from datetime import datetime, timedelta
import hashlib
import json

from . import cafe_handbook as hb
from .cafe_db import connection
from practice_engine import bank

FIELDS=('date','open','openTime','regular','regularTime','close','closeTime')
NAMES={'eju-jp':'日本 EJU','jlpt-jp':'日本 JLPT N1','toefl-jp':'日本托福','toefl-cn':'中国大陆托福'}


def setup(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS cafe_exam_baseline(scope TEXT PRIMARY KEY,checked TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS exam_revisions(id TEXT PRIMARY KEY,scope TEXT NOT NULL, session TEXT NOT NULL,
            before TEXT NOT NULL, proposed TEXT NOT NULL, state TEXT NOT NULL, noticed TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS exam_revisions_by_session ON exam_revisions(scope,session,state);
        CREATE TABLE IF NOT EXISTS exam_bulletins(id TEXT PRIMARY KEY,scope TEXT NOT NULL,title TEXT NOT NULL,
            summary TEXT NOT NULL,url TEXT NOT NULL,published TEXT NOT NULL);
    """)


def digest(value):
    return hashlib.sha256(hb.packed(value).encode()).hexdigest()[:32]


def values(row):
    return [row.get(k) for k in FIELDS] if row else []


def bulletin(db,key,scope,title,summary,url,day):
    db.execute('INSERT OR IGNORE INTO exam_bulletins VALUES(?,?,?,?,?,?)',(key,scope,title,summary,url,day))


def apply_edition(db,scope,old,new,now):
    today=(now.astimezone(hb.TOKYO)-timedelta(hours=scope.endswith('-cn'))).date().isoformat()
    before={r['id']:{k:v for k,v in r.items() if k!='reviewPending'} for r in old}
    after={r['id']:r for r in new}
    visible=[]
    with bank.transaction(db):
        added=[]
        for key in before.keys()|after.keys():
            a,b=before.get(key),after.get(key)
            if not a:
                visible.append(b)
                if b['date']>=today:added.append(b)
                continue
            if a['date']<today or values(a)==values(b):
                db.execute("UPDATE exam_revisions SET state='superseded' WHERE scope=? AND session=? AND state='pending'",(scope,key))
                if b:visible.append(b)
                continue
            change=digest([scope,key,values(a),values(b)])
            old_json,new_json=hb.packed(a),hb.packed(b)
            latest=db.execute("""SELECT * FROM exam_revisions WHERE scope=? AND session=?
                                 ORDER BY rowid DESC LIMIT 1""",(scope,key)).fetchone()
            if (latest and latest['state']!='superseded' and values(json.loads(latest['before']))==values(a)
                    and values(json.loads(latest['proposed']))==values(b)):
                change=latest['id']
            elif latest and db.execute('SELECT 1 FROM exam_revisions WHERE id=?',(change,)).fetchone():
                # The same proposal can reappear after an intervening official edition.
                change=digest([change,latest['id']])
            db.execute("UPDATE exam_revisions SET state='superseded' WHERE scope=? AND session=? AND state='pending' AND id!=?",(scope,key,change))
            db.execute("""INSERT INTO exam_revisions VALUES(?,?,?,?,?,'pending',?) ON CONFLICT(id)
                DO UPDATE SET before=excluded.before,proposed=excluded.proposed
                WHERE exam_revisions.state='pending' AND (exam_revisions.before!=excluded.before OR exam_revisions.proposed!=excluded.proposed)""",
                (change,scope,key,old_json,new_json,today))
            status=db.execute('SELECT state FROM exam_revisions WHERE id=?',(change,)).fetchone()[0]
            if status=='approved':
                if b:visible.append(b)
            elif status=='rejected':visible.append(a)
            else:visible.append({**a,'reviewPending':True})
        if added:
            added.sort(key=lambda r:r['id'])
            first=min(r['date'] for r in added);last=max(r['date'] for r in added)
            title=NAMES[scope]+'公布了新场次'
            note='这次更新有 '+str(len(added))+' 场，考试日为 '+(first+' 至 '+last if first!=last else first)+'。'
            bulletin(db,digest([scope,sorted(r['id'] for r in added)]),scope,title,note,added[0]['source'],today)
    return sorted(visible,key=lambda r:(r['date'],r['id']))


def decide(db,key,approve,now):
    with bank.transaction(db):
        apply_decision(db,key,approve,now)


def apply_decision(db,key,approve,now):
    row=db.execute("SELECT * FROM exam_revisions WHERE id=? AND state='pending'",(key,)).fetchone()
    if not row:raise ValueError('未找到这项待核考试变更。')
    old,new=json.loads(row['before']),json.loads(row['proposed'])
    db.execute('UPDATE exam_revisions SET state=? WHERE id=?',('approved' if approve else 'rejected',key))
    if approve:
        scope=row['scope']
        title=NAMES[scope]+'场次安排有变动'
        note=(new or old)['date']+(' 的考试或报名安排已经更新，请查看报名簿。' if new else ' 的原场次已撤回，请核对报考记录。')
        bulletin(db,key,scope,title,note,(new or old)['source'],now.astimezone(hb.TOKYO).date().isoformat())


def news_for(db,exam_keys,since):
    return [dict(r) for r in db.execute('SELECT * FROM exam_bulletins WHERE published>=? ORDER BY published DESC',(since,)) if r['scope'] in exam_keys]


class ExamNews:
    def __init__(self,database):
        self.database=database

    def connect(self):
        return connection(self.database)

    def verify(self,scope,old,new):
        with closing(self.connect()) as db:return apply_edition(db,scope,old,new,hb.local_now())

    def visible(self,feeds):
        with closing(self.connect()) as db:
            for scope,feed in feeds.items():
                if not any(r.get('reviewPending') for r in feed['rows']):continue
                seen={r['id']:r for r in feed['rows']}
                for row in db.execute("SELECT * FROM exam_revisions WHERE scope=? AND state IN ('approved','rejected') ORDER BY rowid",(scope,)):
                    current=seen.get(row['session'])
                    if not current or not current.get('reviewPending') or values(current)!=values(json.loads(row['before'])):continue
                    # Apply the decision to the current version only.
                    latest=db.execute('SELECT id FROM exam_revisions WHERE scope=? AND session=? ORDER BY rowid DESC LIMIT 1',(scope,row['session'])).fetchone()
                    if latest[0]!=row['id']:continue
                    value=json.loads(row['proposed'] if row['state']=='approved' else row['before'])
                    if value:seen[row['session']]=value
                    else:seen.pop(row['session'])
                feed['rows']=sorted(seen.values(),key=lambda r:(r['date'],r['id']))
        return feeds
