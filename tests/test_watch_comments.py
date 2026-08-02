"""watch-comments のゲート付与テスト。"""

from pathlib import Path
from unittest.mock import patch
import unittest


class TestCheckGateStatus(unittest.TestCase):
    def test_returns_gate_payload(self):
        from scripts.html_review_workbench.resolution_gate import GateResult
        from scripts.html_review_workbench.watch_comments import _check_gate_status

        result = GateResult(gate="open", blocking_threads=[], resolved_actionable=[])
        with patch("scripts.html_review_workbench.resolution_gate.check_gate", return_value=result):
            payload = _check_gate_status(Path("/tmp/test"))
        self.assertIsNotNone(payload)
        self.assertEqual(payload["gate"], "open")

    def test_returns_none_on_error(self):
        from scripts.html_review_workbench.watch_comments import _check_gate_status

        with patch("scripts.html_review_workbench.resolution_gate.check_gate", side_effect=FileNotFoundError):
            payload = _check_gate_status(Path("/tmp/nonexistent"))
        self.assertIsNone(payload)

    def test_returns_blocking_threads_when_blocked(self):
        from scripts.html_review_workbench.resolution_gate import GateResult
        from scripts.html_review_workbench.watch_comments import _check_gate_status

        result = GateResult(
            gate="blocked",
            blocking_threads=[{"thread_id": "cmt_1", "status": "needs_user_reply"}],
            resolved_actionable=[],
        )
        with patch("scripts.html_review_workbench.resolution_gate.check_gate", return_value=result):
            payload = _check_gate_status(Path("/tmp/test"))
        self.assertEqual(payload["gate"], "blocked")
        self.assertEqual(len(payload["blocking_threads"]), 1)


class TestCommentEventOutput(unittest.TestCase):
    def test_document_update_is_not_emitted_by_comment_monitor(self):
        from scripts.html_review_workbench.watch_comments import _comment_event_output

        output = _comment_event_output(
            "document_updated",
            "7",
            {"source": "file_watcher", "revision": "abc"},
            None,
        )

        self.assertIsNone(output)

    def test_browser_comment_update_is_emitted(self):
        from scripts.html_review_workbench.watch_comments import _comment_event_output

        output = _comment_event_output(
            "comment_updated",
            "8",
            {"source": "browser"},
            None,
        )

        self.assertEqual(
            output,
            {
                "event": "comment_updated",
                "id": "8",
                "data": {"source": "browser"},
            },
        )

    def test_agent_comment_update_remains_suppressed(self):
        from scripts.html_review_workbench.watch_comments import _comment_event_output

        self.assertIsNone(
            _comment_event_output(
                "comment_updated",
                "9",
                {"source": "agent"},
                None,
            )
        )


if __name__ == "__main__":
    unittest.main()
