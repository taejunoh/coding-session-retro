import json
import unittest
from friction import Friction


class FrictionTests(unittest.TestCase):
    def setUp(self):
        self.f = Friction()

    def row(self, t, **data):
        self.f.feed(dict(type='response_item', payload=dict(type=t, **data)))

    def call(self, i, name, output, cmd='secret private command'):
        self.row('function_call', call_id=str(i), name=name, arguments=json.dumps(dict(cmd=cmd)))
        self.row('function_call_output', call_id=str(i), output=json.dumps(output))

    def test_repetition(self):
        self.call(1, 'exec_command', dict(exit_code=1))
        self.row('function_call_output', call_id='1', output='Process exited with code 2')
        self.call(2, 'exec_command', dict(exit_code=0))
        self.call(3, 'exec_command', dict(exit_code=0))
        for i in range(4, 6):
            self.call(i, 'exec', '', 'await tools.write_stdin({})')
        r = self.f.result()
        self.assertEqual((r['failure_signals'], r['exact_repeats_last_50'], r['repeats_after_failure']), (1, 2, 1))
        self.assertNotIn('secret', json.dumps(r))

    def test_prompt_and_delegation(self):
        self.call(1, 'spawn_agent', dict(agent_id='secret'))
        self.call(2, 'spawn_agent', dict(agent_id='hidden'))
        self.call(3, 'wait_agent', dict(status={'secret': {'completed': 'private'}}))
        for text in ['왜 멈췄어?', 'Still working?', '아니야', "That's wrong"]:
            self.row('message', role='user', content=[dict(text=text)])
        r = self.f.result()
        self.assertEqual(r['peak_open_delegations'], 2)
        self.assertEqual((r['progress_prompt_candidates'], r['correction_candidates']), (2, 2))
        self.assertNotIn('secret', json.dumps(r))

    def test_custom_tools_and_window(self):
        def submit(i):
            self.row('custom_tool_call', name='exec', call_id=str(i),
                     input='await do_work("private")')
            self.row('custom_tool_call_output', call_id=str(i), output='Process exited with code 1')
        submit(0)
        submit(1)
        for i in range(2, 52):
            self.call(i, 'exec_command', '', cmd='private command ' + str(i))
        submit(52)
        self.assertEqual(self.f.result()['repeats_after_failure'], 1)
        self.assertEqual(self.f.result()['failure_signals'], 3)
