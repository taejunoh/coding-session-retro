"""Single known transcript for engines without a Codex thread ID."""
import argparse
from collections import Counter
from pathlib import Path
import json

from retro import ROOTS, events, signals, parts, safe, HOME
from friction import Friction
from skill_evidence import SkillEvidence


def summarize(agent, rows, installed):
    evidence = SkillEvidence(installed)
    prompts = Friction()
    counts = Counter()
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            counts['unreadable'] += 1
            continue
        if row.get('isSidechain'):
            counts['excluded_sidechain'] += 1
            continue
        if agent == 'claude' and isinstance(row.get('uuid'), str):
            if row['uuid'] in seen:
                continue
            seen.add(row['uuid'])
        try:
            fields = list(signals(agent, row))
            if ('user_events', 1) in fields:
                if agent == 'claude':
                    text = parts(row['message']['content'])
                elif agent == 'grok':
                    text = parts(row['params']['update']['content'])
                else:
                    text = parts(row.get('content'))
                prompts.prompt('message', text)
                evidence.feed(dict(type='response_item', payload=dict(
                    type='message', role='user', content=text)))
            for field, n in fields:
                signal, _, name = field.partition(':')
                if signal in ('called', 'read_attempt'):
                    name = name.split(':')[-1]
                    key = name if name in installed else '(other)'
                    evidence.stats[key][signal] += n
                    evidence.pending.discard(key)
                    if key == 'tdd':
                        evidence.pending.discard('test-driven-development')
                elif field in ('tool_events', 'failure_signals', 'check_commands', 'user_events'):
                    counts[field] += n
        except (AttributeError, KeyError, TypeError, ValueError):
            counts['unreadable'] += 1
    return dict(events=counts, prompts=prompts.prompts['message'], skills=evidence.result())


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('agent', choices=sorted(set(ROOTS) - {'codex'}))
    cli.add_argument('file', type=Path)
    args = cli.parse_args()
    try:
        if args.file.is_symlink() or not args.file.is_file() or args.file.suffix not in ('.json', '.jsonl'):
            cli.error('Expected one local JSON or JSONL transcript')
        installed = {p.parent.name for root in (HOME/ROOTS[args.agent][2], HOME/'.agents/skills')
                     for p in root.glob('*/SKILL.md') if safe(p.parent.name)}
        stats = Counter()
        result = summarize(args.agent, events(args.file, stats), installed)
        print(json.dumps(dict(result, coverage=stats), sort_keys=True))
    except (OSError, TypeError, ValueError, AttributeError, RecursionError):
        cli.error('Cannot read this transcript')
