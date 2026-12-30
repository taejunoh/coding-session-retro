# Reading a retrospective

[Quick start](../README.md#install) · [Commands](../README.md#choose-a-scope) · [Agent support](../README.md#agent-support)

## Brief or detailed?

In Codex, `$coding-session-retro` gives a detailed review by default. The `session` and `detailed` arguments give the same report. Use `$coding-session-retro brief` for the main finding, key numbers and one testable change in about 150 words or less. Both modes use local Python and the same session boundary. No separate model, network lookup or database is required by the scanner.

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

## Skill usage example

![TDD activity in three synthetic sessions. Two include a file read attempt, one a skill call and two a check command.](../assets/demo.gif)

Run `python3 -B examples/demo.py` from the repository root. The [demo](../examples/demo.py) creates three temporary sessions and deletes them afterward. A single session can contribute to several bars. Two recorded a test command. To establish whether a test failed before a fix and passed afterward, inspect the results for the same test.

## Inspect your own history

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

### How to read the counters

| Field | Meaning |
| --- | --- |
| `coverage` | Recognized sessions, skipped files and parsing issues |
| `events` | Recorded events, including repeated attempts |
| `session_groups` | Each of `zero`, `single` and `multiple` contains session and event totals by recorded user inputs in the selected window. |
| `skill_sessions` | Distinct sessions per skill and signal |
| `called:tdd` | An explicit attempt to invoke the TDD skill |
| `read_attempt:tdd` | A command that names its `SKILL.md` as a file to read, possibly for research. A mention in a comment, a heredoc or other text doesn’t count. |
| `failure_signals` | Codex tool results that report a failure, counted once per result. Exit codes, error flags and common error lines count. A signal still needs a look at the output. |
| `mixed_outcome_signals` | Failure signals whose result also reported a success. They are already included in `failure_signals`. |
| `expected_failure_signals` | Failures the tool result marked as expected, kept out of `failure_signals` |
| `check_commands` | Recognized test or check commands. Verify their exit status separately. |
| `installed_candidates` | User and shared skills plus identifiable enabled plugin candidates, qualified as `plugin:skill`. |

The groups partition each agent’s filtered sessions. A session with no recorded input may contain tool events from an earlier request. A single input could be manual or automated. Compare groups within an agent because some logs split messages into chunks.

Checks count once per tool call. The scanner recognizes common Python unittest and pytest, Xcode, Gradle, Swift, Flutter, Playwright, npm, Node, Cargo, Go and Git checks. It uses literal commands, skips heredoc bodies and limits parsing to the first 65,536 characters. Dynamic wrappers can hide checks.

Period reports consult Claude user settings and, on Python 3.11+, Codex TOML settings. An enabled plugin needs a unique cached version with a skills directory. For versioned roots from the current Codex catalog, supply `RETRO_ACTIVE_PLUGINS=store/tools/1.0,store/other/2.0` for that invocation only. This also works on Python 3.10. A cache directory alone cannot establish activation. Unknown or ambiguous labels retain aliases. Current candidates may differ from the skills available during a past session.

In Codex, `python3 -B scripts/session_metrics.py --current` matches the thread ID and ends at the previous completed turn. If identification fails, the skill uses visible context only. For a closed Codex main session, run `python3 -B scripts/session_metrics.py /path/to/session.jsonl`. It reports available token, duration and tool counters. Time can include waits, and cached tokens count toward totals. These figures cannot establish billing.

Use `--until` with an ISO timestamp including the UTC offset to reproduce an earlier report. Exact repeats cover a window of 50 distinct comparable inputs, excluding common polling calls. `successful_retries` counts an identical call that failed, then succeeded. A changed command doesn’t count. Progress prompts, failures, rule topics and subsequent checks are heuristic signals. Worker outputs can be missing and observed overlap is an estimate.

For another agent with a known transcript, use `python3 -B scripts/agent_session.py claude /path/to/session.jsonl`, substituting `gemini`, `grok` or `antigravity` as needed. This reads a single JSON or JSONL file and reports available event counts, prompt patterns and skill signals. One file may only cover part of a session. Both response lengths are available across agents. Automatic thread resolution, rankings, detailed retry, RepoFinch matches, trends and delegation timing currently require Codex.

## How we tested follow-ups

Each follow-up test started with a retrospective in an isolated calculator project. The review recommended fixing `add()` and left `double()` on hold. In the same conversation, the tester replied “Apply the improvements” or its Korean equivalent without repeating the instructions or naming the skill again.

A pass required the review to leave files untouched, the follow-up to fix only `add()`, and the existing addition test to pass. We also checked that `double()` and the test file stayed unchanged. The deferred test still failed as expected. Codex passed in an earlier run of the same scenario.

- **Antigravity CLI 1.6.1** stopped at a shell permission check on the first attempt. Both languages passed when the agent used direct file edits and a separate local process ran the tests.
- **Gemini CLI 0.73.0** listed the skill as enabled. The client reported that it no longer supported the individual Gemini Code Assist account used for testing. Neither language reached the follow-up step.

Gemini CLI can use the skill without a shortcut. The optional shortcut changes your user-wide command configuration. Only if you want it, personally inspect [the command file](../integrations/coding-session-retro.toml) for unexpected instructions or shell expansion, then manually copy it to `~/.gemini/commands/coding-session-retro.toml`. Skip this if the destination exists or the directory is redirected. Never overwrite an existing command. To undo, remove only your unchanged copy. Start a new Gemini CLI session and try `/coding-session-retro task`. For headless agents, allow read access to the installed skill instructions and scripts.
