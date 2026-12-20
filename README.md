# coding-session-retro

A retrospective skill for coding agents. Ask what slowed down a fix, which checks you skipped, or how often your agent used a skill across projects. Get a short list of changes to try in your next session.

![TDD activity in three synthetic sessions. Two recorded a skill file read attempt, one recorded a skill tool call, and two recorded a check command.](assets/demo.gif)

[Run the demo](#try-it-without-an-agent) · [Install the skill](#install) · [See the commands](#choose-a-scope) · [Check what gets read](#privacy-and-limits)

The demo shows why these distinctions matter. Two sessions recorded a test command. Did either test fail before the fix and pass afterward? The logs in this example leave that question open. The bars visualize real scanner output from [three synthetic sessions](examples/demo.py).

## Install

Run this in the project where you want to use the skill. Choose your agent when prompted, then start a fresh session.

```sh
npx skills add taejunoh/coding-session-retro --skill coding-session-retro
```

After finishing a small task, try this prompt.

> Review the task we just finished. What did we verify, what are we assuming, and what should we check first next time?

**Example response** for a login fix that took two retries

> Unit tests passed. We retried twice without checking our assumption about the saved session. The original failure happened on a phone, and we haven’t tested there yet.
>
> Next time, try the same login on the affected device with and without a saved session before changing the code.

### Choose a scope

Type the command in your agent’s chat. In Codex, replace `/coding-session-retro` with `$coding-session-retro`.

| Command | Purpose |
| --- | --- |
| `/coding-session-retro apply` | Apply eligible actions from the immediately preceding review |
| `/coding-session-retro task` | The last task, from request to verification |
| `/coding-session-retro` or `/coding-session-retro brief` | A short review of this session |
| `/coding-session-retro detailed` | Full evidence, rankings and changes since the last review |
| `/coding-session-retro today` | Today’s activity across local projects and agents |
| `/coding-session-retro week` | Recurring issues over the last seven local dates |
| `/coding-session-retro month` | The current calendar month to date |
| `/coding-session-retro skills` | Skill calls and file reads over the last seven dates |
| `/coding-session-retro skills 30d` | The same report for 30 days |
| `/coding-session-retro help` | Available options, without scanning history |

Task reviews use your visible conversation. Session reviews also check the current local transcript when it can be identified safely. Ask for “visible notes only” to skip local history. History reports require **Python 3.10+** and local shell access. Install `zstd` if you want to include compressed JSONL files.

## Act on a review

Reviews leave your project unchanged. In the same chat, reply directly to the review in English or Korean. You can use everyday language without repeating the plan.

| Reply | Scope |
| --- | --- |
| “Apply the improvements” | Implement and test supported local fixes |
| “Show me the plan only” | Describe proposed changes without editing |
| “Apply only #1” | Work on the first recommendation only |
| “Improve the workflow only” | Leave product behavior unchanged |

For example, a review might flag a missing regression test and a pending production release. A follow-up can add and run the test. The release stays on hold. The agent checks current files and skips fixes already in place.

Keep the project and review in context. If your agent misses the short reply, use `$coding-session-retro apply` in Codex or `/coding-session-retro apply` where supported. The skill does not monitor messages in the background. The agent needs workspace write access for edits. Global changes, paid services, publishing and destructive operations require separate authorization.

## Brief or detailed?

Start with the short review. Try `$coding-session-retro detailed` in Codex to investigate where time went. Both modes use local Python and the same session boundary. No separate model, network lookup or database is required by the scanner.

The detailed Codex report ranks up to five completed turns each by recorded tokens and elapsed time. One table combines both rankings. A small vocabulary of activity labels uses request clues and up to 48 tool inputs per turn. Treat labels as estimates. Private command text and filenames stay out of the report. Cached input counts toward tokens. Tool output length is measured in characters. Neither metric gives a bill.

- Exact repeats are grouped by purpose. The scanner also flags different commands aimed at the same file, Android package or Play Store listing within eight comparable calls in one turn. A recheck can be intentional.
- Delegation windows start at a request and end at observed completion. Overlap is the share of their union covered by at least two windows. Wait time uses a separate union. Both can include delays. Repeated assignment text is a lead for inspection.
- RepoFinch links and locally recorded catalog hits are matched to later reads and calls by slug. Results are sampled, unfamiliar labels are pseudonymous and collections can be ambiguous. A local RepoFinch folder name or a GitHub skill document read is a separate source hint. Neither verifies that a skill was applied. The scanner does not fetch the catalog.
- Prompt patterns highlight constraints, completion criteria and short continuation requests. When useful, the review gives one safe before-and-after example. For instance, “Keep checking” could become “Check twice, then report the installed build and switch to another verification method if unchanged.”
- Tagged reviews split the same session into intervals. The next review compares progress requests per message, failure signals per matched tool output and repeats per eligible input in percentage points. Both intervals need at least five completed turns and 20 observations for each reported rate. Smaller samples keep their counts without a delta. These thresholds limit noise and do not establish statistical significance.

## What a session review checks

- Where repeated work, failed commands or requests for progress suggest a detour
- Which project instructions applied and what evidence shows they were followed
- Whether delegated work overlapped and where dependencies required a wait
- Which skills were invoked, which instructions were opened and which relevant skills may have been missed
- Whether the next steps from the previous review have supporting evidence

For example, if you see three failed checks and two identical retries, look for a changed input, environment or hypothesis before running the check again. A failing test can also be a deliberate part of TDD.

The review can tag a proposed change with `[retro:verification]`, `[retro:device]`, `[retro:parallel]` or `[retro:progress]`. Later Codex reviews count related signals after the latest tag in the same conversation. Verify the outcome before marking a change complete. For a different session, supply the previous recommendations yourself. The skill keeps no separate database.

## Try it without an agent

The demo creates temporary sample logs, runs the same [scanner](scripts/retro.py) the skill uses, and removes the samples. It never opens your session history. You only need Git and Python.

```sh
git clone https://github.com/taejunoh/coding-session-retro.git
cd coding-session-retro
python3 -B examples/demo.py
```

You should see three sessions, with two file read attempts, one skill call and two check commands. The counts overlap. One session can contain several signals.

### Inspect your own history

From the checkout, run one of these commands. The scanner prints JSON lines. Your agent can interpret the counters alongside the context you provide.

```sh
# Review only Codex activity from today
python3 -B scripts/retro.py today --agent codex

# Break down the last seven days by session
python3 -B scripts/retro.py week --details

# Look for TDD usage over the last 30 days
python3 -B scripts/retro.py skills --skill tdd --days 30
```

Limit a report to one project with `--project` followed by the working directory’s name or the project identifier from a previous report. A project can appear as unknown when the agent omits its working directory.

<details>
<summary>How to read the counters</summary>

| Field | Meaning |
| --- | --- |
| `coverage` | Recognized sessions, skipped files and parsing issues |
| `events` | Recorded events, including repeated attempts |
| `skill_sessions` | Distinct sessions per skill and signal |
| `called:tdd` | An explicit attempt to invoke the TDD skill |
| `read_attempt:tdd` | An attempt to open its instructions, possibly for research |
| `check_commands` | Recognized test or check commands. Verify their exit status separately. |
| `installed_candidates` | Skill names found in user and shared directories. Project and plugin inventories may differ. |

In Codex, `python3 -B scripts/session_metrics.py --current` matches the thread ID and ends at the previous completed turn. If identification fails, the skill uses visible context only. For a closed Codex main session, run `python3 -B scripts/session_metrics.py /path/to/session.jsonl`. It reports available token, duration and tool counters. Time can include waits, and cached tokens count toward totals. These figures cannot establish billing.

Use `--until` with an ISO timestamp including the UTC offset to reproduce an earlier report. Exact repeats cover a window of 50 distinct comparable inputs, excluding common polling calls. Progress prompts, failures, rule topics and subsequent checks are heuristic signals. Worker outputs can be missing and observed overlap is an estimate.

For another agent with a known transcript, use `python3 -B scripts/agent_session.py claude /path/to/session.jsonl`, substituting `gemini`, `grok` or `antigravity` as needed. This reads a single JSON or JSONL file and reports available event counts, prompt patterns and skill signals. One file may only cover part of a session. Both response lengths are available across agents. Automatic thread resolution, rankings, detailed retry, RepoFinch matches, trends and delegation timing currently require Codex.

</details>

## Agent support

Four agents applied the recommended fix after a short follow-up in both English and Korean. The command check covered `help` and a dry run of `skills 30d`. Local history parsing was tested separately.

| Agent | Explicit invocation | Command check | English follow-up | Korean follow-up | Local history |
| --- | --- | --- | --- | --- | --- |
| Codex CLI | `$coding-session-retro` | Passed | Passed | Passed | Read |
| Claude Code | `/coding-session-retro` | Passed | Passed | Passed | Read |
| Grok Build | `/coding-session-retro` | Passed | Passed | Passed | Read |
| Antigravity CLI | `/coding-session-retro` | Passed | Passed on retry | Passed on retry | Read |
| Gemini CLI | [Optional command](integrations/coding-session-retro.toml) | Blocked | Blocked | Blocked | Read |

### How we tested follow-ups

Each test started with a retrospective in an isolated calculator project. The review recommended fixing `add()` and left `double()` on hold. In the same conversation, the tester replied “Apply the improvements” or its Korean equivalent without repeating the instructions or naming the skill again.

A pass required the review to leave files untouched, the follow-up to fix only `add()`, and the existing addition test to pass. We also checked that `double()` and the test file stayed unchanged. The deferred test still failed as expected. Codex passed in an earlier run of the same scenario.

- **Antigravity CLI 1.6.1** stopped at a shell permission check on the first attempt. Both languages passed when the agent used direct file edits and a separate local process ran the tests.
- **Gemini CLI 0.73.0** listed the skill as enabled. The client reported that it no longer supported the individual Gemini Code Assist account used for testing. Neither language reached the follow-up step.

For the optional Gemini shortcut, copy the TOML file to `~/.gemini/commands/coding-session-retro.toml` if that path is free. For headless agents, allow read access to the installed skill instructions and scripts.

## Privacy and limits

- The Python helpers read local files and make no network requests. Your agent may send summaries to its model provider and use your plan or API quota.
- Reports include skill names, counts and pseudonymous identifiers. Review them before sharing. The scanner omits raw prompts, command bodies and conversation text.
- Reports cover recognized events in supported local formats. Missing logs, changed formats and excluded subagents can affect totals. Large histories can take several minutes.
- The [skill instructions](SKILL.md) ask the agent to propose changes and leave project files, rules and memory untouched unless you request an edit.

## Contributing

Run `python3 -B -m unittest discover -s scripts` before submitting a change. For a new log format, include a small synthetic record and its expected counters. Keep real transcripts and credentials out of issues and pull requests.

[MIT License](LICENSE)
