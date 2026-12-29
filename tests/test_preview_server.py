from __future__ import annotations

import errno
import io
import json
import os
import subprocess
import sys
import threading
import time
import tempfile
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.html_review_workbench.preview_server import (
    DEFAULT_PREVIEW_IDLE_TIMEOUT_SECONDS,
    PreviewConfigurationError,
    resolve_bind,
    start_preview,
)
from scripts.html_review_workbench.event_bus import EventBus
from scripts.html_review_workbench.preview_runtime import (
    ReviewPreviewHandler,
    _resolve_ocr_api_key,
    _resolve_sse_cursor,
)
from scripts.html_review_workbench.preview_host_resolve import (
    ENV_TAILSCALE_BIN,
    ENV_TAILSCALE_IP,
    detect_tailscale_ipv4,
)
from scripts.html_review_workbench.ocr import OcrResult


class _FakeReadyProcess:
    def __init__(self, line: bytes) -> None:
        self.stdout = io.BytesIO(line)


def _write_registered_image_fixture(root: Path) -> Path:
    """renderer manifestと表示中HTMLを含む最小の画像bundleを作る。"""
    images_dir = root / "assets" / "images"
    images_dir.mkdir(parents=True)
    source = images_dir / "sample.png"
    source.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 16)
    (root / "index.html").write_text(
        '<h1>Preview</h1><img src="assets/images/sample.png">',
        encoding="utf-8",
    )
    (root / "renderer-manifest.json").write_text(
        json.dumps(
            {
                "document": {"id": "example-review"},
                "image_assets": [
                    {
                        "image_id": "img-block-1",
                        "path": "assets/images/sample.png",
                        "extension": "png",
                        "mime": "image/png",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return source


class PreviewServerTest(unittest.TestCase):
    def test_auto_mode_falls_back_to_localhost_without_tailscale(self) -> None:
        bind, mode = resolve_bind("auto", tailscale_ip_getter=lambda: None)

        self.assertEqual(bind, "127.0.0.1")
        self.assertEqual(mode, "local")

    def test_auto_mode_uses_tailscale_ip_from_environment(self) -> None:
        bind, mode = resolve_bind(
            "auto",
            tailscale_ip_getter=lambda: detect_tailscale_ipv4(environ={ENV_TAILSCALE_IP: "100.64.12.34"}),
        )

        self.assertEqual(bind, "100.64.12.34")
        self.assertEqual(mode, "tailscale")

    def test_tailscale_detector_uses_configured_binary(self) -> None:
        def fake_runner(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
            if args == ["ifconfig"]:
                return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
            self.assertEqual(args, ["/tmp/fake-tailscale", "ip", "-4"])
            return subprocess.CompletedProcess(args, 0, stdout="100.64.55.66\n", stderr="")

        self.assertEqual(
            detect_tailscale_ipv4(environ={ENV_TAILSCALE_BIN: "/tmp/fake-tailscale"}, runner=fake_runner),
            "100.64.55.66",
        )

    def test_tailscale_detector_prefers_ifconfig_before_cli(self) -> None:
        calls: list[list[str]] = []

        def fake_runner(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
            calls.append(args)
            if args == ["ifconfig"]:
                return subprocess.CompletedProcess(
                    args,
                    0,
                    stdout="\n".join(
                        [
                            "en0: flags=8863<UP>",
                            "\tinet 192.168.1.8 netmask 0xffffff00 broadcast 192.168.1.255",
                            "utun8: flags=8051<UP,POINTOPOINT,RUNNING,MULTICAST>",
                            "\tinet 100.92.198.57 --> 100.92.198.57 netmask 0xffffffff",
                        ]
                    ),
                    stderr="",
                )
            return subprocess.CompletedProcess(args, 0, stdout="100.64.55.66\n", stderr="")

        self.assertEqual(detect_tailscale_ipv4(runner=fake_runner), "100.92.198.57")
        self.assertEqual(calls, [["ifconfig"]])

    def test_tailscale_detector_ignores_invalid_environment_ip(self) -> None:
        def fake_runner(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
            if args == ["ifconfig"]:
                return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
            return subprocess.CompletedProcess(args, 0, stdout="100.64.55.66\n", stderr="")

        self.assertEqual(
            detect_tailscale_ipv4(
                environ={ENV_TAILSCALE_IP: "0.0.0.0", ENV_TAILSCALE_BIN: "/tmp/fake-tailscale"},
                runner=fake_runner,
            ),
            "100.64.55.66",
        )

    def test_tailscale_mode_rejects_unsafe_wildcard_bind(self) -> None:
        with self.assertRaisesRegex(PreviewConfigurationError, "0.0.0.0"):
            resolve_bind("tailscale", tailscale_ip_getter=lambda: "0.0.0.0")

    def test_auto_mode_rejects_invalid_injected_bind(self) -> None:
        with self.assertRaisesRegex(PreviewConfigurationError, "invalid IPv4"):
            resolve_bind("auto", tailscale_ip_getter=lambda: "The Tailscale CLI failed to start")

    def test_start_preview_returns_url_pid_and_writes_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<h1>Preview</h1>", encoding="utf-8")

            session = start_preview(root, "local", owner_pid=os.getpid(), idle_timeout=0)
            try:
                self.assertEqual(session.bind, "127.0.0.1")
                self.assertEqual(session.mode, "local")
                self.assertGreater(session.pid, 0)
                self.assertEqual(session.owner_pid, os.getpid())
                self.assertTrue(session.url.startswith("http://127.0.0.1:"))
                self.assertEqual(session.stop_command, f"bin/kill-review-preview.sh {session.pid}")
                self.assertEqual(Path(session.manifest).parent, (root / "annotations").resolve())

                manifest = json.loads(Path(session.manifest).read_text(encoding="utf-8"))
                self.assertEqual(manifest["schema_version"], "1.0")
                self.assertEqual(manifest["session_id"], session.session_id)
                self.assertEqual(manifest["root"], str(root.resolve()))
                self.assertEqual(manifest["bind"], "127.0.0.1")
                self.assertEqual(manifest["port"], session.port)
                self.assertEqual(manifest["url"], session.url)
                self.assertEqual(manifest["pid"], session.pid)
                self.assertEqual(manifest["owner_pid"], os.getpid())
                self.assertEqual(manifest["owner_session"], session.owner_session)
                self.assertEqual(manifest["status"], "running")
            finally:
                self.assertIsNotNone(session.process)
                session.process.terminate()
                session.process.wait(timeout=5)

    def test_start_preview_passes_image_editor_disable_flag_to_child(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<h1>Preview</h1>", encoding="utf-8")
            process = SimpleNamespace(pid=51234)
            with patch(
                "scripts.html_review_workbench.preview_server.subprocess.Popen",
                return_value=process,
            ) as popen, patch(
                "scripts.html_review_workbench.preview_server._wait_for_ready_signal",
                return_value=54321,
            ):
                start_preview(root, "local", idle_timeout=0, disable_image_editor_launch=True)

            command = popen.call_args.args[0]
            self.assertIn("--disable-image-editor-launch", command)

    def test_preview_default_idle_timeout_is_24_hours(self) -> None:
        from scripts.html_review_workbench.cli import build_parser

        args = build_parser().parse_args(["preview", "--root", "/tmp/out", "--mode", "local"])
        self.assertEqual(DEFAULT_PREVIEW_IDLE_TIMEOUT_SECONDS, 24 * 60 * 60)
        self.assertEqual(args.idle_timeout, DEFAULT_PREVIEW_IDLE_TIMEOUT_SECONDS)

    def test_wait_for_ready_signal_reads_from_non_socket_pipe(self) -> None:
        # Regression: the ready-signal wait must not select() on the child
        # stdout pipe. select() on a pipe is POSIX-only and raises
        # OSError WinError 10038 on Windows. os.pipe() yields non-socket FDs,
        # reproducing that path on every platform.
        from scripts.html_review_workbench.preview_server import _wait_for_ready_signal

        read_fd, write_fd = os.pipe()
        reader = os.fdopen(read_fd, "rb", buffering=0)
        with os.fdopen(write_fd, "wb", buffering=0) as writer:
            writer.write(b'{"port": 51234}\n')

        class _FakeProcess:
            def __init__(self, stdout: object) -> None:
                self.stdout = stdout

        port = _wait_for_ready_signal(_FakeProcess(reader), timeout=5.0)
        self.assertEqual(port, 51234)

    def test_wait_for_ready_signal_accepts_exact_current_success_schema(self) -> None:
        from scripts.html_review_workbench.preview_server import _wait_for_ready_signal

        port = _wait_for_ready_signal(
            _FakeReadyProcess(b'{"ready": true, "port": 51234}\n')
        )

        self.assertEqual(port, 51234)

    def test_wait_for_ready_signal_maps_bind_denial_to_stable_error(self) -> None:
        from scripts.html_review_workbench.preview_server import _wait_for_ready_signal

        process = _FakeReadyProcess(
            b'{"ready": false, "error_code": "bind_not_permitted"}\n'
        )
        with self.assertRaises(PreviewConfigurationError) as raised:
            _wait_for_ready_signal(process)

        self.assertEqual(raised.exception.error_code, "bind_not_permitted")
        self.assertEqual(
            str(raised.exception),
            "preview server failed before becoming ready: bind_not_permitted",
        )

    def test_wait_for_ready_signal_does_not_reflect_unknown_child_details(self) -> None:
        from scripts.html_review_workbench.preview_server import _wait_for_ready_signal

        process = _FakeReadyProcess(
            b'{"ready": false, "error_code": "/Users/private/secret"}\n'
        )
        with self.assertRaises(PreviewConfigurationError) as raised:
            _wait_for_ready_signal(process)

        self.assertIsNone(raised.exception.error_code)
        self.assertEqual(
            str(raised.exception),
            "preview server returned an invalid readiness signal",
        )

    def test_wait_for_ready_signal_maps_bind_failed_to_stable_error(self) -> None:
        from scripts.html_review_workbench.preview_server import _wait_for_ready_signal

        with self.assertRaises(PreviewConfigurationError) as raised:
            _wait_for_ready_signal(
                _FakeReadyProcess(b'{"ready": false, "error_code": "bind_failed"}\n')
            )

        self.assertEqual(raised.exception.error_code, "bind_failed")
        self.assertEqual(
            str(raised.exception),
            "preview server failed before becoming ready: bind_failed",
        )

    def test_wait_for_ready_signal_rejects_malformed_success_payload(self) -> None:
        from scripts.html_review_workbench.preview_server import _wait_for_ready_signal

        for line in (
            b'[]\n',
            b'{"ready": true}\n',
            b'{"ready": true, "port": true}\n',
            b'{"port": 51234, "extra": true}\n',
            b'{"ready": true, "port": 51234, "extra": true}\n',
            b'{"ready": false, "error_code": "bind_failed", "extra": true}\n',
            b'{"ready": false, "error_code": "unknown"}\n',
            b'{"ready": false, "error_code": 1}\n',
            b'{"ready": false, "port": 51234}\n',
            b'{"ready": "false", "port": 51234}\n',
            b'{"ready": 0, "port": 51234}\n',
            b'{"ready": null, "port": 51234}\n',
        ):
            with self.subTest(line=line):
                with self.assertRaisesRegex(
                    PreviewConfigurationError,
                    "invalid readiness signal",
                ):
                    _wait_for_ready_signal(_FakeReadyProcess(line))

    def test_runtime_reports_permission_denied_without_raw_exception(self) -> None:
        from scripts.html_review_workbench.preview_runtime import serve

        with tempfile.TemporaryDirectory() as tmp:
            stdout = io.StringIO()
            bind_error = PermissionError(
                errno.EPERM,
                "Operation not permitted",
                "/Users/private/secret",
            )
            with patch(
                "scripts.html_review_workbench.preview_runtime.ThreadingHTTPServer",
                side_effect=bind_error,
            ):
                with redirect_stdout(stdout):
                    with self.assertRaises(PermissionError):
                        serve(Path(tmp), "127.0.0.1", 0)

        self.assertEqual(
            json.loads(stdout.getvalue()),
            {"ready": False, "error_code": "bind_not_permitted"},
        )
        self.assertNotIn("private", stdout.getvalue())
        self.assertNotIn("Operation not permitted", stdout.getvalue())

    def test_runtime_classifies_other_bind_errors_without_details(self) -> None:
        from scripts.html_review_workbench.preview_runtime import serve

        with tempfile.TemporaryDirectory() as tmp:
            stdout = io.StringIO()
            with patch(
                "scripts.html_review_workbench.preview_runtime.ThreadingHTTPServer",
                side_effect=OSError(errno.EADDRINUSE, "Address already in use"),
            ):
                with redirect_stdout(stdout):
                    with self.assertRaises(OSError):
                        serve(Path(tmp), "127.0.0.1", 51234)

        self.assertEqual(
            json.loads(stdout.getvalue()),
            {"ready": False, "error_code": "bind_failed"},
        )

    def test_wait_for_ready_signal_times_out_without_blocking(self) -> None:
        # A hung child must raise instead of blocking the parent forever.
        from scripts.html_review_workbench.preview_server import _wait_for_ready_signal

        read_fd, write_fd = os.pipe()
        reader = os.fdopen(read_fd, "rb", buffering=0)

        class _FakeProcess:
            def __init__(self, stdout: object) -> None:
                self.stdout = stdout

        try:
            with self.assertRaises(PreviewConfigurationError):
                _wait_for_ready_signal(_FakeProcess(reader), timeout=0.2)
        finally:
            os.close(write_fd)
            reader.close()

    def test_start_preview_terminates_process_when_ready_signal_fails(self) -> None:
        class _FakeProcess:
            pid = 51234
            stdout = None
            terminated = False
            killed = False
            waited = False

            def poll(self) -> int | None:
                return None if not self.terminated else -15

            def terminate(self) -> None:
                self.terminated = True

            def wait(self, timeout: float | None = None) -> int:
                self.waited = True
                return -15

            def kill(self) -> None:
                self.killed = True

        fake_process = _FakeProcess()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<h1>Preview</h1>", encoding="utf-8")
            with patch("scripts.html_review_workbench.preview_server.subprocess.Popen", return_value=fake_process):
                with patch(
                    "scripts.html_review_workbench.preview_server._wait_for_ready_signal",
                    side_effect=PreviewConfigurationError("ready timeout"),
                ):
                    with self.assertRaisesRegex(PreviewConfigurationError, "ready timeout"):
                        start_preview(root, "local")

        self.assertTrue(fake_process.terminated)
        self.assertTrue(fake_process.waited)
        self.assertFalse(fake_process.killed)

    def test_preview_server_exits_when_owner_pid_exits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<h1>Preview</h1>", encoding="utf-8")
            owner = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
            session = start_preview(root, "local", owner_pid=owner.pid, idle_timeout=0, owner_grace=0)
            try:
                owner.terminate()
                owner.wait(timeout=5)
                self.assertIsNotNone(session.process)
                session.process.wait(timeout=7)
            finally:
                if owner.poll() is None:
                    owner.terminate()
                    owner.wait(timeout=5)
                if session.process is not None and session.process.poll() is None:
                    session.process.terminate()
                    session.process.wait(timeout=5)

    def test_owner_pid_death_with_grace_keeps_server_alive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<h1>Preview</h1>", encoding="utf-8")
            owner = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
            session = start_preview(root, "local", owner_pid=owner.pid, idle_timeout=0, owner_grace=10)
            try:
                owner.terminate()
                owner.wait(timeout=5)
                time.sleep(1)
                with urllib.request.urlopen(session.url, timeout=5) as response:
                    self.assertEqual(response.status, 200)
                self.assertIsNotNone(session.process)
                self.assertIsNone(session.process.poll())
            finally:
                if owner.poll() is None:
                    owner.terminate()
                    owner.wait(timeout=5)
                if session.process is not None and session.process.poll() is None:
                    session.process.terminate()
                    session.process.wait(timeout=5)

    def test_owner_pid_death_grace_expires_without_activity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<h1>Preview</h1>", encoding="utf-8")
            owner = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
            session = start_preview(root, "local", owner_pid=owner.pid, idle_timeout=0, owner_grace=3)
            try:
                with urllib.request.urlopen(session.url, timeout=5) as response:
                    self.assertEqual(response.status, 200)
                owner.terminate()
                owner.wait(timeout=5)
                self.assertIsNotNone(session.process)
                session.process.wait(timeout=8)
                self.assertIsNotNone(session.process.poll())
            finally:
                if owner.poll() is None:
                    owner.terminate()
                    owner.wait(timeout=5)
                if session.process is not None and session.process.poll() is None:
                    session.process.terminate()
                    session.process.wait(timeout=5)

    def test_owner_pid_death_uses_idle_timeout_after_grace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<h1>Preview</h1>", encoding="utf-8")
            owner = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
            session = start_preview(root, "local", owner_pid=owner.pid, idle_timeout=8, owner_grace=1)
            try:
                with urllib.request.urlopen(session.url, timeout=5) as response:
                    self.assertEqual(response.status, 200)
                owner.terminate()
                owner.wait(timeout=5)
                time.sleep(4)
                with urllib.request.urlopen(session.url, timeout=5) as response:
                    self.assertEqual(response.status, 200)
            finally:
                if owner.poll() is None:
                    owner.terminate()
                    owner.wait(timeout=5)
                if session.process is not None and session.process.poll() is None:
                    session.process.terminate()
                    session.process.wait(timeout=5)

    def test_preview_server_reads_and_writes_comments_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<h1>Preview</h1>", encoding="utf-8")
            (root / "renderer-manifest.json").write_text(
                json.dumps({"document": {"id": "doc-preview"}}),
                encoding="utf-8",
            )

            session = start_preview(root, "local", owner_pid=os.getpid(), idle_timeout=0)
            try:
                comments_url = session.url.replace("/index.html", "/annotations/comments.json")
                initial = _read_json_url(comments_url)
                self.assertEqual(initial["document_id"], "doc-preview")
                self.assertEqual(initial["comments"], [])

                payload = {
                    "schema_version": "1.0",
                    "document_id": "doc-preview",
                    "comments": [
                        {
                            "id": "cmt-1",
                            "document_id": "doc-preview",
                            "block_id": "overview",
                            "selected_text": "text",
                            "prefix": "",
                            "suffix": "",
                            "comment": "Comment body",
                            "status": "needs_agent_review",
                            "created_at": "2026-05-17T00:00:00+00:00",
                            "replies": [],
                        }
                    ],
                }
                request = urllib.request.Request(
                    comments_url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="PUT",
                )
                with urllib.request.urlopen(request, timeout=5) as response:
                    self.assertEqual(response.status, 200)

                written = json.loads((root / "annotations/comments.json").read_text(encoding="utf-8"))
                self.assertEqual(written["comments"][0]["id"], "cmt-1")

                event = _read_sse_event(
                    session.url.replace("/index.html", "/events"),
                    last_event_id="0",
                )
                self.assertEqual(event["event"], "comment_updated")
                self.assertEqual(event["data"]["source"], "browser")
            finally:
                self.assertIsNotNone(session.process)
                session.process.terminate()
                session.process.wait(timeout=5)

    def test_preview_server_rejects_invalid_position_and_choice_payloads(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<h1>Preview</h1>", encoding="utf-8")
            (root / "renderer-manifest.json").write_text(
                json.dumps({"document": {"id": "doc-preview"}}),
                encoding="utf-8",
            )
            base_thread = {
                "id": "cmt-invalid",
                "document_id": "doc-preview",
                "block_id": "overview",
                "selected_text": "",
                "prefix": "",
                "suffix": "text",
                "anchor": {"kind": "position", "offset": 0, "unit": "code-point"},
                "comment": "改行してください。",
                "status": "needs_agent_review",
                "created_at": "2026-08-09T00:00:00+09:00",
                "replies": [],
            }
            invalid_position = {
                "schema_version": "1.0",
                "document_id": "doc-preview",
                "comments": [base_thread],
            }
            invalid_choice_thread = dict(base_thread)
            invalid_choice_thread.update(
                {
                    "selected_text": "text",
                    "anchor": {"start": 0, "end": 4},
                    "comment": "",
                    "choice_response": {
                        "request_id": "decision",
                        "question": "選択してください",
                        "selection_mode": "single",
                        "options": [{"id": "adopt", "label": "採用"}],
                        "selected_option_ids": ["missing"],
                    },
                }
            )
            invalid_choice = {
                "schema_version": "1.0",
                "document_id": "doc-preview",
                "comments": [invalid_choice_thread],
            }

            session = start_preview(root, "local", owner_pid=os.getpid(), idle_timeout=0)
            try:
                comments_url = session.url.replace("/index.html", "/annotations/comments.json")
                for payload in (invalid_position, invalid_choice):
                    request = urllib.request.Request(
                        comments_url,
                        data=json.dumps(payload).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="PUT",
                    )
                    with self.assertRaises(urllib.error.HTTPError) as raised:
                        urllib.request.urlopen(request, timeout=5)
                    self.assertEqual(raised.exception.code, 400)
                self.assertFalse((root / "annotations/comments.json").exists())
            finally:
                self.assertIsNotNone(session.process)
                session.process.terminate()
                session.process.wait(timeout=5)

    def test_preview_server_rejects_mismatched_comment_document_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<h1>Preview</h1>", encoding="utf-8")
            (root / "renderer-manifest.json").write_text(
                json.dumps({"document": {"id": "example-review"}}),
                encoding="utf-8",
            )
            payload = {
                "schema_version": "1.0",
                "document_id": "other-review",
                "comments": [],
            }

            session = start_preview(root, "local", owner_pid=os.getpid(), idle_timeout=0)
            try:
                comments_url = session.url.replace("/index.html", "/annotations/comments.json")
                request = urllib.request.Request(
                    comments_url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="PUT",
                )
                with self.assertRaises(urllib.error.HTTPError) as raised:
                    urllib.request.urlopen(request, timeout=5)

                self.assertEqual(raised.exception.code, 409)
                error = json.loads(raised.exception.read().decode("utf-8"))
                self.assertEqual(error["error_code"], "comments_document_id_mismatch")
                self.assertFalse((root / "annotations/comments.json").exists())

                annotations = root / "annotations"
                annotations.mkdir(parents=True, exist_ok=True)
                (annotations / "comments.json").write_text(
                    json.dumps(payload),
                    encoding="utf-8",
                )
                with self.assertRaises(urllib.error.HTTPError) as get_raised:
                    urllib.request.urlopen(comments_url, timeout=5)
                self.assertEqual(get_raised.exception.code, 409)
                get_error = json.loads(get_raised.exception.read().decode("utf-8"))
                self.assertEqual(get_error["error_code"], "comments_document_id_mismatch")
            finally:
                self.assertIsNotNone(session.process)
                session.process.terminate()
                session.process.wait(timeout=5)

    def test_preview_server_persists_thread_across_get_and_restart(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<h1>Preview</h1>", encoding="utf-8")
            (root / "renderer-manifest.json").write_text(
                json.dumps({"document": {"id": "example-review"}}),
                encoding="utf-8",
            )
            payload = {
                "schema_version": "1.0",
                "document_id": "example-review",
                "comments": [
                    {
                        "id": "cmt-persistent",
                        "document_id": "example-review",
                        "block_id": "overview",
                        "selected_text": "text",
                        "prefix": "",
                        "suffix": "",
                        "comment": "Persist this comment.",
                        "status": "needs_agent_review",
                        "created_at": "2026-08-03T00:00:00+00:00",
                        "replies": [],
                    }
                ],
            }

            first = start_preview(root, "local", owner_pid=os.getpid(), idle_timeout=0)
            try:
                comments_url = first.url.replace("/index.html", "/annotations/comments.json")
                request = urllib.request.Request(
                    comments_url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="PUT",
                )
                with urllib.request.urlopen(request, timeout=5) as response:
                    self.assertEqual(response.status, 200)
                immediate = _read_json_url(comments_url)
                self.assertEqual(immediate["comments"][0]["id"], "cmt-persistent")
            finally:
                self.assertIsNotNone(first.process)
                first.process.terminate()
                first.process.wait(timeout=5)

            restarted = start_preview(root, "local", owner_pid=os.getpid(), idle_timeout=0)
            try:
                comments_url = restarted.url.replace("/index.html", "/annotations/comments.json")
                restored = _read_json_url(comments_url)
                self.assertEqual(restored["comments"][0]["id"], "cmt-persistent")
            finally:
                self.assertIsNotNone(restarted.process)
                restarted.process.terminate()
                restarted.process.wait(timeout=5)

    def test_preview_server_image_review_endpoint_copies_registered_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _write_registered_image_fixture(root)

            session = start_preview(
                root,
                "local",
                owner_pid=os.getpid(),
                idle_timeout=0,
                disable_image_editor_launch=True,
            )
            try:
                image_review_url = session.url.replace("/index.html", "/annotations/image-reviews")
                request = urllib.request.Request(
                    image_review_url,
                    data=json.dumps(
                        {"image_id": "img-block-1"}
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(request, timeout=5) as response:
                    body = json.loads(response.read().decode("utf-8"))
                self.assertTrue(body["ok"])
                self.assertTrue(body["copy_path"].startswith("annotations/image-reviews/"))
                copy = root / body["copy_path"]
                self.assertTrue(copy.is_file())
                self.assertEqual(copy.read_bytes(), source.read_bytes())
                self.assertFalse(body["launched"])
            finally:
                self.assertIsNotNone(session.process)
                session.process.terminate()
                session.process.wait(timeout=5)

    def test_ocr_handler_returns_success_payload_for_successful_api_response(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            copy_path = root / "annotations" / "image-reviews" / "img_abc123.png"
            copy_path.parent.mkdir(parents=True)
            copy_path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 16)
            sidecar = copy_path.with_suffix(".json")
            sidecar.write_text(
                json.dumps(
                    {
                        "image_id": "img-block-1",
                        "source_path": "assets/images/sample.png",
                        "extension": "png",
                        "mime": "image/png",
                    }
                ),
                encoding="utf-8",
            )
            sidecar.chmod(0o600)
            request_body = json.dumps(
                {
                    "image_id": "img-block-1",
                    "relative_path": "annotations/image-reviews/img_abc123.png",
                }
            ).encode("utf-8")
            handler = object.__new__(ReviewPreviewHandler)
            handler.root = root.resolve()
            handler.rfile = io.BytesIO(request_body)
            handler.headers = {"Content-Length": str(len(request_body))}

            with patch(
                "scripts.html_review_workbench.preview_runtime.load_preview_settings",
                return_value=SimpleNamespace(secret_broker_profile="profile", gemini_model="gemini-test"),
            ), patch(
                "scripts.html_review_workbench.preview_runtime._resolve_ocr_api_key",
                return_value="secret-key",
            ), patch(
                "scripts.html_review_workbench.preview_runtime.run_ocr",
                return_value=OcrResult(text="右下 : コメント", model="gemini-test"),
            ) as run_ocr, patch.object(handler, "_send_json") as send_json:
                handler._handle_ocr_post()

            payload = send_json.call_args.args[0]
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["text"], "右下 : コメント")
            self.assertEqual(payload["model"], "gemini-test")
            run_ocr.assert_called_once_with(
                copy_path.resolve(),
                api_key="secret-key",
                model="gemini-test",
            )

    def test_ocr_key_resolution_passes_configured_profile_to_secret_reader(self) -> None:
        with patch(
            "scripts.html_review_workbench.ocr.resolve_gemini_api_key",
            return_value="test-key",
        ) as resolve_key:
            self.assertEqual(_resolve_ocr_api_key("reviewable-html-workbench"), "test-key")
        resolve_key.assert_called_once_with(profile_id="reviewable-html-workbench")

    def test_image_review_handler_disables_editor_launch_for_owner_side_verification(self) -> None:
        """owner側の検証フラグではコピーだけ作り、画像編集ソフトを起動しない。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_registered_image_fixture(root)
            request_body = json.dumps({"image_id": "img-block-1"}).encode("utf-8")
            handler = object.__new__(ReviewPreviewHandler)
            handler.root = root.resolve()
            handler.disable_image_editor_launch = True
            handler.session_id = None
            handler.server = SimpleNamespace(server_address=("127.0.0.1", 8765))
            handler.rfile = io.BytesIO(request_body)
            handler.headers = {"Content-Length": str(len(request_body))}

            with patch("scripts.html_review_workbench.image_review.subprocess.run") as run, patch.object(
                handler, "_send_json"
            ) as send_json:
                handler._handle_image_review_post()

            payload = send_json.call_args.args[0]
            self.assertTrue(payload["ok"])
            self.assertFalse(payload["launched"])
            self.assertIn("warning", payload)
            self.assertIn("保持", payload["warning"])
            self.assertTrue((root / payload["copy_path"]).is_file())
            run.assert_not_called()

    def test_image_review_handler_launches_editor_from_http_when_enabled(self) -> None:
        """標準起動では設定appで実レビューコピーを開く。実openはモック化する。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_registered_image_fixture(root)
            request_body = json.dumps({"image_id": "img-block-1"}).encode("utf-8")
            handler = object.__new__(ReviewPreviewHandler)
            handler.root = root.resolve()
            handler.disable_image_editor_launch = False
            handler.session_id = None
            handler.server = SimpleNamespace(server_address=("127.0.0.1", 8765))
            handler.rfile = io.BytesIO(request_body)
            handler.headers = {"Content-Length": str(len(request_body))}

            with patch("scripts.html_review_workbench.image_review.subprocess.run") as run, patch.object(
                handler, "_send_json"
            ) as send_json:
                run.return_value = subprocess.CompletedProcess(args=["/usr/bin/open"], returncode=0, stdout="", stderr="")
                handler._handle_image_review_post()

            payload = send_json.call_args.args[0]
            self.assertTrue(payload["ok"])
            self.assertTrue(payload["launched"])
            self.assertNotIn("warning", payload)
            copy_abs = str((root / payload["copy_path"]).resolve())
            run.assert_called_once()
            self.assertEqual(
                run.call_args.args[0],
                ["/usr/bin/open", "-a", "CLIP STUDIO PAINT.app", copy_abs],
            )
            self.assertFalse(run.call_args.kwargs.get("shell"))
            self.assertEqual(run.call_args.kwargs.get("timeout"), 30)

    def test_preview_server_image_review_ignores_client_path_and_extension(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _write_registered_image_fixture(root)
            hidden = root / "assets" / "images" / "hidden.png"
            hidden.write_bytes(b"\x89PNG\r\n\x1a\n" + b"hidden")

            session = start_preview(root, "local", owner_pid=os.getpid(), idle_timeout=0, disable_image_editor_launch=True)
            try:
                image_review_url = session.url.replace("/index.html", "/annotations/image-reviews")
                request = urllib.request.Request(
                    image_review_url,
                    data=json.dumps(
                        {
                            "image_id": "img-block-1",
                            "relative_path": "../outside.png",
                            "extension": "txt",
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(request, timeout=5) as response:
                    body = json.loads(response.read().decode("utf-8"))
                self.assertTrue(body["ok"])
                copy = root / body["copy_path"]
                self.assertEqual(copy.read_bytes(), source.read_bytes())
                self.assertFalse((root / "annotations" / "image-reviews" / hidden.name).exists())
            finally:
                self.assertIsNotNone(session.process)
                session.process.terminate()
                session.process.wait(timeout=5)

    def test_document_update_post_is_no_op_until_index_content_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<h1>Preview</h1>", encoding="utf-8")

            session = start_preview(root, "local", owner_pid=os.getpid(), idle_timeout=0)
            try:
                events_url = session.url.replace("/index.html", "/events")
                unchanged = _post_event(
                    events_url,
                    {
                        "type": "document_updated",
                        "message": "Rendered new document model.",
                        "source": "agent",
                    },
                )
                self.assertFalse(unchanged["changed"])
                self.assertEqual(unchanged["reason"], "document_not_changed")

                (root / "index.html").write_text("<h1>Updated preview</h1>", encoding="utf-8")
                changed = _post_event(
                    events_url,
                    {
                        "type": "document_updated",
                        "message": "Rendered new document model.",
                        "source": "agent",
                    },
                )
                duplicate = _post_event(events_url, {"type": "document_updated"})
                self.assertTrue(changed["changed"])
                self.assertFalse(duplicate["changed"])

                event = _read_sse_event(events_url, last_event_id="0")
                self.assertEqual(event["event"], "document_updated")
                self.assertEqual(event["data"]["source"], "agent")
                self.assertEqual(event["data"]["message"], "Rendered new document model.")
            finally:
                self.assertIsNotNone(session.process)
                session.process.terminate()
                session.process.wait(timeout=5)

    def test_preview_server_keeps_non_document_custom_event_compatibility(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<h1>Preview</h1>", encoding="utf-8")

            session = start_preview(root, "local", owner_pid=os.getpid(), idle_timeout=0)
            try:
                events_url = session.url.replace("/index.html", "/events")
                result = _post_event(events_url, {"type": "custom_ping", "value": 1})
                self.assertEqual(result, {"ok": True, "event_type": "custom_ping"})
                event = _read_sse_event(events_url, last_event_id="0")
                self.assertEqual(event["event"], "custom_ping")
                self.assertEqual(event["data"]["value"], 1)
            finally:
                self.assertIsNotNone(session.process)
                session.process.terminate()
                session.process.wait(timeout=5)

    def test_sse_cursor_skips_history_only_when_header_is_absent(self) -> None:
        event_bus = EventBus()
        event_bus.publish("document_updated", {"revision": "old"})

        self.assertEqual(_resolve_sse_cursor(None, event_bus), event_bus.last_id)
        self.assertEqual(_resolve_sse_cursor("0", event_bus), 0)
        self.assertEqual(_resolve_sse_cursor("invalid", event_bus), event_bus.last_id)
        self.assertEqual(_resolve_sse_cursor("-1", event_bus), 0)

    def test_new_sse_connection_skips_old_event_but_receives_event_after_connection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<h1>Preview</h1>", encoding="utf-8")
            session = start_preview(root, "local", owner_pid=os.getpid(), idle_timeout=0)
            try:
                events_url = session.url.replace("/index.html", "/events")
                _post_event(events_url, {"type": "old_event", "value": "old"})
                connected = threading.Event()
                received: list[dict[str, object]] = []

                def collect_new_event() -> None:
                    request = urllib.request.Request(events_url)
                    with urllib.request.urlopen(request, timeout=5) as response:
                        connected.set()
                        received.append(_read_sse_response(response))

                collector = threading.Thread(target=collect_new_event, daemon=True)
                collector.start()
                self.assertTrue(connected.wait(timeout=5))
                _post_event(events_url, {"type": "new_event", "value": "new"})
                collector.join(timeout=5)

                self.assertEqual(len(received), 1)
                self.assertEqual(received[0]["event"], "new_event")
                replayed = _read_sse_event(events_url, last_event_id="0")
                self.assertEqual(replayed["event"], "old_event")
            finally:
                self.assertIsNotNone(session.process)
                session.process.terminate()
                session.process.wait(timeout=5)

    def test_preview_server_starts_without_owner_pid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<h1>Preview</h1>", encoding="utf-8")

            session = start_preview(root, "local", idle_timeout=0)
            try:
                with urllib.request.urlopen(session.url, timeout=5) as response:
                    self.assertEqual(response.status, 200)
            finally:
                self.assertIsNotNone(session.process)
                session.process.terminate()
                session.process.wait(timeout=5)

    def test_preview_server_idle_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<h1>Preview</h1>", encoding="utf-8")

            session = start_preview(root, "local", owner_pid=os.getpid(), idle_timeout=3)
            try:
                with urllib.request.urlopen(session.url, timeout=5) as response:
                    self.assertEqual(response.status, 200)
                time.sleep(5)
                self.assertIsNotNone(session.process)
                session.process.wait(timeout=5)
                self.assertIsNotNone(session.process.poll())
            finally:
                if session.process is not None and session.process.poll() is None:
                    session.process.terminate()
                    session.process.wait(timeout=5)

    def test_preview_server_without_owner_pid_exits_after_idle_timeout_before_first_request(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<h1>Preview</h1>", encoding="utf-8")

            session = start_preview(root, "local", idle_timeout=1)
            try:
                self.assertIsNone(session.owner_pid)
                self.assertIsNotNone(session.process)
                session.process.wait(timeout=5)
                self.assertIsNotNone(session.process.poll())
            finally:
                if session.process is not None and session.process.poll() is None:
                    session.process.terminate()
                    session.process.wait(timeout=5)


def _read_json_url(url: str) -> object:
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def _post_event(url: str, payload: dict[str, object]) -> dict[str, object]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def _read_sse_event(url: str, *, last_event_id: str | None = None) -> dict[str, object]:
    headers = {"Last-Event-ID": last_event_id} if last_event_id is not None else {}
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=5) as response:
        return _read_sse_response(response)


def _read_sse_response(response: object) -> dict[str, object]:
    event: dict[str, object] = {}
    data = ""
    while True:
        line = response.readline().decode("utf-8").strip()  # type: ignore[attr-defined]
        if line == "":
            break
        if line.startswith("id: "):
            event["id"] = line[4:]
        elif line.startswith("event: "):
            event["event"] = line[7:]
        elif line.startswith("data: "):
            data = line[6:]
    event["data"] = json.loads(data)
    return event


if __name__ == "__main__":
    unittest.main()
