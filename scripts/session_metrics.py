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
from skill_evidence import SkillEvidence
from review_context import ReviewContext

TOOLS = {'exec', 'js', 'wait', 'spawn_agent', 'followup_task', 'request_user_input_async',
         'wait_agent', 'send_message', 'apply_patch', 'exec_command', 'write_stdin'}
TOKENS = ('input_tokens', 'cached_input_tokens', 'output_tokens', 'total_tokens')


def metrics(stream, until=None):
    counts, usage, tools = Counter(), Counter(), Counter()
    friction, skills, review = Friction(), SkillEvidence(), ReviewContext()
    responses, turns = set(), set()
    for line in stream:
        try:
            row = json.loads(line)
            if until and datetime.fromisoformat(row['timestamp'].replace('Z', '+00:00')) > until:
                continue
            kind, p = row['type'], row['payload']
            if not isinstance(p, dict):
                raise ValueError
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
                tools[name if name in TOOLS else 'other'] += 1
                if name == 'request_user_input_async':
                    questions = json.loads(p['arguments'])['questions']
                    if isinstance(questions, list):
                        counts['questions'] += len(questions)
            elif kind == 'event_msg' and p.get('type') == 'task_complete':
                if p['turn_id'] not in turns:
                    duration = p.get('duration_ms')
                    if type(duration) is int and duration >= 0:
                        counts['duration_ms'] += duration
                    else:
                        counts['unknown_durations'] += 1
                    turns.add(p['turn_id'])
            elif kind == 'token_usage_record' and p['response_id'] not in responses:
                record = {key: p['usage'][key] for key in TOKENS}
                if not p['response_id'] or any(type(x) is not int or x < 0 for x in record.values()):
                    raise ValueError
                if record['cached_input_tokens'] > record['input_tokens']:
                    raise ValueError
                responses.add(p['response_id'])
                usage.update(record)
        except (KeyError, ValueError, TypeError, AttributeError, RecursionError):
            counts['unreadable'] += 1
    return dict(counts, completed_turns=len(turns), calls=sum(tools.values()), tools=tools,
                responses=len(responses), tokens=usage or None,
                friction=friction.result(), skills=skills.result(), review=review.result())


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
        for line in stream:
            if b'task_complete' not in line[:256]:
                continue
            try:
                item = json.loads(line)
                if item['type'] == 'event_msg' and item['payload']['type'] == 'task_complete':
                    cutoff = datetime.fromisoformat(item['timestamp'].replace('Z', '+00:00'))
            except (KeyError, ValueError, TypeError, AttributeError):
                continue
        if not cutoff or not cutoff.tzinfo:
            raise ValueError
    return path, cutoff


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', type=Path, nargs='?')
    parser.add_argument('--current', action='store_true', help='Only the current Codex thread through its last completed turn')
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
            print(json.dumps(metrics(stream, until), sort_keys=True))
    except (ValueError, OSError, KeyError, AttributeError, TypeError):
        sys.exit('Cannot read session or cutoff')
