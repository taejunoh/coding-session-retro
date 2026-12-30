"""Fixed-label leads for a single Codex main rollout. No transcript text leaves the scanner."""
from collections import Counter
from hashlib import sha256
import json
import re

PROGRESS = re.compile(
    r'다음\s*(?:작업|단계|할 ?일)|진행\s*(?:중|상황|하고|했|됐)|계속\s*하고|'
    r'왜\s*(?:멈|중단)|병렬로?\s*(?:진행|하고)|전체\s*(?:플랜|계획)|'
    r"\b(?:what.?s next|any updates?|still working|why did you stop|progress report|working in parallel)\b", re.I)
CORRECTION = re.compile(
    r'^(?:아니[ ,.?야요]|그게 아니|내가 (?:말한|원한)|다시 (?:해|수정|확인)|'
    r'(?:no|that.s (?:wrong|not)|i (?:said|meant|asked)|try again|please redo)\b)|'
    r'안\s*맞|잘못[됐했된]|틀렸|여전히\s*(?:안|같)|still (?:broken|fails)', re.I)
# Signals, not verdicts. A successful JS wrapper does not establish command success.
EXIT = re.compile(r'^(?:Process exited with code|exit(?:[ _]code)?[:=])\s*(-?\d+)\s*$', re.I)
FAIL = re.compile(
    r'^(?:failed to call tool|apply_patch verification failed|script (?:failed\b|error:)'
    r'|(?:[\w.]+\.)?(?:ModuleNotFoundError|ImportError|SyntaxError|FileNotFoundError|'
    r'AssertionError|PermissionError|RuntimeError|TypeError|ValueError|Error):\s+\S'
    r'|(?:ba|z)?sh:(?:\s*\d+:)?\s*(?:no matches found|command not found|permission denied):'
    r'|FAILED \((?:errors|failures)=\d+|[1-9]\d* failed(?:,| in )'
    r'|[\w.]+ (?:received invalid arguments:|failed:)|curl: \(\d+\))', re.I)
WRAPPERS = ('output', 'outputs', 'result', 'results', 'content', 'text', 'stderr',
            'stdout', 'data', 'metadata', 'payload', 'structuredContent')


def output_signals(output):
    """Read bounded tool envelopes, never execute or retain arbitrary text."""
    flags = set()
    stack = [(output, 0)]
    for _ in range(512):
        if not stack:
            break
        value, depth = stack.pop()
        if depth >= 12:
            continue
        if isinstance(value, list):
            stack.extend((v, depth + 1) for v in reversed(value[:128]))
        elif isinstance(value, dict):
            code = value.get('exit_code', value.get('exitCode'))
            if isinstance(code, str) and re.fullmatch(r'-?\d{1,9}', code):
                code = int(code)
            has_code = type(code) is int
            failed = (has_code and code != 0) or value.get('isError') is True
            expected = value.get('expected_exit_code')
            if failed:
                if value.get('expected_failure') is True or (
                        has_code and code != 0 and type(expected) is int and expected == code):
                    flags.add('expected')
                    continue  # diagnostic text belongs to this explicit negative control
                flags.add('failure')
            elif has_code:
                flags.add('success')
            stack.extend((value[k], depth + 1) for k in WRAPPERS if k in value)
        elif isinstance(value, str):
            # Avoid arbitrary regex matches on source snippets and echoed command text.
            if len(value) > 262144:
                value = value[:131072] + '\n' + value[-131072:]
            value = value.strip()
            if not value:
                continue
            if value[0] in '[{"':
                obj = unpack(value)
                if obj is not value:
                    stack.append((obj, depth + 1))
                    continue
            for line in value.splitlines():
                line = line.strip()
                if line.startswith(('{', '[')) and len(stack) < 512:
                    obj = unpack(line)
                    if isinstance(obj, (list, dict)):
                        stack.append((obj, depth + 1))
                elif (match := EXIT.match(line)):
                    flags.add('success' if match[1] == '0' else 'failure')
                elif FAIL.match(line):
                    flags.add('failure')
    return flags


