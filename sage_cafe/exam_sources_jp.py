"""Extract Japanese domestic exam dates and registration windows from their issuers."""
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET

EJU_INDEX = 'https://www.jasso.go.jp/ryugaku/eju/about/eju_guide/index.html'
JLPT_INDEX = 'https://info.jees-jlpt.jp/'
TOEFL_DATES = 'https://www.toefl-ibt.jp/test_takers/toefl_ibt/centers_dates.html'
TOEFL_RULES = 'https://www.toefl-ibt.jp/test_takers/toefl_ibt/faq2.html'
# JEES removes older news from the front page before it removes that sitting's guide.
JLPT_ARCHIVED_NOTICES = {(2026, 2): urljoin(JLPT_INDEX, '/other/n1n2close.html')}
JST = timezone(timedelta(hours=9))
JP_WEEKDAYS = '月火水木金土日'
EN_WEEKDAYS = 'Mon Tue Wed Thu Fri Sat Sun'.split()
EN_MONTHS = 'January February March April May June July August September October November December'.split()
EN_DAY = r'([A-Za-z]+)\s+(\d{1,2})\s*\((\w{3})\)'
JP_DAY = r'(?:(\d{4})年)?(\d{1,2})月(\d{1,2})日\(([月火水木金土日])(?:曜日|曜)?\)'


class Document(HTMLParser):
    """Make a small searchable tree, preserving text around inline tags."""
    VOID = frozenset('area base br col embed hr img input link meta param source track wbr'.split())

    def __init__(self, raw):
        super().__init__(convert_charrefs=True)
        self.builder = ET.TreeBuilder()
        self.builder.start('document', {})
        self.stack = []
        self.feed(raw.decode('utf-8-sig'))
        self.close()
        while self.stack:
            self.builder.end(self.stack.pop())
        self.builder.end('document')
        self.root = self.builder.close()

    def handle_starttag(self, tag, attrs):
        self.builder.start(tag, dict(attrs))
        if tag in self.VOID:
            if tag == 'br':
                self.builder.data(' ')
            self.builder.end(tag)
        else:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in self.stack:
            while self.stack:
                last = self.stack.pop()
                self.builder.end(last)
                if last == tag:
                    break

    def handle_data(self, data):
        self.builder.data(data)


def plain(element):
    def parts(node):
        if node.tag not in ('script', 'style', 'rt', 'rp'):
            yield node.text or ''
            for child in node:
                yield from parts(child)
                yield child.tail or ''
    return ' '.join(unicodedata.normalize('NFKC', ''.join(parts(element))).split())


def unique(values, label):
    values = list(values)
    if len(values) != 1:
        raise ValueError(f'Expected one {label}, found {len(values)}')
    return values[0]


def same_site(base, href):
    link = urljoin(base, href or '')
    target = urlsplit(link)
    if target.scheme != 'https' or target.netloc != urlsplit(base).netloc:
        raise ValueError('Unexpected host in official schedule link')
    return link.split('#', 1)[0]


def checked_date(year, month, day, weekday):
    value = date(int(year), int(month), int(day))
    if weekday not in (JP_WEEKDAYS[value.weekday()], EN_WEEKDAYS[value.weekday()]):
        raise ValueError(f'Weekday disagrees with {value}')
    return value


def checked_time(hour, minute='00'):
    if not 0 <= int(hour) <= 23 or not 0 <= int(minute) <= 59:
        raise ValueError('Invalid registration time')
    return f'{int(hour):02}:{int(minute):02}'


def dated_row(exam, year, sitting, exam_day, opening, closing, source, time):
    if not opening <= closing < exam_day or exam_day.year != year:
        raise ValueError('Inconsistent dates in exam guide')
    row = dict(id=f'{exam}-jp-{year}-{sitting}', date=exam_day.isoformat(),
               source=source, round=sitting, open=opening.isoformat(), close=closing.isoformat())
    if time:
        row['closeTime'] = time
    return row


