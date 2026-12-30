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

    def test_finch_tool_spellings_and_multiple_lookups(self):
        s = SkillEvidence(set())
        s.feed(row(type='function_call', call_id='a',
                   name='mcp__codex_apps__repofinch_read_catalog', arguments='{}'))
        s.feed(row(type='custom_tool_call', name='functions.exec', call_id='b',
                   input='await tools.mcp__codex_apps__repofinch_read_catalog({}); '
                         'await tools.mcp__repofinch__search_skills({})'))
        s.feed(row(type='custom_tool_call_output', call_id='b',
                   output='{"isError":true,"error":"unavailable"}'))
        self.assertEqual(s.result()['repofinch']['lookup_attempts'], 3)
        self.assertEqual(s.result()['repofinch']['candidates'], 0)
        self.assertEqual(s.result()['signals'], {})

    def test_finch_mentions_are_not_lookups(self):
        s = SkillEvidence(set())
        call = 'tools.mcp__codex_apps__repofinch__read_catalog({})'
        for text in [f'// {call}', f'/* {call} */', f'const sample = "{call}"',
                     f"console.log('{call}')", f'const code = `{call}`',
                     'const ref = tools.mcp__codex_apps__repofinch_read_catalog',
                     'await tools.mcp__codex_apps__repofinch_refresh_catalog({})']:
            s.feed(row(type='custom_tool_call', name='exec', input=text))
        self.assertEqual(s.result()['repofinch']['lookup_attempts'], 0)

    def test_catalog_is_independent_of_usage(self):
        s = SkillEvidence(set())
        s.feed(row(type='message', role='user', content='https://repofinch.com/repos/owner/logo-design?private'))
        s.feed(row(type='custom_tool_call', name='exec', call_id='a',
                   input='await tools.mcp__codex_apps__repofinch__read_catalog({})'))
        s.feed(row(type='custom_tool_call_output', call_id='a',
                   output='{"repo":"owner/hidden-project","skillId":"tdd"}'))
        self.assertEqual(s.result()['signals'], {})
        s.feed(row(type='function_call', name='Skill', arguments={'skill':'tdd'}))
        s.feed(row(type='function_call', name='read', arguments={'path':'/private/logo-design/SKILL.md'}))
        report = s.result()['repofinch']
        self.assertEqual(report['lookup_attempts'], 1)
        self.assertEqual(report['slug_matches']['tdd'], {'called':1, 'catalog_hits':1})
        self.assertEqual(report['slug_matches']['logo-design'], {'link_mentions':1, 'read_attempt':1})
        for label in ('private', 'owner', 'hidden-project'):
            self.assertNotIn(label, json.dumps(s.result()))

    def test_bounded_and_unrelated_output(self):
        s = SkillEvidence(set())
        s.feed(row(type='function_call_output', call_id='unmatched', output='{"skillId":"tdd"}'))
        self.assertEqual(s.result()['repofinch']['candidates'], 0)
        s.feed(row(type='message', role='assistant',
                   content=' '.join('https://repofinch.com/repos/u/repo%d' % i for i in range(300))))
        report = s.result()['repofinch']
        self.assertEqual(len(report['slug_matches']), 12)
        self.assertEqual(report['skipped_hits'], 44)

    def test_local_finch_and_github_hints(self):
        s = SkillEvidence(set())
        s.feed(row(type='custom_tool_call', name='exec',
                   input="await tools.exec_command({cmd:'cat /home/PRIVATE/RepoFinch-cache/eas-app-stores/SKILL.md'})"))
        s.feed(row(type='function_call', name='read_file',
                   arguments=json.dumps({'path':'/work/repo_finch/eas-app-stores.md'})))
        s.feed(row(type='custom_tool_call', name='exec',
                   input="await fetch('https://raw.githubusercontent.com/PRIVATE/foo/main/skills/tdd/SKILL.md')"))
        s.feed(row(type='function_call', name='exec_command',
                   arguments=json.dumps({'cmd':'curl -L https://raw.githubusercontent.com/PRIVATE/foo/main/mystery/SKILL.md'})))
        r = s.result()
        self.assertEqual(r['repofinch']['lookup_attempts'], 0)
        self.assertEqual(r['repofinch']['slug_matches']['eas-app-stores'], {'path_hints':2,'read_attempt':2})
        self.assertEqual(r['signals']['eas-app-stores']['read_attempt'], 2)
        self.assertEqual(r['signals']['tdd']['read_attempt'], 1)
        self.assertEqual(len(r['source_hints']), 3)
        self.assertNotIn('private', json.dumps(r).lower())
        self.assertNotIn('mystery', json.dumps(r))

    def test_no_read_from_mentions(self):
        s = SkillEvidence(set())
        s.feed(row(type='message', role='user', content='read /RepoFinch/tdd/SKILL.md'))
        s.feed(row(type='function_call', name='exec_command', arguments={'cmd':'echo /RepoFinch/tdd/SKILL.md'}))
        self.assertEqual(s.result()['source_hints'], [])

    def test_display_name_file(self):
        s = SkillEvidence(set())
        s.feed(row(type='function_call', name='read', arguments={'path':'/work/RepoFinch EAS App Stores.md'}))
        self.assertEqual(s.result()['source_hints'][0]['skill'], 'eas-app-stores')

    def test_root_skill_does_not_count_branch_as_skill(self):
        s = SkillEvidence(set())
        s.feed(row(type='function_call', name='exec_command',
                   arguments={'cmd':'curl https://raw.githubusercontent.com/private/tdd/main/SKILL.md'}))
        r = s.result()
        self.assertEqual(r['signals'], {'tdd':{'read_attempt':1}})
        self.assertNotIn('private', json.dumps(r))

    def test_compound_read_paths_and_js(self):
        s = SkillEvidence({'alpha','beta','gamma','delta','epsilon','zeta'})
        for name, arg in [
            ('exec_command', {'cmd':'cd ~/.codex/skills; cat alpha/SKILL.md beta/SKILL.md; head -4 beta/SKILL.md'}),
            ('exec_command', {'cmd':'head -30 SKILL.md','workdir':'/PRIVATE/gamma'}),
            ('exec', """await tools.exec_command({cmd:`cd ~/.codex/skills/delta && head -n 8 SKILL.md`})"""),
            ('exec', """await eval(load("sh"))(`cat ~/.codex/skills/{epsilon,zeta}/SKILL.md`)"""),
            ('js', {'code':"""await fs.readFile('/PRIVATE/alpha/SKILL.md','utf8')"""})]:
            s.feed(row(type='custom_tool_call',name=name,input=arg))
        signals = s.result()['signals']
        self.assertEqual(signals, {k:{'read_attempt': 2 if k=='alpha' else 1} for k in s.installed})
        self.assertNotIn('PRIVATE', json.dumps(s.result()))

    def test_no_inferred_use_from_examples_and_redirects(self):
        s = SkillEvidence({'alpha'})
        for name, arg in [
            ('exec_command',dict(cmd='echo "cat /alpha/SKILL.md"')),
            ('exec_command',dict(cmd='cat /foo.txt > /alpha/SKILL.md')),
            ('exec_command',dict(cmd='echo hello; ls /alpha/SKILL.md')),
            ('exec_command',dict(cmd="cat > demo <<'EOF'\ncat /alpha/SKILL.md\nEOF")),
            ('exec', """const note = "cat /alpha/SKILL.md";"""),
            ('exec', """await tools.exec_command({cmd:'echo /alpha/SKILL.md'})""")]:
            s.feed(row(type='custom_tool_call',name=name,input=arg))
        self.assertEqual(s.result()['signals'], {})

    def test_skill_cwd_does_not_cross_commands(self):
        s = SkillEvidence({'alpha'})
        for arg in ['cd /alpha', 'cat SKILL.md']:
            s.feed(row(type='function_call',name='exec_command',arguments=dict(cmd=arg)))
        self.assertEqual(s.result()['signals'], {})

    def test_empty_js_key_and_newline_no_edit(self):
        s = SkillEvidence({'skill-creator', 'code-review', 'skip'})
        s.feed(row(type='custom_tool_call',name='exec',input="""await eval(load(""))(`
cat ~/.codex/skills/code-review/SKILL.md
head -30 ~/.codex/skills/.system/skill-creator/SKILL.md
sed -i '' 's/a/b/g' ~/.codex/skills/skip/SKILL.md
`)"""))
        self.assertEqual(s.result()['signals'], {
            k:{'read_attempt':1} for k in ('code-review','skill-creator')})
