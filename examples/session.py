"""Replay an in-memory test failure, retry and fix without running any tools."""
import json
import os
from pathlib import Path
import sys
import tempfile


def events():
    yield dict(type="event_msg", payload=dict(type="task_started", turn_id="sample"))
    test = "python -m unittest test_login.TestLogin.test_expired_session"
    failure = "FAIL: expected 401, got 200\nProcess exited with code 1"
    for i, (tool, args, output) in enumerate([
        ("exec_command", {"cmd": test}, failure),
        ("exec_command", {"cmd": test}, failure),
        ("apply_patch", {"patch": "Reject expired sessions in login.py"}, "Done"),
        ("exec_command", {"cmd": test}, "OK\nProcess exited with code 0"),
    ]):
        yield dict(type="response_item", payload=dict(type="function_call", call_id=str(i),
                   name=tool, arguments=json.dumps(args)))
        yield dict(type="response_item", payload=dict(type="function_call_output",
                   call_id=str(i), output=output))
    yield dict(type="event_msg", payload=dict(type="task_complete", turn_id="sample",
               duration_ms=42000))


def main():
    with tempfile.TemporaryDirectory() as home:
        # The scanner resolves its skill inventory at import time.
        os.environ.update(HOME=home, USERPROFILE=home)
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        from session_metrics import metrics

        report = metrics(map(json.dumps, events()))

    friction = report["friction"]
    print("Expired login session  /  synthetic replay")
    print(f"Test runs                {report['tools']['exec_command']}")
    print(f"Failure signals          {friction['failure_signals']}")
    print(f"Retries with same output {friction['repeated_identical_output']}")
    print()
    print("Sample sequence: fail > fail > edit > pass")
    print("Only the expired-session test passed. The full suite is unverified.")
    print("Next step: run the login suite before merging.")


if __name__ == "__main__":
    main()
