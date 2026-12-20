"""Approximate delegation windows from main-thread events, never worker transcripts."""
from collections import Counter
from datetime import datetime
from hashlib import sha256

from friction import unpack
from retro import parts


def millis(row):
    try:
        t = datetime.fromisoformat(row['timestamp'].replace('Z', '+00:00'))
        return round(t.timestamp() * 1000) if t.tzinfo else None
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError, OSError):
        return None


def spans(intervals):
    """Return union and time covered by at least two complete windows."""
    if not intervals:
        return None, None
    changes = Counter()
    for start, end, _ in intervals:
        changes[start] += 1
        changes[end] -= 1
    prev = active = total = overlap = 0
    for t in sorted(changes):
        if active:
            total += t - prev
        if active >= 2:
            overlap += t - prev
        active += changes[t]
        prev = t
    return total, overlap


class Delegation:
    def __init__(self):
        self.pending = {}
        self.aliases = {}
        self.active = {}
        self.work = []
        self.waits = []
        self.seen = set()
        self.requests = self.duplicates = self.wait_count = 0

    def finish(self, name, end):
        if not isinstance(name, str):
            return
        launch = self.active.pop(self.aliases.get(name, name), None)
        if launch:
            start, ordinal = launch
            if start is not None and end is not None and end >= start:
                self.work.append((start, end, ordinal))

    def feed(self, row):
        p = row.get('payload')
        if row.get('type') != 'response_item' or not isinstance(p, dict):
            return
        kind = p.get('type')
        if kind == 'agent_message' and parts(p.get('content')).startswith('Message Type: FINAL_ANSWER'):
            self.finish(p.get('author'), millis(row))
            return
        cid = p.get('call_id')
        if not isinstance(cid, str) or not cid:
            return
        if kind == 'function_call':
            op = str(p.get('name')).split('.')[-1]
            if op not in ('spawn_agent', 'followup_task', 'wait_agent'):
                return
            args = unpack(p.get('arguments'))
            args = args if isinstance(args, dict) else {}
            if op == 'wait_agent':
                self.wait_count += 1
            else:
                self.requests += 1
                msg = args.get('message')
                if isinstance(msg, str) and len(msg.strip()) >= 24:
                    key = sha256(msg.strip().encode('utf8', 'replace')).digest()
                    self.duplicates += key in self.seen
                    self.seen.add(key)
            self.pending[cid] = op, millis(row), self.requests, args.get('target')
            return
        if kind != 'function_call_output' or cid not in self.pending:
            return
        op, start, ordinal, target = self.pending.pop(cid)
        end = millis(row)
        data = unpack(p.get('output'))
        if op == 'wait_agent':
            if start is not None and end is not None and end >= start:
                self.waits.append((start, end, 0))
            status = data.get('status') if isinstance(data, dict) else None
            if isinstance(status, dict):
                for name, state in status.items():
                    keys = set(state) if isinstance(state, dict) else {str(state)}
                    if keys.intersection(('completed', 'errored', 'shutdown')):
                        self.finish(name, end)
            return
        if not isinstance(data, dict) or data.get('error') or data.get('isError'):
            return
        names = [n for n in (data.get('task_name'), data.get('agent_id'), target)
                 if isinstance(n, str) and n]
        if names:
            canonical = next((self.aliases[n] for n in names if n in self.aliases), names[0])
            for n in names:
                self.aliases[n] = canonical
            # Steering an already active worker does not start another parallel window.
            self.active.setdefault(canonical, (start, ordinal))

    def result(self):
        union, overlap = spans(self.work)
        wait, _ = spans(self.waits)
        elapsed = sorted(((b-a, i) for a,b,i in self.work), reverse=True)
        return dict(requests=self.requests, timed_windows=len(elapsed),
                    duplicate_message_candidates=self.duplicates,
                    worker_union_ms=union, overlap_ms=overlap,
                    overlap_pct=round(100*overlap/union, 1) if union else None,
                    wait_calls=self.wait_count, timed_waits=len(self.waits), wait_union_ms=wait,
                    longest=[dict(request=i, elapsed_ms=d) for d,i in elapsed[:5]])