def eju_guide(raw, source, year):
    doc = Document(raw).root
    if not any(re.search(rf'{year}年度\s*日本留学試験\s*実施要項', plain(h)) for h in doc.iter('h1')):
        raise ValueError('Unexpected JASSO guide year')
    exams, periods = {}, {}
    for group in doc.iter('dl'):
        entries = list(group)
        domestic = False
        registration = False
        for i, node in enumerate(entries):
            value = plain(node)
            if node.tag == 'dt':
                registration = value.endswith('受付期間')
                domestic = False
                round_label = re.fullmatch(r'第([12])回', value)
                if round_label and i + 1 < len(entries) and entries[i + 1].tag == 'dd':
                    day = re.fullmatch(JP_DAY, plain(entries[i + 1]))
                    if day:
                        y, m, d, wd = day.groups()
                        key = int(round_label[1])
                        if key in exams or int(y or year) != year:
                            raise ValueError('Conflicting JASSO exam date')
                        exams[key] = checked_date(year, m, d, wd)
            elif node.tag == 'dd' and registration:
                if value in ('<国内>', '<国外>'):
                    domestic = value == '<国内>'
                elif domestic:
                    interval = re.fullmatch(r'\(第([12])回\)\s*' + JP_DAY + r'\s*から\s*' + JP_DAY
                                            + r'\s*(?:(\d{1,2})時(?:(\d{1,2})分)?(?:\(JST\))?)?まで', value)
                    if not interval:
                        raise ValueError('Unrecognized JASSO domestic registration window')
                    key, y1, m1, d1, wd1, y2, m2, d2, wd2, hour, minute = interval.groups()
                    if int(key) in periods:
                        raise ValueError('Duplicate JASSO registration window')
                    periods[int(key)] = (checked_date(y1 or year, m1, d1, wd1),
                                         checked_date(y2 or y1 or year, m2, d2, wd2),
                                         checked_time(hour, minute or '00') if hour else None)
    if exams.keys() != {1, 2} or periods.keys() != exams.keys():
        raise ValueError('Missing JASSO domestic sitting or registration window')
    return [dated_row('eju', year, number, exams[number], *periods[number][:2], source,
                      periods[number][2]) for number in sorted(exams)]


def fetch_eju(fetch, old):
    root = Document(fetch(EJU_INDEX)).root
    urls = {}
    for a in root.iter('a'):
        label = re.fullmatch(r'(\d{4})年度\s*日本留学試験\s*実施要項', plain(a))
        if label and a.get('href'):
            url = same_site(EJU_INDEX, a.get('href'))
            if not re.fullmatch(r'/ryugaku/eju/about/eju_guide/[^/]+\.html', urlsplit(url).path):
                continue
            year = int(label[1])
            if year in urls and urls[year] != url:
                raise ValueError('Conflicting links for JASSO exam year')
            urls[year] = url
    if not urls:
        raise ValueError('No JASSO annual guide found')
    current = datetime.now(JST).date()
    latest = max(urls)
    rows = []
    # An upcoming guide may appear before the current year's final exam.
    for year in sorted(y for y in urls if y >= current.year or y == latest):
        result = eju_guide(fetch(urls[year]), urls[year], year)
        if year == latest or any(row['date'] >= current.isoformat() for row in result):
            rows.extend(result)
    return rows


def english_date(year, groups):
    month, day, weekday = groups
    return checked_date(year, EN_MONTHS.index(month) + 1, day, weekday)


def jlpt_sitting(heading):
    japanese = re.search(r'(\d{4})年(?:度)?第([12])回', heading)
    if japanese:
        return int(japanese[1]), int(japanese[2])
    english = re.search(r'\b(1st|2nd) JLPT in (\d{4})\b', heading, re.I)
    if english:
        return int(english[2]), int(english[1][0])
    return None


