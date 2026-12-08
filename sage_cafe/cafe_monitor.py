"""Operator-only telemetry. Store counts, rates and controlled diagnostics, never request contents."""
from contextlib import closing
from datetime import datetime, time as midnight, timedelta, timezone
from http.client import HTTPException
import logging
from pathlib import Path
import re
import sqlite3
from socket import gaierror
from ssl import SSLError
import time
from urllib.error import HTTPError, URLError
from zoneinfo import ZoneInfo

from .cafe_accounts import BOOK_YEARS
from .cafe_db import connection
from .cafe_editorial import EditorialError

TOKYO = ZoneInfo('Asia/Tokyo')
BEIJING = ZoneInfo('Asia/Shanghai')
PRICE_URL = 'https://api-docs.deepseek.com/zh-cn/quick_start/pricing/'
TARIFF = 'flash-cny-2026-12-07'
UNITS_PER_YUAN = 100_000_000
# State Council holiday schedules, inclusive MMDD ranges. A working weekend is still off-peak.
HOLIDAYS = {
    2026: ((101,103),(215,223),(404,406),(501,505),(619,621),(925,927),(1001,1007)),
    2027: ((101,103),(205,213),(403,405),(501,505),(609,609),(915,915),(1001,1007)),
}
FLASH_MODELS = {'deepseek-flash','deepseek-v4-flash','deepseek-v4.1-flash-1017'}
PURPOSES = {'question':'现场出题','stock':'夜间补题','note':'便笺与问候','admissions':'学校公告','exam_news':'考试公告'}
STAGES = {'write':'命题','blind_review':'盲审','integrity':'材料核查','localize':'解析翻译','compose':'写便笺','extract':'提取公告'}
SOURCES = {'model':'DeepSeek','web':'网页服务','jobs':'定时任务','sources':'公告采集','exams':'考试日程'}
OPERATIONS = {**PURPOSES, **STAGES, 'news':'公告核对','exams':'考试日程','planner':'任务排程',
              'account':'账户','home':'首页','practice':'练习与手帐','monitor':'运营后台','reviews':'变更复核','request':'网页请求',
              'eju-jp':'日本 EJU','jlpt-jp':'日本 JLPT','toefl-jp':'日本托福','toefl-cn':'中国大陆托福','cache':'写入日程缓存'}
LEVELS = {'warning':'警告','error':'错误'}
REASONS = {'ok':'完成','network':'连接中断','timeout':'连接超时','invalid':'返回的数据未通过校验',
           'incomplete':'模型输出被截断','db_busy':'数据库忙','database':'数据库读写失败','storage':'文件读写失败',
           'retry':'任务等待重试','credentials':'模型凭据待检查','unexpected':'服务内部异常','unavailable':'本轮未能生成题目',
           'format':'模型返回的格式无法读取','balance':'模型账户余额不足','limits':'模型调用受到限流',
           'upstream':'上游服务返回错误','http':'上游拒绝请求','denied':'来源拒绝访问',
           'rate_limited':'来源限制访问频率','not_found':'来源页面未找到'}
ACTIVITY = ('visit','signup','session','edit','answer','review')
PAGE_SIZE = 20


