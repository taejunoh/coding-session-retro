"""Local, read-only event summaries. Never emit transcript text or tool arguments."""
import argparse
import collections
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

from check_commands import has_check
from friction import output_signals
from skill_reads import command_reads
from activity import IMPLEMENT
from plugin_inventory import plugin_skills, resolver

HOME = Path.home()
ROOTS = {
    'codex': ('.codex/sessions', '**/*.jsonl*', '.codex/skills'),
    'claude': ('.claude/projects', '*/*.jsonl*', '.claude/skills'),
    'gemini': ('.gemini/tmp', '*/chats/session-*.json*', '.gemini/skills'),
    'grok': ('.grok/sessions', '**/updates.jsonl', '.grok/skills'),
    'antigravity': ('.gemini/antigravity-cli/brain', '*/.system_generated/logs/chunks/transcript_full/*.jsonl', '.gemini/config/skills'),
}
TASKS = {
    'implementation': IMPLEMENT,
    'test':r'\b(test|pytest|unittest|tdd|xcuitest|qa)\b|테스트|검증',
    'debug':r'\b(fix|bug|debug|error)\b|오류|고쳐|버그',
    'design':r'\b(design|ui|ux|logo)\b|디자인|로고',
    'release':r'\b(deploy|publish|release)\b|배포|출시',
    'review':r'\b(review|retro|audit)\b|회고|리뷰|검토',
    'docs':r'\b(docs?|documentation|readme)\b|문서',
}
def ident(s):
    return hashlib.sha256(str(s).encode()).hexdigest()[:12]

def when(value):
    if isinstance(value, (float,int)):
        return dt.datetime.fromtimestamp(value).date()
    return dt.datetime.fromisoformat(value.replace('Z','+00:00')).astimezone().date()

def safe(name):
    return isinstance(name,str) and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,63}',name) and not re.search(r'(?i)sk-|gh[pousr]_|token|secret|password|[a-z0-9]{28}',name)

def parts(x):
    if isinstance(x,list):
        return ' '.join(parts(i) for i in x if isinstance(i,dict) and i.get('type') in ['text','input_text',None])
    if isinstance(x,dict):
        return str(x.get('text',''))
    return x if isinstance(x,str) else ''

def tool(name,args):
    yield 'tool_events',1
    if isinstance(args,str):
        try:
            args=json.loads(args)
        except ValueError:
            args={'command':args}
    if not isinstance(args,dict):
        return
    name=str(name).lower()
    if name in ('skill','activate_skill','use_skill','load_skill'):
        key=args.get('skill') or args.get('name') or args.get('skill_name')
        yield ('called:'+key if safe(key) else 'unidentified_calls'),1
    if name in ('read','read_file','view_file','readfile','cat'):
        path=args.get('file_path') or args.get('path') or args.get('AbsolutePath') or args.get('filePath')
        candidates=[str(path)]
    else:
        cmd=str(args.get('command') or args.get('cmd') or args.get('CommandLine') or args.get('code') or '')[:65536]
        candidates=command_reads(name,cmd,args.get('workdir') or args.get('cwd') or '')
        if has_check(cmd):
            yield 'check_commands',1
    seen=set()
    for path in candidates:
        match=re.search(r'(?:^|/)([\w.:-]+)/SKILL\.md$',path)
        if not match:
            continue
        key=match[1]
        prefix=path[:match.start()]
        plugin=re.search(r'/plugins/cache/[^/]+/([\w.-]+)/[^/]+/skills(?:/[^/]+)*$',prefix)
        if plugin and safe(plugin[1]) and safe(key):
            key=plugin[1]+':'+key
        if safe(key) and key not in seen:
            seen.add(key)
            yield 'read_attempt:'+key,1

