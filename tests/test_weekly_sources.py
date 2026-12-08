"""Offline fixtures anchored to a program and route in the nationwide handoff."""
from datetime import datetime
import sqlite3
import unittest
from unittest.mock import patch

from sage_cafe import weekly_sources as w

SCOPE = 'hokudai'
PROGRAM = 'dept-hokudai-a6058517879394'
ROOT = 'https://www.hokudai.ac.jp/admission/faculty/intl-private/'
NOTICE = 'https://www.hokudai.ac.jp/admission/new-guideline'
ROUTE = '私費外国人留学生（学部）入試'
SCOPE_QUOTE = '2028年4月入学 北海道大学 文学部 人文科学科 ' + ROUTE
JASSO = 'https://www.jasso.go.jp/ryugaku/eju/about/eju_guide/index.html'


def html(content, day=''):
    meta = f'<meta property="article:published_time" content="{day}T09:00:00+09:00">' if day else ''
    return f'<html><head><title>入学試験情報</title>{meta}</head><body><main>{content}</main></body></html>'.encode()


def quote(day):
    return '出願受付の締切日は2028年1月' + str(day) + '日17時必着です。'


def guide(day):
    return html('<h1>' + SCOPE_QUOTE + '</h1><p>' + quote(day) + '</p>')


def candidate(day):
    return dict(
        title='出愿报名截止日',
        summary='学校公布了这次出愿的截止日期和送达时间。',
        kind='deadline',
        quote=quote(day),
        program_ids=[PROGRAM],
        scope_quote=SCOPE_QUOTE,
        intake='2028-04',
        route=ROUTE,
        event_key='application_close',
        date=f'2028-01-{day:02d}',
    )


def moment(day, hour=3):
    return datetime(2026, 12, day, hour, tzinfo=w.TOKYO)


class WeeklyTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:', isolation_level=None)
        self.addCleanup(self.db.close)
        self.db.execute('CREATE TABLE intake_scopes(entry_year,scope_id,checked_at)')
        self.db.execute(
            'CREATE TABLE intake_programs(entry_year,scope_id,program_id,faculty_ja,department_ja,major_ja)'
        )
        self.db.execute('INSERT INTO intake_scopes VALUES(2028,?,?)', (SCOPE, '2026-12-07T01:00:00+09:00'))
        self.db.execute('INSERT INTO intake_programs VALUES(2028,?,?,?,?,NULL)', (SCOPE, PROGRAM, '文学部', '人文科学科'))
        self.pages = {ROOT: html('<p>私費外国人留学生の学部入試に関するお知らせを掲載します。</p>')}
        self.calls = []
        self.extracts = []
        self.scopes = {SCOPE: [ROOT]}
        self.selected = {SCOPE: {PROGRAM: [ROUTE]}}

    def fetch(self, url):
        self.calls.append(url)
        v = self.pages[url]
        if isinstance(v, Exception):
            raise v
        return v

    def run_week(self, now, model=None):
        def call(scope, url, body):
            self.extracts.append((scope, url))
            return model(scope, url, body) if model else []

        return w.collect(self.db, self.scopes, now, fetch=self.fetch, extract=call)

    def first(self):
        self.run_week(moment(7))
        self.pages[ROOT] = html(
            '<p>私費外国人留学生の学部入試に関するお知らせを掲載します。</p><ul>' f'<li><a href="{NOTICE}">私費外国人留学生募集要項</a></li></ul>'
        )
        self.pages[NOTICE] = guide(20)
        self.run_week(moment(14), lambda s, u, t: [candidate(20)] if u == NOTICE else [])
        self.assertEqual(len(w.calendar_for(self.db, self.selected)), 1)

    def test_initial_scan_uses_handoff_and_published_date(self):
        old = ROOT + 'old'
        recent = ROOT + 'recent'
        self.pages[ROOT] = html(
            f'<ul><li>2025年8月7日 <a href="{old}">留学生募集要項</a></li>'
            f'<li>2026年12月9日 <a href="{recent}">留学生の入試情報</a></li>'
            '<li><a href="https://unrelated.example.org/path">外国人入試変更</a></li></ul>'
        )
        self.pages[old] = guide(10)
        self.pages[recent] = guide(15)
        result = self.run_week(moment(14), lambda s, u, t: [candidate(15)] if u == recent else [])
        self.assertEqual(result['failed'], 0)
        self.assertEqual(set(self.extracts), {(SCOPE, recent)})
        self.assertEqual(set(self.calls), {ROOT, old, recent})
        self.assertEqual(w.calendar_for(self.db, self.selected)[0]['date'], '2028-01-15')

    def test_new_same_host_link_gets_verified_once_and_routes_are_private(self):
        self.first()
        self.assertEqual(w.calendar_for(self.db, {SCOPE: [PROGRAM]}), [])
        self.assertFalse(w.news_for(self.db, {SCOPE: {PROGRAM: ['另一选拔路线']}}, [], '2026-12-01'))
        self.assertFalse(w.news_for(self.db, {'utokyo': [PROGRAM]}, [], '2026-12-01'))
        self.assertEqual(len(w.news_for(self.db, {SCOPE: [PROGRAM]}, [], '2026-12-01')), 1)
        n = len(self.extracts)
        self.run_week(moment(21), lambda *_: self.fail('same document sent to model'))
        self.assertEqual(n, len(self.extracts))

    def test_changed_date_pauses_old_reminder_until_owner_decides(self):
        self.first()
        event_id = w.calendar_for(self.db, self.selected)[0]['event_id']
        self.pages[NOTICE] = guide(18)
        self.run_week(moment(21), lambda s, u, t: [candidate(18)] if u == NOTICE else [])
        rows = w.pending_reviews(self.db)
        self.assertEqual(len(rows), 1)
        self.assertEqual(w.calendar_for(self.db, self.selected), [])
        w.decide(self.db, rows[0]['id'], True, moment(21, 5))
        approved = w.calendar_for(self.db, self.selected)
        self.assertEqual([(e['event_id'], e['date']) for e in approved], [(event_id, '2028-01-18')])
        w.decide(self.db, rows[0]['id'], True, moment(21, 5))

    def test_disappearing_exact_deadline_creates_review_instead_of_stale_countdown(self):
        self.first()
        self.pages[NOTICE] = html('<p>' + SCOPE_QUOTE + '。出願要項は改めてお知らせします。</p>')
        self.run_week(moment(21))
        pending = w.pending_reviews(self.db)
        self.assertEqual(len(pending), 1)
        self.assertEqual(w.calendar_for(self.db, self.selected), [])
        w.decide(self.db, pending[0]['id'], False, moment(21, 9))
        self.assertEqual(len(w.calendar_for(self.db, self.selected)), 1)

    def test_model_failure_and_fetch_failure_keep_last_verified_version(self):
        self.first()
        self.pages[NOTICE] = guide(18)

        def unavailable(*args):
            raise TimeoutError('provider')

        response = self.run_week(moment(21), unavailable)
        self.assertGreater(response['failed'], 0)
        self.assertEqual(w.calendar_for(self.db, self.selected)[0]['date'], '2028-01-20')
        self.assertNotIn(SCOPE, w.due_retries(self.db, moment(21, 3)))
        self.assertIn(SCOPE, w.due_retries(self.db, moment(21, 4)))
        self.run_week(
            moment(21, 4),
            lambda s, u, t: [dict(candidate(18), quote='official text that does not appear anywhere')],
        )
        self.assertIn(SCOPE, w.due_retries(self.db, moment(21, 10)))
        self.pages[NOTICE] = OSError('official site temporarily unavailable')
        self.run_week(moment(21, 10))
        self.assertEqual(w.calendar_for(self.db, self.selected)[0]['date'], '2028-01-20')
        self.pages[NOTICE] = guide(18)
        self.run_week(moment(22, 11), lambda s, u, t: [candidate(18)] if u == NOTICE else [])
        self.assertEqual(len(w.pending_reviews(self.db)), 1)

    def test_wrong_scope_tentative_deadlines_and_tightening_require_review(self):
        raw = candidate(15)
        fixtures = [
            (dict(raw, scope_quote='2028年4月入学 大学院 留学生', program_ids=[PROGRAM]), '2028年4月入学 大学院 留学生'),
            (dict(raw, quote='出願締切は2028年1月15日を予定しています。'), '出願締切は2028年1月15日を予定しています。'),
            (dict(raw, kind='news', quote='令和10年度より募集停止となります。'), '令和10年度より募集停止となります。'),
        ]
        self.pages[ROOT] = html(
            '<h1>' + SCOPE_QUOTE + '</h1><p>' + quote(15) + '</p><p>' + ' '.join(s for _, s in fixtures) + '</p>',
            '2026-12-12',
        )
        self.run_week(moment(14), lambda *_: [v for v, _ in fixtures])
        self.assertEqual(len(w.pending_reviews(self.db)), 3)
        self.assertFalse(w.calendar_for(self.db, self.selected))

    def test_december_news_from_exam_does_not_create_a_second_exam_session(self):
        self.scopes = {'eju-jp': [JASSO]}
        text = '日本留学試験の国内会場についてお知らせします。'
        self.pages[JASSO] = html('<p>' + text + '</p>', '2026-12-10')
        self.run_week(
            moment(14), lambda *_: [dict(title='日本 EJU 考场通知', summary='JASSO 更新了国内考场说明。', kind='news', quote=text)]
        )
        self.assertFalse(w.news_for(self.db, {}, ['toefl-cn'], '2026-12-01'))
        self.assertEqual(w.news_for(self.db, {}, ['eju-jp'], '2026-12-01')[0]['url'], JASSO)
        self.assertFalse(w.calendar_for(self.db, {}))

    def test_pdf_documents_use_dedicated_text_extraction(self):
        self.scopes = {'eju-jp': [JASSO]}
        target = 'https://www.jasso.go.jp/ryugaku/eju/guide.pdf'
        self.pages[JASSO] = html(f'<p>2026年12月10日 <a href="{target}">EJU 入学試験資料 PDF</a></p>')
        self.pages[target] = b'%PDF-1.4 mock'
        text = '2027年度日本留学試験の国内会場についてお知らせします。'
        with patch.object(w, '_pdf', return_value=text) as reader:
            self.run_week(
                moment(14), lambda *_: [dict(title='考场说明', summary='日本国内考场说明已发布。', kind='news', quote=text)]
            )
        reader.assert_called_once_with(self.pages[target])
        self.assertEqual(len(w.news_for(self.db, {}, ['eju-jp'], '2026-12-01')), 1)

    def test_confirmed_routes_and_archived_originals_are_available_to_reviewers(self):
        self.first()
        routes = w.available_routes(self.db, {SCOPE: [PROGRAM]})[0]
        self.assertEqual(routes['options'], [{'name': w._text(ROUTE), 'round': ''}])
        news = w.news_for(self.db, {SCOPE: [PROGRAM]}, [], '2026-12-07')[0]
        self.assertEqual(news['published'], '')
        self.assertTrue(news['noticed'].startswith('2026-12-14'))
        self.pages[NOTICE] = guide(18)
        self.run_week(moment(21), lambda s, u, t: [candidate(18)] if u == NOTICE else [])
        self.assertEqual(w.available_routes(self.db, {SCOPE: [PROGRAM]}), [])
        review = w.pending_reviews(self.db)[0]
        self.assertEqual(review['previous']['date'], '2028-01-20')
        self.assertNotEqual(review['previous']['source_digest'], review['source_digest'])
        import zlib

        archived = self.db.execute(
            'SELECT body_zlib FROM weekly_versions WHERE digest=?', (review['previous']['source_digest'],)
        ).fetchone()[0]
        self.assertIn(quote(20), zlib.decompress(archived).decode())

    def test_same_day_release_after_the_handoff_and_since_date_have_separate_meanings(self):
        self.pages[ROOT] = html('<p>' + SCOPE_QUOTE + '</p><p>' + quote(20) + '</p>', '2026-12-07')
        self.run_week(moment(7, 10), lambda *_: [candidate(20)])
        value = w.news_for(self.db, {SCOPE: [PROGRAM]}, [], '2026-12-07')[0]
        self.assertEqual(value['published'], '2026-12-07T09:00:00+09:00')
        self.assertEqual(value['noticed'], '2026-12-07T10:00:00+09:00')
        self.assertEqual(w.news_for(self.db, {SCOPE: [PROGRAM]}, [], '2026-12-08'), [])

    def test_secondary_platform_comments_do_not_become_evidence(self):
        from sage_cafe import exam_sources_cn as china

        text = '2027年全年托福考试官方报名事项于今天公布。'
        source = html(
            '<div class="username">TOEFL托福考试官方</div><div class="user-meta">26-12-04 11:37 微博认证：托福考试官方微博</div>'
            '<article class="article-content">' + text + '</article><div class="comment">留言里填写的虚构日期</div>'
        )
        body, _, day = w._document(source, china.POST_2027, {'www.sina.cn'})
        self.assertEqual(body, text)
        self.assertEqual(day, '2026-12-04')
        with self.assertRaises(ValueError):
            w._document(source.replace('TOEFL托福考试官方'.encode(), '转发账号'.encode()), china.POST_2027, {'www.sina.cn'})

    def test_deadline_change_mislabeled_as_general_news_still_waits_for_review(self):
        self.first()
        self.pages[NOTICE] = guide(18)
        mislabeled = dict(candidate(18), kind='news')
        self.run_week(moment(21), lambda s, u, t: [mislabeled] if u == NOTICE else [])
        self.assertEqual(w.news_for(self.db, self.selected, [], '2026-12-20'), [])
        self.assertEqual(len(w.pending_reviews(self.db)), 1)
        self.assertEqual(w.calendar_for(self.db, self.selected), [])

    def test_untrusted_urls_and_http_campus(self):
        for url in (
            'https://127.0.0.1/',
            'https://[::1]/',
            'https://u@www.hokudai.ac.jp/',
            'http://www.hokudai.ac.jp/',
        ):
            self.assertIsNone(w._url(url))
        self.assertFalse(w._permitted('https://www.hokudai.ac.jp.example.org/', {'www.hokudai.ac.jp'}))
        self.assertTrue(w._permitted('https://www.econ.hokudai.ac.jp/', {'www.hokudai.ac.jp'}))
        self.assertTrue(w._url('http://www.fwu.ac.jp/exam_info/'))
