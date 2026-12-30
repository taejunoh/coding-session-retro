import json
import unittest
from session_metrics import metrics


class PrimaryActivity(unittest.TestCase):
    def run_task(self, prompt):
        rows = [
            ("event_msg", dict(type="task_started", turn_id="t")),
            ("response_item", dict(type="message", role="user", content=prompt)),
        ]
        rows += [
            (
                "response_item",
                dict(
                    type="custom_tool_call", name="exec", input="playwright page.html"
                ),
            )
        ] * 6
        rows.append(
            ("event_msg", dict(type="task_complete", turn_id="t", duration_ms=55))
        )
        report = metrics(json.dumps(dict(type=k, payload=p)) for k, p in rows)
        return report["work"]["by_duration"][0]

    def test_multi_step_primary_request(self):
        t = self.run_task("전체 단계 구현하고 설치 및 검증을 완료한 후 보고해줘")
        self.assertEqual(t["topic"], "implementation")
        self.assertEqual(t["activity"], "implementation + installation + validation")
        self.assertEqual(t["basis"], "request")

    def test_web_only(self):
        t = self.run_task("웹사이트 검증해줘")
        self.assertEqual(t["topic"], "test")
        self.assertEqual(t["activity"], "web validation")

    def test_explicit_no_implementation(self):
        t = self.run_task("구현하지 말고 웹사이트 검증해줘")
        self.assertEqual(t["activity"], "web validation")
