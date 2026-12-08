"""Import a checked nationwide April-intake dossier as evidence for the local café."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from unicodedata import normalize
from urllib.parse import urldefrag, urlsplit
from zipfile import ZipFile

JST = timezone(timedelta(hours=9))
COVERAGE = {'documented', 'partial', 'none_found', 'outside_scope', 'access_failed', 'not_checked'}
MAX_SOURCES = 6
# This university's published admissions office still serves its guide by HTTP.
# weekly_sources requires owner review for changes observed through this exact host.
HTTP_REVIEW_SCHOOLS = {'f140210110625': 'www.fwu.ac.jp'}


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), sort_keys=True)


def digest(value):
    return sha256(compact(value).encode('utf-8')).hexdigest()


def read_archive(directory, metadata):
    content = (directory / metadata['path']).read_bytes()
    if sha256(content).hexdigest() != metadata['sha256']:
        raise ValueError('回包版本与全国交接清单不符：' + metadata['path'])
    return ZipFile(BytesIO(content))


def lines(zip_file, member):
    return [json.loads(line) for line in zip_file.read(member).splitlines() if line.strip()]


def unique(rows, key):
    values = {row[key]: row for row in rows}
    if len(values) != len(rows):
        raise ValueError('全国材料出现重复编号：' + key)
    return values


def safe_url(value, secure=False):
    if not isinstance(value, str) or any(ch.isspace() for ch in value):
        return ''
    try:
        p = urlsplit(value)
        if p.scheme not in (['https'] if secure else ['https', 'http']) or not p.hostname or '.' not in p.hostname:
            return ''
        if p.port not in (None, 443 if p.scheme == 'https' else 80) or p.username or p.password:
            return ''
    except ValueError:
        return ''
    return value


def checked_date(value):
    return datetime.fromisoformat(value).astimezone(JST).date().isoformat()


def load_edition(manifest, edition):
    """Validate ownership, scope, continuity and provenance before altering any persisted state."""
    sources = edition['evidence']
    with read_archive(manifest.parent, sources['assignment']) as original, read_archive(manifest.parent, sources['return']) as response:
        plan = json.loads(original.read('清单.json'))
        jobs = unique(lines(original, '名录/全国任务.jsonl'), 'scope_id')
        programs = unique(lines(original, '名录/专业.jsonl'), 'program_id')
        report = json.loads(response.read('全国核对.json'))
        progress = json.loads(response.read('覆盖进度.json'))
        coverage = lines(response, '专业覆盖.jsonl')
        proposals = lines(response, '名录增补.jsonl')
        inherited = {digest(fact) for name in original.namelist() if name.startswith('既有核对/result-') and name.endswith('.json')
                     for fact in json.loads(original.read(name))['facts']}
    year = edition['year']
    target = f'{year}-04'
    if plan['target'] != target or progress['target'] != target or not (report['batch_id'] == plan['batch_id'] == sources['batch_id']) or not (report['baseline_release'] == plan['baseline_release'] == sources['baseline_release']):
        raise ValueError('入学年度或全国基线不一致')
    checks = unique(report['checks'], 'scope_id')
    candidates = report['facts']
    if set(checks) != set(jobs) or sum(j['kind'] == 'admission' for j in jobs.values()) != plan['schools']:
        raise ValueError('回包中的核对对象不完整')
    for check in checks.values():
        checked_date(check['checked_at'])
    covered = {}
    for group in coverage:
        urls = group['source_urls']
        if group['status'] not in COVERAGE or not isinstance(urls, list) or any(not safe_url(u) for u in urls):
            raise ValueError('专业核对来源或状态无效')
        if group['status'] != 'not_checked' and not urls:
            raise ValueError('专业核对缺少来源')
        for pid in group['program_ids']:
            if pid in covered or programs.get(pid, {}).get('institution_id') != group['scope_id']:
                raise ValueError('专业编号重复或学校归属不一致：' + pid)
            covered[pid] = group
    if set(covered) != set(programs) or len(covered) != plan['programs'] or dict(Counter(r['status'] for r in covered.values())) != progress['program_checks']:
        raise ValueError('专业范围或覆盖统计不一致')
    fingerprints = set()
    for fact in candidates:
        scope = fact['scope_id']
        refs = fact['target']['directory_ids']
        if scope not in jobs or checks[scope]['status'] not in {'partial', 'found'} or any(programs.get(p, {}).get('institution_id') != scope for p in refs):
            raise ValueError('候选事实的学校或专业归属不一致')
        if ((jobs[scope]['kind'] == 'exam') != (fact['fact_kind'] == 'exam_event') or
            not fact['evidence'] or any(not safe_url(e.get('url')) for e in fact['evidence'])):
            raise ValueError('候选事项缺少对应的原始证据')
        fingerprints.add(digest(fact))
    if len(fingerprints) != len(candidates) or len(candidates) != progress['candidates'] or not inherited <= fingerprints:
        raise ValueError('原有候选缺失，或候选重复')
    if len(proposals) != progress['directory_proposals'] or any(p['scope_id'] not in jobs or not safe_url(p['source_url']) for p in proposals):
        raise ValueError('名录增补缺少已核实的目录来源')
    return jobs, programs, checks, covered, candidates, proposals


def scoped_urls(job, check, proposals, groups):
    """Trusted crawl starts are confined to the institution's known or corroborated official hosts."""
    def crawlable(value):
        if not safe_url(value):
            return False
        parts = urlsplit(value)
        return parts.scheme == 'https' or parts.hostname == HTTP_REVIEW_SCHOOLS.get(job['scope_id'])

    read = {urldefrag(p['url']).url for p in check['pages_checked'] if p['outcome'] == 'read' and crawlable(p['url'])}
    start = [urldefrag(url).url for url in job['start_urls'] if crawlable(url)]
    domains = {urlsplit(u).hostname for u in start}
    if job.get('baseline_official_domain'):
        domains.add(job['baseline_official_domain'].lower())
    portals = []
    for p in proposals:
        if p['kind'] == 'official_portal' and crawlable(p.get('portal_url')):
            portal = urldefrag(p['portal_url']).url
            if portal in read:
                portals.append(portal)
                domains.add(urlsplit(portal).hostname)
    # The original assignment lacked campus domains for some schools. Prefer an
    # academic page naming the institution or its campus title and a registry witness.
    if not domains:
        registries = {'www.mext.go.jp', 'www.shidaikyo.or.jp', 'up-j.shigaku.go.jp'}
        named = lambda text: ''.join(normalize('NFKC', text).split())
        school_name = named(job['issuer_ja'])
        pages = [p for p in check['pages_checked'] if p['outcome'] == 'read' and crawlable(p['url'])]
        registry = any('学校身份索引' in p['label'] and urlsplit(p['url']).hostname in registries for p in pages)
        academic = {urlsplit(p['url']).hostname for p in pages if urlsplit(p['url']).hostname.endswith('.ac.jp')}
        for page in pages:
            host = urlsplit(page['url']).hostname
            if host in registries:
                continue
            if school_name in named(page['label']) and (host in academic or registry):
                domains.add(host)
        outside = all(g['status'] == 'outside_scope' for _, g in groups)
        if (registry or outside) and len(academic) == 1:
            domains.update(academic)
    def accepted(url):
        if not crawlable(url):
            return False
        host = urlsplit(url).hostname
        if host in ('www.mext.go.jp', 'www.jasso.go.jp', 'search.keinet.ne.jp'):
            return False
        return any(host == domain or host.endswith('.'+domain) for domain in domains)
    result = {}
    def put(pid, raw, rank):
        if accepted(raw):
            url = urldefrag(raw).url
            result[(pid, url)] = min(rank, result.get((pid, url), rank))
    # Keep an HTML doorway beside any matched PDF so that newly issued editions can be found.
    for n, url in enumerate(start):
        put('', url, 10 + min(n, 5))
    for url in portals:
        put('', url, 12)
    for n, page in enumerate(check['pages_checked']):
        if page['outcome'] == 'read':
            put('', page['url'], 30 + min(n, 15))
    for pid, group in groups:
        for n, url in enumerate(group['source_urls']):
            if urldefrag(url).url in read:
                put(pid, url, min(n, 8))
    return result


