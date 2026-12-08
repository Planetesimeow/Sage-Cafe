"""Monitor the approved public university and exam sources shared by all handbooks."""
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO
import ipaddress
import json
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import unicodedata
import zlib
from urllib.error import HTTPError
from urllib.parse import urldefrag, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener
from uuid import uuid4

TOKYO = timezone(timedelta(hours=9))
EXAMS = {'eju-jp', 'jlpt-jp', 'toefl-jp', 'toefl-cn'}
MAX_BYTES = 7 * 1024 * 1024
LIMIT_SEEDS, LIMIT_CHILDREN = 6, 8
NOTICE = re.compile(
    r'外国人|留学生|入学者選抜|募集要項|出願|入試情報|予告|変更|更新|試験|考试|报名|考位|TOEFL|JLPT|EJU|admission|application|registration|announcement|test date',
    re.I,
)
SENSITIVE = re.compile(
    r'募集(?:の)?停止|廃止|中止|取り消|撤回|資格.{0,14}(?:変更|改定|限定)|締切.{0,12}(?:変更|延長|繰り上げ)|日程.{0,8}(?:変更|訂正)|停招|取消招生|资格收紧|资格变更|截止.{0,6}(?:调整|更改|延期|提前)|cancelled|withdrawn|deadline.{0,12}(?:extend|chang)',
    re.I,
)
TENTATIVE = re.compile(r'予定|予告|見込|調整中|未定|暫定|暂定|预计|拟定|変更の可能性|tentative|provisional|to be confirmed', re.I)
INTAKE = re.compile(r'2028\s*(?:年|年度|入学)|令和\s*(?:10|十)\s*年|(?:April|spring)\s*2028|2028\s*spring', re.I)
FOREIGN = re.compile(r'外国人|外国学校|留学生|外国籍|国際学生|international student|foreign student', re.I)
ALL_UNITS = re.compile(r'全(?:ての|学部共通|学部|学科)|各学部共通|学部共通|all undergraduate (?:programs|faculties)', re.I)
WRONG_INTAKE = re.compile(r'大学院|編入|学部編入|秋季入学|(?:9|10)月入学|修士|博士|postgraduate|graduate school|autumn entry', re.I)
DATE_TOKEN = re.compile(
    r'(?:(20\d{2})\s*(?:[年./-])\s*|令和\s*(\d{1,2})\s*年\s*)(\d{1,2})\s*(?:[月./-])\s*(\d{1,2})\s*日?'
)
CLOCK = re.compile(r'(?<!\d)([01]?\d|2[0-3])\s*(?::\s*([0-5]\d)|時(?:\s*([0-5]?\d)\s*分)?)(?!\d)')
EVENT_WORDS = {
    'application_open': r'(?:出願|申込|受付|报名).{0,14}(?:開始|受付開始|開放|开放|开始)|applications? open',
    'application_close': r'(?:出願|受付|申込|报名|申请).{0,18}(?:締切|期限|必着|消印|截止|終了)|(?:締切|deadline)',
    'interview': r'面接|面试|interview',
    'results': r'合格発表|結果発表|成绩公布|录取结果|results? (?:announcement|release)',
    'enrollment': r'入学手続|入学手续|enroll?ment',
    'exam': r'試験日|試験実施日|考试日|test date|examination date',
}
REVIEW_ONLY = {'change', 'eligibility', 'stop', 'conflict'}
DATE_KINDS = {'deadline', 'schedule'}


def _stamp(now):
    if isinstance(now, str):
        now = datetime.fromisoformat(now)
    if not isinstance(now, datetime):
        raise ValueError('expected an aware schedule time')
    return (now.replace(tzinfo=TOKYO) if now.tzinfo is None else now.astimezone(TOKYO)).isoformat(
        timespec='seconds'
    )


def _text(value, limit=0):
    if not isinstance(value, str):
        return ''
    value = unicodedata.normalize('NFKC', value).strip()
    return value[:limit] if limit else value


def _flat(value):
    return re.sub(r'\s+', '', _text(value)).casefold()


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def _id(*tokens):
    return sha256(_json(tokens).encode()).hexdigest()


def _rows(db, query, args=()):
    cursor = db.execute(query, args)
    fields = [col[0] for col in cursor.description]
    return [dict(zip(fields, row)) for row in cursor]


@contextmanager
def _atomic(db):
    db.execute('SAVEPOINT sage_weekly_write')
    try:
        yield
    except BaseException:
        db.execute('ROLLBACK TO sage_weekly_write')
        raise
    finally:
        db.execute('RELEASE sage_weekly_write')


