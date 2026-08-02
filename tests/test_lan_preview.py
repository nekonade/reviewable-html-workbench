from __future__ import annotations

import io
import json
import os
import stat
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from functools import partial
from pathlib import Path
from unittest import mock

from scripts.html_review_workbench.cli import active_session_transport
from scripts.html_review_workbench.event_bus import EventBus
from scripts.html_review_workbench.preview_host_resolve import (
    _valid_lan_ipv4s_from_ifconfig,
)
from scripts.html_review_workbench.preview_runtime import ReviewPreviewHandler, serve
from scripts.html_review_workbench.preview_server import (
    LAN_TOKEN_HEADER_NAME,
    LAN_TOKEN_QUERY_NAME,
    PreviewConfigurationError,
    PreviewSession,
    _create_lan_auth_token,
    _remove_auth_token,
    read_session_auth_token,
    resolve_binds,
    start_preview,
)
from scripts.html_review_workbench.watch_comments import post_event, run_watch


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


class LanHostResolutionTest(unittest.TestCase):
    def test_detects_only_active_rfc1918_addresses_and_deduplicates(self) -> None:
        lines = [
            "en0: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST>",
            "\tinet 192.168.13.130 netmask 0xffffff00 broadcast 192.168.13.255",
            "\tinet 192.168.13.130 netmask 0xffffff00 broadcast 192.168.13.255",
            "en1: flags=8863<UP,BROADCAST,RUNNING,MULTICAST>",
            "\tinet 10.0.0.12 netmask 0xffffff00 broadcast 10.0.0.255",
            "en2: flags=8822<BROADCAST,SMART,SIMPLEX,MULTICAST>",
            "\tinet 172.16.2.3 netmask 0xffff0000 broadcast 172.16.255.255",
            "utun4: flags=8051<UP,POINTOPOINT,RUNNING,MULTICAST>",
            "\tinet 192.168.55.2 --> 192.168.55.2 netmask 0xffffffff",
            "en3: flags=8863<UP,BROADCAST,RUNNING,MULTICAST>",
            "\tinet 8.8.8.8 netmask 0xffffff00 broadcast 8.8.8.255",
            "\tinet 169.254.2.3 netmask 0xffff0000 broadcast 169.254.255.255",
            "en9: flags=8863<UP,BROADCAST,RUNNING,MULTICAST>",
            "\tinet 192.168.99.9 netmask 0xffffff00 broadcast 192.168.99.255",
            "\tstatus: inactive",
            "en10: flags=8863<UP,BROADCAST,RUNNING,MULTICAST>",
            "\tinet 192.168.100.10 netmask 0xffffff00 broadcast 192.168.100.255",
            "\tstatus: unknown",
        ]
        self.assertEqual(
            _valid_lan_ipv4s_from_ifconfig(lines),
            ("192.168.13.130", "10.0.0.12"),
        )

    def test_resolve_layer_rejects_non_rfc1918_injected_values(self) -> None:
        binds, mode = resolve_binds(
            "lan",
            lan_ip_getter=lambda: (
                "8.8.8.8",
                "127.0.0.1",
                "169.254.2.3",
                "100.100.1.1",
                "192.168.13.130",
                "192.168.13.130",
            ),
        )
        self.assertEqual(binds, ("192.168.13.130",))
        self.assertEqual(mode, "lan")

    def test_lan_mode_without_valid_address_is_classified(self) -> None:
        with self.assertRaises(PreviewConfigurationError) as caught:
            resolve_binds("lan", lan_ip_getter=lambda: ("8.8.8.8", "127.0.0.1"))
        self.assertEqual(caught.exception.error_code, "lan_not_available")


