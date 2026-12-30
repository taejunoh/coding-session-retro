"""Read one explicit Codex session. Only fixed-label counters leave this process."""
from collections import Counter
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
import os
from uuid import UUID
from friction import Friction
from turns import Turns, snapshot
from delegation import Delegation
from skill_evidence import SkillEvidence
from review_context import ReviewContext

TOOLS = {'exec', 'js', 'wait', 'spawn_agent', 'followup_task', 'request_user_input_async',
         'wait_agent', 'send_message', 'apply_patch', 'exec_command', 'write_stdin'}
TOKENS = ('input_tokens', 'cached_input_tokens', 'output_tokens', 'total_tokens')


def metrics(stream, until=None):
    sizes, pending = Counter(), {}
    counts, usage, tools = Counter(), Counter(), Counter()
    friction, skills, review = Friction(), SkillEvidence(), ReviewContext()
    ranking, delegation = Turns(), Delegation()
    responses, turns = set(), set()
    for line in stream:
        try:
            row = json.loads(line)
            if until and datetime.fromisoformat(row['timestamp'].replace('Z', '+00:00')) > until:
                continue
            kind, p = row['type'], row['payload']
            if not isinstance(p, dict):
                raise ValueError
            if kind == 'event_msg' and p.get('type') == 'task_started':
                ranking.begin(p.get('turn_id'), snapshot(friction, usage, counts, turns))
            if kind == 'response_item' and p.get('type') == 'message' and p.get('role') == 'user':
                ranking.message(p)
            delegation.feed(row)
            friction.feed(row)
            skills.feed(row)
            review.feed(row)
            if kind == 'session_meta' and (p.get('source') == 'subagent' or
                    isinstance(p.get('source'), dict) and 'subagent' in p['source']):
                raise SystemExit('Expected a main session')
            if kind == 'compacted':
                counts['compactions'] += 1
            elif kind == 'response_item' and p.get('type') in ('function_call', 'custom_tool_call'):
                name = p.get('name')
                if ranking.active:
                    ranking.activity.observe(p.get('input') or p.get('arguments'))
                category = name if name in TOOLS else 'other'
                tools[category] += 1
                if isinstance(p.get('call_id'), str):
                    pending[p['call_id']] = category
                    if len(pending) > 256:
                        pending.pop(next(iter(pending)))
                if name == 'request_user_input_async':
                    questions = json.loads(p['arguments'])['questions']
                    if isinstance(questions, list):
                        counts['questions'] += len(questions)
            elif kind == 'response_item' and p.get('type') in ('function_call_output', 'custom_tool_call_output'):
                category = pending.pop(p.get('call_id'), None)
                if category and isinstance(p.get('output'), str):
                    sizes[category] += len(p['output'])
            elif kind == 'event_msg' and p.get('type') == 'task_complete':
                if p['turn_id'] not in turns:
                    duration = p.get('duration_ms')
                    if type(duration) is int and duration >= 0:
                        counts['duration_ms'] += duration
                    else:
                        counts['unknown_durations'] += 1
                    turns.add(p['turn_id'])
                    ranking.complete(p, snapshot(friction, usage, counts, turns))
            elif kind == 'token_usage_record' and p['response_id'] not in responses:
                record = {key: p['usage'][key] for key in TOKENS}
                if not p['response_id'] or any(type(x) is not int or x < 0 for x in record.values()):
                    raise ValueError
                if record['cached_input_tokens'] > record['input_tokens']:
                    raise ValueError
                responses.add(p['response_id'])
                usage.update(record)
                ranking.tokens(p.get("turn_id"), record)
        except (KeyError, ValueError, TypeError, AttributeError, RecursionError):
            counts['unreadable'] += 1
    return dict(counts, completed_turns=len(turns), calls=sum(tools.values()), tools=tools,
                responses=len(responses), tokens=usage or None,
                output_characters=dict(sizes.most_common(5)),
                work=ranking.report(snapshot(friction, usage, counts, turns)),
                delegation=delegation.result(),
                friction=friction.result(), skills=skills.result(), review=review.result())


