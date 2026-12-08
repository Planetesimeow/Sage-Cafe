"""Offline checks for NEEA annual tables and the verified ETS China account."""
from copy import deepcopy
from hashlib import sha256
from unittest import TestCase, main
from unittest.mock import patch

from sage_cafe import exam_sources_cn as cn


RULES = '考前2天停止报名。考试日为8月8日，常规报名将在8月1日零时截止。8月6日零时起停止报名。'.encode()
PHOTO = 'https://wx2.sinaimg.cn/middle/calendar.jpg'
POST_NEXT = 'https://www.sina.cn/news/detail/123456789.html'
TABLE_NEXT = 'https://news.neea.cn/TOEFL/1/annual2028.html'


def article(year, announcement, counts, photo=PHOTO, extra=''):
    return (f'<div class="username">{cn.ACCOUNT}</div><div class="user-meta">微博认证：托福考试官方微博</div>'
            f'<article class="article-content">{announcement}，{year}年托福iBT®考位正式开放报名！'
            f'全年共{counts[0]}个考试日期、{counts[1]}个考试场次。'
            f'<div class="image-grid"><img src="{photo}"/></div>{extra}</article>').encode()


def feed(year, link):
    return (f'<a class="post-link" href="{link}"><div class="uname">{cn.ACCOUNT}</div>'
            f'<div class="post-text">{year}年托福考位开放报名，全年考试日历已公布。</div></a>').encode()


def table(rows, year=2028):
    body = ''.join(f'<tr><td>{n}</td><td>{day}</td><td>{window}</td></tr>' for n, day, window in rows)
    return (f'<main><h2>{year}年托福网考<sup>®</sup>报名有关安排</h2>'
            f'经与ETS协商，{year}年托福网考®考位将于12月3日10时开放。'
            f'<table><tr><td>序号</td><td>考试时间</td><td>报名时间</td></tr>{body}</table></main>').encode()


