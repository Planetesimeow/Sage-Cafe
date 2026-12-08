import json
import unittest
from unittest.mock import Mock

from sage_cafe import shiori_daily as daily


def card_input():
    return {'day': '2026-12-07',
            'tasks': [{'title': '拿回借给同学的练习册', 'due': '2026-12-07'},
                      {'title': '归还已经看完的书', 'due': '2026-12-07', 'done': True},
                      {'title': '下个月再开始的事', 'due': '2027-01-07'}],
            'practice': {'attempts': 4, 'correct': 3},
            'news': [{'id': 'jasso-eju-2027', 'title': '日本 EJU 实施要项',
                      'summary': '第一回日本国内报名于 2027 年 3 月 11 日 17:00 截止。',
                      'url': 'https://www.jasso.go.jp/ryugaku/eju/about/eju_guide/2027.html'}],
            'previous': ['王同学的手帐里有证件号。']}


def model_result():
    return {'note': '今天的纸条我放在你这边了。',
            'descriptions': {p: [scene] for p, scene in daily.SCENES.items()},
            'greetings': {p: [lines[-1]] for p, lines in daily.STOCK.items() if p in daily.SCENES}}


class ShioriDailyTests(unittest.TestCase):
    def test_days_facts_come_from_local_records(self):
        card = daily.build(card_input(), lambda system, prompt: model_result())
        self.assertEqual(card['quality'], 'ai')
        self.assertEqual(list(card['greetings']), ['dawn','morning','noon','afternoon','dusk','blue','night'])
        self.assertEqual(card['descriptions'], model_result()['descriptions'])
        note = card['note']
        for word in ('拿回借给同学的练习册', '练了4道题', '答对了3道', '日本 EJU 实施要项', '17:00 截止'):
            self.assertIn(word, note)
        for word in ('归还已经看完的书','下个月再开始的事'):
            self.assertNotIn(word, note)
        self.assertTrue(any('公告' in line for line in card['greetings']['morning']))
        self.assertTrue(any('错题' in line for line in card['greetings']['afternoon']))

    def test_provider_receives_no_private_handbook_values(self):
        provider = Mock(return_value=model_result())
        daily.build(card_input(), provider)
        system, prompt = provider.call_args.args
        wire = json.dumps(prompt, ensure_ascii=False)
        for text in ('借给同学','EJU','2027','王同学','jasso','17:00','练习册','证件号'):
            self.assertNotIn(text, system + wire)
        provider.assert_called_once()

    def test_no_practice_and_no_announcements_are_silent(self):
        card = daily.build({'day':'2026-12-07','practice':{'attempts':0,'correct':0}})
        self.assertIn('待办栏',card['note'])
        for word in ('练习','答对','错题','公告','发布'):
            self.assertNotIn(word,card['note'])
        self.assertEqual(len(card['greetings']['afternoon']),1)

    def test_unavailable_or_partial_content_yields_complete_local_card(self):
        bad = model_result()
        bad['greetings']['blue'] = ['东京大学提前关掉了所有报名。']
        for call in (None, Mock(side_effect=TimeoutError()), Mock(side_effect=ValueError('incomplete JSON')),
                     Mock(return_value={'note':'<script>'}), Mock(return_value=bad)):
            with self.subTest(call=call):
                card = daily.build(card_input(),call)
                self.assertEqual(card['quality'],'local')
                self.assertEqual(set(card['greetings']),set(daily.SCENES))
                self.assertIn('答对了3道',card['note'])
                self.assertNotIn('东京大学',str(card))

    def test_saved_card_reuses_voice_after_finishing_tasks_or_changing_wishes(self):
        saved = daily.build(card_input(),lambda *_:model_result())
        empty = daily.recompose({'day':'2026-12-07'},saved)
        self.assertEqual(empty['quality'],'ai')
        self.assertEqual(empty['note'].splitlines()[0],saved['note'].splitlines()[0])
        self.assertEqual(empty['greetings']['blue'],saved['greetings']['blue'])
        self.assertNotIn('拿回借给同学的练习册',empty['note'])
        self.assertNotIn('17:00',str(empty))
        self.assertFalse(any('公告' in s for s in empty['greetings']['morning']))
        self.assertFalse(any('错题' in s for s in empty['greetings']['afternoon']))
        self.assertEqual(daily.recompose(card_input(),saved),saved)

    def test_legacy_memo_and_partial_new_batch(self):
        data = card_input()
        raw = model_result()
        yesterday = '小盆里的薄荷又长出了一对新叶。'
        data['previous_descriptions'] = {'morning': [yesterday]}
        raw['descriptions']['morning'] = [yesterday, '<img>', '你的考试成绩提高了。']
        card = daily.build(data, lambda *_: raw)
        self.assertNotIn('morning', card['descriptions'])
        self.assertIn('dawn', card['descriptions'])
        self.assertEqual(card['quality'], 'local')
        legacy = {k:v for k,v in card.items() if k!='descriptions'}
        legacy['quality'] = 'ai'
        updated = daily.recompose({'day': data['day']}, legacy)
        self.assertEqual(updated['descriptions'], {})
        self.assertEqual(updated['quality'], 'ai')
        self.assertEqual(updated['greetings']['dawn'], card['greetings']['dawn'])

    def test_repeated_recent_model_lines_and_invalid_counts(self):
        recent = model_result()['note']
        data = {'day':'2026-12-07','previous':[recent],'practice':{'attempts':2,'correct':5}}
        card = daily.build(data,lambda *_:model_result())
        self.assertEqual(card['quality'],'local')
        self.assertNotEqual(card['note'].splitlines()[0],recent)
        self.assertNotIn('答对',card['note'])
        self.assertEqual(daily.practice_counts({'subjects':[{'attempts':3,'correct':1},{'attempts':1,'correct':1}]}),(4,2))


if __name__ == '__main__':
    unittest.main()