def signals(agent,o):
    k=o.get('type')
    text=''
    if agent=='codex':
        p=o.get('payload',{})
        if k=='response_item':
            if p.get('type')=='message' and p.get('role')=='user':
                text=parts(p.get('content'))
                if text.lstrip().startswith(('<environment_context>','# AGENTS.md','<permissions','<turn_aborted>','<subagent_notification>')):
                    return
            elif p.get('type') in ('function_call','custom_tool_call'):
                yield from tool(p.get('name'),p.get('arguments',p.get('input')))
            elif p.get('type') in ('function_call_output','custom_tool_call_output'):
                flags=output_signals(p.get('output'))
                if 'failure' in flags:
                    yield 'failure_signals',1
                    if 'success' in flags:
                        yield 'mixed_outcome_signals',1
                if 'expected' in flags:
                    yield 'expected_failure_signals',1
        elif k=='event_msg' and p.get('type')=='user_message':
            yield 'fallback_user',1
        elif k=='event_msg' and p.get('type')=='task_complete':
            yield 'turn_completions',1
    elif agent=='claude':
        data=o.get('message',{}).get('content',[])
        if k=='user' and not o.get('isMeta'):
            text=parts(data)
            if text.startswith(('<system-reminder>','<local-command','<task-notification>')):
                text=''
        for block in data if isinstance(data,list) else []:
            if block.get('type')=='tool_use':
                yield from tool(block.get('name'),block.get('input'))
            if block.get('type')=='tool_result' and block.get('is_error'):
                yield 'failure_signals',1
    elif agent=='grok':
        u=o.get('params',{}).get('update',{})
        event=u.get('sessionUpdate')
        if event=='user_message_chunk':
            text=parts(u.get('content'))
        if event=='tool_call':
            yield from tool(u.get('title'),u.get('rawInput'))
        if event=='tool_call_update' and u.get('status')=='failed':
            yield 'failure_signals',1
    else:
        if k in ('USER_INPUT','user'):
            text=parts(o.get('content'))
        for t in o.get('toolCalls') or o.get('tool_calls') or []:
            yield from tool(t.get('name'),t.get('args'))
    if text.strip():
        yield 'user_events',1
        for label,pat in TASKS.items():
            if re.search(pat,text[:5000],re.I):
                yield 'topic:'+label,1
        if re.search(r'아니야|잘못했|다시 해|왜 또|틀렸|that.s wrong|try again|you missed',text[:5000],re.I):
            yield 'possible_corrections',1

