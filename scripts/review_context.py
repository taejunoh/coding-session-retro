"""Recognize a few review checkpoints. Never replay or emit transcript instructions."""
from collections import Counter
import re
from retro import parts, tool

RULES = {
    'parallel': r'병렬|parallel',
    'retry': r'같은 실패|repeated failure|retry',
    'device': r'실기기|실제 화면|real device|physical device',
    'verification': r'검증|verify|verification',
}
ACTIONS = {
    'device': r'\badb\s+(-s\s+\S+\s+)?(shell|install)|\bdevicectl\s+device\b',
    'verification': None,
    'parallel': r'^spawn_agent$',
    'progress': r'^progress_update$',
}


class ReviewContext:
    def __init__(self):
        self.rules = set()
        self.follow = {}
        self.events = Counter()
        self.injections = 0

    def feed(self, row):
        p = row['payload']
        kind = p.get('type')
        if row['type'] == 'event_msg' and kind == 'task_complete':
            final = p.get('last_agent_message')
            if isinstance(final, str):
                for label in ACTIONS:
                    if '[retro:' + label + ']' in final:
                        self.follow[label] = 0
            return
        if row['type'] != 'response_item':
            return
        if kind == 'message' and p.get('role') == 'user':
            text = parts(p.get('content')).lstrip()
            if text.startswith('# AGENTS.md'):
                self.injections += 1
                for label, pattern in RULES.items():
                    if re.search(pattern, text, re.I):
                        self.rules.add(label)
            return
        check = False
        if kind == 'message' and p.get('role') == 'assistant' and p.get('phase') == 'commentary':
            command = 'progress_update'
        elif kind in ('function_call', 'custom_tool_call'):
            name = p.get('name')
            if name == 'spawn_agent':
                command = name
            elif name in ('exec', 'functions.exec', 'exec_command', 'shell', 'shell_command'):
                check = ('check_commands', 1) in tool(name, p.get('input') or p.get('arguments'))
                command = str(p.get('input') or p.get('arguments'))[:10000]
            else:
                return
        else:
            return
        for label, pattern in ACTIONS.items():
            observed = check if label == 'verification' else re.search(pattern, command)
            if observed:
                self.events[label] += 1
                if label in self.follow:
                    self.follow[label] += 1

    def result(self):
        return dict(instruction_blocks=self.injections, rule_topics=sorted(self.rules),
                    observed_signals=dict(self.events), signals_since_recommendation=self.follow)
