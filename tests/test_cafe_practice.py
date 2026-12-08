"""Regression tests for the café adapter using the original engine and an isolated bank."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cafe_server import connection, prepare_database, request_progress, run_action
from practice_engine import bank
from practice_engine.deepseek import ServiceError
from practice_engine.items import Invalid


class CafePracticeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'bank.sqlite3'
        prepare_database(self.path)
        self.db = connection(self.path)
        self.addCleanup(self.db.close)
        mock = patch.object(bank, 'Flash', side_effect=ServiceError('offline test'))
        self.provider = mock.start()
        self.addCleanup(mock.stop)

    def test_repeated_startup_keeps_reference_rows_and_empty_student_history(self):
        prepare_database(self.path)
        self.assertEqual(dict(self.db.execute('SELECT state,COUNT(*) FROM items GROUP BY state')),
                         {'approved': 15, 'draft': 6})
        for table in ('exposures', 'scores', 'generation_requests'):
            self.assertEqual(self.db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0], 0)

    def test_fetch_grade_and_resume_use_the_same_student_option_order(self):
        # Attach a reviewed reference item to a learner as a deterministic delivery fixture.
        for track in ('eju', 'toefl'):
            with self.subTest(track=track):
                req = 'test-request-'+track
                row = self.db.execute("SELECT * FROM items WHERE state='approved' AND track=? LIMIT 1", (track,)).fetchone()
                item = json.loads(row['body'])
                student = 'personal.2028'
                with bank.transaction(self.db):
                    viewed = bank.show_item(self.db, student, row['id'], item, row['level'])
                    self.db.execute('INSERT INTO generation_requests(learner,request_id,track,skill,level,theme,operation,item_id) '
                                    'VALUES(?,?,?,?,?,?,?,?)', (student,req,track,row['skill'],row['level'],'fixture','fixture',row['id']))
                question = request_progress(self.db,student,req)
                self.assertEqual(question['options'],viewed['options'])
                self.assertFalse({'result','evidence','answer_index','correct_option','choice_notes_zh'} & question.keys())
                payload = {'request_id':req,'track':track,'skill':row['skill']}
                self.assertEqual(run_action(self.db,'next',student,payload),question)
                self.assertEqual(request_progress(self.db,'demo.2028',req)['status'],'missing')
                pick = (viewed['options'].index(item['options'][item['answer_index']])+1)%4
                choice = {'item_id':row['id'],'choice':pick}
                result = run_action(self.db,'answer',student,choice)
                self.assertFalse(result['correct'])
                self.assertEqual(item['options'][item['answer_index']],viewed['options']['ABCD'.index(result['correct_option'])])
                self.assertTrue(result['evidence'])
                self.assertEqual([s[0] for s in result['choice_notes_zh']],list('ABCD'))
                self.assertEqual(run_action(self.db,'answer',student,choice),result)
                restored = request_progress(self.db,student,req)
                self.assertEqual((restored['selected'],restored['result']),(pick,result))
                with self.assertRaises(Invalid):
                    run_action(self.db,'answer',student,{**choice,'choice':(pick+1)%4})
                with self.assertRaises(Invalid):
                    run_action(self.db,'answer','personal.2027',choice)
        self.provider.assert_not_called()
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM exposures WHERE answered IS NOT NULL').fetchone()[0],2)

    def test_only_new_requests_sync_scores_and_unavailable_never_serves_a_reference(self):
        payload = {'track':'toefl','skill':'inference','request_id':'new-request-1',
                   'scores':[{'scale':'toefl-reading-30','value':25,'date':'2025-05-02'}]}
        unavailable = run_action(self.db,'next','student',payload)
        self.assertEqual(unavailable['status'],'unavailable')
        self.assertNotIn('options',unavailable)
        self.assertEqual(request_progress(self.db,'student',payload['request_id'])['status'],'unavailable')
        def target():
            return bank.target(self.db,'student','toefl','inference')
        self.assertEqual(target()['level'],1)
        run_action(self.db,'next','student',{**payload,'scores':[]})
        self.assertEqual(target()['level'],1)
        self.assertEqual(self.db.execute('SELECT score FROM scores WHERE learner=?',('student',)).fetchone()[0],25)
        total = {'scale':'toefl-total-120','value':105,'date':'2025-05-02'}
        run_action(self.db,'next','student',{**payload,'request_id':'new-request-2','scores':[total]})
        self.assertEqual(target()['level'],1)
        with self.assertRaises(Invalid):
            run_action(self.db,'next','student',{**payload,'request_id':'new-request-3',
                       'scores':[total,{'scale':'eju-reading-200','value':150,'date':'2025-05-02'}]})
        self.assertEqual(self.db.execute('SELECT scale FROM scores WHERE learner=?',('student',)).fetchone()[0],'toefl-total-120')
        self.assertEqual(request_progress(self.db,'student','new-request-3')['status'],'missing')

    def test_inflight_request_and_scope_switch_do_not_start_generation(self):
        key='inflight-request'
        plan=bank.claim_request(self.db,'student','eju-general',None,key,'first-owner')
        self.assertIn('skill',plan)
        self.assertEqual(request_progress(self.db,'student',key)['status'],'in_progress')
        self.assertEqual(run_action(self.db,'next','student',{'track':'eju-general','skill':None,'request_id':key})['status'],'in_progress')
        self.assertEqual(request_progress(self.db,'other',key)['status'],'missing')
        self.provider.assert_not_called()


if __name__=='__main__':
    unittest.main()
