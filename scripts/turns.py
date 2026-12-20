"""Rank completed turns and compare intervals separated by explicit review markers."""
from collections import Counter
from heapq import nlargest
import re

from retro import parts, TASKS
from activity import Activity

MARK = re.compile(r'\[retro:(?:verification|device|parallel|progress|checkpoint)\]')
PROMPT = {
    'acceptance': r'완료\s*기준|통과\s*조건|성공\s*기준|acceptance criteria|done when|must pass',
    'constraint': r'하지\s*마|건드리지|금지|제외|do not|must not|without changing',
    'continuation': r'^(?:계속|다음|진행(?:해|하자)|continue|go ahead|next)[.!? ]*$',
}


def snapshot(friction, usage, counts, turns):
    f = friction.result()
    return Counter(turns=len(turns), duration_ms=counts['duration_ms'],
                   missing_times=counts['unknown_durations'], tokens=usage['total_tokens'],
                   uncached=usage['input_tokens'] - usage['cached_input_tokens'],
                   calls=f['matched_outputs'], errors=f['failure_signals'],
                   repeats=f['exact_repeats_last_50'], eligible=f['comparable_calls'],
                   progress=f['progress_prompt_candidates'], messages=f['user_messages'])


MIN_TURNS = 5
MIN_EVENTS = 20


def rates(c):
    return {key: round(100*c[key]/c[base], 2) if c[base] >= MIN_EVENTS else None
            for key, base in [('progress','messages'), ('errors','calls'), ('repeats','eligible')]}


class Turns:
    def __init__(self):
        self.data = {}
        self.prompts = Counter()
        self.activity = Activity()
        self.active = None
        self.before = self.previous = None
        self.start = Counter()
        self.reviews = 0

    def begin(self, key, totals):
        if isinstance(key, str) and key:
            self.active = key
            self.activity = Activity()
            self.before = totals
            self.data.setdefault(key, {'turn':len(self.data)+1, 'topic':'other'})

    def message(self, payload):
        text = parts(payload.get('content')).strip()[:4000]
        if not text or text.startswith(('<', '# AGENTS.md')):
            return
        for label, pattern in PROMPT.items():
            if re.search(pattern, text, re.I):
                self.prompts[label] += 1
        if self.active:
            self.activity.observe(text, request=True)
            task = self.data[self.active]
            if task['topic'] == 'other':
                task['topic'] = next((k for k, v in TASKS.items() if re.search(v,text,re.I)), 'other')

    def tokens(self, key, record):
        if not isinstance(key, str) or not key:
            return
        task = self.data.setdefault(key, {'turn':len(self.data)+1, 'topic':'other'})
        task['tokens'] = task.get('tokens',0) + record['total_tokens']
        task['uncached_input'] = task.get('uncached_input',0) + record['input_tokens'] - record['cached_input_tokens']

    def complete(self, p, totals):
        key = p['turn_id']
        task = self.data.setdefault(key, {'turn':len(self.data)+1, 'topic':'other'})
        task['complete'] = True
        if key == self.active:
            task.update(self.activity.title())
        ms = p.get('duration_ms')
        if type(ms) is int and ms >= 0:
            task['duration_ms'] = ms
        final = p.get('last_agent_message')
        if isinstance(final, str) and MARK.search(final):
            task['review'] = True
            self.reviews += 1
            self.previous = self.before - self.start if key == self.active and self.before is not None else None
            self.start = totals
        if key == self.active:
            self.active = self.before = None

    def report(self, totals):
        work = [{k:v for k,v in task.items() if k != 'complete'} for task in self.data.values()
                if task.get('complete') and not task.get('review')]
        def top(k):
            return nlargest(5, (t for t in work if k in t), key=lambda t:t[k])
        trend = {'checkpoints':self.reviews}
        if self.reviews:
            now = totals - self.start
            trend['since_review'] = dict(now, turns=now['turns'])
            if self.previous is not None:
                trend['previous_window'] = dict(self.previous, turns=self.previous['turns'])
                trend['insufficient_sample'] = True
                if min(now['turns'], self.previous['turns']) >= MIN_TURNS:
                    a, b = rates(self.previous), rates(now)
                    changes = {k:round(b[k]-a[k],2) for k in a if None not in (a[k], b[k])}
                    if changes:
                        trend['change_percentage_points'] = changes
                        trend['insufficient_sample'] = len(changes) < len(a)
        example = None
        if totals['progress'] >= 2:
            example = dict(before='Any updates?', after='At each milestone, report the result, blocker and next step.')
        elif self.prompts['continuation'] >= 2:
            example = dict(before='Continue.', after='Continue the agreed plan, verify each step and stop at approval boundaries.')
        elif totals['errors'] and not self.prompts['acceptance']:
            example = dict(before='Fix the issue.', after='Reproduce the failure, make the smallest fix and rerun the same check.')
        return dict(by_tokens=top('tokens'), by_duration=top('duration_ms'),
                    illustrative_prompt=example,
                    unranked_tokens=totals['tokens']-sum(t.get('tokens',0) for t in work),
                    prompt_signals=self.prompts, trend=trend)