def unpack(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (ValueError, RecursionError):
            pass
    return value


def fingerprint(name, args):
    # Hash the complete input including working directory. Never compare bare tool names.
    if name not in ('exec', 'js', 'exec_command', 'apply_patch', 'shell', 'shell_command'):
        return None
    if isinstance(args, dict):
        body = args.get('cmd') or args.get('command') or args.get('code') or args.get('patch')
    else:
        body = args
    if not isinstance(body, str) or len(body.strip()) < 12:
        return None
    if re.search(r'write_stdin|wait_agent|yield_control|\.sleep\(|^\s*(?:sleep|tail -f)\s', body):
        return None
    return sha256(json.dumps([name, args], sort_keys=True).encode('utf8', 'replace')).digest()


CATEGORIES = (
    ('edit', r'apply_patch|write_text|writeFile|\*\*\* (?:Update|Add|Delete) File'),
    ('verification', r'\b(?:test|pytest|unittest|build|xcodebuild|gradlew|jest|vitest)\b|git diff --check'),
    ('device', r'\b(?:adb|simctl|devicectl|uiautomator|xcrun)\b|webdriveragent'),
    ('browser', r'\b(?:cua|playwright|locator|screenshot|dom_snapshot|getByRole|page|tab)\.?(?:\(|\.)'),
    ('status', r'git (?:status|diff|log|show|rev-parse|branch)|\b(?:ps|pgrep|lsof|stat|du|df)\s'),
    ('network', r'\b(?:curl|wget|fetch|requests\.get|gh api)\b|mcp__|web__run'),
    ('read_or_search', r'\b(?:cat|head|tail|rg|grep|sed|find|ls|wc|awk|read_text|readFile|glob|open)\b'),
    ('script', r'\b(?:python3?|node|ruby|bash|zsh|osascript|eval|load)\b'),
)
POLL = re.compile(r'\b(?:sleep|watch|poll|setTimeout|setInterval|waitForTimeout|write_stdin|wait_agent)\b')
STORE = re.compile(r'(?:market://details|play\.google\.com/store/apps/details)\?id=([\w.]+)')
DEVICE = re.compile(r'\badb(?:\s+-s\s+([\w.:-]+))?\s+shell\b')
PACKAGE = re.compile(r'\b(?:dumpsys package|pm path|pm list packages)\s+([\w.]+)')
FILE = re.compile(r"""\b(?:cat|head|tail|less)\s+(?:-\w+\s+(?:\d+\s+)?)?["']?([\w./~-]+\.\w+)\b""")
SCOPE = re.compile(r"""(?:\b(?:workdir|cwd)["']?\s*:\s*|\bcd\s+|\bANDROID_SERIAL=)["'`]?([^"'`\s,;&]+)""")


def category(name, body):
    return next((label for label, pat in CATEGORIES if re.search(pat, body, re.I)),
                'javascript' if name == 'js' else 'other')


def intent(body):
    # Match only narrow read/check operations with an identifiable target.
    if POLL.search(body):
        return None
    if 'adb' in body:
        device = DEVICE.search(body)
        if not device:
            return None
        target = STORE.search(body)
        label = 'play_store_listing'
        if not target:
            target = PACKAGE.search(body)
            label = 'android_package_check'
        serial = device[1]
    else:
        target = FILE.search(body)
        label, serial = 'file_inspection', None
    if target:
        context = (serial, target[1], SCOPE.findall(body))
        return label, sha256(repr(context).encode('utf8', 'replace')).digest()


class Friction:
    def __init__(self):
        self.recent = {}
        self.pending = {}
        self.repeat_kinds = Counter()
        self.intents = {}
        self.variants = Counter()
        self.last_output = {}
        self.failed = set()
        self.active = set()
        self.count = Counter()
        self.prompts = {'message': Counter(), 'user_message': Counter()}

    def feed(self, row):
        kind, p = row.get('type'), row.get('payload')
        if not isinstance(p, dict):
            return
        t = p.get('type')
        if (kind == 'event_msg' and t in ('task_started', 'task_complete', 'user_message')) or (
                kind == 'response_item' and t == 'message' and p.get('role') == 'user'):
            self.intents.clear()
        if kind == 'event_msg' and t == 'user_message':
            self.prompt(t, p.get('message'))
        if kind != 'response_item':
            return
        if t == 'message' and p.get('role') == 'user':
            content = p.get('content')
            if isinstance(content, list):
                content = ' '.join(x['text'] for x in content if isinstance(x, dict)
                                   and isinstance(x.get('text'), str))
            self.prompt(t, content)
            return
        if t == 'agent_message':
            from retro import parts
            if parts(p.get('content')).startswith('Message Type: FINAL_ANSWER'):
                agent = p.get('author')
                if agent in self.active:
                    self.active.remove(agent)
                    self.count['finished'] += 1
            return
        cid = p.get('call_id')
        if not isinstance(cid, str) or not cid:
            return
        if t in ('function_call', 'custom_tool_call'):
            name = str(p.get('name')).split('.')[-1]
            args = unpack(p.get('arguments', p.get('input')))
            key = fingerprint(name, args)
            previous = None
            if key:
                self.count['comparable'] += 1
                body = str(args)[:4096]
                if name == 'apply_patch' or 'apply_patch' in body:
                    self.intents.clear()
                match = intent(body)
                if match:
                    prior = self.intents.pop(match, None)
                    if prior and prior[0] != key and self.count['comparable'] - prior[1] <= 8:
                        self.variants[match[0]] += 1
                    self.intents[match] = (key, self.count['comparable'])
                    if len(self.intents) > 8:
                        self.intents.pop(next(iter(self.intents)))
                previous = self.recent.pop(key, None)
                if previous:
                    self.count['repeats'] += 1
                    self.repeat_kinds[category(name, body)] += 1
                    if previous[1]:
                        self.count['after_failure'] += 1
                if key in self.failed:
                    self.count['after_two_failures'] += 1
                self.recent[key] = (cid, False)
                if len(self.recent) > 50:
                    oldest = next(iter(self.recent))
                    self.failed.discard(oldest)
                    self.last_output.pop(oldest, None)
                    self.recent.pop(oldest)
            self.pending[cid] = (key, name, bool(key and previous and previous[1]))
            if len(self.pending) > 256:
                self.pending.pop(next(iter(self.pending)))
        elif t in ('function_call_output', 'custom_tool_call_output') and cid in self.pending:
            key, name, retry = self.pending.pop(cid)
            output = p.get('output')
            self.count['matched'] += 1
            if key:
                self.failed.discard(key)
                if isinstance(output, str) and output and self.recent.get(key, (None,))[0] == cid:
                    digest = sha256(output.encode('utf8', 'replace')).digest()
                    if self.last_output.get(key) == digest:
                        self.count['same_output'] += 1
                    self.last_output[key] = digest
            signals = output_signals(output)
            if 'expected' in signals:
                self.count['expected'] += 1
            if 'success' in signals:
                if 'failure' in signals:
                    self.count['mixed'] += 1
                elif retry and self.recent.get(key) == (cid, False):
                    self.count['recovered'] += 1
            if 'failure' in signals:
                self.count['failures'] += 1
                if key and self.recent.get(key) == (cid, False):
                    self.recent[key] = (cid, True)
                    if retry:
                        self.failed.add(key)
            if name in ('spawn_agent', 'wait_agent'):
                self.delegation(name, unpack(output))

    def prompt(self, kind, text):
        if not isinstance(text, str):
            return
        text = text.strip()
        if text.startswith('<subagent_notification>'):
            self.finish(unpack(text.split('>', 1)[1].split('</subagent_notification>', 1)[0]))
            return
        if not text or text.startswith(('<', '# AGENTS.md')):
            return
        counts = self.prompts[kind]
        counts['messages'] += 1
        if len(text) <= 200 and PROGRESS.search(text):
            counts['progress'] += 1
            if '?' in text or '？' in text:
                counts['progress_questions'] += 1
        if CORRECTION.search(text[:200]):
            counts['corrections'] += 1

    def finish(self, data):
        if isinstance(data, dict) and isinstance(data.get('status'), dict):
            for agent, state in data['status'].items():
                if (isinstance(state, dict) and ('completed' in state or 'errored' in state)) or (
                        isinstance(state, str) and state in ('completed', 'errored', 'shutdown')):
                    if agent in self.active:
                        self.active.remove(agent)
                        self.count['finished'] += 1

    def delegation(self, name, data):
        if not isinstance(data, dict):
            return
        agent = data.get('task_name') or data.get('agent_id')
        if name == 'spawn_agent' and isinstance(agent, str):
            self.active.add(agent)
            self.count['spawned'] += 1
            self.count['peak'] = max(self.count['peak'], len(self.active))
        elif name == 'wait_agent':
            self.finish(data)

    def result(self):
        c = self.count
        u = self.prompts['message'] or self.prompts['user_message']
        return dict(matched_outputs=c['matched'], failure_signals=c['failures'],
                    expected_failure_signals=c['expected'], mixed_outcome_signals=c['mixed'],
                    successful_retries=c['recovered'],
                    comparable_calls=c['comparable'], exact_repeats_last_50=c['repeats'],
                    same_intent_candidates=dict(self.variants),
                    repeat_categories=dict(self.repeat_kinds), repeated_identical_output=c['same_output'],
                    repeats_after_failure=c['after_failure'],
                    repeats_after_two_failures=c['after_two_failures'], user_messages=u['messages'],
                    progress_prompt_candidates=u['progress'],
                    progress_with_question_mark=u['progress_questions'], correction_candidates=u['corrections'],
                    spawn_ids_observed=c['spawned'], terminal_events_matched=c['finished'],
                    peak_open_delegations=c['peak'] if c['finished'] else None)
