<h1 align="center">coding-session-retro</h1>

<p align="center"><strong>What did your coding agent actually verify?</strong><br>
Review retries, spot gaps in testing and choose which fixes to apply.</p>

<p align="center">
  <a href="#install"><img src="assets/install.svg" alt="Install" height="40"></a>
  <a href="#try-it-without-an-agent"><img src="assets/demo.svg" alt="Try demo" height="40"></a>
  <a href="docs/reports.md"><img src="assets/guide.svg" alt="Documentation" height="40"></a>
</p>

<p align="center">
  <a href="https://github.com/taejunoh/coding-session-retro/actions/workflows/tests.yml"><img src="https://github.com/taejunoh/coding-session-retro/actions/workflows/tests.yml/badge.svg?branch=main" alt="Tests on main"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-556177" alt="MIT license"></a>
  <a href="#install"><img src="https://img.shields.io/badge/python-3.10%2B-326893" alt="Python 3.10+"></a>
  <a href="#privacy-and-limits"><img src="https://img.shields.io/badge/analysis-local-28705b" alt="Local analysis"></a>
  <a href="https://repofinch.com/repos/taejunoh/coding-session-retro"><img src="https://img.shields.io/badge/RepoFinch-b43e0d" alt="RepoFinch"></a>
  <a href="https://skills.sh/taejunoh/coding-session-retro/coding-session-retro"><img src="https://img.shields.io/badge/Skills.sh-383c49" alt="Skills.sh"></a>
</p>

<p align="center"><a href="#agent-support">Compare agent support</a></p>