def reverse_lines(stream):
    """Read just the tail needed to find the previous completed turn."""
    end = stream.seek(0, 2)
    fragments = []
    while end:
        start = max(0, end - 65536)
        stream.seek(start)
        chunk = stream.read(end-start).split(b'\n')
        end = start
        if len(chunk) == 1:
            fragments.append(chunk[0])
            continue
        yield chunk[-1] + b''.join(reversed(fragments))
        yield from reversed(chunk[1:-1])
        fragments = [chunk[0]]
    yield b''.join(reversed(fragments))


def current(root, thread):
    """Resolve by exact UUID and metadata only. Never guess the latest file."""
    if not thread or str(UUID(thread)) != thread:
        raise ValueError
    paths = list(root.glob('*/*/*/rollout-*-' + thread + '.jsonl'))
    if len(paths) != 1 or paths[0].is_symlink() or not paths[0].resolve().is_relative_to(root.resolve()):
        raise ValueError
    path = paths[0]
    with path.open('rb') as stream:
        meta = json.loads(stream.readline())
        if meta.get('type') != 'session_meta' or meta['payload'].get('id') != thread:
            raise ValueError
        # Stop before this retrospective, including its helper calls.
        cutoff = None
        for line in reverse_lines(stream):
            if b'task_complete' not in line[:256]:
                continue
            try:
                item = json.loads(line)
                if item['type'] == 'event_msg' and item['payload']['type'] == 'task_complete':
                    cutoff = datetime.fromisoformat(item['timestamp'].replace('Z', '+00:00'))
                    break
            except (KeyError, ValueError, TypeError, AttributeError):
                continue
        if not cutoff or not cutoff.tzinfo:
            raise ValueError
    return path, cutoff


def brief(report):
    """Keep the evidence budget small even when the skill inventory is large."""
    out = {k:report[k] for k in ('completed_turns','calls','tokens','duration_ms',
                                  'unknown_durations','unreadable','compactions') if k in report}
    f = report['friction']
    out['friction'] = {k:f[k] for k in ('user_messages','progress_prompt_candidates',
        'correction_candidates','failure_signals','expected_failure_signals',
        'mixed_outcome_signals','successful_retries','exact_repeats_last_50','repeated_identical_output')}
    out['delegation'] = {k:v for k,v in report['delegation'].items() if k != 'longest'}
    w = report['work']
    out['work'] = dict(by_tokens=w['by_tokens'][:1], by_duration=w['by_duration'][:1],
                       prompt_signals=w['prompt_signals'], trend=w['trend'])
    skills = report['skills']
    finch = skills['repofinch']
    out['catalog'] = dict(lookups=finch['lookup_attempts'], candidates=finch['candidates'],
                          examples=list(finch['slug_matches'].items())[:2])
    out['follow_up'] = report['review']['signals_since_recommendation']
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', type=Path, nargs='?')
    parser.add_argument('--current', action='store_true', help='Only the current Codex thread through its last completed turn')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--brief', action='store_true')
    mode.add_argument('--detailed', action='store_true', help='Full evidence (CLI default)')
    parser.add_argument('--until', help='Inclusive timestamp with UTC offset')
    args = parser.parse_args()
    try:
        until = datetime.fromisoformat(args.until.replace('Z', '+00:00')) if args.until else None
        if until and not until.tzinfo:
            parser.error('Time zone required')
        if args.current:
            if args.session or until:
                parser.error('Use --current alone')
            path, until = current(Path.home()/'.codex/sessions', os.getenv('CODEX_THREAD_ID'))
        elif args.session:
            path = args.session.resolve(strict=True)
        else:
            parser.error('Choose --current or one session')
        if not path.is_file() or path.suffix != '.jsonl':
            parser.error('Expected one JSONL file')
        with path.open('rb') as stream:
            result = metrics(stream, until)
            print(json.dumps(brief(result) if args.brief else result, sort_keys=True))
    except (ValueError, OSError, KeyError, AttributeError, TypeError):
        sys.exit('Cannot read session or cutoff')
