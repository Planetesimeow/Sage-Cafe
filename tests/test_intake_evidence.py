import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from admissions.intake_evidence import public_coverage, school_sources, setup

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'admissions/intakes.json'


class NationwideEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = sqlite3.connect(':memory:')
        cls.addClassCleanup(cls.db.close)
        setup(cls.db, ROOT)
        cls.edition = next(e for e in json.loads(MANIFEST.read_text())['editions'] if e['year'] == 2028)

    def test_release_matches_real_directory_and_repeat_import_preserves_work(self):
        db = self.db
        self.assertEqual(db.execute("SELECT COUNT(*) FROM intake_scopes WHERE kind='admission'").fetchone()[0], 827)
        self.assertEqual(db.execute('SELECT count(*) FROM intake_programs').fetchone()[0], 6320)
        self.assertEqual(db.execute('SELECT count(*) FROM intake_candidates').fetchone()[0], 354)
        self.assertEqual(db.execute('SELECT count(*) FROM intake_proposals').fetchone()[0], 677)
        before = db.total_changes
        setup(db, ROOT)
        self.assertEqual(before, db.total_changes)
        rows = db.execute("SELECT raw_fact FROM intake_candidates WHERE fact_kind='university_event'")
        facts = [json.loads(r[0]) for r in rows]
        self.assertEqual(len(facts), 34)
        self.assertEqual({f['timing']['precision'] for f in facts}, {'relative', 'month'})
        self.assertTrue(all(f['certainty'] == 'tentative' and f['evidence'] for f in facts))

    def test_scoped_urls_stay_with_the_selected_school_and_exclude_exam_scopes(self):
        pid = self.db.execute("SELECT program_id FROM intake_programs WHERE scope_id='utokyo' LIMIT 1").fetchone()[0]
        urls = school_sources(self.db, 'utokyo', [pid])
        self.assertGreater(len(urls), 0)
        self.assertLessEqual(len(urls), 6)
        self.assertEqual(len(urls), len(set(urls)))
        self.assertTrue(all('u-tokyo.ac.jp/' in u and '#' not in u for u in urls))
        self.assertFalse(urls[0].endswith('.pdf'))
        legacy = self.db.execute("SELECT DISTINCT scope_id FROM intake_source_urls WHERE url LIKE 'http://%'").fetchall()
        self.assertEqual(legacy, [('f140210110625',)])
        self.assertIn('http://www.fwu.ac.jp/exam_info/2027/', school_sources(self.db, 'f140210110625'))
        self.assertEqual(self.db.execute('SELECT COUNT(DISTINCT scope_id) FROM intake_source_urls').fetchone()[0], 827)
        self.assertEqual(school_sources(self.db, 'jasso-eju-2027'), [])
        self.assertEqual(school_sources(self.db, 'utokyo', [pid], 2027), [])
        self.assertEqual(school_sources(self.db, 'utokyo', ['not-a-tokyo-program']), school_sources(self.db, 'utokyo'))

    def test_browser_index_keeps_status_separate_from_published_dates(self):
        text = (ROOT/'public/intake-data.js').read_text()
        data = json.loads(text.split('window.SageIntakes=', 1)[1].strip().rstrip(';'))
        public = data['coverage']['2028']
        self.assertEqual(public, public_coverage(MANIFEST, self.edition))
        self.assertEqual(len(public['programs']), 6320)
        self.assertEqual(len(public['schools']), 827)
        self.assertNotIn('jasso-eju-2027', public['schools'])
        self.assertEqual({group['state'] for group in public['groups']}, {'partial', 'none_found','documented','outside_scope'})
        self.assertFalse(data['routes'])
        self.assertFalse(data['links'])

    def test_changed_archive_fails_without_damaging_previous_edition(self):
        edition = json.loads(json.dumps(self.edition))
        for key in ('assignment', 'return'):
            entry = edition['evidence'][key]
            entry['path'] = str((MANIFEST.parent / entry['path']).resolve())
        edition['evidence']['return']['sha256'] = '0' * 64
        with tempfile.TemporaryDirectory() as work:
            dest = Path(work)/'admissions'
            dest.mkdir()
            (dest/'intakes.json').write_text(json.dumps({'editions':[edition]}))
            with self.assertRaisesRegex(ValueError, '回包版本'):
                setup(self.db, work)
        self.assertEqual(self.db.execute('SELECT count(*) FROM intake_candidates').fetchone()[0], 354)

if __name__ == '__main__':
    unittest.main()