def events(f,stats):
    if f.suffix=='.json':
        yield from json.load(f.open('rb')).get('messages',[])
        return
    proc=None
    if f.suffix=='.zst':
        if not shutil.which('zstd'):
            stats['compressed_skipped']+=1
            return
        proc=subprocess.Popen(['zstd','-dc','--',str(f)],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    try:
        with (proc.stdout if proc else f.open('rb')) as stream:
            for line in stream:
                if len(line)>16000000:
                    stats['oversized_lines']+=1
                    continue
                if b'"timestamp"' in line[:150] and any(v in line[:180] for v in (b'"type":"reasoning"',b'"type":"token_usage_record"',b'"type":"world_state"',b'"type":"item_completed"',b'"type":"token_count"')):
                    continue
                try:
                    yield json.loads(line)
                except ValueError:
                    stats['malformed']+=1
    finally:
        if proc and proc.wait() not in (0,-13):
            stats['compressed_errors']+=1

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('mode',choices=['today','week','skills','month','all'])
    cli.add_argument('--agent',choices=ROOTS)
    cli.add_argument('--days',type=int)
    cli.add_argument('--project',help='Exact cwd basename or project pseudonym')
    cli.add_argument('--skill')
    cli.add_argument('--details',action='store_true')
    cli.add_argument('--inventory',action='store_true')
    args=cli.parse_args()
    today=dt.date.today()
    if args.days is not None and not 1<=args.days<=36500:
        cli.error('Choose 1–36500 days')
    days=args.days or {'today':1,'week':7,'skills':7,'month':today.day,'all':0}[args.mode]
    start=today-dt.timedelta(days=days-1) if days else dt.date.min
    print(json.dumps(dict(start=str(start) if days else 'all',end=str(today),clock='local')))
    for agent,(root,glob,install) in ROOTS.items():
        if args.agent and args.agent!=agent:
            continue
        folder=HOME/root
        stats=collections.Counter()
        sessions={}
        seen=set()
        for f in sorted(folder.glob(glob)):
            if not f.name.endswith(('.json','.jsonl','.jsonl.zst')) or f.is_symlink() or not f.is_file():
                continue
            try:
                if not f.resolve().is_relative_to(folder.resolve()):
                    stats['outside_source_skipped']+=1
                    continue
                if dt.date.fromtimestamp(f.stat().st_mtime)<start:
                    continue
                stats['files']+=1
                sid=f.parents[4].name if agent=='antigravity' else f.parent.name if agent=='grok' else f.name.split('.json')[0]
                project=f.parent.parent.name if agent=='gemini' else f.parent.name if agent=='claude' else ''
                initialized=False
                for n,o in enumerate(events(f,stats)):
                    try:
                        if agent=='codex' and o.get('type')=='session_meta':
                            if initialized:
                                continue
                            initialized=True
                            p=o['payload']
                            sid=p.get('id') or p.get('session_id') or sid
                            project=p.get('cwd','')
                            if isinstance(p.get('source'),dict) and 'subagent' in p['source']:
                                stats['subagent_files_excluded']+=1
                                break
                            continue
                        if agent=='claude' and o.get('isSidechain'):
                            continue
                        if agent in ('claude','gemini'):
                            sid=o.get('sessionId') or sid
                            project=o.get('cwd') or project
                        stamp=o.get('timestamp') or o.get('created_at')
                        if stamp is None:
                            continue
                        day=when(stamp)
                        if day<start or day>today:
                            continue
                        alias=ident(project) if project else 'unknown'
                        if args.project and args.project.lower() not in (Path(project).name.lower(),alias):
                            continue
                        entries=list(signals(agent,o))
                        if not entries:
                            continue
                        event_id=o.get('uuid') or o.get('id') or (stamp,o.get('ordinal',n),o.get('type'))
                        key=(sid,str(event_id))
                        if key in seen:
                            stats['duplicate_events']+=1
                            continue
                        seen.add(key)
                        rec=sessions.setdefault(sid,dict(id=ident(sid),project=alias,days=set(),counts=collections.Counter()))
                        rec['days'].add(str(day))
                        for label,value in entries:
                            rec['counts'][label]+=value
                    except (KeyError,ValueError,AttributeError,TypeError,OverflowError):
                        stats['malformed']+=1
            except (OSError,ValueError,AttributeError):
                stats['file_errors']+=1
        total=collections.Counter()
        groups={key:dict(sessions=0,events=collections.Counter()) for key in ('zero','single','multiple')}
        usage=collections.Counter()
        projects=collections.Counter()
        names={p.parent.name for base in (HOME/install, HOME/'.agents/skills') for p in base.glob('*/SKILL.md') if safe(p.parent.name)}
        plugins=plugin_skills(HOME,agent,safe)
        resolve=resolver(names,plugins)
        selected=args.skill if safe(args.skill) else None
        for rec in sessions.values():
            c=rec['counts']
            fallback=c.pop('fallback_user',0)
            if fallback and not c['user_events']:
                c['user_events']=fallback
            # Normalize before filtering. Never let a filter disambiguate a bare name.
            matched=False
            normalized=collections.Counter()
            for key,count in c.items():
                if key.startswith(('called:', 'read_attempt:')):
                    action, _, raw=key.partition(':')
                    name=resolve(raw)
                    if selected and selected.lower() in (raw.lower(),raw.split(':')[-1].lower(),
                                                        (name or '').lower()):
                        matched=True
                        if not name and raw.lower()==selected.lower() and ':' not in raw:
                            name=selected
                    key=action+':'+(name or 'ref-'+ident(raw))
                normalized[key]+=count
            if args.skill and not matched:
                continue
            c=rec['counts']=normalized
            stats['sessions']+=1
            projects[rec['project']]+=1
            total.update(c)
            inputs=c['user_events']
            group=groups['zero' if inputs==0 else 'single' if inputs==1 else 'multiple']
            group['sessions']+=1
            group['events'].update(c)
            usage.update(k for k in c if k.startswith(('called:','read_attempt:')))
            if args.details:
                print(json.dumps(dict(rec,agent=agent,days=sorted(rec['days']))))
        out=dict(agent=agent,available=folder.is_dir(),coverage=stats,events=total,
                 session_groups=groups,skill_sessions=usage,projects=projects)
        if args.inventory or args.mode=='skills':
            out['installed_candidates']=sorted(names | plugins)
        print(json.dumps(out))

if __name__=='__main__':
    main()
