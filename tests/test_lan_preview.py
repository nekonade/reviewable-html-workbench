from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.html_review_workbench.access_registry import (
    AccessRegistry,
    AccessRegistryPendingLimitError,
)
from scripts.html_review_workbench.cli import active_session_mode, active_session_transport
from scripts.html_review_workbench.event_bus import EventBus
from scripts.html_review_workbench.preview_host_resolve import (
    _valid_lan_ipv4s_from_ifconfig,
)
from scripts.html_review_workbench.preview_runtime import (
    MAX_JSON_BODY_BYTES,
    PREVIEW_CSP,
    RequestBodyTooLargeError,
    ReviewPreviewHandler,
    _content_length,
    serve,
)
from scripts.html_review_workbench.preview_server import PreviewConfigurationError, resolve_binds, start_preview


class LanHostResolutionTest(unittest.TestCase):
    def test_detects_only_active_rfc1918_addresses_and_deduplicates(self) -> None:
        lines = [
            "en0: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST>",
            "\tinet 192.168.1.20 netmask 0xffffff00 broadcast 192.168.1.255",
            "\tinet 192.168.1.20 netmask 0xffffff00 broadcast 192.168.1.255",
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
            ("192.168.1.20", "10.0.0.12"),
        )

    def test_resolve_layer_rejects_non_rfc1918_injected_values(self) -> None:
        binds, mode = resolve_binds(
            "lan",
            lan_ip_getter=lambda: (
                "8.8.8.8",
                "127.0.0.1",
                "169.254.2.3",
                "100.100.1.1",
                "192.168.1.20",
                "192.168.1.20",
            ),
        )
        self.assertEqual(binds, ("192.168.1.20",))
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
                serve(Path(tmpdir), ("192.168.1.20", "192.168.1.21"), 0, idle_timeout=0)
        self.assertEqual([server.address for server in created], [
            ("192.168.1.20", 0),
            ("192.168.1.21", 43123),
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
                serve(Path(tmpdir), ("192.168.1.20", "192.168.1.21"), 0, idle_timeout=0)
        self.assertTrue(created[0].closed)
        self.assertEqual(
            json.loads(output.getvalue()),
            {"ready": False, "error_code": "bind_failed"},
        )
        self.assertNotIn("sensitive", output.getvalue())


class _MemoryLanHandler(ReviewPreviewHandler):
    """ソケットをbindせずに認可ハンドラを検証するための最小HTTP代替。"""

    def __init__(self, *, root: Path, registry: AccessRegistry, session_id: str) -> None:
        self.root = root.resolve()
        self.store = None
        self.event_bus = EventBus()
        self.session_id = session_id
        self.access_registry = registry
        self.disable_image_editor_launch = True
        self.document_revision_tracker = None
        self.path = "/index.html"
        self.command = "GET"
        self.headers = Message()
        self.rfile = io.BytesIO()
        self.wfile = io.BytesIO()
        self.status = 0
        self.response_headers = Message()
        self.client_address = ("198.51.100.7", 43210)

    def send_response(self, code: int, message: str | None = None) -> None:
        self.status = int(code)

    def send_header(self, keyword: str, value: str) -> None:
        self.response_headers[keyword] = value

    def end_headers(self) -> None:
        if "Cache-Control" not in self.response_headers:
            self.response_headers["Cache-Control"] = "no-store"
        if "Referrer-Policy" not in self.response_headers:
            self.response_headers["Referrer-Policy"] = "no-referrer"
        if "Content-Security-Policy" not in self.response_headers:
            self.response_headers["Content-Security-Policy"] = PREVIEW_CSP
        return None

    def send_error(self, code: int, message: str | None = None) -> None:
        self.status = int(code)

    def send_head(self):  # type: ignore[no-untyped-def]
        if self._path().startswith("/outside-link") or self._path().startswith("/safe-dir"):
            self.send_error(404)
            return None
        payload = b"safe preview"
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        return io.BytesIO(payload)


class LanAuthenticationTest(unittest.TestCase):
    def setUp(self) -> None:
        ReviewPreviewHandler._access_rate_buckets.clear()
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
        self.session_id = "0123456789abcdef0123456789abcdef"
        self.registry = AccessRegistry(Path(self.tempdir.name) / "access.sqlite3")
        self.responses: list[object] = []

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def _request(self, path: str, *, method: str = "GET", headers=None, data=None):  # type: ignore[no-untyped-def]
        handler = _MemoryLanHandler(
            root=self.root,
            registry=self.registry,
            session_id=self.session_id,
        )
        handler.path = path
        handler.command = method
        request_headers = dict(headers or {})
        if method in {"POST", "PUT", "PATCH", "DELETE"}:
            # LANのブラウザfetchを模したsame-origin metadata。個別テストで
            # Origin / Fetch Metadataを欠落・変更させてfail-closedを検証する。
            request_headers.setdefault("Host", "preview.test")
            request_headers.setdefault("Origin", "http://preview.test")
            request_headers.setdefault("Sec-Fetch-Site", "same-origin")
        for key, value in request_headers.items():
            handler.headers[key] = value
        request_body = data or b""
        if request_body and "Content-Length" not in handler.headers:
            handler.headers["Content-Length"] = str(len(request_body))
        handler.rfile = io.BytesIO(request_body)
        getattr(handler, f"do_{method}")()
        response = SimpleNamespace(
            status=handler.status,
            headers=handler.response_headers,
            read=lambda: handler.wfile.getvalue(),
        )
        self.responses.append(response)
        return response

    def _credentials(self, *, session: str = "S" * 43) -> tuple[str, str, dict[str, str]]:
        device = "D" * 43
        return device, session, {
            "Cookie": f"rhw_device_v1={device}; rhw_access_{self.session_id}={session}"
        }

    def _request_access(self, device: str, session: str):  # type: ignore[no-untyped-def]
        data = json.dumps(
            {"device_credential": device, "session_credential": session}
        ).encode("utf-8")
        return self._request(
            "/__access/request",
            method="POST",
            headers={"Content-Type": "application/json"},
            data=data,
        )

    def _approve(self, device: str, session: str) -> dict[str, str]:
        response = self._request_access(device, session)
        self.assertEqual(response.status, 202)
        payload = json.loads(response.read().decode("utf-8"))
        pending = self.registry.list_pending()
        self.assertEqual(len(pending), 1)
        self.assertEqual(payload["request_id"], pending[0].request_id)
        self.registry.approve(
            request_id=pending[0].request_id,
            requested_at=pending[0].requested_at,
        )
        return {"Cookie": f"rhw_device_v1={device}; rhw_access_{self.session_id}={session}"}

    def test_unapproved_page_is_minimal_and_never_returns_credentials(self) -> None:
        device, session, _ = self._credentials()
        response = self._request("/index.html")
        body = response.read().decode("utf-8")
        self.assertEqual(response.status, 200)
        self.assertIn("アクセスを申請", body)
        self.assertIn(self.session_id, body)
        self.assertIn("rhw_access_", body)
        self.assertIn("credentials: 'omit'", body)
        self.assertNotIn(device, body)
        self.assertNotIn(session, body)
        self.assertNotIn("Set-Cookie", response.headers)
        self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
        self.assertEqual(response.headers["Content-Security-Policy"], PREVIEW_CSP)

        requested = self._request_access(device, session)
        response_body = requested.read().decode("utf-8")
        self.assertNotIn(device, response_body)
        self.assertNotIn(session, response_body)
        self.assertNotIn(device, str(requested.headers))
        self.assertNotIn(session, str(requested.headers))
        self.assertNotIn(device.encode("utf-8"), (Path(self.tempdir.name) / "access.sqlite3").read_bytes())
        self.assertNotIn(session.encode("utf-8"), (Path(self.tempdir.name) / "access.sqlite3").read_bytes())

    def test_unapproved_unknown_method_is_routed_to_access_gate(self) -> None:
        handler = _MemoryLanHandler(
            root=self.root,
            registry=self.registry,
            session_id=self.session_id,
        )
        handler.command = "PROPFIND"

        # BaseHTTPRequestHandlerが未知methodを501へ送るのと同じ入口を、
        # 実socketなしでPreview handlerへ渡す。
        ReviewPreviewHandler.send_error(handler, 501, "Unsupported method")

        self.assertEqual(handler.status, 200)
        self.assertIn("アクセスを申請", handler.wfile.getvalue().decode("utf-8"))

    def test_pending_approval_cookie_deletion_and_revocation_gate_access(self) -> None:
        device, session, _ = self._credentials()
        headers = self._approve(device, session)
        self.assertEqual(self._request("/index.html", headers=headers).status, 200)
        self.assertEqual(self._request("/index.html").status, 200)
        self.assertIn("アクセスを申請", self.responses[-1].read().decode("utf-8"))
        trusted = self.registry.list_trusted()[0]
        self.registry.revoke(request_id=trusted.request_id)
        denied = self._request("/index.html", headers=headers)
        self.assertEqual(denied.status, 200)
        self.assertIn("アクセスを申請", denied.read().decode("utf-8"))

    def test_approved_credentials_retain_symlink_protection(self) -> None:
        device, session, _ = self._credentials()
        headers = self._approve(device, session)
        self.assertEqual(self._request("/outside-link.txt", headers=headers).status, 404)
        self.assertEqual(self._request("/outside-link.txt", method="HEAD", headers=headers).status, 404)
        self.assertEqual(self._request("/safe-dir/", headers=headers).status, 404)
        self.assertEqual(self._request("/safe-dir/", method="HEAD", headers=headers).status, 404)

    def test_status_uses_request_id_only_and_session_cookie_names_are_isolated(self) -> None:
        device, session, _ = self._credentials()
        requested = self._request_access(device, session)
        request_id = json.loads(requested.read().decode("utf-8"))["request_id"]
        status = self._request(f"/__access/status/{request_id}")
        self.assertEqual(json.loads(status.read().decode("utf-8"))["status"], "pending")

        other_session = "fedcba9876543210fedcba9876543210"
        other_credential = "T" * 43
        other, state = self.registry.create_request(
            session_id=other_session,
            device_credential=device,
            session_credential=other_credential,
        )
        self.assertEqual(state, "pending")
        self.assertNotEqual(f"rhw_access_{self.session_id}", f"rhw_access_{other_session}")
        self.assertNotEqual(other.request_id, request_id)

    def test_status_rejects_invalid_request_id_without_reflecting_it(self) -> None:
        invalid = "not-a-request-id?secret"
        response = self._request(f"/__access/status/{invalid}")
        self.assertEqual(response.status, 400)
        body = response.read().decode("utf-8")
        self.assertNotIn(invalid, body)
        self.assertNotIn("request_id", body)

    def test_access_request_rate_limit_and_small_body_limit_fail_closed(self) -> None:
        ReviewPreviewHandler._access_rate_buckets.clear()
        for index in range(10):
            response = self._request_access("D" * 42 + str(index), "S" * 43)
            self.assertEqual(response.status, 202)
        limited = self._request_access("D" * 42 + "x", "T" * 43)
        self.assertEqual(limited.status, 429)
        self.assertNotIn("D" * 42, limited.read().decode("utf-8"))

        ReviewPreviewHandler._access_rate_buckets.clear()
        oversized = json.dumps(
            {
                "device_credential": "D" * 43,
                "session_credential": "S" * 43,
                "padding": "x" * 1000,
            }
        ).encode("utf-8")
        body_limit = self._request(
            "/__access/request",
            method="POST",
            headers={"Content-Type": "application/json"},
            data=oversized,
        )
        self.assertEqual(body_limit.status, 413)
        self.assertNotIn("D" * 43, body_limit.read().decode("utf-8"))

        oversized_default = SimpleNamespace(
            headers={"Content-Length": str(MAX_JSON_BODY_BYTES + 1)}
        )
        with self.assertRaises(RequestBodyTooLargeError):
            _content_length(oversized_default)

        ReviewPreviewHandler._access_rate_buckets.clear()
        with mock.patch.object(
            self.registry,
            "create_request",
            side_effect=AccessRegistryPendingLimitError("access request capacity is full"),
        ):
            capacity = self._request_access("Z" * 43, "Y" * 43)
        self.assertEqual(capacity.status, 429)
        self.assertNotIn("Z" * 43, capacity.read().decode("utf-8"))

    def test_state_changing_json_requires_content_type_and_same_origin_metadata(self) -> None:
        device, session, _ = self._credentials()
        content_type = self._request(
            "/__access/request",
            method="POST",
            headers={"Content-Type": "text/plain"},
            data=json.dumps({"device_credential": device, "session_credential": session}).encode("utf-8"),
        )
        self.assertEqual(content_type.status, 415)

        cross_origin = self._request(
            "/__access/request",
            method="POST",
            headers={"Content-Type": "application/json", "Origin": "http://evil.test"},
            data=json.dumps({"device_credential": device, "session_credential": session}).encode("utf-8"),
        )
        self.assertEqual(cross_origin.status, 403)

        missing_origin = self._request(
            "/__access/request",
            method="POST",
            headers={"Content-Type": "application/json", "Origin": "", "Sec-Fetch-Site": "same-origin"},
            data=json.dumps({"device_credential": device, "session_credential": session}).encode("utf-8"),
        )
        self.assertEqual(missing_origin.status, 403)

        cross_fetch_metadata = self._request(
            "/__access/request",
            method="POST",
            headers={"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
            data=json.dumps({"device_credential": device, "session_credential": session}).encode("utf-8"),
        )
        self.assertEqual(cross_fetch_metadata.status, 403)

    def test_local_agent_json_without_browser_origin_keeps_existing_cli_contract(self) -> None:
        handler = _MemoryLanHandler(
            root=self.root,
            registry=self.registry,
            session_id=self.session_id,
        )
        handler.session_id = None
        handler.headers = Message()
        handler.headers["Content-Type"] = "application/json"

        self.assertTrue(handler._require_json_same_origin())

    def test_approved_state_endpoint_rejects_simple_or_cross_origin_requests(self) -> None:
        device, session, _ = self._credentials()
        cookies = self._approve(device, session)
        payload = json.dumps({"state": {"choice": "keep"}}).encode("utf-8")

        simple = self._request(
            "/annotations/state/choice.json",
            method="PUT",
            headers={**cookies, "Content-Type": "text/plain"},
            data=payload,
        )
        self.assertEqual(simple.status, 415)

        cross_origin = self._request(
            "/annotations/state/choice.json",
            method="PUT",
            headers={**cookies, "Content-Type": "application/json", "Origin": "http://evil.test"},
            data=payload,
        )
        self.assertEqual(cross_origin.status, 403)


class LanSessionSecurityTest(unittest.TestCase):
    @mock.patch("scripts.html_review_workbench.preview_server.find_active_session")
    def test_active_lan_session_does_not_return_agent_http_transport(self, find_session) -> None:  # type: ignore[no-untyped-def]
        find_session.return_value = {
            "mode": "lan",
            "root": "/tmp/bundle",
            "session_id": "0123456789abcdef0123456789abcdef",
            "bind": "192.168.1.20",
            "binds": ["192.168.1.20"],
            "port": 43123,
        }
        self.assertEqual(active_session_mode(Path("/tmp/bundle")), "lan")
        self.assertIsNone(active_session_transport(Path("/tmp/bundle")))

    def test_lan_session_uses_clean_urls_and_only_passes_a_nonsecret_session_id(self) -> None:
        process = mock.Mock(pid=45678)
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            with (
                mock.patch(
                    "scripts.html_review_workbench.preview_server.resolve_binds",
                    return_value=(("192.168.1.20", "192.168.1.21"), "lan"),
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

            argv = popen.call_args.args[0]
            self.assertIn("--session-id", argv)
            self.assertIn(session.session_id, argv)
            self.assertNotIn("auth-token-file", argv)
            self.assertNotIn("?", session.url)
            manifest = Path(session.manifest).read_text(encoding="utf-8")
            self.assertNotIn("rhw_access_token", manifest)
            self.assertNotIn("Set-Cookie", manifest)
            self.assertIn('"mode": "lan"', manifest)

    @mock.patch("scripts.html_review_workbench.preview_server.find_active_session")
    def test_unrelated_explicit_url_is_rejected(self, find_session) -> None:  # type: ignore[no-untyped-def]
        find_session.return_value = {
            "mode": "lan",
            "root": "/tmp/bundle",
            "session_id": "0123456789abcdef0123456789abcdef",
            "bind": "192.168.1.20",
            "binds": ["192.168.1.20", "192.168.1.21"],
            "port": 43123,
        }
        with self.assertRaises(PreviewConfigurationError) as caught:
            active_session_transport(Path("/tmp/bundle"), "http://example.com:43123")
        self.assertEqual(caught.exception.error_code, "preview_url_not_allowed")

    @mock.patch("scripts.html_review_workbench.preview_server.find_active_session")
    def test_forged_external_bind_manifest_is_rejected(self, find_session) -> None:  # type: ignore[no-untyped-def]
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

    @mock.patch("scripts.html_review_workbench.preview_server.find_active_session")
    def test_malformed_explicit_urls_are_rejected(self, find_session) -> None:  # type: ignore[no-untyped-def]
        find_session.return_value = {
            "mode": "lan",
            "root": "/tmp/bundle",
            "session_id": "0123456789abcdef0123456789abcdef",
            "bind": "192.168.1.20",
            "binds": ["192.168.1.20"],
            "port": 43123,
        }
        for requested_url in (
            "http://192.168.1.20:abc",
            "http://192.168.1.20:99999",
            "http://[192.168.1.20:43123",
        ):
            with self.subTest(url=requested_url):
                with self.assertRaises(PreviewConfigurationError) as caught:
                    active_session_transport(Path("/tmp/bundle"), requested_url)
                self.assertEqual(caught.exception.error_code, "preview_url_not_allowed")


if __name__ == "__main__":
    unittest.main()