def public_coverage(manifest, edition):
    """Group identical status/source tuples to keep the searchable browser index compact."""
    jobs, _, checks, covered, _, proposals = load_edition(manifest, edition)
    groups, index, programs = [], {}, {}
    groups_by_school, proposals_by_school = defaultdict(list), defaultdict(list)
    for proposal in proposals:
        proposals_by_school[proposal['scope_id']].append(proposal)
    for pid, row in covered.items():
        groups_by_school[row['scope_id']].append((pid, row))
        check = checks[row['scope_id']]
        key = (row['status'], checked_date(check['checked_at']), next(iter(row['source_urls']), ''))
        if key not in index:
            index[key] = len(groups)
            groups.append(dict(zip(('state', 'checkedOn', 'url'), key)))
        programs[pid] = index[key]
    schools = {}
    for key, check in checks.items():
        if jobs[key]['kind'] == 'admission':
            sources = scoped_urls(jobs[key], check, proposals_by_school[key], groups_by_school[key])
            general = sorted((rank, url) for (pid, url), rank in sources.items() if not pid)
            official = next((u for _, u in general if not urlsplit(u).path.lower().endswith('.pdf')),
                            general[0][1] if general else '')
            schools[key] = {'state': check['status'], 'checkedOn': checked_date(check['checked_at']), 'url': official}
    return {'groups': groups, 'programs': programs, 'schools': schools}