def setup(db):
    db.execute(
        """CREATE TABLE IF NOT EXISTS weekly_documents (
        scope TEXT NOT NULL, url TEXT NOT NULL, digest TEXT, body TEXT, checked TEXT, succeeded TEXT,
        failures INTEGER NOT NULL DEFAULT 0, retry_at TEXT, problem TEXT, lease TEXT, lease_until TEXT,
        PRIMARY KEY(scope,url))"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS weekly_links (
        scope TEXT NOT NULL, parent TEXT NOT NULL, url TEXT NOT NULL, title TEXT, listed TEXT, fresh INTEGER NOT NULL,
        PRIMARY KEY(scope,parent,url))"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS weekly_news (
        id TEXT PRIMARY KEY, scope TEXT NOT NULL, url TEXT NOT NULL, title TEXT NOT NULL, summary TEXT NOT NULL,
        quote TEXT NOT NULL, scope_quotes TEXT NOT NULL, kind TEXT NOT NULL, program_ids TEXT NOT NULL,
        all_programs INTEGER NOT NULL, route TEXT, round TEXT, event_key TEXT, event_id TEXT,
        date TEXT, time TEXT, zone TEXT, published TEXT NOT NULL, noticed TEXT NOT NULL, state TEXT NOT NULL,
        reason TEXT, decision_at TEXT, replaces TEXT, eligible_event INTEGER NOT NULL, intake TEXT)"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS weekly_versions (
        scope TEXT NOT NULL, url TEXT NOT NULL, digest TEXT NOT NULL, seen TEXT NOT NULL, body_zlib BLOB NOT NULL,
        PRIMARY KEY(scope,url,digest))"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS weekly_origins (
        news_id TEXT PRIMARY KEY REFERENCES weekly_news(id),scope TEXT NOT NULL,url TEXT NOT NULL,digest TEXT NOT NULL)"""
    )
    db.execute('CREATE INDEX IF NOT EXISTS weekly_scope_state ON weekly_news(scope,state,noticed)')
    db.execute('CREATE INDEX IF NOT EXISTS weekly_event ON weekly_news(event_id,state)')
    db.execute('CREATE INDEX IF NOT EXISTS weekly_replaces ON weekly_news(replaces,state)')


def _url(value, base=None):
    if base:
        value = urljoin(base, value)
    try:
        value = urldefrag(value)[0]
        p = urlsplit(value)
        host = p.hostname or ''
        secure = p.scheme == 'https' and p.port in (None, 443)
        legacy_campus = p.scheme == 'http' and host == 'www.fwu.ac.jp' and p.port in (None, 80)
        if (
            not (secure or legacy_campus)
            or p.username is not None
            or p.password is not None
            or not re.fullmatch(r'[a-z0-9.-]+', host)
            or '..' in host
            or '.' not in host
            or host.endswith(('.localhost', '.local', '.internal'))
            or len(value) > 1800
            or re.search(r'[\x00-\x20\\]', value)
        ):
            return None
        try:
            ipaddress.ip_address(host)
        except ValueError:
            return value
    except (TypeError, ValueError):
        pass
    return None


def _permitted(url, hosts):
    valid = _url(url)
    if not valid:
        return False
    host = urlsplit(valid).hostname
    if host in hosts:
        return True
    # Institutions' own campus subdomains are appropriate evidence. Shared publishers
    # and government services must be on the particular host named in the source list.
    return any(
        root.endswith('.ac.jp')
        and (host == root.removeprefix('www.') or host.endswith('.' + root.removeprefix('www.')))
        for root in hosts
    )


