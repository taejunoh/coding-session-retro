import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from session_metrics import brief, metrics


class TurnTests(unittest.TestCase):
    def setUp(self):
        self.rows = []

    def add(self, kind, **p):
        self.rows.append(json.dumps(dict(type=kind, payload=p)))

    def task(self, i, text, final='done'):
        self.add('event_msg', type='task_started', turn_id=str(i))
        self.add('response_item', type='message', role='user', content=text)
        for _ in range(2):
            self.add('token_usage_record', response_id=str(i), turn_id=str(i),
                     usage=dict(input_tokens=i, cached_input_tokens=1, output_tokens=1, total_tokens=i+1))
        self.add('event_msg', type='task_complete', turn_id=str(i),
                 last_agent_message=final, duration_ms=100-i)

    def test_top_and_privacy(self):
        for i in range(1,9):
            self.task(i, 'test PRIVATE_FIXTURE must pass')
        report = metrics(self.rows)
        w = report['work']
        self.assertEqual([v['turn'] for v in w['by_tokens']], [8,7,6,5,4])
        self.assertEqual([v['turn'] for v in w['by_duration']], [1,2,3,4,5])
        self.assertEqual(w['by_tokens'][0]['uncached_input'], 7)
        self.assertEqual(w['by_tokens'][0]['topic'], 'test')
        self.assertEqual(w['prompt_signals']['acceptance'], 8)
        self.assertNotIn('PRIVATE_FIXTURE', json.dumps(report))
        self.assertEqual(len(brief(report)['work']['by_tokens']),1)
        self.assertLess(len(json.dumps(brief(report))), len(json.dumps(report)))

    def test_trend(self):
        self.task(1, 'Any updates?')
        self.task(2, 'review', '[retro:progress]')
        w = metrics(self.rows)['work']
        self.assertEqual(w['trend']['since_review']['turns'],0)
        self.assertNotIn('change_percentage_points',w['trend'])
        self.task(3, 'do not publish')
        trend = metrics(self.rows)['work']['trend']
        self.assertTrue(trend['insufficient_sample'])
        self.assertNotIn('change_percentage_points', trend)
        self.assertEqual(trend['since_review']['tokens'],4)
        self.task(4, 'review', '[retro:checkpoint]')
        self.task(5, '계속')
        trend = metrics(self.rows)['work']['trend']
        self.assertEqual(trend['previous_window']['tokens'],4)
        self.assertEqual(trend['checkpoints'],2)

    def test_tail_crosses_blocks(self):
        from io import BytesIO
        from session_metrics import reverse_lines
        lines = [b'first', b'x'*180000, b'last', b'']
        self.assertEqual(list(reverse_lines(BytesIO(b'\n'.join(lines)))), lines[::-1])

    def test_repeated_read_and_volume(self):
        for i in ('1','2'):
            self.add('response_item', type='function_call', name='exec_command',
                     arguments='{"cmd":"cat private_file"}',call_id=i)
            self.add('response_item', type='function_call_output', output='PRIVATE', call_id=i)
        r = metrics(self.rows)
        self.assertEqual(r['friction']['repeat_categories'], {'read_or_search':1})
        self.assertEqual(r['friction']['repeated_identical_output'],1)
        self.assertEqual(r['output_characters'],{'exec_command':14})
        self.assertNotIn('private', json.dumps(r).lower())

    def test_change_requires_each_denominator(self):
        for i in range(20):
            self.task(i+1, 'Any updates?')
        self.task(21, 'review', '[retro:progress]')
        for i in range(19):
            self.task(i+22, 'done')
        self.assertNotIn('change_percentage_points', metrics(self.rows)['work']['trend'])
        self.task(41, 'done')
        trend = metrics(self.rows)['work']['trend']
        self.assertEqual(trend['change_percentage_points'], {'progress': -100})

    def test_tool_activity_and_private_path(self):
        self.add('event_msg', type='task_started', turn_id='1')
        self.add('response_item', type='message', role='user', content='계속')
        self.add('response_item', type='custom_tool_call', name='exec', input='adb shell dumpsys package PRIVATE_ID')
        self.add('event_msg', type='task_complete', turn_id='1', duration_ms=1)
        self.task(2, '지도 오류 고쳐줘 PRIVATE_ID')
        r = metrics(self.rows)
        top = r['work']['by_duration']
        self.assertEqual(top[0]['activity'], 'map debugging')
        self.assertEqual(top[1]['activity'], 'android device checks')
        self.assertNotIn('PRIVATE_ID', json.dumps(r))

    def test_too_few_turns_even_with_many_messages(self):
        for key in ('a','b'):
            self.add('event_msg',type='task_started',turn_id=key)
            for _ in range(22):
                self.add('response_item',type='message',role='user',content='Any updates?')
            self.add('event_msg',type='task_complete',turn_id=key,duration_ms=1)
            if key=='a':
                self.task(25,'review','[retro:progress]')
        r = metrics(self.rows)['work']['trend']
        self.assertNotIn('change_percentage_points', r)
        self.assertTrue(r['insufficient_sample'])

    def test_prompt_is_an_example_not_a_quote(self):
        self.task(1, 'PRIVATE 계속 진행 중이야?')
        self.task(2, '다음 작업은?')
        w = metrics(self.rows)['work']
        self.assertIn('after', w['illustrative_prompt'])
        self.assertNotIn('PRIVATE', json.dumps(w))

    def test_default_matches_detailed_and_brief_is_opt_in(self):
        for i in range(1, 7):
            self.task(i, 'test')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'session.jsonl'
            path.write_text('\n'.join(self.rows), encoding='utf-8')
            script = Path(__file__).with_name('session_metrics.py')

            def scan(*flags):
                return json.loads(subprocess.check_output(
                    [sys.executable, '-B', str(script), str(path), *flags]))

            default = scan()
            self.assertEqual(default, scan('--detailed'))
            self.assertEqual(len(default['work']['by_tokens']), 5)
            self.assertEqual(scan('--brief')['work']['by_tokens'],
                             default['work']['by_tokens'][:1])
