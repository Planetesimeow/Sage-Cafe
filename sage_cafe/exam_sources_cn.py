"""Verify mainland China TOEFL iBT test-center dates against NEEA and ETS China."""
from datetime import date, timedelta
from hashlib import sha256
from html.parser import HTMLParser
import re
from unicodedata import normalize
from urllib.parse import urljoin, urlsplit


BOOKING = 'https://toefl.neea.cn/'
RULES = 'https://www.toefl.cn/test-takers/ibt/register/how-to-register.html'
FEED = 'https://www.sina.cn/media/2516912343'
ANNUAL_TABLE = 'https://news.neea.cn/TOEFL/1/TOEFL_D65FA3139CD64041B3336898B5BBBB8E.html'
POST_2027 = 'https://www.sina.cn/news/detail/5372366479426016.html'
ACCOUNT = 'TOEFL托福考试官方'

# Both public sizes of the Dec 4 poster were visually checked. The two columns
# cover Jan–Jun and Jul–Dec. The legend assigns yellow dates both sessions.
POSTER_2027_HASHES = {
    'b3e99e00b452f58eed2ffb5045097fb6194b0de78979794c1d8deecaef6c5049',
    '84e7ca5d4025692335f28ca626c40378bc73b19de26dabb8c9d7afbec4662a91',
}
POSTER_2027_MONTHS = (
    '09+ 16+ 23 30', '24 27+', '03 20+ 27+', '10 17 28', '15+ 23 28', '12 20+ 26',
    '03 10+ 17+ 24 29', '18+ 25+ 28+ 29', '04+ 18 22 29+', '13 23 30', '06 13 20 27', '11 18 29',
)


class ChinaScheduleNeedsReview(ValueError):
    """An official source changed or the annual data could not be confirmed."""


class ChinaScheduleUnavailable(ValueError):
    """The sources could not be read on this attempt."""


def _compact(value):
    return re.sub(r'\s+', '', normalize('NFKC', value)).replace('®', '').replace('#', '')


class _Node:
    def __init__(self, tag, attrs=()):
        self.tag = tag
        self.attrs = dict(attrs)
        self.children = []
        self.closed = False

    def select(self, tag=None, cls=None):
        for child in self.children:
            if isinstance(child, str) or child.tag in ('script', 'style'):
                continue
            if (tag is None or tag == child.tag) and (not cls or cls in (child.attrs.get('class') or '').split()):
                yield child
            yield from child.select(tag, cls)

    def text(self):
        if self.tag in ('script', 'style'):
            return ''
        return ''.join(child if isinstance(child, str) else child.text() for child in self.children)


class _Page(HTMLParser):
    void = frozenset('area base br col embed hr img input link meta param source track wbr'.split())

    def __init__(self, raw):
        super().__init__(convert_charrefs=True)
        self.root = _Node('document')
        self.stack = [self.root]
        try:
            html = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            html = raw.decode('gb18030')
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        node = _Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in self.void:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                self.stack[i].closed = True
                del self.stack[i:]
                return

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.void:
            self.handle_endtag(tag)

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def _first_text(node, cls):
    return _compact(next((part.text() for part in node.select(cls=cls)), ''))


def _read(fetch, url):
    try:
        raw = fetch(url)
        return raw if isinstance(raw, bytes) and raw else None
    except (OSError, ValueError):
        return None


def _error_page(page):
    title = next((x.text() for x in page.select('title')), '')
    return bool(re.search(r'\b(?:40[1349]|429|50[0-4]|forbidden|access denied|service unavailable)\b'
                          r'|验证码|访问受限|系统维护', title, re.I))


def _official_url(base, href, kind):
    if not isinstance(href, str) or not href.strip():
        return None
    try:
        url = urlsplit(urljoin(base, href.strip()))
        if url.scheme not in ('https', 'http') or url.netloc.lower() != url.hostname:
            return None
    except ValueError:
        return None
    if kind == 'table':
        allowed = url.hostname in ('news.neea.cn', 'news.neea.edu.cn') and re.fullmatch(
            r'/TOEFL/\d+/[\w.-]+\.html?', url.path, re.I | re.ASCII)
    elif kind == 'post':
        allowed = url.hostname == 'www.sina.cn' and re.fullmatch(r'/news/detail/\d+\.html', url.path)
    else:
        allowed = re.fullmatch(r'wx\d+\.sinaimg\.cn', url.hostname or '') and re.fullmatch(
            r'/[\w.-]+/[\w.-]+\.(?:jpg|jpeg|png|webp)', url.path, re.I | re.ASCII)
    if allowed:
        return url._replace(scheme='https', fragment='').geturl()
    return None


