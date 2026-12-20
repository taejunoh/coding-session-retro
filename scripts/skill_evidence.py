"""Bounded, non-causal signals for a single local session."""
from collections import Counter, defaultdict
import re

from retro import HOME, ROOTS, parts, safe, signals, tool, ident

# Suggest only specific task matches, never arbitrary text from a transcript.
MATCHES = {
    'parallel-mobile-testing': r'(?=.*\bios\b)(?=.*(?:android|안드로이드))(?=.*(?:test|device|검증|실기기|테스트))',
    'logo-design': r'(?=.*(?:\blogo\b|로고))(?=.*(?:design|create|make|디자인|만들|제작))',
    'frontend-design': r'(?=.*(?:landing page|웹사이트|랜딩 페이지))(?=.*(?:design|디자인))',
    'systematic-debugging': r'\breproduce (?:a |the )?(?:crash|bug)\b|(?:오류|버그|크래시)\s*재현',
    'test-driven-development': r'\btdd\b|test.driven development|테스트 주도 개발',
    'code-review': r'\bcode review\b|코드\s*리뷰',
}
KNOWN = set(MATCHES) | {'verification-before-completion', 'coding-session-retro',
                        'brainstorming', 'writing-plans', 'eas-app-stores', 'tdd'}
CHECK = re.compile(r'\b(?:xcodebuild\b[^\n;]*?\btest|swift test|gradlew? :?[\w:]*[Tt]est\w*|'
                   r'python3? (?:-B )?-m unittest|npx playwright test)\b')


FINCH_URL = re.compile(r'https?://(?:www\.)?repofinch\.com/repos/[\w.-]+/([\w.-]+)', re.I)
FINCH_CALL = re.compile(r'\bmcp__(?:codex_apps__)?repofinch__(?:read_catalog|search\w*|find\w*)\s*\(', re.I)
FINCH_FIELD = re.compile(r'"(?:skillId|skillSlug|repo)"\s*:\s*"(?:[\w.-]+/)?([\w.-]+)"')


class SkillEvidence:
    def __init__(self, installed=None):
        if installed is None:
            installed = set()
            for base in (HOME / ROOTS['codex'][2], HOME / '.agents/skills'):
                try:
                    installed.update(p.parent.name for p in base.glob('*/SKILL.md')
                                     if safe(p.parent.name))
                except OSError:
                    continue
        self.installed = set(installed)
        self.stats = defaultdict(Counter)
        self.finch = defaultdict(Counter)
        self.finch_pending = set()
        self.finch_calls = 0
        self.finch_skipped = 0
        self.active = set()
        self.relevant = set()
        self.pending = set()
        self.unmatched = Counter()
        self.before_first_signal = Counter()

    def end_task(self):
        self.before_first_signal.update(self.pending.difference(self.stats))
        self.unmatched.update(self.pending)
        self.pending.clear()
        self.active.clear()

    def finch_links(self, text, catalog=False):
        # A repository slug is only a candidate. Collections may have several skills.
        if not isinstance(text, str):
            return
        sample = text[:65536]
        names = set(FINCH_URL.findall(sample)) if 'repofinch.com/repos/' in sample.lower() else set()
        if catalog:
            names.update(FINCH_FIELD.findall(sample.replace(r'\"', '"')))
        for name in sorted(names):
            key = name.lower().rstrip('.')
            if not safe(key):
                continue
            if len(self.finch) >= 256 and key not in self.finch:
                self.finch_skipped += 1
                continue
            self.finch[key]['catalog_hits' if catalog else 'link_mentions'] += 1

    def finch_summary(self):
        # Hide unfamiliar labels, even for plausible-looking URLs and tool results.
        ranked = sorted(self.finch, key=lambda k: (-self.finch[k]['called'],
                        -self.finch[k]['read_attempt'], -sum(self.finch[k].values()), k))
        return {'lookup_attempts': self.finch_calls, 'candidates': len(ranked),
                'omitted': max(0, len(ranked)-12), 'skipped_hits': self.finch_skipped,
                'slug_matches': {k if k in KNOWN or k in self.installed else 'ref-' + ident(k):
                                 dict(self.finch[k]) for k in ranked[:12]}}

    def feed(self, row):
        p = row.get('payload')
        if not isinstance(p, dict):
            return
        kind = p.get('type')
        if row.get('type') == 'event_msg' and kind in ('task_started', 'task_complete'):
            self.end_task()
        if row.get('type') != 'response_item':
            return
        cid = p.get('call_id')
        if kind in ('function_call_output', 'custom_tool_call_output'):
            matched = isinstance(cid, str) and cid in self.finch_pending
            if matched:
                self.finch_pending.discard(cid)
            self.finch_links(p.get('output'), matched)
            return
        if kind == 'message' and p.get('role') == 'assistant':
            self.finch_links(parts(p.get('content')))
        if kind == 'message' and p.get('role') == 'user':
            if parts(p.get('content')).lstrip().startswith('<'):
                return
            if not dict(signals('codex', row)).get('user_events'):
                return
            self.end_task()
            text = parts(p.get('content'))[:5000]
            self.finch_links(text)
            for key, pattern in MATCHES.items():
                if key in self.installed and re.search(pattern, text, re.I | re.S):
                    self.relevant.add(key)
                    self.pending.add(key)
            return
        if kind not in ('custom_tool_call', 'function_call'):
            return
        name = str(p.get('name') or '').lower()
        args = p.get('arguments', p.get('input'))
        text = args[:65536] if isinstance(args, str) else str(args)[:65536]
        self.finch_links(text)
        if FINCH_CALL.fullmatch(name + '(') or (
                name in ('exec', 'functions.exec') and 'repofinch' in text and FINCH_CALL.search(text)):
            self.finch_calls += 1
            if isinstance(cid, str) and len(self.finch_pending) < 32:
                self.finch_pending.add(cid)
        if name in ('exec', 'functions.exec') and isinstance(args, str):
            # Raw JavaScript is data. Do not run it or parse embedded responses.
            args = {'cmd': args}
        observed = set()
        check = name in ('exec', 'functions.exec', 'exec_command', 'shell') and CHECK.search(str(args))
        matches = set()
        for label, _ in tool(name, args):
            if label == 'check_commands':
                check = True
            action, _, key = label.partition(':')
            if action in ('called', 'read_attempt'):
                key = key.split(':')[-1]
                if key.lower() in self.finch:
                    matches.add((key.lower(), action))
                if key not in KNOWN and key not in self.installed:
                    key = '(other)'
                observed.add((key, action))
            elif action == 'unidentified_calls':
                observed.add(('(other)', 'called'))
        for key, action in matches:
            self.finch[key][action] += 1
        if check:
            for key in self.active:
                self.stats[key]['later_check_commands'] += 1
        for key, action in observed:
            self.stats[key][action] += 1
            self.active.add(key)
            self.pending.discard(key)
            if key == 'tdd':
                self.pending.discard('test-driven-development')

    def result(self):
        missing = self.relevant.difference(self.stats)
        if 'tdd' in self.stats:
            missing.discard('test-driven-development')
        early = self.before_first_signal + Counter(self.pending.difference(self.stats))
        return {'repofinch': self.finch_summary(),
                'unmatched_before_first_observed_use': dict(early),
                'signals': {key: dict(self.stats[key]) for key in sorted(self.stats)},
                'task_matches_without_signal': sorted(missing),
                'requests_without_same_turn_signal': dict(self.unmatched + Counter(self.pending))}
