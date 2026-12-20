import json
import unittest

from delegation import Delegation


class DelegationTests(unittest.TestCase):
    def setUp(self):
        self.d = Delegation()

    def feed(self, t, kind, **fields):
        self.d.feed(dict(timestamp=f'2026-01-01T00:00:{t:02}Z', type='response_item',
                         payload=dict(type=kind, **fields)))

    def call(self, t, cid, op, **args):
        self.feed(t, 'function_call', name=op, call_id=cid, arguments=json.dumps(args))

    def output(self, t, cid, **data):
        self.feed(t, 'function_call_output', call_id=cid, output=json.dumps(data))

    def test_windows(self):
        for i in (0, 2):
            self.call(i, str(i), 'spawn_agent', message='PRIVATE same long message for both')
            self.output(i+1, str(i), task_name='PRIVATE'+str(i), agent_id=str(i))
        self.call(4, 'a', 'wait_agent')
        self.call(5, 'b', 'wait_agent')
        self.feed(6, 'agent_message', author='PRIVATE0', content='Message Type: FINAL_ANSWER')
        self.output(7, 'a', status={'2':{'completed':'PRIVATE'}})
        self.output(8, 'b', status={'2':'completed'})
        self.call(9, 'c', 'followup_task', target='2')
        self.output(10, 'c', success=True)
        self.feed(11, 'agent_message', author='PRIVATE2', content='Message Type: FINAL_ANSWER')
        r = self.d.result()
        self.assertEqual([x['elapsed_ms'] for x in r['longest']], [6000,5000,2000])
        self.assertEqual(r['wait_union_ms'],4000)
        self.assertEqual(r['overlap_ms'],4000)
        self.assertEqual(r['worker_union_ms'],9000)
        self.assertEqual(r['duplicate_message_candidates'],1)
        self.assertNotIn('PRIVATE',json.dumps(r))

    def test_missing(self):
        self.call(0,'a','spawn_agent')
        self.output(1,'a',agent_id='x')
        self.call(2,'b','wait_agent')
        r = self.d.result()
        for key in ('overlap_ms','overlap_pct','worker_union_ms','wait_union_ms'):
            self.assertIsNone(r[key])