_TABLE_TITLE = re.compile(r'(20\d{2})年(?:度)?托福(?:iBT|网考)?报名(?:及考试时间)?(?:的)?有关安排', re.I)
_POST_TITLE = re.compile(r'(20\d{2})年(?:度)?托福(?:iBT|网考|考试)?(?:考位|考试日历|考试日期|考试安排)', re.I)
_CHINESE_DATE = re.compile(r'(20\d{2})年(\d{1,2})月(\d{1,2})日')
_OPEN_CLOCK = re.compile(
    r'(?:(?P<year>20\d{2})年)?(?P<month>\d{1,2})月(?P<day>\d{1,2})日'
    r'(?:\([^)]{1,12}\))?(?P<period>凌晨|早上|上午|中午|下午|晚上)?'
    r'(?P<hour>\d{1,2})(?:[时点](?:(?P<minute>\d{1,2})分?)?|:(?P<colon>\d{2}))')


def _opening(match, fallback_year=None):
    year = match['year'] or fallback_year
    if not year:
        raise ValueError('缺少报名开放年份')
    day = date(int(year), int(match['month']), int(match['day']))
    hour = int(match['hour'])
    minute = int(match['minute'] or match['colon'] or 0)
    if match['period'] in ('下午', '晚上', '中午') and hour < 12:
        hour += 12
    if match['period'] == '凌晨' and hour == 12:
        hour = 0
    if not 0 <= hour < 24 or not 0 <= minute < 60:
        raise ValueError('报名开放时刻无效')
    return day, f'{hour:02}:{minute:02}'


def _row(day, slot, source, opening, opening_time, close, **evidence):
    if opening >= close:
        raise ValueError('报名结束时间早于开放时间')
    stamp = day.isoformat()
    return {
        'id': f'toefl-cn-{stamp}-{slot}', 'date': stamp, 'slot': slot, 'source': source,
        'open': opening.isoformat(), 'openTime': opening_time,
        'regular': (day - timedelta(days=7)).isoformat(), 'regularTime': '00:00',
        'close': close.isoformat(), 'closeTime': '00:00', 'ruleSource': RULES, **evidence,
    }


def _table_links(page, base):
    results = {}
    for anchor in page.select('a'):
        url = _official_url(base, anchor.attrs.get('href'), 'table')
        title = _TABLE_TITLE.search(_compact(anchor.text() + (anchor.attrs.get('title') or '')))
        if url and title:
            results[url] = int(title[1])
    return results


def _table_rows(page, url, year):
    body = _compact(page.text())
    match = _TABLE_TITLE.search(body)
    if not match or int(match[1]) != year:
        raise ValueError('公告标题与年度不符')
    opening_sentence = re.search(r'考位(?:将)?(?:于|自)(.{1,60}?)(?:开放|开报)', body)
    opening_clock = opening_sentence and _OPEN_CLOCK.search(opening_sentence[1])
    if not opening_clock:
        raise ValueError('公告未列明报名开放时刻')
    result = []
    number = 1
    for table in page.select('table'):
        records = [[_compact(cell.text()) for cell in tr.children
                    if isinstance(cell, _Node) and cell.tag in ('td', 'th')] for tr in table.select('tr')]
        header = next((i for i, cells in enumerate(records)
                       if cells == ['序号', '考试时间', '报名时间']), None)
        if header is None:
            continue
        if not table.closed:
            raise ValueError('考试时间表下载不完整')
        for cells in records[header + 1:]:
            if not any(cells):
                continue
            if len(cells) != 3 or cells[0] != str(number):
                raise ValueError('场次编号不连续或表格结构已改变')
            when = re.fullmatch(_CHINESE_DATE.pattern + r'(上午|下午)场', cells[1])
            window = re.fullmatch(_CHINESE_DATE.pattern + r'(?:[—–\-~～－]+|至|到)' + _CHINESE_DATE.pattern, cells[2])
            if not when or not window:
                raise ValueError('无法核对场别或报名起止日')
            exam = date(*map(int, when.groups()[:3]))
            first = date(*map(int, window.groups()[:3]))
            last = date(*map(int, window.groups()[3:]))
            opening, clock = _opening(opening_clock, first.year)
            if exam.year != year or opening != first or last != exam - timedelta(days=3):
                raise ValueError('表格日期与公告年份、开放日期或 ETS 截止规则冲突')
            result.append(_row(exam, 'am' if when[4] == '上午' else 'pm', url, first, clock,
                               last + timedelta(days=1)))
            number += 1
        break
    if not result or len({r['id'] for r in result}) != len(result):
        raise ValueError('考试时间表为空或场次重复')
    return result


