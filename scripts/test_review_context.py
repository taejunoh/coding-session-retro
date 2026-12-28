import json
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4

from session_metrics import current, metrics


class ContextTests(unittest.TestCase):
    def test_current_and_cutoff(self):
        thread = str(uuid4())
        def row(kind, second, **payload):
            return json.dumps(dict(type=kind, timestamp=f'2026-01-01T10:00:0{second}Z', payload=payload))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root/'2026/01/01'/f'rollout-2026-{thread}.jsonl'
            path.parent.mkdir(parents=True)
            path.write_text('\n'.join([row('session_meta', 0, id=thread),
                row('event_msg', 1, type='task_complete', turn_id='a', duration_ms=100),
                row('response_item', 2, type='function_call', name='exec')]))
            target, cutoff = current(root, thread)
            self.assertEqual(metrics(target.read_bytes().splitlines(), cutoff)['calls'], 0)
            with self.assertRaises(ValueError):
                current(root, str(uuid4()))
            with self.assertRaises(ValueError):
                current(root, '*')
            path.with_name(f'rollout-other-{thread}.jsonl').write_bytes(path.read_bytes())
            with self.assertRaises(ValueError):
                current(root, thread)

    def test_review_signals(self):
        events = []
        def add(kind='response_item', **data):
            events.append(json.dumps(dict(type=kind, payload=data)))
        add(type='message', role='user', content='# AGENTS.md\n병렬로 검증 PRIVATE_FIXTURE')
        add(type='function_call', name='exec', input='npm test')
        add('event_msg', type='task_complete', turn_id='x',
            last_agent_message='[retro:verification] [retro:parallel] [retro:PRIVATE_FIXTURE]')
        for i in range(3):
            add(type='function_call', name='exec', input='npm test PRIVATE_FIXTURE', call_id=str(i))
            add(type='function_call_output', call_id=str(i), output='Process exited with code 1')
        add(type='function_call', name='exec_command', arguments=json.dumps({'cmd':'echo pytest'}))
        add(type='function_call', name='exec_command', arguments=json.dumps({'cmd':'flutter test'}))
        result = metrics(events)
        self.assertEqual(result['review']['signals_since_recommendation'], {'verification': 4, 'parallel': 0})
        self.assertEqual(result['review']['rule_topics'], ['parallel','verification'])
        self.assertEqual(result['friction']['repeats_after_two_failures'], 1)
        self.assertNotIn('PRIVATE_FIXTURE', json.dumps(result))

    def test_task_name_completion(self):
        rows = [dict(type='function_call', name='spawn_agent', call_id='1'),
                dict(type='function_call_output', call_id='1', output='{"task_name":"/root/a"}'),
                dict(type='agent_message', author='/root/a', content='Message Type: FINAL_ANSWER')]
        r = metrics([json.dumps(dict(type='response_item', payload=p)) for p in rows])
        self.assertEqual(r['friction']['terminal_events_matched'], 1)
