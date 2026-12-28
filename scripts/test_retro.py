"""Exercise the scanner with an isolated home containing synthetic records only."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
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

    def test_input_groups_isolate_bursts_and_respect_filters(self):
        stamp = date.today().isoformat() + 'T12:00:00'
        user = dict(timestamp=stamp, type='response_item',
                    payload=dict(type='message', role='user', content='PRIVATE_FIXTURE'))
        fallback = dict(timestamp=stamp, type='event_msg', payload=dict(type='user_message'))
        call = dict(timestamp=stamp, type='response_item',
                    payload=dict(type='function_call', name='Skill', arguments=dict(skill='demo')))
        self.write('.codex/sessions/long.jsonl', [user, user, fallback, call])
        self.write('.codex/sessions/tool.jsonl', [call])
        self.write('.codex/sessions/fallback.jsonl', [fallback])
        before = self.scan('week', '--agent', 'codex')[1]['session_groups']
        self.assertEqual(before['single'], dict(sessions=1, events=dict(user_events=1)))
        self.assertEqual(before['multiple']['events']['user_events'], 2)
        for i in range(100):
            self.write(f'.codex/sessions/short-{i}.jsonl', [user, fallback])
        result = self.scan('week', '--agent', 'codex')[1]
        groups = result['session_groups']
        self.assertEqual(groups['multiple'], before['multiple'])
        self.assertEqual(groups['single'], dict(sessions=101, events=dict(user_events=101)))
        self.assertEqual(groups['zero']['sessions'], 1)
        self.assertEqual(groups['zero']['events']['tool_events'], 1)
        self.assertEqual(sum(g['sessions'] for g in groups.values()), result['coverage']['sessions'])
        for key, count in result['events'].items():
            self.assertEqual(sum(g['events'].get(key, 0) for g in groups.values()), count)
        filtered = self.scan('week', '--agent', 'codex', '--skill', 'demo')[1]['session_groups']
        self.assertEqual(filtered['single'], dict(sessions=0, events={}))
        for group in ('zero', 'multiple'):
            self.assertEqual(filtered[group]['sessions'], 1)
            self.assertEqual(filtered[group]['events']['called:demo'], 1)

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

    @patch.dict(os.environ, RETRO_ACTIVE_PLUGINS='store/alpha/2,store/beta/1,store/escape/1')
    def test_plugin_owners_versions_and_redaction(self):
        for name in ('alpha/2/skills/group/shared', 'beta/1/skills/shared',
                     'alpha/2/skills/unique', 'alpha/1/skills/PRIVATE_FIXTURE',
                     'unused/1/skills/PRIVATE_FIXTURE'):
            self.write('.codex/plugins/cache/store/' + name + '/SKILL.md', [])
        self.write('outside/1/skills/PRIVATE_FIXTURE/SKILL.md', [])
        (self.home / '.codex/plugins/cache/store/escape').symlink_to(self.home / 'outside')
        def call(name, **args):
            return dict(timestamp=date.today().isoformat() + 'T12:00:00', type='response_item',
                        payload=dict(type='function_call', name=name, arguments=args))
        self.write('.codex/sessions/example.jsonl', [
            call('Skill', skill='shared'), call('Skill', skill='beta:shared'),
            call('Skill', skill='unique'), call('Skill', skill='PRIVATE_FIXTURE:unique'),
            call('Read', path='/home/.codex/plugins/cache/store/alpha/2/skills/group/shared/SKILL.md'),
            call('exec_command', cmd='python3 -B -m unittest discover -s scripts'),
            call('exec_command', cmd='echo "flutter test"')])
        _, detail, result = self.scan('skills', '--agent', 'codex', '--details')
        self.assertEqual(result['installed_candidates'], ['alpha:shared', 'alpha:unique', 'beta:shared'])
        self.assertEqual(result['events']['check_commands'], 1)
        self.assertEqual(detail['counts'], result['events'])
        self.assertEqual(result['events']['called:alpha:unique'], 1)
        self.assertEqual(result['events']['called:beta:shared'], 1)
        self.assertEqual(result['events']['read_attempt:alpha:shared'], 1)
        self.assertEqual(sum(k.startswith('called:ref-') for k in result['events']), 2)
        selected = self.scan('skills', '--agent', 'codex', '--skill', 'alpha:shared')[1]
        self.assertEqual(selected['coverage']['sessions'], 1)

    def test_claude_requires_enabled_plugin_and_unique_version(self):
        self.write('.claude/plugins/cache/store/demo/1/skills/example/SKILL.md', [])
        settings = self.home / '.claude/settings.json'
        for enabled in (False, True):
            settings.write_text(json.dumps({'enabledPlugins': {'demo@store': enabled}}))
            result = self.scan('skills', '--agent', 'claude')[1]
            self.assertEqual(result['installed_candidates'], ['demo:example'] if enabled else [])
        self.write('.claude/plugins/cache/store/demo/2/skills/new/SKILL.md', [])
        self.assertEqual(self.scan('skills', '--agent', 'claude')[1]['installed_candidates'], [])
        settings.write_text('broken')
        self.assertEqual(self.scan('skills', '--agent', 'claude')[1]['installed_candidates'], [])

    @unittest.skipUnless(sys.version_info >= (3, 11), 'stdlib TOML reader requires Python 3.11')
    @patch.dict(os.environ, RETRO_ACTIVE_PLUGINS='store/off/1')
    def test_codex_config_and_disabled_override(self):
        for plugin in ('on', 'off'):
            self.write(f'.codex/plugins/cache/store/{plugin}/1/skills/example/SKILL.md', [])
        config = self.home / '.codex/config.toml'
        config.write_text('[plugins."on@store"]\nenabled=true\n[plugins."off@store"]\nenabled=false')
        result = self.scan('skills', '--agent', 'codex')[1]
        self.assertEqual(result['installed_candidates'], ['on:example'])
