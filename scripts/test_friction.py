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

    def test_wrappers(self):
        for n, cmd in enumerate(['await tab.playwright.getByRole("button")',
                'await tools.exec_command({cmd:"adb shell pm path private.name"})',
                'await tools.exec_command({cmd:"ls /private"})']):
            for i in (1,2):
                self.call(n*2+i, 'js', '', cmd)
        self.assertEqual(self.f.result()['repeat_categories'],
                         {'browser':1, 'device':1, 'read_or_search':1})

    def test_intent_is_scoped(self):
        cmd = 'adb -s PRIVATE shell am start -d market://details?id=example.app'
        self.call(1,'exec_command', '', cmd)
        self.call(2,'exec_command', '', cmd.replace('market://', 'https://play.google.com/store/apps/'))
        self.call(3,'exec_command', '', cmd.replace('PRIVATE', 'PRIVATE2'))
        self.call(4,'exec_command', '', cmd.replace('example.app', 'another.app'))
        self.call(5,'exec_command', '', 'sleep 1; '+cmd)
        self.row('message', role='user', content='new task')
        self.call(6,'exec_command', '', cmd)
        self.call(7,'exec_command', '', 'cat /PRIVATE/readme.md')
        self.call(8,'exec_command', '', 'head -n 2 /PRIVATE/readme.md')
        self.call(9,'exec_command', '', 'cd new && head -n 3 /PRIVATE/readme.md')
        r = self.f.result()
        self.assertEqual(r['same_intent_candidates'], {'play_store_listing':1, 'file_inspection':1})
        self.assertNotIn('PRIVATE', json.dumps(r))
