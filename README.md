# session-retro

Turn a coding session into a short review of what worked, what went wrong, and what to try next. Review one task from the conversation or look for recurring patterns across local coding agent histories.

## Install

```sh
npx skills add taejunoh/session-retro --skill session-retro
```

Select your agent in the installer. Alternatively, copy this repository into the agent’s skills directory as `session-retro`, keeping `SKILL.md`, `agents/` and `scripts/` together. Start a fresh session after installing.

Task and session reviews use the visible conversation. History reports require Python 3.10 or newer. The Python helpers use the standard library. Install the optional `zstd` executable to include compressed JSONL logs.

## Ask for a review

> Do a retrospective on the task we just completed. What should we check earlier next time?

> 이번 세션 회고해줘. 반복된 실수와 다음에 할 일을 정리해줘.

For explicit invocation use `$session-retro` in Codex CLI and `/session-retro` in Claude Code, Grok Build and Antigravity CLI.

| Example | Scope |
| --- | --- |
| `/session-retro` | Current conversation |
| `/session-retro task` | Last task only |
| `/session-retro today` | Today across available local sessions |
| `/session-retro week` | Today and the six preceding local dates |
| `/session-retro month` | Current calendar month to date |
| `/session-retro skills` | Skill usage over the last seven dates |
| `/session-retro skills 30d` | Skill usage over the last 30 dates |
| `/session-retro help` | Show options without scanning |

In Codex, for example, type `$session-retro skills 30d`. Gemini CLI users can optionally copy [session-retro.toml](integrations/session-retro.toml) into `~/.gemini/commands/` for the slash command.

## What a review looks like

Suppose a login fix took two retries, unit tests passed, and nobody checked a physical device. A useful review might read as follows.

- **Verified** — Unit tests passed. Device behavior remains unknown.
- **Friction** — Both retries used the same unverified assumption.
- **Next step** — Reproduce the original failure on a device and compare expected and observed behavior before changing the fix again.

## Local analysis

Run these from the skill directory to inspect the counters directly.

```sh
python3 -B scripts/retro.py today
python3 -B scripts/retro.py week --details
python3 -B scripts/retro.py skills --days 30 --agent codex
python3 -B scripts/retro.py skills --skill tdd
```

The scanner reads supported local history formats for Codex, Claude Code, Gemini CLI, Grok Build and Antigravity CLI. Use `--agent` or `--project` to narrow the scan. The project filter accepts the working directory basename or a reported project pseudonym. Large histories can take several minutes.

- The helpers make no network requests. Your coding agent may send summaries to its model provider and use your plan or API quota.
- Output includes counts, skill names and pseudonymous identifiers. Review it before sharing. The scanner omits raw prompts, command bodies and conversation text.
- Missing histories, unsupported formats, excluded subagents and skipped records limit coverage. A skill read or invocation attempt does not establish success. Counters alone cannot show whether a skill caused an improvement.
- For a single Codex main session, `python3 -B scripts/session_metrics.py /path/to/session.jsonl` summarizes available token and tool counters. Token totals include cached context and do not determine billing.

## Verification

Command help and 30-day skill report routing were tested in Codex, Claude Code, Grok Build and Antigravity CLI. Gemini CLI listed the skill, but account restrictions prevented a live model test. Scanner checks use synthetic records. Use this command to run them.

```sh
python3 -B -m unittest discover -s scripts
```

[MIT License](LICENSE)
