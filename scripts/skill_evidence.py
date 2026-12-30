"""Bounded, non-causal signals for a single local session."""
from collections import Counter, defaultdict
import re
import json

from retro import HOME, ROOTS, parts, safe, signals, tool, ident

# Suggest only specific task matches, never arbitrary text from a transcript.
MATCHES = {
    'parallel-mobile-testing': r'^(?=.*\bios\b)(?=.*(?:android|안드로이드))(?=.*(?:test|device|검증|실기기|테스트))',
    'logo-design': r'^(?=.*(?:\blogo\b|로고))(?=.*(?:design|create|make|디자인|만들|제작))',
    'frontend-design': r'^(?=.*(?:landing page|웹사이트|랜딩 페이지))(?=.*(?:design|디자인))',
    'systematic-debugging': r'\breproduce (?:a |the )?(?:crash|bug)\b|(?:오류|버그|크래시)\s*재현',
    'test-driven-development': r'\btdd\b|test.driven development|테스트 주도 개발',
    'code-review': r'\bcode review\b|코드\s*리뷰',
}
KNOWN = set(MATCHES) | {'verification-before-completion', 'coding-session-retro',
                        'brainstorming', 'writing-plans', 'eas-app-stores', 'tdd'}
FINCH_URL = re.compile(r'https?://(?:www\.)?repofinch\.com/repos/[\w.-]+/([\w.-]+)', re.I)
FINCH_CALL = re.compile(r'\bmcp__(?:codex_apps__)?repofinch_{1,2}(?:read_catalog|search\w*|find\w*)\s*\(', re.I)
# Scan only the bounded JS payload. Never evaluate a recorded command.
# Skip strings (including templates) and comments before counting call sites.
_JS_LITERAL = re.compile(
    r"""//[^\n\r]*|/\*.*?(?:\*/|\Z)|"(?:\\.|[^"\\])*(?:"|\Z)|"""
    r"""'(?:\\.|[^'\\])*(?:'|\Z)|`(?:\\.|[^`\\])*(?:`|\Z)""", re.S
)


def finch_attempts(name, text):
    if FINCH_CALL.fullmatch(name + '('):
        return 1
    if name not in ('exec', 'functions.exec') or 'repofinch' not in text.lower():
        return 0
    code = _JS_LITERAL.sub(' ', text)
    return sum(1 for _ in FINCH_CALL.finditer(code))


FINCH_FIELD = re.compile(r'"(?:skillId|skillSlug|repo)"\s*:\s*"(?:[\w.-]+/)?([\w.-]+)"')


FINCH_DIR = re.compile(r'(?:^|[/_.-])repo[-_ ]?finch(?:[-_. ]|/)', re.I)
GITHUB = re.compile(r'https://(?:raw\.githubusercontent\.com|github\.com)/([\w.-]+/[\w.-]+)/', re.I)
PATH = re.compile(r"""(?:^|[\s"'\x60(])([^\s"'\x60;|&()<>]{1,700}\.md)\b""", re.I)
READ = re.compile(r"""(?:^|[\s"'\x60;|&])(?:cat|head|tail|less|sed|curl|wget)\s+|\b(?:readFile(?:Sync)?|fetch|Path)\(""")
READ_TOOLS = {'read', 'read_file', 'view_file', 'readfile', 'cat'}


def read_sources(name, args, text):
    """Extract evidence from a read-shaped command only. Never open paths."""
    if '.md' not in text.lower():
        return
    direct = name in READ_TOOLS
    if not direct and name not in ('exec','functions.exec','exec_command','shell','shell_command','js'):
        return
    if isinstance(args, str) and args.startswith('{'):
        try:
            args = json.loads(text)
        except (ValueError, RecursionError):
            return
    if isinstance(args, dict):
        keys = ('file_path','path','AbsolutePath','filePath') if direct else ('cmd','command','CommandLine','code')
        text = next((args[k][:65536] for k in keys if isinstance(args.get(k),str)), '')
    for block in re.split(r'[;|&\n]', text):
        if not direct and not READ.search(block):
            continue
        if 'finch' in block.lower():
            block = re.sub(r'repo[ _-]?finch[ _-]+([a-z0-9]+(?:[ _-]+[a-z0-9]+){0,8})(?=\.md|/)',
                           lambda m: 'repofinch/' + '-'.join(m[1].lower().split()), block, flags=re.I)
        for match in PATH.finditer(block):
            path = match[1].lower()
            repo = GITHUB.match(path)
            finch = not repo and FINCH_DIR.search(path)
            if not finch and not repo:
                continue
            directory, _, filename = path.rpartition('/')
            if filename == 'skill.md':
                key = directory.rsplit('/',1)[-1]
                if repo and key in ('main','master','head'):
                    key = repo[1].split('/')[1]
            elif finch and filename.endswith('.md'):
                key = filename[:-3]
                if key not in KNOWN:
                    continue
            else:
                continue
            if safe(key):
                yield key, ('github-' + ident(repo[1]) if repo else 'repofinch_path')


class SkillEvidence:
    def __init__(self, installed=None):
        if installed is None:
            installed = set()
            for base in (HOME / ROOTS['codex'][2], HOME / ROOTS['codex'][2] / '.system',
                         HOME / '.agents/skills'):
                try:
                    installed.update(p.parent.name for p in base.glob('*/SKILL.md')
                                     if safe(p.parent.name))
                except OSError:
                    continue
        self.installed = set(installed)
        self.stats = defaultdict(Counter)
        self.finch = defaultdict(Counter)
        self.sources = Counter()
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
        attempts = finch_attempts(name, text)
        if attempts:
            self.finch_calls += attempts
            if isinstance(cid, str) and len(self.finch_pending) < 32:
                self.finch_pending.add(cid)
        if name in ('exec', 'functions.exec') and isinstance(args, str):
            # Raw JavaScript is data. Do not run it or parse embedded responses.
            args = {'cmd': args}
        observed = set()
        source_reads = set(read_sources(name, args, text))
        for slug, origin in sorted(source_reads):
            if origin == 'repofinch_path' and (slug in self.finch or len(self.finch) < 256):
                self.finch[slug]['path_hints'] += 1
            label = slug if slug in KNOWN or slug in self.installed else 'ref-' + ident(slug)
            if (label, origin) in self.sources or len(self.sources) < 256:
                self.sources[label, origin] += 1
        check = False
        matches = set()
        hints = [('read_attempt:' + key, 1) for key, origin in source_reads]
        for label, _ in [*tool(name, args), *hints]:
            if label == 'check_commands':
                check = True
            action, _, key = label.partition(':')
            if action in ('called', 'read_attempt'):
                key = key.split(':')[-1]
                if key.lower() in ('main','master','head') and any(
                        origin.startswith('github-') for _,origin in source_reads):
                    continue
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
                'source_hints': [dict(skill=k, origin=o, read_attempts=n)
                                 for (k,o),n in self.sources.most_common(12)],
                'unmatched_before_first_observed_use': dict(early),
                'signals': {key: dict(self.stats[key]) for key in sorted(self.stats)},
                'task_matches_without_signal': sorted(missing),
                'requests_without_same_turn_signal': dict(self.unmatched + Counter(self.pending))}