def _network(hosts):
    class OfficialRedirect(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if not _permitted(newurl, hosts):
                raise ValueError('redirect outside the official source')
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    opener = build_opener(OfficialRedirect())

    def fetch(url):
        if not _permitted(url, hosts):
            raise ValueError('source is outside the approved hosts')
        with opener.open(url, timeout=12) as response:
            body = response.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES or not body:
                raise ValueError('empty or oversized source')
            return body

    return fetch


def _dates(text):
    found = set()
    for match in DATE_TOKEN.finditer(_text(text)):
        year, era, month, day = match.groups()
        try:
            found.add(date(int(year) if year else 2018 + int(era), int(month), int(day)).isoformat())
        except ValueError:
            continue
    return found


def _single_date(text):
    found = _dates(text)
    return next(iter(found)) if len(found) == 1 else None


def _publication(value):
    value = _text(value, 64)
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is not None:
            return parsed.astimezone(TOKYO).isoformat(timespec='seconds')
    except ValueError:
        pass
    return _single_date(value[:10]) or _single_date(value)


class _Page(HTMLParser):
    breaks = {'p', 'li', 'tr', 'dd', 'dt', 'h1', 'h2', 'h3', 'h4', 'section', 'div', 'br', 'td', 'th', 'article'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = []
        self.parts = []
        self.title = []
        self.in_title = False
        self.groups = []
        self.anchors = []
        self.anchor = None
        self.published = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ('script', 'style', 'nav', 'footer', 'template', 'noscript', 'svg'):
            self.hidden.append(tag)
        if self.hidden:
            return
        if tag == 'title':
            self.in_title = True
        if tag == 'meta' and (a.get('property') or a.get('name') or a.get('itemprop') or '').lower() in (
            'article:published_time',
            'datepublished',
            'dc.date.issued',
            'publication_date',
            'datepublishedtime',
        ):
            self.published = _publication(a.get('content')) or self.published
        if tag == 'time' and a.get('itemprop', '').lower() == 'datepublished':
            self.published = _publication(a.get('datetime')) or self.published
        if tag in self.breaks:
            self.parts.append('\n')
        if tag in ('li', 'tr', 'p', 'dd', 'article'):
            self.groups.append((tag, []))
        if tag == 'a' and isinstance(a.get('href'), str):
            self.anchor = {'url': a['href'], 'text': [], 'group': self.groups[-1][1] if self.groups else []}
            self.anchors.append(self.anchor)

    def handle_endtag(self, tag):
        if self.hidden:
            if self.hidden[-1] == tag:
                self.hidden.pop()
            return
        if tag == 'title':
            self.in_title = False
        if tag == 'a':
            self.anchor = None
        if tag in self.breaks:
            self.parts.append('\n')
        if self.groups and self.groups[-1][0] == tag:
            self.groups.pop()

    def handle_data(self, text):
        if self.hidden:
            return
        if self.in_title:
            self.title.append(text)
        self.parts.append(text)
        if self.groups:
            self.groups[-1][1].append(text)
        if self.anchor:
            self.anchor['text'].append(text)

    def result(self, url, hosts):
        raw = ''.join(self.parts)
        lines = [re.sub(r'[^\S\n]+', ' ', s).strip() for s in raw.splitlines()]
        body = '\n'.join(s for s in lines if s)
        if len(body) < 20 or re.search(
            r'Just a moment\.\.\.|checking your browser|Access Denied|アクセスが拒否|Access to this page has been denied',
            body[:220],
            re.I,
        ):
            raise ValueError('official page is unreadable')
        if not self.published:
            mt = re.search(r'(?:掲載日|公開日|投稿日|发布日期|发布时间|published(?: on)?)\s*[:：]?\s*([^\n]{7,30})', body, re.I)
            if mt:
                self.published = _single_date(mt[1])
        items = {}
        for anchor in self.anchors:
            target = _url(anchor['url'], url)
            label = ' '.join(''.join(anchor['text']).split())
            context = ' '.join(''.join(anchor['group']).split())[:400]
            if (
                not target
                or not _permitted(target, hosts)
                or target == url
                or not label
                or not NOTICE.search(label + ' ' + context)
            ):
                continue
            path = urlsplit(target).path.lower()
            if re.search(r'\.(?:jpg|jpeg|png|gif|svg|mp[34]|zip|docx?|xlsx?|csv|css|js|xml)$', path) or re.search(
                r'/(?:login|search|cart)(?:/|$)', path
            ):
                continue
            if urlsplit(target).hostname in {'www.sina.cn', 'sina.cn'} and not re.fullmatch(
                r'/news/detail/\d+\.html', path
            ):
                continue
            listed = _single_date(context) or _single_date(label)
            items[target] = (label, listed)
        return body, items, self.published


def _pdf(raw):
    try:
        from pypdf import PdfReader
    except ImportError:
        binary = shutil.which('pdftotext')
        if not binary:
            bundled = (
                Path.home()
                / '.cache/codex-runtimes/codex-primary-runtime/dependencies/native/poppler/poppler/bin/pdftotext'
            )
            binary = str(bundled) if bundled.is_file() else None
        if not binary:
            raise ValueError('PDF text extraction unavailable')
        proc = subprocess.run(
            [binary, '-f', '1', '-l', '120', '-layout', '-enc', 'UTF-8', '-', '-'],
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=24,
            check=True,
        )
        body = proc.stdout.decode('utf-8')
    else:
        reader = PdfReader(BytesIO(raw))
        body = '\n'.join(page.extract_text() or '' for page in reader.pages[:120])
    if len(body.strip()) < 30:
        raise ValueError('PDF has no readable text layer')
    return body


def _sina(raw, url):
    # These pages include replies and other accounts' recommendations. Only
    # the verified testing agency's own text can serve as exam evidence.
    from . import exam_sources_cn as china

    root = china._Page(raw).root
    if url == china.FEED:
        links = {}
        lines = []
        for post in root.select('a', 'post-link'):
            if china._first_text(post, 'uname') != china.ACCOUNT:
                continue
            target = china._official_url(url, post.attrs.get('href'), 'post')
            words = next((node.text().strip() for node in post.select(cls='post-text')), '')
            if not target or not NOTICE.search(words):
                continue
            timing = next((node.text().strip() for node in post.select(cls='time')), '')
            listed = _single_date(timing)
            links[target] = (words[:200], listed)
            lines.append(words)
        if not lines:
            raise ValueError('verified official feed unavailable')
        return '\n'.join(lines), links, None
    if china._first_text(root, 'username') != china.ACCOUNT or '微博认证:托福考试官方微博' not in china._first_text(
        root, 'user-meta'
    ):
        raise ValueError('official exam account could not be verified')
    article = next(root.select('article', 'article-content'), None)
    if not article or not article.closed:
        raise ValueError('official exam notice is incomplete')
    meta = china._first_text(root, 'user-meta')
    matched = re.match(r'(\d{2})-(\d{2})-(\d{2})', meta)
    listed = _single_date('20' + matched[0]) if matched else None
    return article.text().strip(), {}, listed


def _document(raw, url, hosts):
    if isinstance(raw, str):
        raw = raw.encode('utf-8')
    if not isinstance(raw, bytes) or len(raw) > MAX_BYTES or not raw:
        raise ValueError('invalid document')
    if urlsplit(url).hostname == 'www.sina.cn':
        return _sina(raw, url)
    if raw.startswith(b'%PDF-'):
        return _pdf(raw), {}, None
    if b'<' not in raw[:1000]:
        raise ValueError('unrecognized official document')
    for codec in ('utf-8-sig', 'cp932', 'gb18030'):
        try:
            html = raw.decode(codec)
            break
        except UnicodeError:
            continue
    else:
        raise ValueError('unrecognized source encoding')
    page = _Page()
    page.feed(html)
    page.close()
    return page.result(url, hosts)


def _table(db, name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def _first_check(db, scope, when):
    if scope in EXAMS and _table(db,'cafe_exam_baseline'):
        row=db.execute('SELECT checked FROM cafe_exam_baseline WHERE scope=?',(scope,)).fetchone()
        if row:return row[0]
    if _table(db, 'intake_scopes'):
        row = db.execute(
            'SELECT checked_at FROM intake_scopes WHERE entry_year=2028 AND scope_id=?',
            ('jasso-eju-2027' if scope == 'eju-jp' else scope,),
        ).fetchone()
        if row and row[0]:
            return _publication(str(row[0])) or str(row[0])[:10]
    # First encounter of an exam archive is a baseline. Dated releases within
    # this week's inspection window may still be useful on the first run.
    return (datetime.fromisoformat(when).date() - timedelta(days=7)).isoformat()


def _programs(db, scope):
    if not _table(db, 'intake_programs'):
        return {}
    return {
        r[0]: tuple(filter(None, r[1:]))
        for r in db.execute(
            'SELECT program_id,faculty_ja,department_ja,major_ja FROM intake_programs WHERE entry_year=2028 AND scope_id=?',
            (scope,),
        )
    }


def _claim(db, scope, url, when, force):
    until = (datetime.fromisoformat(when) + timedelta(minutes=15)).isoformat(timespec='seconds')
    token = uuid4().hex
    with _atomic(db):
        db.execute('INSERT OR IGNORE INTO weekly_documents(scope,url) VALUES(?,?)', (scope, url))
        previous = _rows(db, 'SELECT * FROM weekly_documents WHERE scope=? AND url=?', (scope, url))[0]
        if previous['lease_until'] and previous['lease_until'] > when:
            return None
        if previous['retry_at'] and previous['retry_at'] > when and not force:
            return None
        db.execute(
            'UPDATE weekly_documents SET checked=?,lease=?,lease_until=? WHERE scope=? AND url=?',
            (when, token, until, scope, url),
        )
    return previous, token


def _fail(db, scope, url, token, previous, when, error):
    count = previous['failures'] + 1
    seconds = (3600, 21600, 86400)[min(2, count - 1)]
    model_delay = getattr(error, 'delay', None)
    if isinstance(model_delay, (int, float)):
        seconds = max(seconds, min(model_delay, 7 * 86400))
    if isinstance(error, HTTPError) and error.headers:
        retry = error.headers.get('Retry-After', '')
        if retry.isdigit():
            seconds = max(seconds, min(int(retry), 7 * 86400))
    later = (datetime.fromisoformat(when) + timedelta(seconds=seconds)).isoformat(timespec='seconds')
    with _atomic(db):
        updated = db.execute(
            'UPDATE weekly_documents SET failures=?,retry_at=?,problem=?,lease=NULL,lease_until=NULL WHERE scope=? AND url=? AND lease=?',
            (count, later, type(error).__name__, scope, url, token),
        )
    return (later,count) if updated.rowcount else None


def _snippet(text, previous, limit=30000):
    if len(text) <= limit:
        return text
    old = set(previous.splitlines()) if previous else set()
    parts = text.splitlines()
    selected = {i for i, line in enumerate(parts[:38])}
    hits = [i for i, line in enumerate(parts) if line not in old and (NOTICE.search(line) or INTAKE.search(line))]
    for i in hits:
        selected.update(range(max(0, i - 2), min(len(parts), i + 4)))
    return '\n'.join(parts[i] for i in sorted(selected))[:limit]


def _slot(row):
    if row.get('kind') not in DATE_KINDS | {'change', 'conflict', 'stop'}:
        return ''
    requested = _text(row.get('event_key'), 80)
    quote = _text(row.get('quote'))
    if requested in EVENT_WORDS and re.search(EVENT_WORDS[requested], quote, re.I):
        return requested
    hits = [k for k, v in EVENT_WORDS.items() if re.search(v, quote, re.I)]
    return hits[0] if len(hits) == 1 else ''


def _candidate(scope, url, body, old, raw, when, published, programs):
    if not isinstance(raw, dict):
        raise ValueError('invalid candidate')
    quote = _text(raw.get('quote'), 900)
    kind = raw.get('kind')
    if kind not in DATE_KINDS | REVIEW_ONLY | {'news'}:
        raise ValueError('unrecognized model output')
    title, summary = _text(raw.get('title'), 135), _text(raw.get('summary'), 650)
    scopes = raw.get('scope_quotes') or [raw.get('scope_quote')]
    if not isinstance(scopes, list):
        scopes = []
    scopes = [_text(s, 500) for s in scopes[:4] if _text(s, 500)]
    if not title or not summary or len(_flat(quote)) < 8 or _flat(quote) not in _flat(body):
        raise ValueError('model quotation could not be located in the official edition')
    if any(_flat(s) not in _flat(body) for s in scopes):
        raise ValueError('model scope quotation could not be located in the official edition')
    if old and all(_flat(s) in _flat(old) for s in [quote, *scopes]):
        return None
    evidence = ' '.join([quote, *scopes])
    if scope == 'jlpt-jp':
        levels = set(re.findall(r'(?<![A-Z0-9])N[1-5](?![0-9])', evidence, re.I))
        if levels and 'N1' not in {level.upper() for level in levels}:
            return None
    # A model calling an exact deadline or eligibility threshold “news” must
    # not bypass the checks that apply to those facts.
    if kind == 'news' and scope not in EXAMS:
        if _dates(quote) and any(re.search(expr, quote, re.I) for expr in EVENT_WORDS.values()):
            kind = 'deadline'
            raw = {**raw, 'kind': kind}
        elif re.search(r'出願資格|受験資格|応募資格|(?:EJU|TOEFL|JLPT|日本語能力).{0,32}(?:以上|必須|のみ認め)', quote, re.I):
            kind = 'eligibility'
    ids = raw.get('program_ids', [])
    if not isinstance(ids, list) or any(not isinstance(pid, str) for pid in ids):
        ids = []
    ids = sorted(set(ids))
    allprograms = (
        raw.get('all_programs') is True
        and bool(ALL_UNITS.search(evidence))
        and not re.search(r'除く|除き|例外|を除外|対象外|ただし|一部学部|except|excluding', evidence, re.I)
    )
    route = _text(raw.get('route'), 180)
    round_ = _text(raw.get('round'), 100)
    intake = _text(raw.get('intake'), 16)
    reason = ''
    if scope not in EXAMS:
        if not INTAKE.search(evidence) or not FOREIGN.search(evidence) or WRONG_INTAKE.search(evidence):
            reason = '入学季或本科留学生路线仍待核对'
        if intake and intake != '2028-04':
            reason = '入学年月不同'
        if ids:
            # A mention of the faculty alone cannot establish a specific major.
            for pid in ids:
                names = programs.get(pid, ())
                if not names or not any(_flat(n) in _flat(evidence) for n in (names[1:] or names)):
                    reason = '专业与原文的对应仍待核对'
        elif not allprograms:
            reason = '尚未确认适用专业'
        if route and _flat(route) not in _flat(evidence):
            reason = '选拔路线与原文不符'
        if round_ and _flat(round_) not in _flat(evidence):
            reason = '轮次与原文不符'
    scope_verified = not reason
    if urlsplit(url).scheme != 'https':
        reason = '校方仅提供 HTTP，须人工复核原件'
    if kind in REVIEW_ONLY or SENSITIVE.search(evidence + ' ' + title):
        reason = '涉及更正、资格、停招或来源冲突'
    event_key = _slot(raw)
    raw_day = _text(raw.get('date'), 16)
    try:
        day = date.fromisoformat(raw_day).isoformat() if raw_day else ''
    except ValueError:
        day = ''
    if day != raw_day:
        day = ''
    time = _text(raw.get('time'), 5)
    times = {f'{int(m[1]):02d}:{int(m[2] or m[3] or "0"):02d}' for m in CLOCK.finditer(quote)}
    if not time and len(times) == 1:
        time = next(iter(times))
    exact = (
        bool(day)
        and _dates(quote) == {day}
        and (not times and not time or times == {time})
        and not TENTATIVE.search(evidence + ' ' + title)
        and bool(event_key)
    )
    if kind in DATE_KINDS:
        if not exact or day < when[:10] or (scope not in EXAMS and (intake != '2028-04' or not route)):
            reason = reason or '日期、时刻或适用范围仍待核对'
        if scope in EXAMS:
            reason = reason or '正式考试日期由考试日历独立核验'
    jurisdiction = 'Asia/Shanghai' if scope == 'toefl-cn' else 'Asia/Tokyo'
    event_id = (
        _id(scope, sorted(ids), allprograms, _flat(route), _flat(round_), event_key, '2028-04')
        if event_key and scope not in EXAMS
        else ''
    )
    ident = _id(scope, url, kind, ids, route, round_, quote, scopes, day, time)
    return dict(
        id=ident,
        scope=scope,
        url=url,
        title=title,
        summary=summary,
        quote=quote,
        scope_quotes=_json(scopes),
        kind=kind,
        program_ids=_json(ids),
        all_programs=int(allprograms),
        route=route,
        round=round_,
        event_key=event_key,
        event_id=event_id,
        date=day,
        time=time,
        zone=jurisdiction,
        published=published or '',
        noticed=when,
        state='pending' if reason else 'published',
        reason=reason,
        decision_at=None,
        replaces=None,
        eligible_event=int(
            bool(kind!='stop' and scope_verified and exact and event_id and (ids or allprograms) and route and intake == '2028-04')
        ),
        intake=intake,
    )


def program_ids(row):
    ids=row['program_ids']
    return set(json.loads(ids) if isinstance(ids,str) else ids)


def covers_scope(proposed,old):
    if _flat(proposed['route'])!=_flat(old['route']) or proposed['round'] and _flat(proposed['round'])!=_flat(old['round']):
        return False
    return bool(proposed['all_programs'] or (not old['all_programs'] and program_ids(old)<=program_ids(proposed)))


def related_published(db,row):
    related = []
    if row['event_key']:
        candidates = _rows(
            db,
            """SELECT * FROM weekly_news WHERE scope=? AND event_key=? AND state='published' AND eligible_event=1
               ORDER BY (event_id=?) DESC,noticed DESC,id""",
            (row['scope'], row['event_key'],row['event_id']),
        )
        programs = program_ids(row)
        for item in candidates:
            overlap = (
                item['all_programs']
                or row['all_programs']
                or bool(programs.intersection(json.loads(item['program_ids'])))
            )
            same_route = not item['route'] or not row['route'] or _flat(item['route']) == _flat(row['route'])
            same_round = not item['round'] or not row['round'] or _flat(item['round']) == _flat(row['round'])
            if overlap and same_route and same_round:
                related.append(item)
    return related


def _save_candidate(db, row):
    related=related_published(db,row)
    for prior in related:
        if prior['id'] == row['id']:
            return False
        if (
            (prior['date'], prior['time']) != (row['date'], row['time'])
            or row['kind'] in REVIEW_ONLY
            or any((word in prior['quote']) != (word in row['quote']) for word in ('必着', '消印', '窓口'))
        ):
            row.update(state='pending', reason='已发布的日程或办理口径可能发生变动', replaces=prior['id'])
            break
        if prior['event_id'] == row['event_id'] and prior['quote'] == row['quote']:
            return False
    seen = db.execute('SELECT state FROM weekly_news WHERE id=?', (row['id'],)).fetchone()
    if seen and seen[0] == 'superseded' and row.get('replaces'):
        row['id'] = _id('restored-edition', row['id'], row['replaces'])
    columns = list(row)
    return bool(
        db.execute(
            'INSERT OR IGNORE INTO weekly_news('
            + ','.join(columns)
            + ') VALUES('
            + ','.join('?' for _ in columns)
            + ')',
            tuple(row.values()),
        ).rowcount
    )


def _flag_removed(db, scope, url, body, when):
    prior = _rows(
        db,
        "SELECT * FROM weekly_news WHERE scope=? AND url=? AND state='published' AND eligible_event=1 "
        "AND NOT EXISTS(SELECT 1 FROM weekly_news p WHERE p.replaces=weekly_news.id AND p.state='pending')",
        (scope, url),
    )
    count = 0
    surface = _flat(body)
    for row in prior:
        if _flat(row['quote']) in surface:
            continue
        previous = row['id']
        row.update(
            id=_id('source-revision', previous, sha256(body.encode()).hexdigest()),
            kind='change',
            title='已公布的日程待复核',
            summary='官网资料已经更新，原先的日期条款需要重新核对。',
            state='pending',
            replaces=previous,
            eligible_event=0,
            noticed=when,
            published='',
            decision_at=None,
            reason='新版官方资料中未找到上次发布的原文。以下引文来自上一版。',
        )
        columns = list(row)
        inserted = db.execute(
            'INSERT OR IGNORE INTO weekly_news('
            + ','.join(columns)
            + ') VALUES('
            + ','.join('?' for _ in columns)
            + ')',
            tuple(row.values()),
        ).rowcount
        if inserted:
            count += 1
            db.execute(
                'INSERT OR IGNORE INTO weekly_origins(news_id,scope,url,digest) VALUES(?,?,?,?)',
                (row['id'], scope, url, sha256(body.encode()).hexdigest()),
            )
    return count


def _read_one(db, scope, url, hosts, fetch, extract, when, cutoff, programs, force, listing=None, discover=False, on_error=None):
    ticket = _claim(db, scope, url, when, force)
    if not ticket:
        return 'skipped', 0
    previous, token = ticket
    try:
        raw = fetch(url)
        body, links, published = _document(raw, url, hosts)
        body = body[:280000]
        published = published or (listing or {}).get('listed')
        fresh = bool((listing or {}).get('fresh'))
        if published and (published[:10] > when[:10] or len(published) > 10 and published > when):
            published = None
        digest = sha256(body.encode()).hexdigest()
        changed = previous['digest'] != digest
        dated_new = bool(published and cutoff < published)
        from .exam_sources_cn import FEED as china_exam_feed

        eligible = (
            url != china_exam_feed
            and changed
            and (bool(previous['digest']) or dated_new or (fresh and (not published or published > cutoff)))
        )
        proposed = []
        if eligible and extract:
            rows = extract(scope, url, _snippet(body, previous['body'] or ''))
            if not isinstance(rows, list) or len(rows) > 100:
                raise ValueError('model returned invalid entries')
            for raw_row in rows:
                candidate = _candidate(scope, url, body, previous['body'] or '', raw_row, when, published, programs)
                if candidate:
                    proposed.append(candidate)
        elif eligible and extract is None:
            raise ValueError('official evidence is awaiting extraction')
        count = 0
        with _atomic(db):
            owned = db.execute(
                'SELECT lease FROM weekly_documents WHERE scope=? AND url=?', (scope, url)
            ).fetchone()
            if not owned or owned[0] != token:
                return 'skipped', 0
            if discover:
                for link, (title, listed) in links.items():
                    db.execute(
                        """INSERT INTO weekly_links(scope,parent,url,title,listed,fresh) VALUES(?,?,?,?,?,?)
                        ON CONFLICT(scope,parent,url) DO UPDATE SET title=excluded.title,listed=COALESCE(excluded.listed,weekly_links.listed)""",
                        (scope, url, link, title, listed, int(bool(previous['digest']))),
                    )
            for row in proposed:
                if _save_candidate(db, row):
                    count += 1
                    db.execute(
                        'INSERT OR IGNORE INTO weekly_origins(news_id,scope,url,digest) VALUES(?,?,?,?)',
                        (row['id'], scope, url, digest),
                    )
            if changed and previous['digest']:
                count += _flag_removed(db, scope, url, body, when)
            if count:
                db.execute(
                    'INSERT OR IGNORE INTO weekly_versions(scope,url,digest,seen,body_zlib) VALUES(?,?,?,?,?)',
                    (scope, url, digest, when, zlib.compress(body.encode(), 3)),
                )
            db.execute(
                """UPDATE weekly_documents SET digest=?,body=?,succeeded=?,failures=0,retry_at=NULL,problem=NULL,lease=NULL,lease_until=NULL
                          WHERE scope=? AND url=? AND lease=?""",
                (digest, body, when, scope, url, token),
            )
        return 'checked', count
    except Exception as err:
        retry = _fail(db, scope, url, token, previous, when, err)
        if on_error and retry:
            on_error(scope,urlsplit(url).hostname,err,*retry)
        return 'failed', 0


def collect(db, scopes, now, *, fetch=None, extract=None, force=False, on_error=None):
    """Check selected source sets, one hop deep. Seed URLs come from the reviewed catalog."""
    setup(db)
    when = _stamp(now)
    stats = {'checked': 0, 'failed': 0, 'skipped': 0, 'candidates': 0}
    for scope, urls in scopes.items():
        seeds = list(dict.fromkeys(v for link in urls if isinstance(link, str) and (v := _url(link))))[:LIMIT_SEEDS]
        if not seeds:
            continue
        hosts = {urlsplit(u).hostname for u in seeds}
        getter = fetch or _network(hosts)
        programs = _programs(db, scope) if scope not in EXAMS else {}
        cutoff = _first_check(db, scope, when)

        def inspect(url, listing=None, discover=False):
            status, added = _read_one(
                db, scope, url, hosts, getter, extract, when, cutoff, programs, force, listing, discover, on_error
            )
            stats[status] += 1
            stats['candidates'] += added

        for url in seeds:
            inspect(url, discover=True)
        placeholders = ','.join('?' for _ in seeds)
        children = _rows(
            db,
            'SELECT l.url,MAX(l.listed) AS listed,MAX(l.fresh) AS fresh,d.succeeded,d.retry_at FROM weekly_links l '
            'LEFT JOIN weekly_documents d ON d.scope=l.scope AND d.url=l.url WHERE l.scope=? AND l.parent IN ('
            + placeholders
            + ') '
            'GROUP BY l.url ORDER BY CASE WHEN d.retry_at IS NOT NULL AND d.retry_at<=? THEN 0 WHEN MAX(l.fresh)=1 AND d.succeeded IS NULL THEN 1 '
            'WHEN MAX(l.listed)>? AND d.succeeded IS NULL THEN 2 ELSE 3 END,COALESCE(d.succeeded, ?) ASC,MAX(l.listed) DESC,l.url',
            (scope, *seeds, when, cutoff, '0000'),
        )
        selected = [
            r
            for r in children
            if r['url'] not in seeds
            and _permitted(r['url'], hosts)
            and (force or not r['retry_at'] or r['retry_at'] <= when)
        ]
        for item in selected[:LIMIT_CHILDREN]:
            inspect(item['url'], item)
    return stats


def retry_slots(db, now):
    return dict(
        db.execute(
            'SELECT scope,MIN(retry_at) FROM weekly_documents WHERE retry_at<=? GROUP BY scope', (_stamp(now),)
        )
    )


def due_retries(db, now):
    return set(retry_slots(db, now))


def _arrange(row):
    result = dict(row)
    result['program_ids'] = json.loads(result['program_ids'])
    result['all_programs'] = bool(result['all_programs'])
    result['scope_quotes'] = json.loads(result['scope_quotes'])
    return result


def _matches(row, program_map, exam_keys, strict):
    scope = row['scope']
    if scope in EXAMS:
        return scope in exam_keys and not strict
    if scope not in program_map:
        return False
    selected = program_map[scope]
    ids = set(row['program_ids'])
    relevant = set(selected) if row['all_programs'] else set(selected) & ids
    if not relevant:
        return False
    # An explicitly selected conflicting route must not receive this item. A
    # profile with only a saved program may see a labelled news notice; its
    # calendar waits for a confirmed matching route.
    if not row['route']:
        return not strict
    for pid in relevant:
        if not isinstance(selected, dict):
            if not strict:
                return True
            continue
        routes = selected.get(pid) or []
        if isinstance(routes, str):
            routes = [routes]
        if not routes and not strict:
            return True
        for route in routes:
            if isinstance(route, dict):
                name = route.get('name') or route.get('route') or ''
                round_ = route.get('round') or ''
            else:
                if row['round'] and _flat(route) == _flat(row['route'] + ' ' + row['round']):
                    return True
                name, round_ = route, ''
            if _flat(name) == _flat(row['route']) and (not row['round'] or _flat(round_) == _flat(row['round'])):
                return True
    return False


# An unresolved replacement pauses both the previous edition and corroborating
# editions for that calendar event. A superseded baseline cannot hide a new decision.
VISIBLE_EDITION = """NOT EXISTS (SELECT 1 FROM weekly_news p WHERE p.state='pending' AND
    ((p.replaces=n.id AND (p.event_id=n.event_id OR p.event_id='')) OR (n.eligible_event=1 AND n.event_id!='' AND p.event_id=n.event_id
     AND EXISTS (SELECT 1 FROM weekly_news prior WHERE prior.id=p.replaces AND prior.state='published'))))"""


def _partial_revisions(db,scope):
    """A faculty-specific correction shadows only its recipients under a wider edition."""
    grouped={}
    rows=_rows(db,"""SELECT p.*,prior.event_id AS baseline FROM weekly_news p JOIN weekly_news prior ON prior.id=p.replaces
        WHERE prior.scope=? AND prior.state='published' AND prior.event_id!='' AND p.event_id!='' AND p.event_id!=prior.event_id
        AND (p.state IN ('pending','published') OR (p.state='superseded' AND p.decision_at IS NOT NULL))""",(scope,))
    for row in rows:
        grouped.setdefault(row['baseline'],[]).append(_arrange(row))
    return grouped


def _remaining_audience(row,program_map,strict,revisions):
    scope=row['scope']
    selected=program_map.get(scope,{})
    for pid in selected:
        routes=selected.get(pid) if isinstance(selected,dict) else []
        if isinstance(routes,str):routes=[routes]
        for route in routes or [None]:
            one={scope:{pid:[route] if route else []}}
            if _matches(row,one,(),strict) and not any(_matches(rev,one,(),strict) for rev in revisions):
                return True
    return False


def _published(db, program_map, exam_keys, since, strict):
    scopes = set(program_map) | set(exam_keys)
    if not scopes:
        return []
    condition = ' AND n.eligible_event=1 AND n.date>=?' if strict else ' AND n.noticed>=?'
    found = []
    for scope in scopes:
        partial=_partial_revisions(db,scope) if scope in program_map else {}
        rs = _rows(
            db,
            "SELECT n.* FROM weekly_news n WHERE n.state='published' AND n.scope=?"
            + condition
            + ' AND '+VISIBLE_EDITION+' ORDER BY n.noticed DESC',
            (scope, str(since)),
        )
        for row in rs:
            item = _arrange(row)
            revisions=partial.get(item['event_id'])
            if _matches(item, program_map, exam_keys, strict) and (not revisions or _remaining_audience(item,program_map,strict,revisions)):
                found.append(item)
    if strict:
        # Use the latest published provenance for an already-known event.
        unique = {}
        for item in sorted(found, key=lambda x: (x['noticed'], x['id'])):
            unique[item['event_id']] = item
        return sorted(unique.values(), key=lambda x: (x['date'], x['event_id']))
    unique = {}
    for item in sorted(found, key=lambda x: (x['noticed'], x['id'])):
        key = (
            item['scope'],
            item['kind'],
            tuple(item['program_ids']),
            _flat(item['route']),
            _flat(item['round']),
            _flat(item['quote']),
            item['date'],
        )
        unique.setdefault(key, item)
    return sorted(unique.values(), key=lambda x: (x['noticed'], x['id']), reverse=True)


def available_routes(db, program_map):
    available = []
    for scope, programs in sorted(program_map.items()):
        partial=_partial_revisions(db,scope)
        rows = _rows(
            db,
            """SELECT n.event_id,n.route,n.round,n.program_ids,n.all_programs FROM weekly_news n
                        WHERE n.scope=? AND n.state='published' AND n.eligible_event=1 AND """+VISIBLE_EDITION,
            (scope,),
        )
        options = {pid: set() for pid in programs}
        for row in rows:
            eligible = set(options) if row['all_programs'] else set(json.loads(row['program_ids'])) & set(options)
            for pid in eligible:
                route={'name':row['route'],'round':row['round'] or ''}
                if row['route'] and not any(_matches(rev,{scope:{pid:[route]}},(),True) for rev in partial.get(row['event_id'],())):
                    options[pid].add((row['route'], row['round'] or ''))
        for pid, routes in sorted(options.items()):
            if routes:
                available.append(
                    {
                        'scope': scope,
                        'program_id': pid,
                        'options': [{'name': name, 'round': r} for name, r in sorted(routes)],
                    }
                )
    return available


def news_for(db, school_program_map, exam_keys, since):
    return _published(db, school_program_map, exam_keys, since, False)


def calendar_for(db, school_program_map, since='0001-01-01'):
    return _published(db, school_program_map, (), since, True)


def pending_reviews(db):
    rows = [_arrange(r) for r in _rows(db, "SELECT * FROM weekly_news WHERE state='pending' ORDER BY noticed DESC")]
    for item in rows:
        origin = db.execute('SELECT digest FROM weekly_origins WHERE news_id=?', (item['id'],)).fetchone()
        item['source_digest'] = origin[0] if origin else None
        if item['replaces']:
            old = _rows(
                db,
                """SELECT n.id,n.date,n.time,n.zone,n.quote,n.url,n.published,n.noticed,o.digest AS source_digest
                        FROM weekly_news n LEFT JOIN weekly_origins o ON o.news_id=n.id WHERE n.id=?""",
                (item['replaces'],),
            )
            item['previous'] = old[0] if old else None
    return rows


def decide(db, candidate_id, approve, now):
    when = _stamp(now)
    with _atomic(db):
        rows=_rows(db,'SELECT * FROM weekly_news WHERE id=?',(candidate_id,))
        if not rows:
            raise ValueError('找不到这条公告')
        row=rows[0]
        target = 'published' if approve else 'rejected'
        if row['state'] == target:
            return
        if row['state'] != 'pending':
            raise ValueError('这条公告已有决定')
        parent,event=row['replaces'],row['event_id']
        if approve and row['kind']=='stop' and row['eligible_event']:
            # Older queues could retain the referenced deadline on a suspension notice.
            row['eligible_event']=0
            db.execute('UPDATE weekly_news SET eligible_event=0 WHERE id=?',(candidate_id,))
        if approve and parent:
            if not db.execute("SELECT 1 FROM weekly_news WHERE id=? AND state='published'",(parent,)).fetchone():
                raise ValueError('上一版公告已被替代，请重新核对当前版本。')
        if approve and event:
            for edition in related_published(db,row):
                if (row['eligible_event'] or edition['id']==parent) and covers_scope(row,edition):
                    db.execute("UPDATE weekly_news SET state='superseded' WHERE id=?",(edition['id'],))
        if approve and event and (parent or row['eligible_event']):
            db.execute("""UPDATE weekly_news SET state='superseded' WHERE id!=? AND state='pending'
                          AND event_id=? AND replaces IS ? AND (replaces IS NOT NULL OR eligible_event=1)""",
                       (candidate_id,event,parent))
        db.execute(
            'UPDATE weekly_news SET state=?,decision_at=?,noticed=? WHERE id=?', (target, when, when, candidate_id)
        )


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='核对高校官网及考试机构的公告变更')
    parser.add_argument('--db', type=Path, required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--list', action='store_true')
    action.add_argument('--approve', metavar='ID')
    action.add_argument('--reject', metavar='ID')
    args = parser.parse_args()
    if not args.db.is_file():
        parser.error('找不到咖啡厅数据库')
    with sqlite3.connect(args.db) as connection:
        setup(connection)
        if args.list:
            print(json.dumps(pending_reviews(connection), ensure_ascii=False, indent=2))
        else:
            decide(connection, args.approve or args.reject, bool(args.approve), datetime.now(TOKYO))
