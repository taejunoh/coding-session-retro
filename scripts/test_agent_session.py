import unittest
from agent_session import summarize


class AgentTest(unittest.TestCase):
    def test_formats(self):
        for agent, rows in {
            'claude': [{'type':'assistant','message':{'content':[{'type':'tool_use','name':'Skill','input':{'skill':'tdd'}}]}}],
            'gemini': [{'type':'gemini','toolCalls':[{'name':'activate_skill','args':{'name':'tdd'}}]}],
            'grok': [{'params':{'update':{'sessionUpdate':'tool_call','title':'Skill','rawInput':{'name':'tdd'}}}}],
            'antigravity': [{'tool_calls':[{'name':'Skill','args':{'name':'tdd'}}]}],
        }.items():
            with self.subTest(agent=agent):
                self.assertEqual(summarize(agent, rows, {'tdd'})['skills']['signals']['tdd']['called'], 1)