def _post_links(page):
    candidates = {}
    for link in page.select('a', 'post-link'):
        if _first_text(link, 'uname') != ACCOUNT:
            continue
        content = _first_text(link, 'post-text')
        title = _POST_TITLE.search(content)
        url = _official_url(FEED, link.attrs.get('href'), 'post')
        if url and title and ('开放' in content or '全年' in content):
            year = int(title[1])
            if year >= 2026:
                candidates[url] = year
    return candidates


def _announcement(page, url, year):
    if _first_text(page, 'username') != ACCOUNT or '微博认证:托福考试官方微博' not in _first_text(page, 'user-meta'):
        raise ValueError('发布账号身份未核实')
    article = next(page.select('article', 'article-content'), None)
    if not article or not article.closed:
        raise ValueError('公告正文缺失')
    content = _compact(article.text())
    title = _POST_TITLE.search(content)
    if not title or int(title[1]) != year:
        raise ValueError('官号正文与年度不符')
    counts = re.search(r'(\d+)个考试日期.{0,18}?(\d+)个?考试场次', content)
    openings = list(_OPEN_CLOCK.finditer(content))
    if not counts or not openings:
        raise ValueError('缺少考试日期数、场次数或报名开放时刻')
    # The release post places the full timestamp next to the booking announcement.
    clock = next((m for m in openings if m['year'] and '开放' in content[m.end():m.end()+60]), None)
    if not clock:
        raise ValueError('未找到带年份的考位开放时刻')
    opening, opening_time = _opening(clock)
    photos = []
    for grid in article.select(cls='image-grid'):
        for img in grid.select('img'):
            photo = _official_url(url, img.attrs.get('src') or img.attrs.get('data-src'), 'poster')
            if photo and photo not in photos:
                photos.append(photo)
    return (int(counts[1]), int(counts[2])), opening, opening_time, photos, _table_links(article, url)


def _verified_poster_rows(fetch, url, year, notice, old):
    counts, opening, clock, photos, _ = notice
    fetched = False
    for photo in photos:
        raw = _read(fetch, photo)
        if raw is None:
            continue
        fetched = True
        digest = sha256(raw).hexdigest()
        days = []
        if year == 2027 and digest in POSTER_2027_HASHES:
            for month, entries in enumerate(POSTER_2027_MONTHS, 1):
                for entry in entries.split():
                    day = date(year, month, int(entry.rstrip('+')))
                    days.append((day, 'am'))
                    if entry.endswith('+'):
                        days.append((day, 'pm'))
        else:
            batch = [r for r in old if url in (r.get('source'), r.get('posterSource')) and r.get('posterHash') == digest]
            days = [(date.fromisoformat(r['date']), r['slot']) for r in batch]
        if not days:
            continue
        if (len({d for d, _ in days}), len(days)) != counts or len(set(days)) != len(days):
            raise ValueError('已核验海报与正文总场数不符')
        return [_row(day, slot, url, opening, clock, day - timedelta(days=2),
                     posterSource=url, poster=photo, posterHash=digest) for day, slot in days]
    if photos and not fetched:
        raise ChinaScheduleUnavailable(f'{year} 年 ETS 中国的考期海报暂时无法读取。')
    return None


def _rule_check(fetch):
    raw = _read(fetch, RULES)
    if raw is None:
        raise ChinaScheduleUnavailable('暂时无法读取 ETS 中国的报名截止规则。')
    page = _Page(raw).root
    if _error_page(page):
        raise ChinaScheduleUnavailable('ETS 中国的报名规则页暂时无法访问。')
    body = _compact(page.text())
    if not all(s in body for s in ('考前2天停止报名', '考试日为8月8日', '常规报名将在8月1日零时截止', '8月6日零时起停止报名')):
        raise ChinaScheduleNeedsReview('ETS 中国的报名规则页面已变动，截止时间待核验。')


def _same_schedule(rows):
    return {(r['id'], r['open'], r['openTime'], r['regular'], r['close']) for r in rows}


def _combine_evidence(row, prior):
    """Keep both prior and live witnesses only when their registration details agree."""
    fields = ('date', 'slot', 'open', 'openTime', 'regular', 'regularTime', 'close', 'closeTime')
    if not prior or any(row.get(key) != prior.get(key) for key in fields):
        return row
    if _official_url(BOOKING, prior.get('source'), 'table') and not _official_url(BOOKING, row['source'], 'table'):
        row['source'] = prior['source']
    if row['source'] == prior.get('source') and prior.get('sourceArchive'):
        row['sourceArchive'] = True
    if not row.get('posterHash') and prior.get('posterHash'):
        for key in ('posterSource', 'poster', 'posterHash'):
            if prior.get(key):
                row[key] = prior[key]
    return row


