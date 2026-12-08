"""Refresh the public exam timetable separately from each student's handbook."""
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import threading
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from .exam_sources_cn import ChinaScheduleUnavailable, fetch_toefl_cn
from .exam_sources_jp import fetch_eju, fetch_jlpt, fetch_toefl

SOURCES = {'eju-jp': fetch_eju, 'jlpt-jp': fetch_jlpt, 'toefl-jp': fetch_toefl, 'toefl-cn': fetch_toefl_cn}
PUBLIC_HOSTS = {
    'www.jasso.go.jp', 'info.jees-jlpt.jp', 'www.jees-jlpt.jp', 'www.toefl-ibt.jp',
    'www.toefl.cn', 'news.neea.cn', 'news.neea.edu.cn', 'www.neea.cn', 'toefl.neea.cn', 'toefl-main.neea.cn',
    'www.sina.cn', 'm.weibo.cn', 'weibo.com', 'www.weibo.com',
    *{f'wx{i}.sinaimg.cn' for i in range(1, 5)},
}
SEED_PREFIX = 'window.ExamCalendarSeed = '
MAX_BYTES = 6 * 1024 * 1024


def public_url(url):
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or parsed.hostname not in PUBLIC_HOSTS or parsed.port not in (None, 443) or parsed.username is not None:
        raise ValueError('unrecognized timetable source')
    return url


class OfficialRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, public_url(newurl))


def fetch_public(url):
    with build_opener(OfficialRedirect()).open(public_url(url), timeout=12) as response:
        data = response.read(MAX_BYTES + 1)
    if not data or len(data) > MAX_BYTES:
        raise ValueError('empty or oversized source')
    return data


def verified_rows(key, rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError('no verified exam dates')
    seen = set()
    for row in rows:
        day = date.fromisoformat(row['date'])
        if not row['id'].startswith(key + '-') or row['id'] in seen:
            raise ValueError('inconsistent exam identifier')
        seen.add(row['id'])
        for field in ('source', 'ruleSource', 'changeSource', 'posterSource'):
            if row.get(field):
                public_url(row[field])
        if not row.get('source'):
            raise ValueError('missing official source')
        dates = [date.fromisoformat(row[k]) for k in ('open', 'regular', 'close') if row.get(k)]
        if sorted(dates + [day]) != dates + [day]:
            raise ValueError('inconsistent registration dates')
    return sorted(rows, key=lambda row: (row['date'], row['id']))


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


class ExamCalendar:
    def __init__(self, seed_file, cache_file, providers=None, fetch=fetch_public):
        seed = Path(seed_file).read_text(encoding='utf-8').strip()
        if not seed.startswith(SEED_PREFIX):
            raise ValueError('unrecognized timetable seed')
        self.feeds = json.loads(seed[len(SEED_PREFIX):].rstrip(';'))['feeds']
        self.cache = Path(cache_file)
        self.providers = providers if providers is not None else SOURCES
        self.news = None
        self.on_error = None
        self.fetch = fetch
        self.lock = threading.Lock()
        self.running = set()
        self.stopped = threading.Event()
        try:
            cached = json.loads(self.cache.read_text(encoding='utf-8'))['feeds']
            for key, entry in cached.items():
                if key in self.feeds and datetime.fromisoformat(entry['verifiedAt']) >= datetime.fromisoformat(self.feeds[key]['verifiedAt']):
                    if entry.get('checkedAt'):
                        datetime.fromisoformat(entry['checkedAt'])
                    entry['rows'] = verified_rows(key, entry['rows'])
                    self.feeds[key] = entry
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def refresh_one(self, key):
        with self.lock:
            old = deepcopy(self.feeds[key])
        try:
            rows = verified_rows(key, self.providers[key](self.fetch, deepcopy(old['rows'])))
            if self.news:rows=self.news.verify(key,old['rows'],rows)
            now = timestamp()
            result = {'rows': rows, 'state': 'current', 'checkedAt': now, 'verifiedAt': now}
        except Exception as exc:
            result = {**old, 'checkedAt': timestamp(), 'state': 'offline' if isinstance(exc, (OSError, ChinaScheduleUnavailable)) else 'review'}
            if self.on_error:
                self.on_error(key,exc,datetime.fromisoformat(result['checkedAt']).timestamp()+3600)
        with self.lock:
            self.feeds[key] = result
            self.running.discard(key)
            temporary = self.cache.with_suffix('.tmp')
            try:
                self.cache.parent.mkdir(parents=True, exist_ok=True)
                temporary.write_text(json.dumps({'version': 1, 'feeds': self.feeds}, ensure_ascii=False), encoding='utf-8')
                os.replace(temporary, self.cache)
            except OSError as exc:
                if self.on_error:
                    self.on_error('cache',exc,None)

    def refresh_due(self,force=False):
        now = datetime.now(timezone.utc)
        with self.lock:
            for key in self.providers:
                entry = self.feeds[key]
                checked = entry.get('checkedAt')
                interval = timedelta(hours=24 if entry.get('state') == 'current' else 1)
                if key in self.running or (not force and checked and now - datetime.fromisoformat(checked) < interval):
                    continue
                self.running.add(key)
                threading.Thread(target=self.refresh_one, args=(key,), daemon=True).start()

    def start(self):
        def monitor():
            while not self.stopped.is_set():
                self.refresh_due()
                self.stopped.wait(15 * 60)
        threading.Thread(target=monitor, daemon=True).start()

    def snapshot(self):
        with self.lock:
            feeds,refreshing=deepcopy(self.feeds),sorted(self.running)
        return {'version':1,'feeds':self.news.visible(feeds) if self.news else feeds,'refreshing':refreshing}
