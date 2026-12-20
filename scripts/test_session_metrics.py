from datetime import datetime
import json
import unittest
from session_metrics import metrics


class Metrics(unittest.TestCase):
    def test_privacy_replay_and_cutoff(self):
        def record(kind, **data):
            return json.dumps(dict(timestamp='2026-12-20T17:00:00Z', type=kind, payload=data))
        usage = record('token_usage_record', response_id='private', usage=dict(input_tokens=12,
                       cached_input_tokens=8, output_tokens=3, total_tokens=15))
        turn = record('event_msg', type='task_complete', turn_id='private', duration_ms=200)
        calls = [record('response_item', type='function_call', name='request_user_input_async',
                        arguments=json.dumps(dict(questions=['private', 'private']))),
                 record('response_item', type='custom_tool_call', name='private')]
        result = metrics([usage, usage, turn, turn, 'broken', *calls, turn.replace('17:', '18:')],
                         datetime.fromisoformat('2026-12-20T17:30:00+00:00'))
        self.assertEqual(result['tokens']['total_tokens'], 15)
        self.assertEqual(result['questions'], 2)
        self.assertEqual(result['calls'], 2)
        self.assertEqual(result['unreadable'], 1)
        self.assertEqual(result['duration_ms'], 200)
        self.assertNotIn('private', json.dumps(result))
        self.assertIsNone(metrics([])['tokens'])