[![Synthetic login test replay. The same test failed twice, then passed after an edit. Next check: run the full login suite before merging.](assets/session.svg)](#try-it-without-an-agent)

## Install

Use a trusted, already installed [Skills CLI](https://github.com/vercel-labs/skills) and a local checkout of this repository. Check the origin and compare `git rev-parse HEAD` with the commit you intended to install. Review the working tree, including `SKILL.md` and `scripts/`. In your target project, replace the path below with the reviewed checkout, select your agent and scope, then start a fresh chat.

```sh
skills add /path/to/coding-session-retro --skill coding-session-retro
```

After your next fix, type this in **Codex**.

```text
$coding-session-retro task
```

In **Claude Code, Grok Build or Antigravity CLI**, use `/coding-session-retro task`. For Gemini CLI, see [agent support](#agent-support).

This first review uses the conversation you already have. It leaves your files unchanged. Local history analysis needs Python 3.10+ and shell access.

## Act on a review

Here’s how the login example could play out in the same chat.

> **You** — Run a retrospective on the last task. What should I check before merging?
>
> **Agent** — The expired-session test passed after the edit. The rest of the login suite is unverified.
>
> 1. Run the login suite and report any failures.
> 2. Keep the release on hold until approval.
>
> **You** — Apply only #1.

The agent checks the current project, runs the selected check and reports the result. The release stays on hold.

Detailed and period reviews list every improvement the evidence supports, most important first. Each one has a High, Medium or Low label and a line of evidence, such as how many sessions showed the problem. High items get a full explanation and the rest stay at one line. A brief review suggests one change.

For a problem that keeps coming back, the review names the place to fix it, such as a test, a lint rule, a CI check or an existing document. It also lists decisions you made that could guide later choices. Those stay separate from the numbered fixes, and “Apply all” never adopts them.

| Reply directly to the review | What the agent does |
| --- | --- |
| “Show me the plan only” | Proposes changes without editing |
| “Apply the improvements” | Makes and tests eligible high-priority local fixes |
| “Apply #1, #4 and #7” | Applies only the numbers you pick |
| “Apply all” | Applies every eligible fix at any priority |
| “Improve the workflow only” | Leaves product behavior unchanged |

Follow-ups work in English and Korean. If your agent misses the reply, try `$coding-session-retro apply` in Codex or `/coding-session-retro apply` where supported. The agent needs write access for edits. Global changes, paid services, commits, publishing and destructive operations require separate authorization.

### Improving the review itself

When the same review error appears across two or more projects, returns after a verified fix, or a single case exposes a clear defect or gap, the agent can suggest a fix to `coding-session-retro`. The proposal explains the evidence, the smallest change and how to test it. Reviews use only the selected scope.

Reply directly with “Improve the retro skill” or “스킬도 개선해줘” to authorize the proposed skill changes alone. “Apply all” and numbered replies leave the skill untouched. A later review can check the result when it has comparable new evidence.

## Choose a scope

Run `$coding-session-retro` in Codex or `/coding-session-retro` in supported chat clients for a **detailed review of the current session**. “Review this session” gives the same result. For a quick takeaway, add `brief` or ask “Give me a brief retro.” You’ll get the main finding, key numbers and one testable change in about 150 words or less.

| What do you want to know? | Argument | Evidence |
| --- | --- | --- |
| What happened in the last task? | `task` | Visible conversation only |
| Where did time go? | No argument, `session` or `detailed` | Current session, with turn rankings in Codex |
| What’s one thing to improve? | `brief` | Current session, condensed |
| What keeps going wrong? | `today`, `week`, `month` | Local history across projects and agents |
| Which skills did my agents use? | `skills`, `skills 30d` | Read attempts and calls over 7 or 30 days |
| Which commands are available? | `help` | No scan |

`week` covers the last seven local calendar dates. `month` starts on the first of this month. [See sample output, project filters and metric definitions](docs/reports.md).

## Try it without an agent

From the reviewed checkout, run the [synthetic example](examples/session.py) with Python 3.10+. It runs offline without reading your chats or executing the sample commands.

```sh
python3 -B examples/session.py
```

```text
Expired login session  /  synthetic replay
Test runs                3
Failure signals          2
Retries with same output 1

Sample sequence: fail > fail > edit > pass
Only the expired-session test passed. The full suite is unverified.
Next step: run the login suite before merging.
```

The scanner computes the counts. The sequence and suggested next step illustrate how to interpret them. [Try the three-session skill usage demo](docs/reports.md#skill-usage-example).

## Agent support

Four agents applied the recommended fix after a short follow-up in both English and Korean. The command check covered `help` and a dry run of `skills 30d`. Local history parsing was tested separately.

| Agent | Explicit invocation | Command check | English follow-up | Korean follow-up | Local history |
| --- | --- | --- | --- | --- | --- |
| <img src="assets/agents/codex.svg" width="22" height="22" align="absmiddle" alt=""> Codex CLI | `$coding-session-retro` | Passed | Passed | Passed | Read |
| <img src="assets/agents/claude.svg" width="22" height="22" align="absmiddle" alt=""> Claude Code | `/coding-session-retro` | Passed | Passed | Passed | Read |
| <img src="assets/agents/grok.svg" width="22" height="22" align="absmiddle" alt=""> Grok Build | `/coding-session-retro` | Passed | Passed | Passed | Read |
| <img src="assets/agents/antigravity.svg" width="22" height="22" align="absmiddle" alt=""> Antigravity CLI | `/coding-session-retro` | Passed | Passed on retry | Passed on retry | Read |
| <img src="assets/agents/gemini.svg" width="22" height="22" align="absmiddle" alt=""> Gemini CLI | [Optional command](integrations/coding-session-retro.toml) | Blocked | Blocked | Blocked | Read |

Antigravity passed with direct file edits and separate test execution. Gemini CLI 0.73.0 listed the skill but blocked the individual account used for testing. [Test details and Gemini setup](docs/reports.md#how-we-tested-follow-ups).

## Privacy and limits

- **Choose your scope.** Use `task` or ask for “visible notes only” to skip history. Session reviews use a reliably identified transcript when available. Period reports can include other projects.
- **The Python scanner runs locally.** It makes no network requests. Your agent may send summaries to its model provider and use your plan or API quota. Review skill names and pseudonymous IDs before sharing.
- **Check the evidence.** A read attempt does not prove a skill was used. A test command alone cannot establish a pass. Missing records and excluded worker sessions affect totals. Install `zstd` to read supported compressed JSONL logs.
- [Skill instructions](SKILL.md) describe review boundaries and when the agent may edit files.

## Contributing

Run `python3 -B -m unittest discover -s scripts` before submitting a change. For a new log format, include a small synthetic record and its expected counters. Keep real transcripts and credentials out of issues and pull requests.

[MIT License](LICENSE) · Agent logos from [Lobe Icons](https://github.com/lobehub/lobe-icons) ([MIT](assets/agents/LICENSE)).
