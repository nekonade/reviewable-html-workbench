"""watch-comments のゲート付与テスト。"""

from pathlib import Path
from io import StringIO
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


class TestLocalLanTransport(unittest.TestCase):
    def test_local_watch_emits_comment_event_without_http(self):
        from scripts.html_review_workbench.watch_comments import run_local_watch

        with unittest.mock.patch(
            "scripts.html_review_workbench.watch_comments._check_gate_status",
            return_value={"gate": "open"},
        ), unittest.mock.patch(
            "scripts.html_review_workbench.watch_comments.http.client.HTTPConnection"
        ) as connection:
            with unittest.mock.patch(
                "scripts.html_review_workbench.watch_comments._file_signature",
                side_effect=["before", "after"],
            ):
                output = StringIO()
                self.assertEqual(
                    run_local_watch(
                        Path("/tmp/lan-bundle"),
                        max_iterations=1,
                        poll_interval=0,
                        output=output,
                    ),
                    0,
                )
        connection.assert_not_called()
        payload = __import__("json").loads(output.getvalue())
        self.assertEqual(payload["event"], "comment_updated")
        self.assertEqual(payload["data"]["source"], "file_watcher")
        self.assertEqual(payload["gate"], {"gate": "open"})

    def test_local_notify_returns_noop_then_changed_without_http(self):
        from scripts.html_review_workbench import watch_comments

        watch_comments._LOCAL_DOCUMENT_REVISIONS.clear()
        with unittest.mock.patch(
            "scripts.html_review_workbench.watch_comments.http.client.HTTPConnection"
        ) as connection, unittest.mock.patch(
            "scripts.html_review_workbench.watch_comments._file_signature",
            side_effect=["same", "changed"],
        ), patch("builtins.print") as output:
            self.assertEqual(watch_comments.send_local_notify(Path("/tmp/lan-bundle")), 0)
            self.assertEqual(watch_comments.send_local_notify(Path("/tmp/lan-bundle")), 0)
        connection.assert_not_called()
        first = __import__("json").loads(output.call_args_list[0].args[0])
        second = __import__("json").loads(output.call_args_list[1].args[0])
        self.assertEqual(first["reason"], "document_not_changed")
        self.assertTrue(second["changed"])
        self.assertEqual(second["reason"], "document_changed")

    def test_direct_private_lan_http_transport_fails_closed(self):
        from scripts.html_review_workbench.watch_comments import post_event, run_watch

        with patch("scripts.html_review_workbench.watch_comments.http.client.HTTPConnection") as connection:
            with self.assertRaises(ValueError):
                post_event("http://192.168.1.20:43123", "custom")
            with self.assertRaises(ValueError):
                run_watch("http://10.0.0.5:43123")
        connection.assert_not_called()

    def test_loopback_and_tailscale_http_transport_remains_available(self):
        from scripts.html_review_workbench.watch_comments import post_event

        response = unittest.mock.Mock()
        response.read.return_value = b'{"ok": true}'
        connection = unittest.mock.Mock()
        connection.getresponse.return_value = response
        with patch(
            "scripts.html_review_workbench.watch_comments.http.client.HTTPConnection",
            return_value=connection,
        ):
            self.assertEqual(post_event("http://127.0.0.1:43123", "custom")["ok"], True)
            self.assertEqual(post_event("http://100.64.1.2:43123", "custom")["ok"], True)
        self.assertEqual(connection.request.call_count, 2)


if __name__ == "__main__":
    unittest.main()