class LanRuntimeBindingTest(unittest.TestCase):
    def test_port_zero_is_resolved_once_before_all_listeners_start(self) -> None:
        created: list[object] = []

        class FakeServer:
            def __init__(self, address, handler):  # type: ignore[no-untyped-def]
                self.address = address
                self.handler = handler
                self.server_address = (address[0], 43123 if address[1] == 0 else address[1])
                self.closed = False
                created.append(self)

            def serve_forever(self):  # type: ignore[no-untyped-def]
                return None

            def shutdown(self):  # type: ignore[no-untyped-def]
                return None

            def server_close(self):  # type: ignore[no-untyped-def]
                self.closed = True

        with tempfile.TemporaryDirectory() as tmpdir:
            output = io.StringIO()
            with (
                mock.patch("scripts.html_review_workbench.preview_runtime.ThreadingHTTPServer", FakeServer),
                mock.patch("scripts.html_review_workbench.preview_runtime._start_comments_file_watcher"),
                redirect_stdout(output),
            ):
                serve(Path(tmpdir), ("192.168.13.130", "192.168.13.131"), 0, idle_timeout=0)
        self.assertEqual([server.address for server in created], [
            ("192.168.13.130", 0),
            ("192.168.13.131", 43123),
        ])
        self.assertTrue(all(server.closed for server in created))
        self.assertEqual(json.loads(output.getvalue()), {"ready": True, "port": 43123})

    def test_partial_bind_failure_closes_every_open_listener(self) -> None:
        created: list[object] = []

        class FakeServer:
            def __init__(self, address, handler):  # type: ignore[no-untyped-def]
                if len(created) == 1:
                    raise OSError("sensitive operating system detail")
                self.server_address = (address[0], 43123)
                self.closed = False
                created.append(self)

            def server_close(self):  # type: ignore[no-untyped-def]
                self.closed = True

        with tempfile.TemporaryDirectory() as tmpdir:
            output = io.StringIO()
            with (
                mock.patch("scripts.html_review_workbench.preview_runtime.ThreadingHTTPServer", FakeServer),
                redirect_stdout(output),
                self.assertRaises(OSError),
            ):
                serve(Path(tmpdir), ("192.168.13.130", "192.168.13.131"), 0, idle_timeout=0)
        self.assertTrue(created[0].closed)
        self.assertEqual(
            json.loads(output.getvalue()),
            {"ready": False, "error_code": "bind_failed"},
        )
        self.assertNotIn("sensitive", output.getvalue())


class LanAuthenticationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name) / "bundle"
        self.root.mkdir()
        (self.root / "index.html").write_text("safe preview", encoding="utf-8")
        outside = Path(self.tempdir.name) / "outside.txt"
        outside.write_text("outside secret", encoding="utf-8")
        (self.root / "outside-link.txt").symlink_to(outside)
        safe_directory = self.root / "safe-dir"
        safe_directory.mkdir()
        (safe_directory / "index.html").symlink_to(outside)
        self.token = "test-only-lan-token"
        handler_class = type(
            "IsolatedAuthHandler",
            (ReviewPreviewHandler,),
            {"_last_activity": 0.0, "_lock": threading.Lock()},
        )
        from http.server import ThreadingHTTPServer

        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            partial(handler_class, root=self.root, event_bus=EventBus(), auth_token=self.token),
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.no_redirect = urllib.request.build_opener(_NoRedirect)
        self.responses: list[object] = []

    def tearDown(self) -> None:
        for response in self.responses:
            response.close()  # type: ignore[attr-defined]
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.tempdir.cleanup()

    def _request(self, path: str, *, method: str = "GET", headers=None, data=None):  # type: ignore[no-untyped-def]
        request = urllib.request.Request(
            self.base_url + path,
            method=method,
            headers=headers or {},
            data=data,
        )
        try:
            response = self.no_redirect.open(request, timeout=2)
        except urllib.error.HTTPError as exc:
            response = exc
        self.responses.append(response)
        return response

    def test_query_bootstrap_always_redirects_and_removes_token(self) -> None:
        token_path = f"/index.html?view=full&{LAN_TOKEN_QUERY_NAME}={self.token}"
        first = self._request(token_path)
        self.assertEqual(first.status, 303)
        cookie = first.headers["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        self.assertEqual(first.headers["Location"], "/index.html?view=full")
        self.assertEqual(first.headers["Referrer-Policy"], "no-referrer")

        revisit = self._request(token_path, headers={"Cookie": cookie.split(";", 1)[0]})
        self.assertEqual(revisit.status, 303)
        self.assertNotIn(LAN_TOKEN_QUERY_NAME, revisit.headers["Location"])

        clean = self._request("/index.html", headers={"Cookie": cookie.split(";", 1)[0]})
        self.assertEqual(clean.status, 200)
        self.assertEqual(clean.headers["Referrer-Policy"], "no-referrer")

    def test_every_supported_method_requires_authentication(self) -> None:
        for method, path in (
            ("GET", "/index.html"),
            ("HEAD", "/index.html"),
            ("PUT", "/annotations/checklist-state.json"),
            ("POST", "/events"),
            ("OPTIONS", "/index.html"),
        ):
            with self.subTest(method=method):
                response = self._request(path, method=method, data=b"{}" if method in {"PUT", "POST"} else None)
                self.assertEqual(response.status, 404)

        body = json.dumps({"type": "document_updated"}).encode("utf-8")
        response = self._request(
            "/events",
            method="POST",
            headers={LAN_TOKEN_HEADER_NAME: self.token, "Content-Type": "application/json"},
            data=body,
        )
        self.assertEqual(response.status, 200)

    def test_root_escape_symlink_is_rejected_for_get_and_head(self) -> None:
        headers = {LAN_TOKEN_HEADER_NAME: self.token}
        self.assertEqual(self._request("/outside-link.txt", headers=headers).status, 404)
        self.assertEqual(self._request("/outside-link.txt", method="HEAD", headers=headers).status, 404)
        self.assertEqual(self._request("/safe-dir/", headers=headers).status, 404)
        self.assertEqual(self._request("/safe-dir/", method="HEAD", headers=headers).status, 404)


class LanSessionSecurityTest(unittest.TestCase):
    def test_manifest_contains_only_clean_urls(self) -> None:
        token = "test-only-token"
        session = PreviewSession(
            schema_version="1.0",
            session_id="session-1",
            root="/tmp/bundle",
            bind="192.168.13.130",
            port=43123,
            url=f"http://192.168.13.130:43123/index.html?{LAN_TOKEN_QUERY_NAME}={token}",
            pid=123,
            owner_pid=None,
            created_at="2026-08-02T00:00:00Z",
            mode="lan",
            status="running",
            owner_session="test",
            manifest="/tmp/manifest.json",
            stop_command="stop",
            idle_timeout=86400,
            binds=("192.168.13.130", "192.168.13.131"),
            share_urls=(
                f"http://192.168.13.130:43123/index.html?{LAN_TOKEN_QUERY_NAME}={token}",
                f"http://192.168.13.131:43123/index.html?{LAN_TOKEN_QUERY_NAME}={token}",
            ),
            auth_token_path="/tmp/token",
            process=None,
        )
        self.assertIn(token, json.dumps(session.to_payload()))
        manifest_json = json.dumps(session.manifest_payload())
        self.assertNotIn(token, manifest_json)
        self.assertNotIn(LAN_TOKEN_QUERY_NAME, manifest_json)

    def test_token_sidecar_has_owner_only_permissions(self) -> None:
        path, token = _create_lan_auth_token(os.urandom(16).hex())
        try:
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(path.read_text(encoding="ascii"), token)
        finally:
            _remove_auth_token(path)

    def test_sigterm_removes_token_sidecar(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            with mock.patch(
                "scripts.html_review_workbench.preview_server.resolve_binds",
                return_value=(("127.0.0.1",), "lan"),
            ):
                session = start_preview(root, "lan", idle_timeout=0)
            token_path = Path(session.auth_token_path or "")
            self.assertTrue(token_path.is_file())
            self.assertIsNotNone(session.process)
            session.process.terminate()  # type: ignore[union-attr]
            session.process.wait(timeout=5)  # type: ignore[union-attr]
            self.assertFalse(token_path.exists())

    def test_token_is_not_written_to_child_argv_or_manifest(self) -> None:
        process = mock.Mock(pid=45678)
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            with (
                mock.patch(
                    "scripts.html_review_workbench.preview_server.resolve_binds",
                    return_value=(("192.168.13.130", "192.168.13.131"), "lan"),
                ),
                mock.patch(
                    "scripts.html_review_workbench.preview_server.subprocess.Popen",
                    return_value=process,
                ) as popen,
                mock.patch(
                    "scripts.html_review_workbench.preview_server._wait_for_ready_signal",
                    return_value=43123,
                ),
            ):
                session = start_preview(root, "lan", idle_timeout=0)

            token = session.url.split(f"{LAN_TOKEN_QUERY_NAME}=", 1)[1]
            argv = popen.call_args.args[0]
            self.assertFalse(any(token in str(argument) for argument in argv))
            manifest = Path(session.manifest).read_text(encoding="utf-8")
            self.assertNotIn(token, manifest)
            self.assertNotIn(LAN_TOKEN_QUERY_NAME, manifest)
            self.assertIn('"mode": "lan"', manifest)
            _remove_auth_token(Path(session.auth_token_path or ""))

    @mock.patch("scripts.html_review_workbench.preview_server.read_session_auth_token")
    @mock.patch("scripts.html_review_workbench.preview_server.find_active_session")
    def test_token_is_not_loaded_for_unrelated_explicit_url(self, find_session, read_token) -> None:  # type: ignore[no-untyped-def]
        find_session.return_value = {
            "mode": "lan",
            "root": "/tmp/bundle",
            "session_id": "0123456789abcdef0123456789abcdef",
            "bind": "192.168.13.130",
            "binds": ["192.168.13.130", "192.168.13.131"],
            "port": 43123,
        }
        with self.assertRaises(PreviewConfigurationError) as caught:
            active_session_transport(Path("/tmp/bundle"), "http://example.com:43123")
        self.assertEqual(caught.exception.error_code, "preview_url_not_allowed")
        read_token.assert_not_called()

    @mock.patch("scripts.html_review_workbench.preview_server.read_session_auth_token")
    @mock.patch("scripts.html_review_workbench.preview_server.find_active_session")
    def test_forged_external_bind_manifest_is_rejected_before_token_load(self, find_session, read_token) -> None:  # type: ignore[no-untyped-def]
        find_session.return_value = {
            "mode": "lan",
            "root": "/tmp/bundle",
            "session_id": "0123456789abcdef0123456789abcdef",
            "bind": "example.com",
            "binds": ["example.com"],
            "port": 43123,
        }
        with self.assertRaises(PreviewConfigurationError) as caught:
            active_session_transport(Path("/tmp/bundle"), "http://example.com:43123")
        self.assertEqual(caught.exception.error_code, "preview_session_invalid")
        read_token.assert_not_called()

    def test_path_traversal_session_id_cannot_resolve_token_sidecar(self) -> None:
        manifest = {
            "mode": "lan",
            "root": "/tmp/bundle",
            "session_id": "../outside",
        }
        self.assertIsNone(read_session_auth_token(Path("/tmp/bundle"), manifest))

    @mock.patch("scripts.html_review_workbench.preview_server.read_session_auth_token")
    @mock.patch("scripts.html_review_workbench.preview_server.find_active_session")
    def test_malformed_explicit_urls_are_rejected_before_token_load(self, find_session, read_token) -> None:  # type: ignore[no-untyped-def]
        find_session.return_value = {
            "mode": "lan",
            "root": "/tmp/bundle",
            "session_id": "0123456789abcdef0123456789abcdef",
            "bind": "192.168.13.130",
            "binds": ["192.168.13.130"],
            "port": 43123,
        }
        for requested_url in (
            "http://192.168.13.130:abc",
            "http://192.168.13.130:99999",
            "http://[192.168.13.130:43123",
        ):
            with self.subTest(url=requested_url):
                with self.assertRaises(PreviewConfigurationError) as caught:
                    active_session_transport(Path("/tmp/bundle"), requested_url)
                self.assertEqual(caught.exception.error_code, "preview_url_not_allowed")
        read_token.assert_not_called()


class LanAgentClientAuthenticationTest(unittest.TestCase):
    def test_notify_sends_token_in_header(self) -> None:
        response = mock.Mock()
        response.read.return_value = b'{"ok": true}'
        connection = mock.Mock()
        connection.getresponse.return_value = response
        with mock.patch(
            "scripts.html_review_workbench.watch_comments.http.client.HTTPConnection",
            return_value=connection,
        ):
            result = post_event(
                "http://192.168.13.130:43123",
                "document_updated",
                auth_token="test-only-token",
            )
        self.assertTrue(result["ok"])
        headers = connection.request.call_args.kwargs["headers"]
        self.assertEqual(headers[LAN_TOKEN_HEADER_NAME], "test-only-token")

    def test_watch_sends_token_in_header(self) -> None:
        response = mock.Mock(status=403)
        connection = mock.Mock()
        connection.getresponse.return_value = response
        with mock.patch(
            "scripts.html_review_workbench.watch_comments.http.client.HTTPConnection",
            return_value=connection,
        ):
            with redirect_stdout(io.StringIO()):
                result = run_watch(
                    "http://192.168.13.130:43123",
                    auth_token="test-only-token",
                )
        self.assertEqual(result, 2)
        headers = connection.request.call_args.kwargs["headers"]
        self.assertEqual(headers[LAN_TOKEN_HEADER_NAME], "test-only-token")


if __name__ == "__main__":
    unittest.main()
