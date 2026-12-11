from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from sage_cafe import cafe_handbook as hb, shiori_daily, study_journal as study
from sage_cafe.cafe_db import connection


class StudyJournalTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/'study.sqlite3'
        self.db = connection(self.path)
        self.addCleanup(self.db.close)
        hb.setup(self.db)
        self.now = datetime(2026,12,11,12,tzinfo=hb.TOKYO)
        self.learner = 'account:alice:personal.2028'

    def entry(self, start, end=None):
        return dict(id=str(uuid4()), revision=0, start=int(start.timestamp()),
                    end=int(end.timestamp()) if end else None)

    def submit(self, entry=None, learner=None):
        return study.handle(self.db,learner or self.learner,{'entry':entry} if entry else {},self.now)

    def test_cross_device_replay_edit_and_account_isolation(self):
        start = self.entry(self.now-timedelta(hours=2))
        self.submit(start)
        self.assertEqual(self.submit(start)['sessions'][0]['revision'],1)
        self.assertEqual(self.submit(learner='account:alice:personal')['sessions'][0]['id'],start['id'])
        self.assertEqual(self.submit(learner='account:bob:personal')['sessions'],[])
        finish = dict(start,revision=1,end=int(self.now.timestamp()))
        self.assertEqual(self.submit(finish)['days'][-1]['seconds'],7200)
        self.assertEqual(self.submit(start)['sessions'][0]['end'],finish['end'])
        self.assertEqual(self.submit(finish)['sessions'][0]['revision'],2)
        corrected = dict(finish,revision=2,end=finish['end']-600)
        self.submit(corrected)
        self.assertIn('conflict',self.submit(finish))
        self.assertEqual(self.submit()['days'][-1]['seconds'],6600)

    def test_simultaneous_devices_cannot_double_count(self):
        def begin(_):
            with closing(connection(self.path)) as db:
                return study.handle(db,self.learner,{'entry':self.entry(self.now)},self.now)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(begin,range(2)))
        self.assertEqual(sum('conflict' in r for r in results),1)
        self.assertEqual(len(self.submit()['sessions']),1)

    def test_day_boundary_open_entries_and_memo_recomposition(self):
        begin = self.now.replace(hour=3,minute=40)
        self.submit(self.entry(begin,begin+timedelta(minutes=40)))
        self.assertEqual([d['seconds'] for d in self.submit()['days'][-2:]],[1200,1200])
        pending = self.entry(self.now)
        self.submit(pending)
        self.assertEqual(self.submit()['days'][-1]['seconds'],1200)
        facts = study.bookmark_facts(self.db,self.learner,'2026-12-11')
        self.assertEqual(facts['minutes'],20)
        data = {'day':'2026-12-11','study':facts}
        def provider(_system,payload):
            self.assertNotIn('study',payload)
            self.assertNotIn('20 分钟',str(payload))
        card = shiori_daily.build(data,provider)
        self.assertIn('20 分钟',card['note'])
        self.assertNotIn('分钟',card['studyAside']['text'])
        updated = shiori_daily.recompose(dict(data,study=None),card)
        self.assertNotIn('分钟',updated['note'])
        self.assertNotIn('studyAside',updated)

    def test_multiple_sessions_rhythm_and_missing_days(self):
        for i in range(1,6):
            day = self.now-timedelta(days=i)
            self.submit(self.entry(day,day+timedelta(minutes=30)))
            self.submit(self.entry(day+timedelta(hours=2),day+timedelta(hours=3)))
        report = self.submit()
        self.assertEqual(report['days'][-2]['seconds'],5400)
        self.assertEqual(report['startRhythm'],{'days':5,'near':5,'minute':720})
        self.assertEqual(report['endRhythm']['minute'],900)
        self.assertEqual(report['days'][-1]['ids'],[])
        self.assertIn('conflict',self.submit(self.entry(day+timedelta(minutes=10),day+timedelta(minutes=20))))
