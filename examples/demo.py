"""Run the actual scanner against three synthetic sessions in a temporary home."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def write(path, events):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")


def scan(home):
    now = datetime.now(timezone.utc)
    path = "skills/tdd/SKILL.md"
    for i in range(2):
        stamp = (now - timedelta(days=i)).isoformat()
        events = [dict(timestamp=stamp, type="response_item",
                       payload=dict(type="function_call", name="read_file",
                                    arguments={"path": path}))]
        if i == 0:
            events.append(dict(timestamp=stamp, type="response_item",
                               payload=dict(type="function_call", name="exec_command",
                                            arguments={"cmd": "npm test"})))
        write(home / ".codex/sessions" / f"demo-{i}.jsonl", events)

    blocks = [dict(type="tool_use", name="Skill", input={"skill": "tdd"}),
              dict(type="tool_use", name="Bash", input={"command": "npm test"})]
    write(home / ".claude/projects/demo/session.jsonl", [
        dict(timestamp=now.isoformat(), type="assistant", message={"content": blocks})
    ])
    scanner = Path(__file__).resolve().parents[1] / "scripts/retro.py"
    output = subprocess.check_output(
        [sys.executable, "-B", str(scanner), "skills", "--skill", "tdd", "--details"],
        env={**os.environ, "HOME": str(home), "USERPROFILE": str(home)}, text=True)
    return [row["counts"] for row in map(json.loads, output.splitlines()) if "counts" in row]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        rows = scan(Path(tmp))
    print("TDD activity  /  synthetic sessions")
    print()
    for key, label in [("read_attempt:tdd", "Skill file read attempted"),
                       ("called:tdd", "Skill tool called"),
                       ("check_commands", "Check command recorded")]:
        print(f"{label:<28}{sum(bool(r.get(key)) for r in rows)} of {len(rows)}")
    print()
    print("Next check")
    print("Did a test fail before the fix and pass after?")


if __name__ == "__main__":
    main()
