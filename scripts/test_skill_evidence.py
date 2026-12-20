import json
import unittest

from skill_evidence import SkillEvidence


def row(**payload):
    return dict(type='response_item', payload=payload)


class EvidenceTest(unittest.TestCase):
    def test_signals_and_boundaries(self):
        s = SkillEvidence({'parallel-mobile-testing', 'logo-design'})
        s.feed(row(type='message', role='user', content='iOS Android 테스트, 로고 디자인'))
        s.feed(row(type='custom_tool_call', name='exec',
                   input="await tools.exec_command({cmd:'cat /private/parallel-mobile-testing/SKILL.md'})"))
        s.feed(row(type='function_call', name='Skill',
                   arguments='{"skill":"plugin:parallel-mobile-testing"}'))
        check = row(type='function_call', name='exec_command', arguments='{"cmd":"npm test"}')
        s.feed(check)
        s.feed(dict(type='event_msg', payload={'type': 'task_complete'}))
        s.feed(check)
        result = s.result()
        self.assertEqual(result['signals']['parallel-mobile-testing'],
                         dict(read_attempt=1, called=1, later_check_commands=1))
        self.assertEqual(result['task_matches_without_signal'], ['logo-design'])

    def test_unknown_labels_and_context(self):
        s = SkillEvidence({'logo-design'})
        s.feed(row(type='message', role='user', content='# AGENTS.md logo design'))
        s.feed(row(type='function_call', name='read', arguments={'path': '/private/SKILL.md'}))
        s.feed(row(type='message', role='user', content='code review'))
        self.assertNotIn('private', json.dumps(s.result()))
        self.assertEqual(s.result()['task_matches_without_signal'], [])

    def test_later_read_does_not_erase_earlier_gap(self):
        s = SkillEvidence({'logo-design'})
        s.feed(row(type='message', role='user', content='로고 디자인'))
        s.feed(dict(type='event_msg', payload={'type':'task_complete'}))
        s.feed(row(type='message', role='user', content='로고 디자인'))
        s.feed(row(type='function_call', name='read', arguments={'path':'/logo-design/SKILL.md'}))
        self.assertEqual(s.result()['requests_without_same_turn_signal'], {'logo-design':1})
        self.assertEqual(s.result()['unmatched_before_first_observed_use'], {'logo-design':1})