class ChinaTOEFLTests(TestCase):
    def setUp(self):
        self.assets = {
            cn.RULES: RULES,
            cn.FEED: feed(2027, cn.POST_2027),
            cn.POST_2027: article(2027, '2026年12月4日（周五）上午10点', (41, 55)),
            PHOTO: b'reviewed calendar fixture',
        }
        self.fetches = []
        self.window = '2027年12月3日—2028年1月6日'
        # Only the checksum is substituted. The month/day transcription is the real ETS list.
        allowed = {sha256(self.assets[PHOTO]).hexdigest()}
        self.allow = patch.object(cn, 'POSTER_2027_HASHES', allowed)
        self.allow.start()
        self.addCleanup(self.allow.stop)

    def fetch(self, url):
        self.fetches.append(url)
        if url not in self.assets:
            raise OSError('HTTP 403')
        return self.assets[url]

    def test_existing_poster_and_unavailable_historical_table(self):
        old = [{'id': 'toefl-cn-2026-12-26-pm', 'date': '2026-12-26', 'slot': 'pm', 'source': cn.ANNUAL_TABLE}]
        self.assets[cn.ANNUAL_TABLE] = b'<html><title>403 Forbidden</title></html>'
        result = cn.fetch_toefl_cn(self.fetch, old)
        self.assertEqual(len(result), 56)
        self.assertEqual(result[0], old[0])
        self.assertEqual(len({r['date'] for r in result[1:]}), 41)
        morning, afternoon = result[1:3]
        self.assertEqual(morning['date'], '2027-01-09')
        self.assertEqual(morning['id'], 'toefl-cn-2027-01-09-am')
        self.assertEqual(afternoon['slot'], 'pm')
        self.assertEqual((morning['open'], morning['openTime']), ('2026-12-04', '10:00'))
        self.assertEqual((morning['regular'], morning['regularTime']), ('2027-01-02', '00:00'))
        self.assertEqual((morning['close'], morning['closeTime']), ('2027-01-07', '00:00'))
        self.assertEqual(morning['ruleSource'], cn.RULES)
        self.assertEqual(morning['posterHash'], sha256(self.assets[PHOTO]).hexdigest())
        self.assertEqual(result, cn.fetch_toefl_cn(self.fetch, result))

    def test_new_official_table_is_discovered_with_exact_slots_and_deadlines(self):
        self.assets[cn.BOOKING] = (f'<a href="{TABLE_NEXT}">2028年托福网考报名有关安排</a>'
                                   '<a href="https://example.org/TOEFL/1/annual.html">'
                                   '2029年托福网考报名有关安排</a>').encode()
        self.assets[TABLE_NEXT] = table([(1, '2028年1月9日上午场', self.window),
                                         (2, '2028年1月9日下午场', self.window)])
        result = cn.fetch_toefl_cn(self.fetch, [])
        self.assertEqual(len(result), 57)
        self.assertEqual([r['slot'] for r in result[-2:]], ['am', 'pm'])
        self.assertEqual(result[-1]['source'], TABLE_NEXT)
        self.assertEqual(result[-1]['open'], '2027-12-03')
        self.assertEqual(result[-1]['close'], '2028-01-07')
        self.assertFalse(any('example.org' in url for url in self.fetches))

    def test_new_poster_does_not_overwrite_the_last_verified_snapshot(self):
        old = cn.fetch_toefl_cn(self.fetch, [])
        snapshot = deepcopy(old)
        self.assets[cn.FEED] = feed(2028, POST_NEXT)
        self.assets[POST_NEXT] = article(2028, '2027年12月3日上午10点', (1, 2))
        with self.assertRaisesRegex(cn.ChinaScheduleNeedsReview, '2028.*待核验'):
            cn.fetch_toefl_cn(self.fetch, old)
        self.assertEqual(old, snapshot)

    def test_new_announcements_can_link_to_an_independently_verified_neea_table(self):
        self.assets[cn.FEED] = feed(2028, POST_NEXT)
        link = f'<a href="{TABLE_NEXT}">2028年托福网考报名有关安排</a>'
        self.assets[POST_NEXT] = article(2028, '2027年12月3日上午10点', (1, 2), extra=link)
        self.assets[TABLE_NEXT] = table([(1, '2028年1月9日上午场', self.window),
                                         (2, '2028年1月9日下午场', self.window)])
        result = cn.fetch_toefl_cn(self.fetch, [])
        self.assertEqual(result[-1]['source'], TABLE_NEXT)
        self.assets[POST_NEXT] = article(2028, '2027年12月3日上午10点', (1, 1), extra=link)
        with self.assertRaisesRegex(cn.ChinaScheduleNeedsReview, '公告不一致'):
            cn.fetch_toefl_cn(self.fetch, result)

    def test_rolling_table_keeps_old_year_and_two_sources_survive_a_later_outage(self):
        from datetime import date, timedelta
        previous = cn.fetch_toefl_cn(self.fetch, [])
        def chinese(day):
            return f'{day.year}年{day.month}月{day.day}日'
        entries = []
        for i, row in enumerate(previous, 1):
            day = date.fromisoformat(row['date'])
            entries.append((i, chinese(day) + ('上午场' if row['slot'] == 'am' else '下午场'),
                            '2026年12月4日—' + chinese(day - timedelta(days=3))))
        self.assets[cn.ANNUAL_TABLE] = table(entries, 2027).replace('12月3日10时'.encode(), '12月4日10时'.encode())
        history = {'id':'toefl-cn-2026-12-26-am','date':'2026-12-26','slot':'am','source':cn.ANNUAL_TABLE}
        result = cn.fetch_toefl_cn(self.fetch, [history] + previous)
        self.assertTrue(result[0]['sourceArchive'])
        self.assertNotIn('sourceArchive', history)
        self.assertEqual(result[-1]['source'], cn.ANNUAL_TABLE)
        self.assertEqual(result[-1]['posterSource'], cn.POST_2027)
        self.assertEqual(result[-1]['poster'], PHOTO)
        del self.assets[PHOTO]
        self.assertEqual(result, cn.fetch_toefl_cn(self.fetch, result))
        del self.assets[cn.ANNUAL_TABLE]
        with self.assertRaises(cn.ChinaScheduleUnavailable):
            cn.fetch_toefl_cn(self.fetch, result)
        self.assets[PHOTO] = b'reviewed calendar fixture'
        self.assertEqual(result, cn.fetch_toefl_cn(self.fetch, result))

    def test_changed_or_truncated_official_table_cannot_remove_booked_sessions(self):
        self.assets[cn.BOOKING] = f'<a href="{TABLE_NEXT}">2028年托福网考报名有关安排</a>'.encode()
        self.assets[TABLE_NEXT] = table([(1, '2028年1月9日上午场', self.window),
                                         (2, '2028年1月9日下午场', self.window)])
        old = cn.fetch_toefl_cn(self.fetch, [])
        self.assets[TABLE_NEXT] = table([(1, '2028年1月9日上午场', self.window)])
        with self.assertRaisesRegex(cn.ChinaScheduleNeedsReview, '场次减少'):
            cn.fetch_toefl_cn(self.fetch, old)
        self.assets[TABLE_NEXT] = table([(1, '2028年1月9日上午场', self.window)]).split(b'</table>')[0]
        with self.assertRaisesRegex(cn.ChinaScheduleNeedsReview, '下载不完整'):
            cn.fetch_toefl_cn(self.fetch, old)

    def test_outages_rule_drift_and_untrusted_images_stay_distinct(self):
        del self.assets[cn.RULES]
        with self.assertRaises(cn.ChinaScheduleUnavailable):
            cn.fetch_toefl_cn(self.fetch, [])
        self.assets[cn.RULES] = '报名截止规则已经变更'.encode()
        with self.assertRaises(cn.ChinaScheduleNeedsReview):
            cn.fetch_toefl_cn(self.fetch, [])
        self.assets[cn.RULES] = RULES
        self.assets[cn.POST_2027] = article(2027, '2026年12月4日上午10点', (41, 55),
                                             photo='https://example.org/forged.png')
        with self.assertRaises(cn.ChinaScheduleNeedsReview):
            cn.fetch_toefl_cn(self.fetch, [])
        self.assertFalse(any('example.org' in url for url in self.fetches))


if __name__ == '__main__':
    main()
