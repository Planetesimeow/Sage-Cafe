import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from sage_cafe.exam_calendar import ExamCalendar, public_url

SEED = Path(__file__).resolve().parents[1] / 'public/exam-calendar-seed.js'


class CalendarCacheTests(unittest.TestCase):
    def test_interrupted_or_invalid_refresh_retains_each_verified_calendar(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / 'exam-calendar.json'
            service = ExamCalendar(SEED, cache, providers={})
            original = service.snapshot()['feeds']['eju-jp']['rows']
            def dropped(fetch, old):
                old.clear()
                raise OSError('connection interrupted')
            service.providers['eju-jp'] = dropped
            service.refresh_one('eju-jp')
            entry = service.snapshot()['feeds']['eju-jp']
            self.assertEqual(entry['rows'], original)
            self.assertEqual(entry['state'], 'offline')
            service.providers['eju-jp'] = lambda fetch, old: [old[0],old[0]]
            service.refresh_one('eju-jp')
            reopened = ExamCalendar(SEED, cache, providers={}).snapshot()['feeds']
            self.assertEqual(reopened['eju-jp']['rows'], original)
            self.assertEqual(reopened['eju-jp']['state'], 'review')
            self.assertEqual(reopened['jlpt-jp']['state'], 'current')
            service.providers['eju-jp'] = lambda fetch, old: old
            service.refresh_one('eju-jp')
            self.assertEqual(json.loads(cache.read_text())['feeds']['eju-jp']['state'], 'current')
            with patch('sage_cafe.exam_calendar.threading.Thread') as thread:
                service.refresh_due()
                thread.assert_not_called()

    def test_only_public_source_hosts_can_be_contacted(self):
        with self.assertRaises(ValueError):
            public_url('https://localhost/redirect')
        self.assertTrue(public_url('https://www.jasso.go.jp/').startswith('https://'))