def fetch_toefl_cn(fetch, old):
    """Return verified rows across years. On either ValueError subclass keep the previous snapshot."""
    old = [r for r in old if str(r.get('id', '')).startswith('toefl-cn-')]
    _rule_check(fetch)
    # NEEA publishes a new year at the same URL. Only the actual notice title dates its table.
    table_urls = {ANNUAL_TABLE: 2026}
    post_urls = {POST_2027: 2027}
    for row in old:
        source = row.get('source', '')
        year = int(row['date'][:4])
        if _official_url(BOOKING, source, 'table'):
            table_urls[source] = year
        elif _official_url(FEED, source, 'post'):
            post_urls[source] = year
        if _official_url(FEED, row.get('posterSource'), 'post'):
            post_urls[row['posterSource']] = year

    catalogue = _read(fetch, BOOKING)
    if catalogue:
        table_urls.update(_table_links(_Page(catalogue).root, BOOKING))
    feed = _read(fetch, FEED)
    listed = _post_links(_Page(feed).root) if feed else {}
    post_urls.update(listed)

    notices = {}
    pending = {}
    unavailable = set()
    for url, year in post_urls.items():
        raw = _read(fetch, url)
        if raw is None:
            unavailable.add(year)
            continue
        try:
            page = _Page(raw).root
            if _error_page(page):
                unavailable.add(year)
                continue
            notices[url] = _announcement(page, url, year)
            table_urls.update(notices[url][-1])
        except ValueError as error:
            pending[year] = f'{error}（{url}）'

    by_year = {}
    published_year = None
    for url, expected_year in table_urls.items():
        year = expected_year
        raw = _read(fetch, url)
        if raw is None:
            unavailable.add(year)
            continue
        try:
            page = _Page(raw).root
            if _error_page(page):
                unavailable.add(year)
                continue
            if url == ANNUAL_TABLE:
                title = _TABLE_TITLE.search(_compact(page.text()))
                if title:
                    year = int(title[1])
            rows = _table_rows(page, url, year)
        except ValueError as error:
            pending[year] = f'{error}（{url}）'
            continue
        if year in by_year and _same_schedule(by_year[year]) != _same_schedule(rows):
            raise ChinaScheduleNeedsReview(f'{year} 年教育部考试院的不同公告存在冲突，待核验。')
        by_year[year] = rows
        if url == ANNUAL_TABLE:
            published_year = year

    for url, notice in notices.items():
        year = post_urls[url]
        try:
            rows = _verified_poster_rows(fetch, url, year, notice, old)
        except ChinaScheduleUnavailable:
            unavailable.add(year)
            if year not in by_year:
                continue
            rows = None
        except ValueError as error:
            raise ChinaScheduleNeedsReview(f'{year} 年中国大陆托福海报待核验。{error}（{url}）') from error
        if year in by_year:
            existing = by_year[year]
            counts, opening, clock, _, _ = notice
            if (len({r['date'] for r in existing}), len(existing)) != counts or any(
                (r['open'], r['openTime']) != (opening.isoformat(), clock) for r in existing
            ) or (rows and _same_schedule(existing) != _same_schedule(rows)):
                raise ChinaScheduleNeedsReview(f'{year} 年中国大陆托福的官方公告不一致，待核验。')
            if rows:
                posters = {r['id']: r for r in rows}
                by_year[year] = [_combine_evidence(r, posters[r['id']]) for r in existing]
        elif rows:
            by_year[year] = rows
        else:
            pending[year] = f'发现新的考试日历，海报日期和场别待核验（{url}）'

    if pending:
        year = max(pending)
        raise ChinaScheduleNeedsReview(f'{year} 年中国大陆托福公告待核验。{pending[year]}')
    latest = max((*post_urls.values(), *table_urls.values(), *by_year))
    if not by_year or latest in unavailable and latest not in by_year:
        raise ChinaScheduleUnavailable(f'暂时无法核验 {latest} 年中国大陆托福公告。')
    known = {r['id']: r for r in old}
    for year, rows in by_year.items():
        previous_ids = {r['id'] for r in old if r['date'].startswith(f'{year}-')}
        if not previous_ids.issubset(r['id'] for r in rows):
            raise ChinaScheduleNeedsReview(f'{year} 年中国大陆托福公告的场次减少，待核验。')
        known.update({r['id']: _combine_evidence(r, known.get(r['id'])) for r in rows})
    if published_year is not None:
        for key, row in known.items():
            if row.get('source') == ANNUAL_TABLE and int(row['date'][:4]) < published_year:
                known[key] = dict(row, sourceArchive=True)
    return sorted(known.values(), key=lambda r: r['id'])
