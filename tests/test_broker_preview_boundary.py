"""Broker child lifetimeとpreview serverのFD境界テスト。実serverは起動しない。

標準unittestへの等価移行版。移行前(pytest依存)ファイルの各テストケースと
1:1で対応する。migration-table.json に対応表・境界・同等性の根拠を記録する。
外部pytest依存を排除し、Python3.12標準ライブラリのみで全体discoverに参加できる。
"""
from __future__ import annotations

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.html_review_workbench import cli, preview_server
from scripts.html_review_workbench.preview_settings import PreviewConfigurationError


class BrokerPreviewBoundaryTest(unittest.TestCase):
    """migration-table.jsonの6ケースと1:1対応。ゲート削除・skipなし。"""

    def setUp(self) -> None:
        self._env_backup = dict(os.environ)

    def tearDown(self) -> None:
        os.environ.clear()
        os.environ.update(self._env_backup)

    def test_broker_inherited_fds_are_explicit_and_valid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            attestation = tmp_path / "attestation"
            api_key = tmp_path / "api-key"
            entrypoint = tmp_path / "entrypoint"
            derived_key = tmp_path / "derived-attestation-key"
            attestation.write_bytes(b"capability")
            api_key.write_bytes(b"fake-key")
            entrypoint.write_bytes(b"broker-entrypoint")
            derived_key.write_bytes(b"x" * 32)
            with attestation.open("rb") as attestation_handle, api_key.open(
                "rb"
            ) as api_handle, entrypoint.open("rb") as entrypoint_handle, derived_key.open(
                "rb"
            ) as derived_key_handle:
                environ = {
                    "SECRET_BROKER_ATTESTATION_FD": str(attestation_handle.fileno()),
                    "SECRET_BROKER_API_KEY_FD": str(api_handle.fileno()),
                    "SECRET_BROKER_ENTRYPOINT_FD": str(entrypoint_handle.fileno()),
                    "SECRET_BROKER_ATTESTATION_KEY_FD": str(derived_key_handle.fileno()),
                }
                self.assertEqual(
                    preview_server._broker_inherited_fds(environ),
                    tuple(
                        sorted(
                            (
                                attestation_handle.fileno(),
                                api_handle.fileno(),
                                entrypoint_handle.fileno(),
                                derived_key_handle.fileno(),
                            )
                        )
                    ),
                )

    def test_broker_inherited_fds_reject_invalid_descriptor(self) -> None:
        with self.assertRaises(PreviewConfigurationError):
            preview_server._broker_inherited_fds({"SECRET_BROKER_ATTESTATION_FD": "999999"})

    def test_broker_inherited_fds_rejects_legacy_raw_secret_fd(self) -> None:
        with self.assertRaises(PreviewConfigurationError):
            preview_server._broker_inherited_fds({"SECRET_BROKER_ATTESTATION_SECRET_FD": "3"})

    def test_start_preview_passes_only_broker_fds_to_server_child(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "bundle"
            (root / "annotations").mkdir(parents=True)
            (root / "index.html").write_text("<h1>test</h1>", encoding="utf-8")
            calls: dict[str, object] = {}

            class FakeProcess:
                pid = 4321
                stdout = io.BytesIO()

            def fake_popen(command, **kwargs):
                calls.update(command=command, kwargs=kwargs)
                return FakeProcess()

            os.environ["SECRET_BROKER_ATTESTATION_FD"] = "3"
            os.environ["SECRET_BROKER_API_KEY_FD"] = "4"
            os.environ["SECRET_BROKER_ENTRYPOINT_FD"] = "5"
            os.environ["SECRET_BROKER_ATTESTATION_KEY_FD"] = "6"
            os.environ["GEMINI_API_KEY"] = "manual-secret-must-not-pass"

            with patch.object(preview_server.subprocess, "Popen", side_effect=fake_popen), patch.object(
                preview_server, "_wait_for_ready_signal", return_value=1234
            ), patch.object(preview_server.os, "fstat", return_value=object()):
                session = preview_server.start_preview(root, "local", idle_timeout=0)

            self.assertEqual(session.pid, 4321)
            self.assertIs(calls["kwargs"].get("close_fds"), True)
            self.assertEqual(calls["kwargs"].get("pass_fds"), (3, 4, 5, 6))
            self.assertNotIn("GEMINI_API_KEY", calls["kwargs"]["env"])

    def test_cli_broker_preview_waits_for_server_process(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            class FakeProcess:
                def wait(self):
                    return 0

            session = SimpleNamespace(
                process=FakeProcess(),
                to_payload=lambda: {"status": "running", "pid": 4321},
            )
            os.environ["SECRET_BROKER_ATTESTATION_FD"] = "3"
            args = SimpleNamespace(
                root=str(tmp),
                mode="local",
                owner_session=None,
                owner_pid=None,
                idle_timeout=0,
                owner_grace=0,
                port=0,
                disable_image_editor_launch=True,
            )
            captured = io.StringIO()
            with patch.object(cli, "start_preview", return_value=session):
                with redirect_stdout(captured):
                    result = cli.preview(args)
            self.assertEqual(result, 0)
            self.assertIn('"pid": 4321', captured.getvalue())

    def test_broker_lan_preview_does_not_add_reveal_listener_or_tokenized_url(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "bundle"
            (root / "annotations").mkdir(parents=True)
            (root / "index.html").write_text("<h1>test</h1>", encoding="utf-8")
            calls: dict[str, object] = {}

            class FakeProcess:
                pid = 4321
                stdout = io.BytesIO()

            def fake_popen(command, **kwargs):
                calls.update(command=command, kwargs=kwargs)
                return FakeProcess()

            os.environ["SECRET_BROKER_ATTESTATION_FD"] = "3"

            with patch.object(preview_server.subprocess, "Popen", side_effect=fake_popen), patch.object(
                preview_server, "_wait_for_ready_signal", return_value=1234
            ), patch.object(
                preview_server,
                "resolve_binds",
                return_value=(("192.168.1.20",), "lan"),
            ), patch.object(preview_server.os, "fstat", return_value=object()):
                session = preview_server.start_preview(root, "lan", idle_timeout=0)

            command = calls["command"]
            self.assertNotIn("127.0.0.1", command)
            self.assertIn("--session-id", command)
            self.assertNotIn("?", session.url)
            self.assertNotIn("reveal", session.to_payload())


if __name__ == "__main__":
    unittest.main()
