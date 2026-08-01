from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch


class CliHelpersTest(unittest.TestCase):
    def test_fail_preserves_status_error_extra_key_order(self) -> None:
        from scripts.html_review_workbench.cli import _fail

        stdout = io.StringIO()
        with redirect_stdout(stdout):
            exit_code = _fail(ValueError("bad config"), root="/tmp/root", mode="local")

        self.assertEqual(exit_code, 2)
        self.assertEqual(
            stdout.getvalue().strip(),
            '{"status": "failed", "error": "bad config", "root": "/tmp/root", "mode": "local"}',
        )

    def test_fail_includes_stable_error_code_without_runtime_details(self) -> None:
        from scripts.html_review_workbench.cli import _fail
        from scripts.html_review_workbench.preview_server import PreviewConfigurationError

        stdout = io.StringIO()
        error = PreviewConfigurationError(
            "preview server failed before becoming ready: bind_not_permitted",
            error_code="bind_not_permitted",
        )
        with redirect_stdout(stdout):
            exit_code = _fail(error, root="/tmp/root", mode="local")

        self.assertEqual(exit_code, 2)
        payload = json.loads(stdout.getvalue())
        self.assertEqual(payload["error_code"], "bind_not_permitted")
        self.assertNotIn("Operation not permitted", stdout.getvalue())

    def test_preview_cli_omits_root_and_child_details_on_startup_failure(self) -> None:
        from scripts.html_review_workbench.cli import main

        class _FailedPreviewProcess:
            pid = 51234

            def __init__(self) -> None:
                self.stdout = io.BytesIO(
                    b'{"ready": false, "error_code": "bind_not_permitted"}\n'
                    b'STDERR_MARKER Operation not permitted /Users/private/secret\n'
                )

            def poll(self) -> int:
                return 1

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "sensitive-preview-root"
            root.mkdir()
            (root / "index.html").write_text("<h1>Preview</h1>", encoding="utf-8")
            stdout = io.StringIO()
            argv = [
                "html-review-workbench",
                "preview",
                "--root",
                str(root),
                "--mode",
                "local",
            ]
            with patch(
                "scripts.html_review_workbench.preview_server.subprocess.Popen",
                return_value=_FailedPreviewProcess(),
            ):
                with patch.object(sys, "argv", argv):
                    with redirect_stdout(stdout):
                        exit_code = main()

        self.assertEqual(exit_code, 2)
        payload = json.loads(stdout.getvalue())
        self.assertEqual(
            payload,
            {
                "status": "failed",
                "error": "preview server failed before becoming ready: bind_not_permitted",
                "error_code": "bind_not_permitted",
                "mode": "local",
            },
        )
        for secret in (str(root), "STDERR_MARKER", "Operation not permitted", "/Users/private"):
            self.assertNotIn(secret, stdout.getvalue())

    def test_preview_cli_missing_root_does_not_echo_input_path(self) -> None:
        from scripts.html_review_workbench.cli import main

        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "private-missing-root"
            stdout = io.StringIO()
            argv = [
                "html-review-workbench",
                "preview",
                "--root",
                str(missing),
                "--mode",
                "local",
            ]
            with patch.object(sys, "argv", argv):
                with redirect_stdout(stdout):
                    exit_code = main()

            self.assertEqual(exit_code, 2)
            self.assertEqual(
                json.loads(stdout.getvalue()),
                {
                    "status": "failed",
                    "error": "preview root does not exist",
                    "mode": "local",
                },
            )
            self.assertNotIn(str(missing), stdout.getvalue())

    def test_active_session_base_url_returns_none_for_malformed_manifest(self) -> None:
        from scripts.html_review_workbench.cli import active_session_base_url

        with patch(
            "scripts.html_review_workbench.preview_server.find_active_session",
            return_value={"bind": "127.0.0.1", "port": "8000"},
        ):
            self.assertIsNone(active_session_base_url(Path("/tmp/root")))

    def test_active_session_base_url_builds_http_url(self) -> None:
        from scripts.html_review_workbench.cli import active_session_base_url

        with patch(
            "scripts.html_review_workbench.preview_server.find_active_session",
            return_value={"bind": "127.0.0.1", "port": 8000},
        ):
            self.assertEqual(active_session_base_url(Path("/tmp/root")), "http://127.0.0.1:8000")

    def test_watch_comments_no_session_keeps_failed_json_shape(self) -> None:
        import argparse

        from scripts.html_review_workbench.cli import watch_comments

        stdout = io.StringIO()
        with patch("scripts.html_review_workbench.cli.active_session_base_url", return_value=None):
            with redirect_stdout(stdout):
                exit_code = watch_comments(argparse.Namespace(root="/tmp/root", url=None))

        self.assertEqual(exit_code, 2)
        self.assertEqual(
            json.loads(stdout.getvalue()),
            {"status": "failed", "error": "no active preview session found"},
        )


if __name__ == "__main__":
    unittest.main()