SCHEMA = (
    '''CREATE TABLE IF NOT EXISTS intake_editions (
       entry_year INTEGER PRIMARY KEY, batch_id TEXT NOT NULL, baseline_release TEXT NOT NULL,
       assignment_hash TEXT NOT NULL, return_hash TEXT NOT NULL, imported_at TEXT NOT NULL)''',
    '''CREATE TABLE IF NOT EXISTS intake_scopes (
       entry_year INTEGER NOT NULL, scope_id TEXT NOT NULL, kind TEXT NOT NULL, issuer_ja TEXT NOT NULL,
       status TEXT NOT NULL, checked_at TEXT NOT NULL, raw_check TEXT NOT NULL,
       PRIMARY KEY(entry_year,scope_id))''',
    '''CREATE TABLE IF NOT EXISTS intake_programs (
       entry_year INTEGER NOT NULL, program_id TEXT NOT NULL, scope_id TEXT NOT NULL, faculty_ja TEXT NOT NULL,
       department_ja TEXT NOT NULL, major_ja TEXT NOT NULL, status TEXT NOT NULL,
       source_urls TEXT NOT NULL, note_zh TEXT NOT NULL, PRIMARY KEY(entry_year,program_id))''',
    '''CREATE TABLE IF NOT EXISTS intake_candidates (
       entry_year INTEGER NOT NULL, fingerprint TEXT NOT NULL, scope_id TEXT NOT NULL,
       fact_kind TEXT NOT NULL, fact_key TEXT NOT NULL, operation TEXT NOT NULL, certainty TEXT NOT NULL,
       raw_fact TEXT NOT NULL, PRIMARY KEY(entry_year,fingerprint))''',
    '''CREATE TABLE IF NOT EXISTS intake_proposals (
       entry_year INTEGER NOT NULL, fingerprint TEXT NOT NULL, scope_id TEXT NOT NULL,
       kind TEXT NOT NULL, raw_proposal TEXT NOT NULL, PRIMARY KEY(entry_year,fingerprint))''',
    '''CREATE TABLE IF NOT EXISTS intake_source_urls (
       entry_year INTEGER NOT NULL, scope_id TEXT NOT NULL, program_id TEXT NOT NULL, url TEXT NOT NULL, priority INTEGER NOT NULL,
       PRIMARY KEY(entry_year,scope_id,program_id,url))''',
    'CREATE INDEX IF NOT EXISTS intake_program_scope ON intake_programs(entry_year,scope_id)',
    'CREATE INDEX IF NOT EXISTS intake_candidate_scope ON intake_candidates(entry_year,scope_id,fact_kind)',
)


