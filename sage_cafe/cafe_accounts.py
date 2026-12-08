"""Accounts, revocable browser sessions, and versioned personal handbooks."""
from hashlib import scrypt, sha256
from hmac import compare_digest
import json
import secrets
import sqlite3
import time
import unicodedata

from . import cafe_handbook as hb
from practice_engine import bank
from practice_engine.items import Invalid


SESSION_SECONDS = 30 * 86400
BOOK_YEARS = {'personal': 2027, 'personal.2028': 2028}


class AccountError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def setup(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS cafe_accounts (
            id TEXT PRIMARY KEY, login TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
            salt BLOB NOT NULL, password_hash BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS cafe_sessions (
            digest TEXT PRIMARY KEY, account TEXT NOT NULL REFERENCES cafe_accounts(id) ON DELETE CASCADE,
            expires INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS cafe_sessions_expiry ON cafe_sessions(expires);
        CREATE TABLE IF NOT EXISTS cafe_auth_limits (
            bucket TEXT PRIMARY KEY, attempts INTEGER NOT NULL, until INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS cafe_account_books (
            account TEXT NOT NULL REFERENCES cafe_accounts(id) ON DELETE CASCADE,
            scope TEXT NOT NULL, revision INTEGER NOT NULL, document TEXT NOT NULL,
            PRIMARY KEY(account,scope));
        CREATE TABLE IF NOT EXISTS cafe_local_test_accounts (
            account TEXT PRIMARY KEY REFERENCES cafe_accounts(id) ON DELETE CASCADE);
    """)


def username(value):
    value = unicodedata.normalize('NFKC', value.strip())
    if not 3 <= len(value) <= 32 or any(not (c.isalnum() or c in '_-') for c in value):
        raise AccountError('用户名用 3 至 32 个字，可以用中日文、字母、数字、短横线或下划线。')
    return value


def digest(token):
    return sha256(token.encode()).hexdigest()


def password_hash(password, salt):
    return scrypt(password.encode(), salt=salt, n=32768, r=8, p=3, dklen=32, maxmem=64*1024*1024)


def new_password(value):
    if not 12 <= len(value) <= 128:
        raise AccountError('密码需要 12 至 128 个字符，也可以用一句容易记住的话。')
    salt = secrets.token_bytes(16)
    return salt, password_hash(value, salt)


def allow_attempt(db, action, peer, login):
    """Reserve attempts before the expensive password check, including across restarts."""
    now = int(time.time())
    buckets = [(action+'/ip/'+peer, 8 if action=='register' else 80, 3600 if action=='register' else 900)]
    if action=='login':
        buckets.append(('login/name/'+login, 12, 900))
    with bank.transaction(db):
        db.execute('DELETE FROM cafe_auth_limits WHERE until<=?', (now,))
        for key,limit,_ in buckets:
            row = db.execute('SELECT attempts FROM cafe_auth_limits WHERE bucket=?', (digest(key),)).fetchone()
            if row and row[0]>=limit:
                raise AccountError('刚才尝试得有些频繁，请稍后再试。',429)
        for key,_,window in buckets:
            db.execute("""INSERT INTO cafe_auth_limits VALUES(?,1,?)
                ON CONFLICT(bucket) DO UPDATE SET attempts=attempts+1""",(digest(key),now+window))


def create_local_test(db, raw_name, password):
    name = username(raw_name)
    if not 1 <= len(password) <= 128:
        raise AccountError('本机测试密码需要 1 至 128 个字符。')
    owner, salt = secrets.token_hex(16), secrets.token_bytes(16)
    hashed = password_hash(password,salt)
    with bank.transaction(db):
        if db.execute('SELECT 1 FROM cafe_accounts WHERE login=?',(name.casefold(),)).fetchone():
            raise AccountError('这个用户名已被使用。',409)
        db.execute('INSERT INTO cafe_accounts VALUES(?,?,?,?,?)',(owner,name.casefold(),name,salt,hashed))
        db.execute('INSERT INTO cafe_local_test_accounts VALUES(?)',(owner,))


def session(db, token, *, allow_local_test=False):
    if not token:
        return None
    return db.execute("""SELECT a.id,a.name FROM cafe_sessions s JOIN cafe_accounts a ON a.id=s.account
        WHERE s.digest=? AND s.expires>? AND (? OR NOT EXISTS (
        SELECT 1 FROM cafe_local_test_accounts t WHERE t.account=a.id))""",
        (digest(token),int(time.time()),allow_local_test)).fetchone()


def forget(db, token):
    if token:
        db.execute('DELETE FROM cafe_sessions WHERE digest=?',(digest(token),))


def issue_session(db, account, previous):
    now = int(time.time())
    token = secrets.token_urlsafe(32)
    db.execute('DELETE FROM cafe_sessions WHERE expires<=?', (now,))
    forget(db,previous)
    db.execute('INSERT INTO cafe_sessions VALUES(?,?,?)',(digest(token),account,now+SESSION_SECONDS))
    return token


def sign_in(db, mode, raw_name, password, peer, previous=None, *, allow_local_test=False):
    name = username(raw_name)
    login = name.casefold()
    allow_attempt(db,mode,peer,login)
    if mode=='register':
        salt,hashed = new_password(password)
        owner = secrets.token_hex(16)
        with bank.transaction(db):
            try:
                db.execute('INSERT INTO cafe_accounts VALUES(?,?,?,?,?)',(owner,login,name,salt,hashed))
            except sqlite3.IntegrityError:
                raise AccountError('这个用户名已经有人用了，可以登录或换一个名字。',409) from None
            return issue_session(db,owner,previous)

    row = db.execute("""SELECT id,salt,password_hash FROM cafe_accounts a WHERE login=?
        AND (? OR NOT EXISTS (SELECT 1 FROM cafe_local_test_accounts t WHERE t.account=a.id))""",
        (login,allow_local_test)).fetchone()
    supplied = password_hash(password[:129],row['salt'] if row else bytes(16))
    if not row or not compare_digest(supplied,row['password_hash']):
        raise AccountError('用户名或密码不对，再看看有没有打错。',401)
    with bank.transaction(db):
        # A concurrent password reset also invalidates a login using the old credential.
        current = db.execute('SELECT password_hash FROM cafe_accounts WHERE id=?',(row['id'],)).fetchone()
        if not current or not compare_digest(supplied,current[0]):
            raise AccountError('密码已更新，请重新登录。',401)
        db.execute('DELETE FROM cafe_auth_limits WHERE bucket=?',(digest('login/name/'+login),))
        return issue_session(db,row['id'],previous)


def reset_password(db, name, password):
    salt,hashed = new_password(password)
    with bank.transaction(db):
        row = db.execute('SELECT id FROM cafe_accounts WHERE login=?',(username(name).casefold(),)).fetchone()
        if not row:
            raise AccountError('找不到这个用户名。')
        db.execute('UPDATE cafe_accounts SET salt=?,password_hash=? WHERE id=?',(salt,hashed,row[0]))
        db.execute('DELETE FROM cafe_sessions WHERE account=?',(row[0],))


def books(db, owner):
    return {r['scope']:{'revision':r['revision'],'document':json.loads(r['document'])}
            for r in db.execute('SELECT scope,revision,document FROM cafe_account_books WHERE account=?',(owner,))}


def checked_book(doc,scope):
    if (scope not in BOOK_YEARS or not isinstance(doc,dict) or doc.get('version')!=1
            or doc.get('entryYear')!=BOOK_YEARS[scope] or not isinstance(doc.get('prefs'),dict)):
        raise Invalid('这本手帐的入学年度或格式有误。')
    for key,label in [('schools','name'),('exams','type'),('tasks','title')]:
        rows=doc.get(key)
        if not isinstance(rows,list) or len(rows)>4000:
            raise Invalid('手帐中的记录格式有误。')
        ids=set()
        for row in rows:
            if not isinstance(row,dict) or not isinstance(row.get(label),str) or not row[label].strip():
                raise Invalid('手帐中有不完整的记录。')
            uid=row.get('id')
            if not isinstance(uid,str) or not 0<len(uid)<=100 or uid in ids:
                raise Invalid('记录标识有误。')
            ids.add(uid)
    return json.dumps(doc,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)


def sync(db,owner,learner,scope,data,now):
    # The full notebook and the scheduler's projection commit together. A stale device
    # cannot replace today's tasks or practice scores before it reconciles its edits.
    expected=data.get('bookRevision')
    if type(expected) is not int or expected<0:
        raise Invalid('手帐版本无效。')
    document=checked_book(data.get('document'),scope)
    snapshot=hb.clean_snapshot(data.get('snapshot'),scope)
    if snapshot['year']!=BOOK_YEARS[scope]:
        raise Invalid('手帐年度不一致。')
    with bank.transaction(db):
        row=db.execute('SELECT revision,document FROM cafe_account_books WHERE account=? AND scope=?',(owner,scope)).fetchone()
        revision=row['revision'] if row else 0
        if expected!=revision and (not row or document!=row['document']):
            return {'status':'book_conflict','bookRevision':revision,'document':json.loads(row['document']) if row else None}
        if not row or document!=row['document']:
            revision+=1
            db.execute("""INSERT INTO cafe_account_books VALUES(?,?,?,?) ON CONFLICT(account,scope)
                DO UPDATE SET revision=excluded.revision,document=excluded.document""",(owner,scope,revision,document))
        result=hb.write_snapshot(db,learner,scope,snapshot,None,now)
    return {**result,'bookRevision':revision}
