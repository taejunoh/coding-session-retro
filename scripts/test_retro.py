"""Exercise the scanner with an isolated home containing synthetic records only."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path


class ScannerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)

    def write(self, path, records):
        file = self.home / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(''.join(json.dumps(row) + '\n' for row in records) + 'broken\n')

    def scan(self, *args):
        output = subprocess.check_output(
            [sys.executable, '-B', str(Path(__file__).with_name('retro.py')), *args],
            text=True, env=dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home)))
        self.assertNotIn('PRIVATE_FIXTURE', output)
        return [json.loads(line) for line in output.splitlines()]

    def test_periods_and_exclusion(self):
        for days in (0, 6, 7, 29, 30, 31):
            day = date.today() - timedelta(days=days)
            self.write(f'.codex/sessions/{days}.jsonl', [
                dict(type='session_meta', payload=dict(id=str(days), cwd='/PRIVATE_FIXTURE')),
                dict(timestamp=day.isoformat() + 'T12:00:00', type='response_item',
                     payload=dict(type='message', role='user', content='PRIVATE_FIXTURE'))])
        self.write('.codex/sessions/child.jsonl', [
            dict(type='session_meta', payload=dict(id='child', source={'subagent': {}}))])
        for args, expected in [(('today',), 1), (('week',), 2), (('skills', '--days', '30'), 4),
                               (('month',), sum(n < date.today().day for n in (0, 6, 7, 29, 30, 31)))]:
            result = self.scan(*args, '--agent', 'codex')[1]
            self.assertEqual(result['coverage']['sessions'], expected)
            self.assertEqual(result['coverage']['subagent_files_excluded'], 1)

    def test_untrusted_labels_are_aliases_in_details_and_totals(self):
        self.write('.claude/skills/demo/SKILL.md', [])
        blocks = [dict(type='tool_use', name='Skill', input=dict(skill='PRIVATE_FIXTURE:demo')),
                  dict(type='tool_use', name='Skill', input=dict(skill='PRIVATE_FIXTURE')),
                  dict(type='tool_use', name='Read', input=dict(file_path='/PRIVATE_FIXTURE/SKILL.md'))]
        self.write('.claude/projects/a/example.jsonl', [
            dict(type='assistant', timestamp=date.today().isoformat() + 'T12:00:00',
                 message=dict(content=blocks))])
        _, detail, summary = self.scan('skills', '--agent', 'claude', '--details')
        self.assertEqual(summary['skill_sessions']['called:demo'], 1)
        alias = next(key for key in detail['counts'] if key.startswith('called:ref-'))
        self.assertEqual(summary['events'][alias], 1)
        self.assertEqual(summary['skill_sessions'][alias.replace('called:', 'read_attempt:')], 1)

    def test_skip_redirected_project(self):
        self.write('outside/example.jsonl', [dict(type='user', timestamp=date.today().isoformat()+'T12:00:00')])
        projects = self.home / '.claude/projects'
        projects.mkdir(parents=True)
        (projects / 'redirect').symlink_to(self.home / 'outside', target_is_directory=True)
        result = self.scan('today', '--agent', 'claude')[1]
        self.assertFalse(result['events'])
        self.assertEqual(result['coverage']['outside_source_skipped'], 1)

    def test_skill_signals_and_duplicates(self):
        blocks = [dict(type='tool_use', name='Skill', input=dict(skill='demo')),
                  dict(type='tool_use', name='Read', input=dict(file_path='/PRIVATE_FIXTURE/demo/SKILL.md'))]
        for copy in ('a', 'b'):
            self.write(f'.claude/projects/{copy}/example.jsonl', [
                dict(type='assistant', uuid='event', sessionId='PRIVATE_FIXTURE',
                     timestamp=date.today().isoformat() + 'T12:00:00', message=dict(content=blocks))])
        result = self.scan('skills', '--agent', 'claude', '--skill', 'demo')[1]
        self.assertEqual(result['skill_sessions'], {'called:demo': 1, 'read_attempt:demo': 1})
        self.assertEqual(result['coverage']['duplicate_events'], 1)
        self.assertEqual(result['coverage']['malformed'], 2)