def jlpt_guide(raw, url):
    doc = Document(raw).root
    heading = unique((plain(n) for n in doc.iter() if n.get('id') == 'enTitle'), 'JEES title')
    session = jlpt_sitting(heading)
    if not session:
        raise ValueError('Unrecognized JEES sitting')
    year, sitting = session
    day_strings = []
    for group in doc.iter('dl'):
        children = list(group)
        if any(n.tag == 'dt' and re.search(r'\bN1\b', plain(n)) for n in children):
            day_strings.extend(plain(follow) for label, follow in zip(children, children[1:])
                               if label.tag == 'dt' and plain(label) == 'Test Date' and follow.tag == 'dd')
    when = re.fullmatch(EN_DAY + r',?\s*(\d{4})', unique(day_strings, 'JEES N1 exam date'))
    if not when or int(when[4]) != year:
        raise ValueError('JEES date disagrees with its sitting')
    exam = english_date(year, when.groups()[:3])
    window = unique((plain(n) for n in doc.iter('p') if re.search(r'application period\s*:', plain(n), re.I)),
                    'JEES registration window')
    match = re.search(EN_DAY + r'(?:,\s*(\d{4}))?\s*[-–—~]\s*' + EN_DAY
                      + r',?\s*(\d{4})(?:\s*\(\s*-?\s*(\d{1,2}):(\d{2})\s*\))?\s*$', window)
    if not match:
        raise ValueError('Unrecognized JEES registration window')
    opening = english_date(match[4] or match[8], match.groups()[:3])
    closing = english_date(match[8], match.groups()[4:7])
    time = checked_time(match[9], match[10]) if match[9] else None
    return dated_row('jlpt', year, sitting, exam, opening, closing, url, time)


def jlpt_closure(body, year):
    # A prefecture or only another level selling out does not close N1 nationally.
    levels = r'N[1-5](?:(?:,?\s+and\s+|,\s*|\s*&\s*)N[1-5])*'
    closed = re.search(r'(?:^|[.!?]\s+)Applications for (' + levels + r') closed at '
                       r'(\d{1,2}):(\d{2}),?\s+([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})\s*(?:[.!]|$)',
                       body, re.I)
    if closed and 'N1' in closed[1].upper():
        return (date(int(closed[6]), EN_MONTHS.index(closed[4].title()) + 1, int(closed[5])).isoformat(),
                checked_time(closed[2], closed[3]))
    closed = re.search(r'(?:^|[。!?]\s*)(?:(\d{4})年)?(\d{1,2})月(\d{1,2})日\(([月火水木金土日])(?:曜日)?\)'
                       r'\s*(\d{1,2}):(\d{2})で(N[1-5](?:[・、]N[1-5])*)の申(?:し込|込)みを締め切りました', body)
    if closed and 'N1' in closed[7]:
        return checked_date(closed[1] or year, closed[2], closed[3], closed[4]).isoformat(), checked_time(closed[5], closed[6])
    return None


def apply_closure(row, closure, source):
    day, hour = closure
    if not row['open'] <= day <= row['close']:
        raise ValueError('JEES closure is outside its published registration window')
    row.update(close=day, closeTime=hour, changeSource=source)


def fetch_jlpt(fetch, old):
    doc = Document(fetch(JLPT_INDEX)).root
    links = {same_site(JLPT_INDEX, a.get('href')) for guide in doc.iter('section') if guide.get('id') == 'guide'
             for a in guide.iter('a') if a.get('href') and jlpt_sitting(plain(a))}
    if not links:
        raise ValueError('No JLPT sitting guides')
    old_rows = {row['id']: row for row in old}
    rows = {}
    for link in sorted(links):
        row = jlpt_guide(fetch(link), link)
        year, sitting = int(row['date'][:4]), row['round']
        if (year, sitting) in rows:
            raise ValueError('Conflicting JEES sitting guides')
        previous = old_rows.get(row['id'], {})
        notice = JLPT_ARCHIVED_NOTICES.get((year, sitting))
        previous_source = previous.get('changeSource')
        if previous_source and previous_source != JLPT_INDEX:
            notice = same_site(JLPT_INDEX, previous_source)
        if notice:
            article = Document(fetch(notice)).root
            title = unique((plain(n) for n in article.iter() if n.get('id') == 'enTitle'), 'JEES notice title')
            if jlpt_sitting(title) != (year, sitting):
                raise ValueError('JEES closure is for a different sitting')
            # Its bilingual versions must agree if both contain a dated nationwide closure.
            closure = unique({v for p in article.iter('p') if (v := jlpt_closure(plain(p), year))}, 'JEES N1 closure')
            apply_closure(row, closure, notice)
        elif previous_source == JLPT_INDEX and previous.get('close') <= row['close']:
            # Older front-page notices rotate off. Preserve the previously verified closure.
            apply_closure(row, (previous['close'], previous['closeTime']), JLPT_INDEX)
        rows[(year, sitting)] = row
    for notice in doc.iter('section'):
        if notice.get('id') != 'notice':
            continue
        for group in notice.iter('dl'):
            entries = list(group)
            for title, body in zip(entries, entries[1:]):
                if title.tag != 'dt' or body.tag != 'dd':
                    continue
                heading = plain(title)
                key = jlpt_sitting(heading)
                if key not in rows or re.search(r'prefecture|test area|地区|都道府県', heading, re.I):
                    continue
                row = rows[key]
                for paragraph in body.iter('p'):
                    closure = jlpt_closure(plain(paragraph), key[0])
                    if closure and closure < (row['close'], row.get('closeTime', '23:59')):
                        apply_closure(row, closure, JLPT_INDEX)
    return sorted(rows.values(), key=lambda row: row['date'])


