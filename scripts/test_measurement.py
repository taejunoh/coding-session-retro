import json
import unittest
from retro import signals
from session_metrics import metrics, brief


class Measurement(unittest.TestCase):
    def test_consistent_session_period_and_brief(self):
        rows = []

        def row(**p):
            return {"type": "response_item", "payload": p}

        for n, payload in enumerate(
            [
                {"result": {"output": "FAILED (failures=1)", "exit_code": 0}},
                {"exit_code": 0},
                {"exit_code": 2, "expected_exit_code": 2},
                {"exit_code": 0, "text": "0 failed in 1s"},
            ]
        ):
            rows.append(
                row(
                    type="custom_tool_call",
                    name="exec",
                    call_id=str(n),
                    input='await runUserCommand("PRIVATE")',
                )
            )
            rows.append(
                row(
                    type="custom_tool_call_output",
                    call_id=str(n),
                    output=[{"type": "text", "text": json.dumps(payload)}],
                )
            )
        report = metrics(map(json.dumps, rows))
        detail = report["friction"]
        summary = brief(report)["friction"]
        period = [k for evt in rows for k, v in signals("codex", evt)]
        for name in [
            "failure_signals",
            "expected_failure_signals",
            "mixed_outcome_signals",
        ]:
            self.assertEqual(
                (summary[name], detail[name], period.count(name)), (1, 1, 1)
            )
        self.assertEqual(summary["successful_retries"], 1)
        self.assertNotIn("PRIVATE", json.dumps(report))