def setup(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS ops_meta(id INTEGER PRIMARY KEY CHECK(id=1), started INTEGER NOT NULL, pruned TEXT);
        INSERT OR IGNORE INTO ops_meta(id,started) VALUES(1,CAST(strftime('%s','now') AS INTEGER));
        CREATE TABLE IF NOT EXISTS ops_readers(
            account TEXT PRIMARY KEY REFERENCES cafe_accounts(id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS ops_activity(
            day TEXT NOT NULL, account TEXT NOT NULL REFERENCES cafe_accounts(id) ON DELETE CASCADE,
            action TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY(day,account,action));
        CREATE TABLE IF NOT EXISTS ops_calls(
            id INTEGER PRIMARY KEY, at INTEGER NOT NULL, purpose TEXT NOT NULL, stage TEXT NOT NULL,
            outcome TEXT NOT NULL, http INTEGER, input_tokens INTEGER, cached INTEGER, output_tokens INTEGER,
            tariff TEXT, band TEXT, cost_units INTEGER);
        CREATE INDEX IF NOT EXISTS ops_calls_time ON ops_calls(at);
        CREATE TABLE IF NOT EXISTS ops_errors(
            id INTEGER PRIMARY KEY, at INTEGER NOT NULL, level TEXT NOT NULL, source TEXT NOT NULL,
            operation TEXT NOT NULL, reason TEXT NOT NULL, http INTEGER, retry_at INTEGER, attempt INTEGER, host TEXT, location TEXT);
        CREATE INDEX IF NOT EXISTS ops_errors_time ON ops_errors(at,id);
        CREATE INDEX IF NOT EXISTS ops_exposure_shown ON exposures(shown);
        CREATE INDEX IF NOT EXISTS ops_approved_created ON items(created) WHERE state='approved';
    """)
    if 'location' not in {row[1] for row in db.execute('PRAGMA table_info(ops_errors)')}:
        db.execute('ALTER TABLE ops_errors ADD COLUMN location TEXT')
    # Observe committed changes at the same boundary as the business record. Replayed answers,
    # sync polling and initial empty notebooks cause no activity updates.
    account = "substr(NEW.learner,9,32)"
    personal = ' OR '.join("NEW.learner='account:'||a.id||':"+scope+"'" for scope in BOOK_YEARS)
    rules = (
        ('signup','AFTER INSERT ON cafe_accounts','1','NEW.id','1'),
        ('session','AFTER INSERT ON cafe_sessions','1','NEW.account','1'),
        ('edit','AFTER UPDATE OF document ON cafe_account_books','OLD.document!=NEW.document','NEW.account','1'),
        ('answer','AFTER UPDATE OF choice ON exposures','OLD.choice IS NULL AND NEW.choice IS NOT NULL',account,personal),
        ('review','AFTER INSERT ON practice_reviews','1',account,personal),
    )
    for action, event, condition, owner, scope in rules:
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS ops_track_{action} {event} WHEN {condition}
            BEGIN INSERT INTO ops_activity(day,account,action,n)
            SELECT date('now','+9 hours'),a.id,'{action}',1 FROM cafe_accounts a WHERE a.id={owner} AND ({scope})
            ON CONFLICT(day,account,action) DO UPDATE SET n=n+1; END""")
    prune(db)


def prune(db, now=None):
    now = time.time() if now is None else now
    day = datetime.fromtimestamp(now,TOKYO).date()
    if db.execute('SELECT pruned FROM ops_meta WHERE id=1').fetchone()[0] == day.isoformat():
        return
    oldest = day - timedelta(days=89)
    threshold = int(datetime.combine(oldest,midnight.min,TOKYO).timestamp())
    with db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('DELETE FROM ops_calls WHERE at<?',(threshold,))
        db.execute('DELETE FROM ops_errors WHERE at<?',(threshold,))
        db.execute('DELETE FROM ops_activity WHERE day<?',(oldest.isoformat(),))
        db.execute('UPDATE ops_meta SET pruned=? WHERE id=1',(day.isoformat(),))


def reader(db, user):
    return bool(user and db.execute('SELECT 1 FROM ops_readers WHERE account=?',(user['id'],)).fetchone())


def access(db, login, grant):
    row = db.execute('SELECT id FROM cafe_accounts WHERE login=?',(login,)).fetchone()
    if row is None:
        raise ValueError('找不到这个已注册账户。')
    if grant:
        db.execute('INSERT OR IGNORE INTO ops_readers VALUES(?)',(row[0],))
    else:
        db.execute('DELETE FROM ops_readers WHERE account=?',(row[0],))


def visit(db, account):
    try:
        if not db.execute("SELECT 1 FROM ops_activity WHERE day=date('now','+9 hours') AND account=? AND action='visit'",(account,)).fetchone():
            db.execute("INSERT OR IGNORE INTO ops_activity VALUES(date('now','+9 hours'),?,'visit',1)",(account,))
    except sqlite3.Error:
        logging.warning('Café visit metrics unavailable')


def price_band(at):
    local = datetime.fromtimestamp(at,BEIJING)
    if local.weekday() >= 5 or not (9 <= local.hour < 12 or 14 <= local.hour < 18):
        return 'off_peak'
    holidays = HOLIDAYS.get(local.year)
    if holidays is None:
        return None
    mmdd = local.month*100 + local.day
    return 'off_peak' if any(start <= mmdd <= end for start,end in holidays) else 'peak'


def token_counts(usage):
    if not isinstance(usage,dict):
        return None,None,None

    def count(value):
        return value if type(value) is int and 0 <= value <= 1_000_000_000 else None

    total = count(usage.get('input_tokens',usage.get('prompt_tokens')))
    output = count(usage.get('output_tokens',usage.get('completion_tokens')))
    detail = usage.get('input_tokens_details') or usage.get('prompt_tokens_details') or {}
    hit = count(usage.get('prompt_cache_hit_tokens',detail.get('cached_tokens') if isinstance(detail,dict) else None))
    miss = count(usage.get('prompt_cache_miss_tokens'))
    if total is None and hit is not None and miss is not None:
        total = hit + miss
    if hit is None and total is not None and miss is not None:
        hit = total - miss
    if total == 0 and hit is None:
        hit = 0
    if hit is not None and (total is None or not 0 <= hit <= total or miss is not None and hit+miss != total):
        hit = None
    return total,hit,output


def http_reason(status):
    if status in (401,403): return 'credentials'
    if status == 402: return 'balance'
    if status == 429: return 'limits'
    if status and status >= 500: return 'upstream'
    return 'http'


def diagnostic(exc):
    if isinstance(exc,EditorialError):
        return (http_reason(exc.status),exc.status) if exc.status else (exc.reason,None)
    if isinstance(exc,HTTPError):
        label={401:'denied',403:'denied',404:'not_found',429:'rate_limited'}.get(exc.code)
        return label or ('upstream' if exc.code>=500 else 'http'),exc.code
    if isinstance(exc,TimeoutError) or isinstance(getattr(exc,'reason',None),TimeoutError):
        return 'timeout',None
    if isinstance(exc,(ConnectionError,URLError,HTTPException,gaierror,SSLError)):
        return 'network',None
    if isinstance(exc,sqlite3.Error):
        return ('db_busy' if getattr(exc,'sqlite_errorname','') in ('SQLITE_BUSY','SQLITE_LOCKED') else 'database'),None
    if isinstance(exc,OSError): return 'storage',None
    if isinstance(exc,(ValueError,KeyError,TypeError)): return 'invalid',None
    return 'unexpected',None


def location(exc):
    """Identify the deepest application frame without paths, locals, messages or source text."""
    root = Path(__file__).resolve().parents[1]
    frame = exc.__traceback__
    where = None
    while frame:
        path = Path(frame.tb_frame.f_code.co_filename)
        if path.parent in (root,root/'sage_cafe',root/'admissions',root/'practice_engine') and re.fullmatch(r'[a-z_][a-z0-9_]*\.py',path.name):
            where = f'{path.relative_to(root)}:{frame.tb_lineno}'
        frame = frame.tb_next
    return where


def error(db, source, operation, reason, *, level='error', http=None, retry_at=None, attempt=None, at=None, host=None, exc=None):
    # All prose comes from the operator UI's dictionaries. Never persist exception messages or URLs.
    host = host if isinstance(host,str) and re.fullmatch(r'[a-z0-9.-]{1,253}',host) else None
    db.execute('INSERT INTO ops_errors(at,level,source,operation,reason,http,retry_at,attempt,host,location) VALUES(?,?,?,?,?,?,?,?,?,?)',
               (int(time.time() if at is None else at),level if level in LEVELS else 'error',source if source in SOURCES else 'web',
                operation if operation in OPERATIONS else 'request',reason if reason in REASONS else 'unexpected',
                http if type(http) is int and 100 <= http <= 599 else None,
                int(retry_at) if retry_at is not None else None,attempt,host,location(exc) if exc else None))


def safe_write(database, write):
    try:
        with closing(connection(database)) as db:
            write(db)
    except sqlite3.Error:
        logging.warning('Café monitoring storage unavailable')


def observe(database, purpose):
    """Return a thread-safe per-request callback shared by the writer and both reviewers."""
    def record(*, stage, model, at, usage, outcome, status):
        if status is not None and status != 200:
            outcome = http_reason(status)
        total,hit,output = token_counts(usage)
        band = price_band(at) if isinstance(model,str) and model.lower() in FLASH_MODELS else None
        cost = None
        if band and None not in (total,hit,output):
            # Hundred-millionths of CNY per token. Keep the priced snapshot on every call.
            cost = (2*hit + 100*(total-hit) + 400*output) * (2 if band == 'peak' else 1)
        def save(db):
            with db:
                db.execute('BEGIN')
                db.execute("""INSERT INTO ops_calls(at,purpose,stage,outcome,http,input_tokens,cached,output_tokens,tariff,band,cost_units)
                           VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(int(at),purpose,stage,outcome,status,total,hit,output,TARIFF if band else None,band,cost))
                if outcome != 'ok':
                    error(db,'model',stage,outcome,http=status,at=at)
        safe_write(database,save)
    return record if database else None


def report(db, days=7, *, source='', level='', page=1, now=None):
    now = int(time.time() if now is None else now)
    today = datetime.fromtimestamp(now,TOKYO).date()
    days = days if days in (1,7,30) else 7
    first = today - timedelta(days=days-1)
    since = int(datetime.combine(first,midnight.min,TOKYO).timestamp())
    started = db.execute('SELECT started FROM ops_meta WHERE id=1').fetchone()[0]
    data_from = max(since,started)
    ledger = """COUNT(*) calls, COUNT(cost_units) priced, COALESCE(SUM(cost_units),0) cost_units,
        COALESCE(SUM(input_tokens),0) input_tokens, COALESCE(SUM(cached),0) cached,
        COALESCE(SUM(output_tokens),0) output_tokens, COALESCE(SUM(outcome!='ok'),0) failed"""
    parameters = (data_from,now)
    ai = dict(db.execute(f'SELECT {ledger} FROM ops_calls WHERE at BETWEEN ? AND ?',parameters).fetchone())
    ai['groups'] = [dict(r) for r in db.execute(f"""SELECT purpose,{ledger} FROM ops_calls WHERE at BETWEEN ? AND ?
                         GROUP BY purpose ORDER BY cost_units DESC,calls DESC,purpose""",parameters)]
    instants = tuple(datetime.fromtimestamp(t,timezone.utc).isoformat(timespec='microseconds') for t in (data_from,now+1))
    ai['new_questions'] = db.execute("""SELECT COUNT(*) FROM items WHERE source LIKE 'DeepSeek/live/%' AND state='approved'
                             AND created>=? AND created<?""",
                      instants).fetchone()[0]
    ai['served'] = dict(db.execute("""SELECT r.source,COUNT(*) FROM cafe_reserve_items r JOIN exposures e
                          ON r.learner=e.learner AND r.item_id=e.item_id
                          WHERE e.shown>=? AND e.shown<? GROUP BY r.source""",instants))
    day_range = (first.isoformat(),today.isoformat())
    daily = {(first+timedelta(days=i)).isoformat():{'active':0,**dict.fromkeys(ACTIVITY,0)} for i in range(days)}
    totals = dict.fromkeys(ACTIVITY,0)
    for row in db.execute('SELECT day,action,sum(n) n FROM ops_activity WHERE day BETWEEN ? AND ? GROUP BY day,action',day_range):
        daily[row['day']][row['action']] = row['n']
        totals[row['action']] += row['n']
    for day,active in db.execute('SELECT day,count(DISTINCT account) FROM ops_activity WHERE day BETWEEN ? AND ? GROUP BY day',day_range):
        daily[day]['active'] = active
    totals['active'] = db.execute('SELECT count(DISTINCT account) FROM ops_activity WHERE day BETWEEN ? AND ?',day_range).fetchone()[0]
    totals['accounts'] = db.execute('SELECT count(*) FROM cafe_accounts').fetchone()[0]
    totals['daily'] = [{'day':day,**row} for day,row in daily.items()]
    filters = ['at BETWEEN ? AND ?']
    args = list(parameters)
    for column,value,allowed in (('source',source,SOURCES),('level',level,LEVELS)):
        if value in allowed:
            filters.append(column+'=?')
            args.append(value)
    where = ' AND '.join(filters)
    overall = db.execute('SELECT count(*) FROM ops_errors WHERE at BETWEEN ? AND ?',parameters).fetchone()[0]
    total = db.execute('SELECT count(*) FROM ops_errors WHERE '+where,args).fetchone()[0] if len(filters)>1 else overall
    pages = max(1,(total+PAGE_SIZE-1)//PAGE_SIZE)
    page = min(pages,max(page,1))
    errors = [dict(r) for r in db.execute('SELECT at,level,source,operation,reason,http,retry_at,attempt,host,location FROM ops_errors WHERE '
               +where+' ORDER BY at DESC,id DESC LIMIT ? OFFSET ?',(*args,PAGE_SIZE,(page-1)*PAGE_SIZE))]
    retrying = db.execute("SELECT count(*) FROM cafe_jobs WHERE state='retry'").fetchone()[0]
    return {'days':days,'as_of':now,'started':started,'activity':totals,'ai':ai,
            'errors':{'overall':overall,'total':total,'page':page,'pages':pages,'rows':errors,'retrying':retrying}}