def toefl_lead_days(raw):
    doc = Document(raw).root
    faq = unique((n for n in doc.iter('div') if 'box_faq' in n.get('class', '').split()
                  and 'テストの申込締切日' in plain(n)), 'ETS registration FAQ')
    ordinary = re.search(r'締切は、?\s*テストの(\d+)日前\(中(\d+)日\)', plain(faq))
    late = re.search(r'空席がある場合にはテストの(\d+)日前\(中(\d+)日\)まで申込', plain(faq))
    if not ordinary or not late:
        raise ValueError('Unrecognized ETS regular/late registration rules')
    regular_days, late_days = int(ordinary[1]), int(late[1])
    if not 0 < late_days < regular_days or int(ordinary[2]) != regular_days - 1 or int(late[2]) != late_days - 1:
        raise ValueError('Inconsistent ETS registration rules')
    return regular_days, late_days


def fetch_toefl(fetch, old):
    root = Document(fetch(TOEFL_DATES)).root
    regular_days, late_days = toefl_lead_days(fetch(TOEFL_RULES))
    table = unique((t for t in root.iter('table') if t.find('thead') is not None
                    and '会場実施日' in plain(t.find('thead')) and 'TOEFL iBT' in plain(t.find('thead'))),
                   'ETS Japan test-center schedule')
    years = [int(y) for y in re.findall(r'(\d{4})年', plain(table.find('thead')))]
    if not years or len(years) > 2 or years[-1] - years[0] not in (0, 1):
        raise ValueError('Missing or ambiguous ETS schedule year')
    year, previous_month = years[0], None
    dates = []
    for tr in table.findall('./tbody/tr'):
        cells = [plain(n) for n in tr if n.tag in ('td', 'th')]
        month = re.fullmatch(r'(?:(\d{4})年)?(\d{1,2})月', cells[0]) if len(cells) == 2 else None
        if not month:
            raise ValueError('Unrecognized ETS schedule month')
        number = int(month[2])
        if previous_month is not None and number < previous_month:
            year += 1
        if month[1] and previous_month is None:
            year = int(month[1])
        if (month[1] and int(month[1]) != year) or not years[0] <= year <= years[-1]:
            raise ValueError('ETS monthly row disagrees with the table year')
        previous_month = number
        for item in re.split(r'[、,]', cells[1]):
            token = re.fullmatch(r'\s*(\d{1,2})\s*\(([月火水木金土日])(?:曜(?:日)?)?\)\s*', item)
            if not token:
                raise ValueError('Unrecognized ETS test day')
            day = checked_date(year, number, token[1], token[2])
            if dates and dates[-1] >= day:
                raise ValueError('ETS test days are repeated or out of order')
            dates.append(day)
    if not dates:
        raise ValueError('ETS schedule has no dated sessions')
    return [dict(id=f'toefl-jp-{d.isoformat()}', date=d.isoformat(), source=TOEFL_DATES,
                 regular=(d - timedelta(days=regular_days)).isoformat(),
                 close=(d - timedelta(days=late_days)).isoformat(), ruleSource=TOEFL_RULES) for d in dates]
