import unittest

from sage_cafe import exam_sources_jp as source


ETS_TABLE = """<table><thead><tr><td>2026年-2027年 TOEFL iBT 会場実施日</td></tr></thead>
<tbody><tr><td>12月</td><td>23(水)</td></tr>
<tr><td>2027年1月</td><td>6(水)、9(土)</td></tr></tbody></table>"""
ETS_RULES = """<div class="box_faq"><p>テストの申込締切日はいつですか</p>
<p>受験料での締切は、テストの7日前（中6日）です。<br>空席がある場合にはテストの2日前（中1日）まで申込を受け付けています。</p></div>"""
EJU_GUIDE = """<h1>2027年度 日本留学試験 実施要項</h1>
<dl><dt>第1回</dt><dd>2027年6月20日（日曜日）</dd><dt>第2回</dt><dd>2027年11月14日（日曜日）</dd></dl>
<dl><dt>2）受付期間</dt><dd>＜国内＞</dd>
<dd>（第1回）2027年2月15日（月曜日）から3月11日（木曜日）17時まで</dd>
<dd>（第2回）2027年7月12日（月曜日）から8月5日（木曜日）17時まで</dd>
<dd>＜国外＞</dd><dd>（第1回）2027年2月15日（月曜日）から3月11日（木曜日）まで</dd></dl>"""
EJU_URL = source.EJU_INDEX.replace('index.html', '2027.html')
JLPT_URL = source.JLPT_INDEX + 'info/2026-2jisshiannnai.html'
JLPT_HOME = """<section id="guide"><a href="/info/2026-2jisshiannnai.html">The 2nd JLPT in 2026 (December)</a></section>"""
JLPT_GUIDE = """<div id="enTitle">The 2nd JLPT in 2026 (December)</div>
<dl><dt>Test Date</dt><dd>December 6 (Sun), 2026</dd><dt>N1・N2</dt><dd>Test starts at 9:10</dd></dl>
<p>①Application period: <strong>August 24 (Mon) &#8211; September 7 (Mon), 2026 (-17:00)</strong></p>
<p>Scores in late January 2027</p>"""
JLPT_CLOSED = """<div id="enTitle">About Applications for the 2nd JLPT in 2026 (December): N1 and N2</div>
<p>Applications for N1 and N2 closed at 12:00, August 31, 2026. Applications for N1 and N2 will not reopen.</p>
<p>8月31日(月)12:00でN1・N2の申し込みを締め切りました。</p>"""


def reader(documents):
    return lambda url: documents[url].encode('utf-8')


class JapanExamSourcesTest(unittest.TestCase):
    def test_eju_discovers_both_domestic_rounds(self):
        index = '<a href="2027.html">2027年度 日本留学試験 実施要項</a>'
        rows = source.fetch_eju(reader({source.EJU_INDEX: index, EJU_URL: EJU_GUIDE}), [])
        self.assertEqual([(r['id'], r['date'], r['open'], r['close'], r['closeTime']) for r in rows], [
            ('eju-jp-2027-1', '2027-06-20', '2027-02-15', '2027-03-11', '17:00'),
            ('eju-jp-2027-2', '2027-11-14', '2027-07-12', '2027-08-05', '17:00'),
        ])
        with self.assertRaises(ValueError):
            source.eju_guide(EJU_GUIDE.replace('＜国内＞', '＜国外＞').encode(), EJU_URL, 2027)

    def test_jlpt_discovers_guide_and_applies_confirmed_n1_closure(self):
        archived = source.JLPT_ARCHIVED_NOTICES[(2026, 2)]
        docs = {source.JLPT_INDEX: JLPT_HOME, JLPT_URL: JLPT_GUIDE, archived: JLPT_CLOSED}
        row, = source.fetch_jlpt(reader(docs), [])
        self.assertEqual((row['id'], row['date'], row['open'], row['close'], row['closeTime'], row['changeSource']),
                         ('jlpt-jp-2026-2', '2026-12-06', '2026-08-24', '2026-08-31', '12:00', archived))
        with self.assertRaises(ValueError):
            source.fetch_jlpt(reader(dict(docs, **{archived: JLPT_CLOSED.replace('August 31', 'August 30')})), [])

    def test_jlpt_closure_survives_front_page_news_rotation(self):
        july_url = source.JLPT_INDEX + 'info/2026-1jisshiannai.html'
        home = JLPT_HOME.replace('2nd', '1st').replace('/info/2026-2jisshiannnai.html', '/info/2026-1jisshiannai.html')
        guide = JLPT_GUIDE.replace('2nd', '1st').replace('December 6 (Sun)', 'July 5 (Sun)')
        guide = guide.replace('August 24 (Mon) &#8211; September 7 (Mon)', 'March 17 (Tue) &#8211; April 7 (Tue)')
        notice = ('<section id="notice"><dl><dt>About Applications for the 1st JLPT in 2026</dt>'
                  '<dd><p>Applications for N3 and N4 closed at 12:00, March 25, 2026.</p>'
                  '<p>Applications for N1 and N2 closed at 12:00, March 31, 2026.</p></dd></dl></section>')
        docs = {source.JLPT_INDEX: home + notice, july_url: guide}
        row, = source.fetch_jlpt(reader(docs), [])
        self.assertEqual((row['close'], row['changeSource']), ('2026-03-31', source.JLPT_INDEX))
        docs[source.JLPT_INDEX] = home
        self.assertEqual(source.fetch_jlpt(reader(docs), [row]), [row])

    def test_toefl_cross_year_deadlines_using_japan_rules(self):
        rows = source.fetch_toefl(reader({source.TOEFL_DATES: ETS_TABLE, source.TOEFL_RULES: ETS_RULES}), [])
        self.assertEqual([r['date'] for r in rows], ['2026-12-23', '2027-01-06', '2027-01-09'])
        self.assertEqual((rows[1]['regular'], rows[1]['close']), ('2026-12-30', '2027-01-04'))
        self.assertNotIn('open', rows[1])
        self.assertNotIn('closeTime', rows[1])

    def test_toefl_invalid_weekday_broken_date_and_unverified_rule_raise(self):
        for dates, rules in [(ETS_TABLE.replace('23(水)', '23(土)'), ETS_RULES),
                             (ETS_TABLE.replace('9(土)', '調整中'), ETS_RULES),
                             (ETS_TABLE.replace('2027年1月', '2028年1月'), ETS_RULES),
                             (ETS_TABLE, ETS_RULES.replace('7日前', '8日前'))]:
            with self.subTest(dates=dates, rules=rules), self.assertRaises(ValueError):
                source.fetch_toefl(reader({source.TOEFL_DATES: dates, source.TOEFL_RULES: rules}), [])

    def test_result_dates_and_other_exam_levels_are_excluded(self):
        with self.assertRaises(ValueError):
            source.fetch_jlpt(reader({source.JLPT_INDEX: '<p>Scores available in January 2027</p>'}), [])
        self.assertIsNone(source.jlpt_closure('Applications for N3, N4 and N5 closed at 12:00, August 27, 2026.', 2026))
        self.assertIsNone(source.jlpt_closure('Applications for N1 in Tokyo closed at 12:00, August 31, 2026.', 2026))


if __name__ == '__main__':
    unittest.main()