def setup(db, root):
    """Import a new pinned edition atomically. All candidate facts stay separate from published events."""
    manifest = Path(root) / 'admissions/intakes.json'
    config = json.loads(manifest.read_text(encoding='utf-8'))
    db.execute('SAVEPOINT nationwide_intake')
    try:
        for statement in SCHEMA:
            db.execute(statement)
        for edition in config['editions']:
            if not edition.get('evidence'):
                continue
            source = edition['evidence']
            year = edition['year']
            versions = (source['assignment']['sha256'], source['return']['sha256'])
            prior = db.execute('SELECT assignment_hash,return_hash FROM intake_editions WHERE entry_year=?', (year,)).fetchone()
            if prior and tuple(prior) == versions:
                continue
            jobs, programs, checks, covered, facts, proposals = load_edition(manifest, edition)
            for name in ('intake_scopes', 'intake_programs', 'intake_source_urls'):
                db.execute(f'DELETE FROM {name} WHERE entry_year=?', (year,))
            db.executemany('INSERT INTO intake_scopes VALUES (?,?,?,?,?,?,?)', (
                (year, key, jobs[key]['kind'], jobs[key]['issuer_ja'], c['status'], c['checked_at'], compact(c))
                for key, c in checks.items()))
            db.executemany('INSERT INTO intake_programs VALUES (?,?,?,?,?,?,?,?,?)', (
                (year, pid, g['scope_id'], programs[pid]['faculty_ja'] or '', programs[pid]['department_ja'] or '',
                 programs[pid]['major_ja'] or '', g['status'], compact(g['source_urls']), g['note_zh']) for pid, g in covered.items()))
            db.executemany('INSERT OR IGNORE INTO intake_candidates VALUES (?,?,?,?,?,?,?,?)', (
                (year, digest(f), f['scope_id'], f['fact_kind'], f['fact_key'], f['operation'], f['certainty'], compact(f)) for f in facts))
            db.executemany('INSERT OR IGNORE INTO intake_proposals VALUES (?,?,?,?,?)', (
                (year, digest(p), p['scope_id'], p['kind'], compact(p)) for p in proposals))
            groups_by_school = defaultdict(list)
            for pid, g in covered.items():
                groups_by_school[g['scope_id']].append((pid, g))
            proposals_by_school = defaultdict(list)
            for p in proposals:
                proposals_by_school[p['scope_id']].append(p)
            for key, job in jobs.items():
                if job['kind'] != 'admission':
                    continue
                urls = scoped_urls(job, checks[key], proposals_by_school[key], groups_by_school[key])
                db.executemany('INSERT INTO intake_source_urls VALUES (?,?,?,?,?)',
                               ((year, key, pid, url, rank) for (pid, url), rank in urls.items()))
            db.execute('INSERT OR REPLACE INTO intake_editions VALUES (?,?,?,?,?,?)',
                       (year, source['batch_id'], source['baseline_release'], *versions, datetime.now(JST).isoformat()))
        db.execute('RELEASE nationwide_intake')
    except Exception:
        db.execute('ROLLBACK TO nationwide_intake')
        db.execute('RELEASE nationwide_intake')
        raise


def school_sources(db, school_id, program_ids=(), entry_year=2028):
    """Return at most six vetted URLs, including a school doorway and selected program sources."""
    program_ids = set(program_ids)
    rows = db.execute('''SELECT program_id,url,priority FROM intake_source_urls
                         WHERE entry_year=? AND scope_id=? ORDER BY priority,url''', (entry_year, school_id))
    general, specific = [], []
    for pid, url, _ in rows:
        if not pid:
            general.append(url)
        elif pid in program_ids:
            specific.append(url)
    doorway = next((u for u in general if not urlsplit(u).path.lower().endswith('.pdf')), None)
    order = ([doorway] if doorway else []) + specific + general
    return list(dict.fromkeys(order))[:MAX_SOURCES]
