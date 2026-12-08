"""Offline publication, historical reviews, frozen exposures, and writer/reader contracts."""
from contextlib import closing
from datetime import datetime
from itertools import permutations, product
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch, Mock

from cafe_server import connection, prepare_database, request_progress, run_action
from practice_engine import bank, curriculum, deepseek, items, journal, library
from sage_cafe import cafe_handbook as hb, cafe_stock as stock


class QuestionLibraryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'practice.sqlite3'
        self.clock = datetime(2026, 12, 8, 5, tzinfo=hb.TOKYO)

    def test_published_coverage_sources_keys_and_notes_in_every_option_order(self):
        prepare_database(self.path)
        with closing(connection(self.path)) as db:
            rows = db.execute(f"SELECT i.*, {library.TEXT_KIND} AS kind FROM items i WHERE {library.REVIEWED}").fetchall()
        foundations = {}
        toefl = set()
        for row in rows:
            body = items.check_item(json.loads(row['body']))
            self.assertEqual(row['id'], items.item_id(body))
            review = json.loads(row['review'])
            if row['level'] == 1:
                self.assertIsNone(items.foundation_load_issue(body))
                key = row['track'], row['skill']
                foundations[key] = foundations.get(key, 0) + 1
            if row['track'] == 'toefl':
                toefl.add((row['skill'], row['level'], row['kind']))
            if row['source'] == 'bundled-editorial':
                self.assertNotIn('blind_review', review)
                self.assertNotIn('integrity', review)
                self.assertEqual(body['level'], row['level'])
                report = review['editorial_review']
                packet = curriculum.for_item(row['track'], row['skill'], row['kind'], level=row['level'])
                sources = report['sources']
                self.assertTrue(sources and all(packet['sources'][k] == v for k, v in sources.items()))
                if row['track'] == 'eju-general':
                    self.assertTrue({c['source'] for c in packet['cards'] if c['kind'] == 'fact'} & sources.keys())
                notes = body
            else:
                notes = review['blind_review']
                self.assertEqual(notes['valid_indices'], [body['answer_index']])
            for order in permutations(range(4)):
                answer = body['answer_index']
                feedback = bank.answer_feedback(body, review, order, answer)
                self.assertEqual(feedback['correct_option'], 'ABCD'[order.index(answer)])
                self.assertTrue(feedback['evidence'] and all(q in body['passage'] for q in feedback['evidence']))
                if row['source'] == 'bundled-editorial':
                    self.assertEqual(feedback['choice_notes_zh'], [letter + '：' + notes['choice_notes_zh'][i]
                                                                   for letter, i in zip('ABCD', order)])
        self.assertEqual(toefl, set(product(('detail', 'inference'), (1, 2, 3), ('daily_life', 'academic'))))
        for track, skill in product(('eju', 'toefl'), ('detail', 'inference')):
            self.assertGreaterEqual(foundations[track, skill], 2)
        domains = {journal.skill_title(track, skill).split(' · ')[0] for (track, skill), n in foundations.items()
                   if track == 'eju-general' and n >= 2}
        self.assertEqual(domains, {'政治', '经济', '社会', '地理', '历史'})

    def test_upgrade_keeps_first_answer_open_board_mistake_and_draft(self):
        # Build the historical inventory and omit the new catalog as in release 1.0.2.
        with patch.object(library, 'load_starters'):
            prepare_database(self.path)
        with closing(connection(self.path)) as db:
            db.execute('DROP TABLE item_catalog')
            source_rows = dict(db.execute('SELECT id,review FROM items'))
            archived = db.execute("""SELECT * FROM items WHERE json_extract(body,'$.topic') IN
                ('Theatre market scene repainting','course poster size change') ORDER BY level""").fetchall()
            self.assertEqual(len(archived), 2)
            for row in archived:
                body = json.loads(row['body'])
                bank.show_item(db, 'visitor', row['id'], body, row['level'])
                db.execute('INSERT INTO cafe_reserve_items(learner,request_id,item_id) VALUES(?,?,?)',
                           ('visitor', row['id'], row['id']))
            first, held = archived
            order = json.loads(db.execute('SELECT option_order FROM exposures WHERE item_id=?',(first['id'],)).fetchone()[0])
            wrong = (order.index(json.loads(first['body'])['answer_index']) + 1) % 4
            bank.answer(db, 'visitor', first['id'], wrong)
            before = journal.mistake(db, 'visitor', first['id'])
            board = request_progress(db, 'visitor', held['id'])
            hb.sync(db, 'new', 'personal.2028', {'year': 2028, 'range': ['toefl']}, 0, self.clock)
            db.execute('INSERT INTO cafe_question_stock VALUES(?,?)', ('new', first['id']))
            saved = list(map(tuple, db.execute('SELECT * FROM exposures ORDER BY item_id')))
        for _ in range(2):
            prepare_database(self.path)
            with closing(connection(self.path)) as db:
                self.assertEqual(saved, list(map(tuple, db.execute('SELECT * FROM exposures ORDER BY item_id'))))
                self.assertEqual(before, journal.mistake(db, 'visitor', first['id']))
                self.assertEqual(board, request_progress(db, 'visitor', held['id']))
                self.assertEqual(stock.shelf(db, 'new', hb.handbook(db, 'new')), [])
                self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
                current = dict(db.execute('SELECT id,review FROM items'))
                self.assertTrue(all(current[k] == value for k, value in source_rows.items()))
                self.assertEqual(db.execute("SELECT COUNT(*) FROM items WHERE state='draft' AND review IS NULL").fetchone()[0], 6)
                for row in archived:
                    self.assertIsNone(db.execute(f'SELECT i.id FROM items i WHERE i.id=? AND {library.REVIEWED}',
                                                 (row['id'],)).fetchone())
        with closing(connection(self.path)) as db:
            self.assertEqual(bank.answer(db, 'visitor', first['id'], wrong), before['result'])
            self.assertIn('correct_option', bank.answer(db, 'visitor', held['id'], 1))
            self.assertGreaterEqual(journal.mistakes(db, 'visitor')['total'], 1)
            # Exercise the real reserve and stock paths at the requested band, independent of placement policy.
            self.verify_editorial_delivery(db)

    def verify_editorial_delivery(self, db):
        learner = 'foundation'
        track, skill = 'eju-general', 'institutions'
        settings = {'year': 2028, 'range': [track], 'practiceFocus': {'track': track, 'skill': skill}}
        hb.sync(db, learner, 'personal.2028', settings, 0, self.clock)
        book = hb.handbook(db, learner)
        with patch.object(bank, 'target', return_value={'level': 1}):
            key = hb.reserve_board(db, learner, book, self.clock)
            row = db.execute('SELECT * FROM cafe_boards WHERE learner=?', (learner,)).fetchone()
            self.assertTrue(hb.reviewed_reserve(db, learner, row))
            first = request_progress(db, learner, key)
            self.assertEqual((first['level'], first['source'], first['skill']), (1, 'reviewed_reserve', skill))
            source = db.execute('SELECT body,source FROM items WHERE id=?', (first['item_id'],)).fetchone()
            self.assertEqual(source['source'], 'bundled-editorial')
            body = json.loads(source['body'])
            correct = first['options'].index(body['options'][body['answer_index']])
            self.assertFalse(run_action(db, 'answer', learner, {'item_id':first['item_id'], 'choice':(correct + 1) % 4})['correct'])
            self.assertTrue(journal.review(db, learner, first['item_id'], 'review-one', correct)['correct'])
            self.assertEqual(journal.mistake(db, learner, first['item_id'])['result']['evidence'], body['evidence'])
            day = hb.service_day(self.clock)
            stock.schedule(db, learner, day)
            stock.fill_step(db, learner, day)
            key = hb.reserve_board(db, learner, book, self.clock, more_after=key)
            second = request_progress(db, learner, key)
            self.assertEqual((second['level'], second['source'], second['skill']), (1, 'night_stock', skill))
            self.assertNotEqual(first['item_id'], second['item_id'])

    def test_new_bank_delivers_two_distinct_reviewed_foundations(self):
        prepare_database(self.path)
        with closing(connection(self.path)) as db:
            self.verify_editorial_delivery(db)

    def test_writer_receives_same_genre_historical_anchor_without_rewriting_the_review(self):
        prepare_database(self.path)
        with closing(connection(self.path)) as db:
            with patch.object(bank, 'target', return_value={'level': 1}), \
                 patch.object(bank, 'available_text_kinds', return_value=['daily_life']), \
                 patch.object(bank, 'write_item', side_effect=deepseek.ServiceError('offline')) as writer:
                bank.next_question(db, 'test', 'toefl', 'detail', client_factory=lambda **_: Mock(calls=[]))
            patterns = writer.call_args.kwargs['anchors']
            old = db.execute("""SELECT body,review FROM items WHERE json_extract(body,'$.topic')='campus lab kit collection'""").fetchone()
            self.assertIn(json.loads(old['body'])['pattern'], patterns)
            self.assertNotIn('text_kind', json.loads(old['review'])['blind_review'])
            other_kinds = {r[0] for r in db.execute(f"""SELECT json_extract(i.body,'$.pattern') FROM items i
                WHERE i.track='toefl' AND {library.TEXT_KIND}!='daily_life'""")}
            self.assertFalse(other_kinds.intersection(patterns))

    def test_all_challenge_writers_require_two_axes_and_base_rejects_long_text(self):
        prepare_database(self.path)
        with closing(connection(self.path)) as db:
            rows = db.execute("SELECT body FROM items WHERE source='bundled-editorial' AND level=3").fetchall()
            long_item = json.loads(db.execute("SELECT body FROM items WHERE json_extract(body,'$.topic')='Theatre market scene repainting'").fetchone()[0])
        for row in rows:
            body = json.loads(row[0])
            client = Mock()
            client.ask.return_value = body  # four independent options, no paired axes
            with self.assertRaisesRegex(deepseek.DraftError, '两种不同的说法'):
                deepseek.write_item(client, body['track'], body['skill'], 3, [])
            self.assertEqual(client.ask.call_args.args[2]['option_layout'], 'cross_axes')
        long_item['level'] = 1
        client = Mock()
        client.ask.return_value = long_item
        with self.assertRaisesRegex(deepseek.DraftError, '语言负担'):
            deepseek.write_item(client, 'toefl', 'inference', 1, [])

    def test_repeated_population_candidates_use_different_sources_and_stay_unpublished(self):
        prepare_database(self.path)
        with closing(connection(self.path)) as db:
            designs = []
            def duplicate_draft(*args, fictional_figures, **kwargs):
                designs.append(fictional_figures['design'])
                raise items.Invalid('near-identical wording')
            with patch.object(bank, 'target', return_value={'level': 3}), patch.object(bank, 'write_item', duplicate_draft):
                result = bank.next_question(db, 'test', 'eju-general', 'population-change', client_factory=lambda **_: Mock(calls=[]))
            self.assertEqual(set(designs), set(items.POPULATION_DESIGNS))
            self.assertEqual(result['generation_failures'], ['near-identical wording'] * 3)
            self.assertEqual(result['status'], 'unavailable')
            self.assertEqual(db.execute('SELECT count(*) FROM exposures').fetchone()[0], 0)

    def test_verified_population_lines_are_the_entire_passage(self):
        figures = items.population_figures(42, 'bounds_and_correction')
        lines = figures['student_source_lines']
        client = Mock()
        client.ask.return_value = {
            'track':'eju-general', 'skill':'population-change', 'level':3,
            'topic':'test example', 'pattern':'test source fidelity', 'question':'二つの資料から何がいえるか。',
            'passage':'同じ地域の人口は300人減少した。', 'research_context':'実は同じ町だった。',
            'option_axes':{'first':['増加した。','減少した。'], 'second':['上限である。','下限である。']},
            'answer_index':1, 'evidence':lines[1:3], 'choice_notes_zh':['示例解析'] * 4,
        }
        result = deepseek.write_item(client, 'eju-general', 'population-change', 3, [], fictional_figures=figures)
        self.assertEqual(result['passage'], '\n'.join(lines))
        self.assertEqual(len(set(result['options'])), 4)
        payload = client.ask.call_args.args[2]
        self.assertNotIn('research_context', payload['return_json_like'])
        self.assertNotIn('passage', payload['return_json_like'])

    def test_population_scopes_and_independent_arithmetic(self):
        for seed, design in product(range(60), items.POPULATION_DESIGNS):
            figures = items.population_figures(seed, design)
            a, b = figures['statistical_scopes']
            self.assertNotEqual(a.split('（')[0], b.split('（')[0])
            self.assertNotEqual(a.split('（')[1], b.split('（')[1])
            lines, checks = figures['student_source_lines'], figures['editor_checks_only']
            self.assertTrue(all(scope in '\n'.join(lines) for scope in (a, b)))
            numbers = [[int(n) for n in re.findall(r'([+-]?\d+)人', line)] for line in lines]
            if design == 'bounds_and_correction':
                total, = numbers[1]
                lo, hi = numbers[2]
                natural, migration = numbers[3]
                count, = numbers[4]
                delta = -count if '転出' in lines[4] else count
                self.assertEqual(checks['other_inclusive_range'], [total-hi, total-lo])
                self.assertEqual(checks['corrected_total_change'], natural + migration + delta)
                self.assertEqual(checks['extra_arrivals_to_break_even'], -(natural + migration + delta))
            elif design == 'boundary_and_balance':
                arrivals, departures = numbers[2]
                start, end = numbers[3]
                net, = numbers[4]
                self.assertEqual(checks['whole_area_net'], arrivals - departures)
                self.assertEqual(checks['natural_change'], end - start - net)
            else:
                loss, recovery = numbers[1]
                north_base, south_base = numbers[2]
                north, south = numbers[3]
                self.assertEqual(checks['annual_change'], recovery - loss)
                self.assertEqual(checks['larger_absolute_gain'], '南地区' if south > north else '北地区')
                self.assertEqual(checks['higher_growth_rate'], '北地区' if north * south_base > south * north_base else '南地区')


if __name__ == '__main__':
    unittest.main()
