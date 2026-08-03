"""Runtime HTTP serving primitives for preview sessions."""

from __future__ import annotations

import errno
import hashlib
import hmac
import json
import re
import signal
import sys
import threading
import time
from http.cookies import CookieError, SimpleCookie
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from scripts.html_review_workbench.comment_store import (
    CommentStore,
    CommentStoreError,
    resolve_expected_document_id,
)
from scripts.html_review_workbench.common import pid_is_alive
from scripts.html_review_workbench.event_bus import EventBus, format_sse

DEFAULT_PREVIEW_IDLE_TIMEOUT_SECONDS = 24 * 60 * 60


STATE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class DocumentRevisionTracker:
    """index.html の実内容を基準に更新通知を一度だけ配信する。"""

    def __init__(self, root: Path, event_bus: EventBus) -> None:
        self.root = root.resolve()
        self.index_path = self.root / "index.html"
        self.event_bus = event_bus
        self._lock = threading.Lock()
        self._revision = self._read_current_revision()

    @property
    def revision(self) -> str | None:
        with self._lock:
            return self._revision

    def publish_if_changed(
        self,
        *,
        source: str,
        message: str = "",
        stability_delay: float = 0.0,
    ) -> dict[str, object]:
        """安定した新しい内容だけを配信し、呼び出し結果を返す。"""
        candidate = self._read_current_revision()
        with self._lock:
            known_revision = self._revision
        if candidate is None:
            return {
                "changed": False,
                "reason": "document_unavailable",
                "revision": known_revision,
            }
        if candidate == known_revision:
            return {
                "changed": False,
                "reason": "document_not_changed",
                "revision": candidate,
            }

        if stability_delay > 0:
            time.sleep(stability_delay)
            settled_candidate = self._read_current_revision()
            if settled_candidate != candidate:
                return {
                    "changed": False,
                    "reason": "document_not_stable",
                    "revision": known_revision,
                }

        with self._lock:
            if candidate == self._revision:
                return {
                    "changed": False,
                    "reason": "document_not_changed",
                    "revision": candidate,
                }
            self._revision = candidate
            data: dict[str, object] = {"source": source, "revision": candidate}
            if message:
                data["message"] = message
            self.event_bus.publish("document_updated", data)
        return {"changed": True, "reason": "document_changed", "revision": candidate}

    def _read_current_revision(self) -> str | None:
        """root 内の安定して読めた index.html の内容hashを返す。"""
        try:
            resolved = self.index_path.resolve(strict=True)
            resolved.relative_to(self.root)
            before = resolved.stat()
            if not resolved.is_file():
                return None
            content = resolved.read_bytes()
            after = resolved.stat()
        except (OSError, ValueError):
            return None
        if (
            before.st_ino != after.st_ino
            or before.st_size != after.st_size
            or before.st_mtime_ns != after.st_mtime_ns
            or len(content) != after.st_size
        ):
            return None
        return hashlib.sha256(content).hexdigest()


class ReviewPreviewHandler(SimpleHTTPRequestHandler):
    comments_route = "/annotations/comments.json"
    checklist_route = "/annotations/checklist-state.json"
    state_route_prefix = "/annotations/state/"
    events_route = "/events"
    _last_activity: float = 0.0
    _lock = threading.Lock()

    @classmethod
    def touch_activity(cls) -> None:
        with cls._lock:
            cls._last_activity = time.monotonic()

    @classmethod
    def seconds_since_last_activity(cls) -> float:
        with cls._lock:
            if cls._last_activity == 0.0:
                return 0.0
            return time.monotonic() - cls._last_activity

    def __init__(
        self,
        *args: object,
        root: Path,
        event_bus: EventBus,
        auth_token: str | None = None,
        document_revision_tracker: DocumentRevisionTracker | None = None,
        **kwargs: object,
    ) -> None:
        self.root = root.resolve()
        self.store = CommentStore(self.root)
        self.event_bus = event_bus
        self.auth_token = auth_token
        self.document_revision_tracker = document_revision_tracker or DocumentRevisionTracker(
            self.root,
            event_bus,
        )
        super().__init__(*args, directory=str(self.root), **kwargs)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def do_GET(self) -> None:
        if not self._authorize_request(allow_query_token=True):
            return
        self.touch_activity()
        path = self._path()
        if path == self.comments_route:
            try:
                self._send_json(self.store.read(self._document_id()))
            except CommentStoreError as exc:
                self._send_comment_error(exc)
            return
        if path == self.events_route:
            self._handle_sse()
            return
        super().do_GET()

    def do_HEAD(self) -> None:
        if not self._authorize_request(allow_query_token=True):
            return
        self.touch_activity()
        super().do_HEAD()

    def do_PUT(self) -> None:
        if not self._authorize_request():
            return
        self.touch_activity()
        if self._path() == self.checklist_route:
            self._handle_checklist_put()
            return
        if self._path().startswith(self.state_route_prefix):
            self._handle_state_put(self._path())
            return
        if self._path() != self.comments_route:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        try:
            payload = json.loads(self.rfile.read(_content_length(self)).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, CommentStoreError) as exc:
            self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return
        try:
            self.store.write(payload, expected_document_id=self._document_id())
        except CommentStoreError as exc:
            self._send_comment_error(exc)
            return
        source = self.headers.get("X-Comment-Source", "browser")
        self.event_bus.publish("comment_updated", {"source": source})
        self._send_json({"ok": True, "path": "annotations/comments.json"})

    def do_POST(self) -> None:
        if not self._authorize_request():
            return
        self.touch_activity()
        if self._path() != self.events_route:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        try:
            body = json.loads(self.rfile.read(_content_length(self)).decode("utf-8"))
        except (json.JSONDecodeError, CommentStoreError) as exc:
            self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return
        event_type = body.get("type", "custom")
        data = {k: v for k, v in body.items() if k != "type"}
        if event_type == "document_updated":
            message = data.get("message", "")
            result = self.document_revision_tracker.publish_if_changed(
                source=str(data.get("source", "agent")),
                message=message if isinstance(message, str) else "",
                stability_delay=0.2,
            )
            self._send_json({"ok": True, "event_type": event_type, **result})
            return
        self.event_bus.publish(event_type, data)
        self._send_json({"ok": True, "event_type": event_type})

    def do_OPTIONS(self) -> None:
        self._handle_unsupported_authenticated_method()

    def do_DELETE(self) -> None:
        self._handle_unsupported_authenticated_method()

    def do_PATCH(self) -> None:
        self._handle_unsupported_authenticated_method()

    def do_TRACE(self) -> None:
        self._handle_unsupported_authenticated_method()

    def do_CONNECT(self) -> None:
        self._handle_unsupported_authenticated_method()

    def _handle_unsupported_authenticated_method(self) -> None:
        if not self._authorize_request():
            return
        self.send_error(HTTPStatus.NOT_IMPLEMENTED)

    def _authorize_request(self, *, allow_query_token: bool = False) -> bool:
        if self.auth_token is None:
            return True

        from scripts.html_review_workbench.preview_server import (
            LAN_TOKEN_HEADER_NAME,
            LAN_TOKEN_QUERY_NAME,
        )

        parsed = urlparse(self.path)
        query_items = parse_qsl(parsed.query, keep_blank_values=True)
        query_tokens = [value for key, value in query_items if key == LAN_TOKEN_QUERY_NAME]
        if query_tokens:
            if allow_query_token and len(query_tokens) == 1 and self._token_matches(query_tokens[0]):
                clean_query = urlencode(
                    [(key, value) for key, value in query_items if key != LAN_TOKEN_QUERY_NAME]
                )
                clean_path = urlunparse(("", "", parsed.path, parsed.params, clean_query, parsed.fragment))
                self.send_response(HTTPStatus.SEE_OTHER)
                self.send_header("Location", clean_path or "/")
                self.send_header(
                    "Set-Cookie",
                    f"{LAN_TOKEN_QUERY_NAME}={self.auth_token}; Path=/; HttpOnly; SameSite=Strict",
                )
                self.send_header("Content-Length", "0")
                self.end_headers()
                return False
            self.send_response(HTTPStatus.NOT_FOUND)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return False

        header_token = self.headers.get(LAN_TOKEN_HEADER_NAME, "")
        if self._token_matches(header_token):
            return True

        cookie_token = ""
        raw_cookie = self.headers.get("Cookie", "")
        if raw_cookie:
            try:
                cookie = SimpleCookie()
                cookie.load(raw_cookie)
                morsel = cookie.get(LAN_TOKEN_QUERY_NAME)
                if morsel is not None:
                    cookie_token = morsel.value
            except CookieError:
                cookie_token = ""
        if self._token_matches(cookie_token):
            return True

        self.send_response(HTTPStatus.NOT_FOUND)
        self.send_header("Content-Length", "0")
        self.end_headers()
        return False

    def _token_matches(self, candidate: str) -> bool:
        return bool(candidate) and self.auth_token is not None and hmac.compare_digest(
            candidate,
            self.auth_token,
        )

    def send_head(self):  # type: ignore[no-untyped-def]
        """root外を指すsymlinkの静的配信を拒否する。"""
        target = Path(super().translate_path(self.path)).resolve()
        if target.is_dir():
            for index_name in ("index.html", "index.htm"):
                index_target = target / index_name
                if index_target.exists():
                    target = index_target.resolve()
                    break
        try:
            target.relative_to(self.root)
        except ValueError:
            self.send_response(HTTPStatus.NOT_FOUND)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        return super().send_head()

    def log_message(self, format: str, *args: object) -> None:
        """query tokenを含み得るアクセスログを通常出力へ残さない。"""
        return

    def _handle_checklist_put(self) -> None:
        """作業チェックリストの状態を保存する。

        読み出しは静的配信をそのまま使うため、ここでは書き込みだけを扱う。
        端末をまたいで同じ状態を見せることが目的で、同時更新は後勝ちとする。
        """
        try:
            payload = json.loads(self.rfile.read(_content_length(self)).decode("utf-8"))
        except json.JSONDecodeError as exc:
            self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return
        if not isinstance(payload, dict) or not isinstance(payload.get("state"), dict):
            self._send_json(
                {"ok": False, "error": "checklist payload must contain a state object"},
                status=HTTPStatus.BAD_REQUEST,
            )
            return
        target = self.root / "annotations" / "checklist-state.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        self._send_json({"ok": True, "path": "annotations/checklist-state.json"})

    def _handle_state_put(self, path: str) -> None:
        """操作部品が触った結果を任意の名前で保存する。

        `PUT /annotations/state/<name>.json` を受け、`annotations/state/<name>.json` へ書く。
        名前は英数字とハイフン・アンダースコアだけに限り、path traversal を防ぐ。
        読み出しは静的配信をそのまま使うため、ここでは書き込みだけを扱う。
        端末をまたいで同じ状態を見せることが目的で、同時更新は後勝ちとする。
        """
        name = path[len(self.state_route_prefix) :]
        if not name.endswith(".json") or not STATE_NAME_RE.match(name[: -len(".json")]):
            self._send_json(
                {"ok": False, "error": "state name must match [A-Za-z0-9][A-Za-z0-9_-]{0,63}.json"},
                status=HTTPStatus.BAD_REQUEST,
            )
            return
        try:
            payload = json.loads(self.rfile.read(_content_length(self)).decode("utf-8"))
        except json.JSONDecodeError as exc:
            self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return
        if not isinstance(payload, dict) or not isinstance(payload.get("state"), dict):
            self._send_json(
                {"ok": False, "error": "state payload must contain a state object"},
                status=HTTPStatus.BAD_REQUEST,
            )
            return
        target = self.root / "annotations" / "state" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        self._send_json({"ok": True, "path": f"annotations/state/{name}"})

    def _handle_sse(self) -> None:
        last_id = _resolve_sse_cursor(self.headers.get("Last-Event-ID"), self.event_bus)
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()

        try:
            for event in self.event_bus.subscribe(last_event_id=last_id):
                self.wfile.write(format_sse(event))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    def _send_json(self, payload: dict[str, object], status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_comment_error(self, exc: CommentStoreError) -> None:
        error_code = exc.error_code
        status = (
            HTTPStatus.CONFLICT
            if error_code in {"comments_document_id_mismatch", "comments_document_id_unavailable"}
            else HTTPStatus.BAD_REQUEST
        )
        payload: dict[str, object] = {"ok": False, "error": str(exc)}
        if error_code:
            payload["error_code"] = error_code
        self._send_json(payload, status=status)

    def _document_id(self) -> str:
        return resolve_expected_document_id(self.root)

    def _path(self) -> str:
        return urlparse(self.path).path


def serve(
    root: Path,
    bind: str | tuple[str, ...],
    port: int,
    owner_pid: int | None = None,
    idle_timeout: float = DEFAULT_PREVIEW_IDLE_TIMEOUT_SECONDS,
    owner_grace: float = 300.0,
    auth_token_file: Path | None = None,
) -> None:
    from scripts.html_review_workbench.preview_server import PreviewConfigurationError, _validate_bind

    raw_binds = (bind,) if isinstance(bind, str) else bind
    binds: list[str] = []
    for candidate in raw_binds:
        validated = _validate_bind(candidate)
        if validated not in binds:
            binds.append(validated)
    if not binds:
        raise PreviewConfigurationError("preview server requires at least one bind address")
    root = root.resolve()
    if not root.is_dir():
        raise PreviewConfigurationError("preview root does not exist")
    try:
        auth_token = _read_auth_token(auth_token_file)
    except RuntimeError:
        _write_startup_signal({"ready": False, "error_code": "auth_failed"})
        _remove_auth_token_file(auth_token_file)
        raise
    handler_class = type(
        f"SessionReviewPreviewHandler_{id(root)}_{time.monotonic_ns()}",
        (ReviewPreviewHandler,),
        {"_last_activity": 0.0, "_lock": threading.Lock()},
    )
    event_bus = EventBus()
    document_revision_tracker = DocumentRevisionTracker(root, event_bus)
    handler = partial(
        handler_class,
        root=root,
        event_bus=event_bus,
        auth_token=auth_token,
        document_revision_tracker=document_revision_tracker,
    )
    servers: list[ThreadingHTTPServer] = []
    try:
        actual_port = port
        for index, listen_address in enumerate(binds):
            listen_port = actual_port if index else port
            server = ThreadingHTTPServer((listen_address, listen_port), handler)
            server.daemon_threads = True
            servers.append(server)
            if index == 0:
                actual_port = int(server.server_address[1])
    except OSError as exc:
        for opened_server in servers:
            opened_server.server_close()
        error_code = (
            "bind_not_permitted"
            if isinstance(exc, PermissionError)
            or exc.errno in {errno.EACCES, errno.EPERM}
            else "bind_failed"
        )
        _write_startup_signal({"ready": False, "error_code": error_code})
        _remove_auth_token_file(auth_token_file)
        raise
    group = _PreviewServerGroup(servers)
    previous_signal_handlers: dict[int, object] = {}
    if threading.current_thread() is threading.main_thread():
        for signal_number in (signal.SIGTERM, signal.SIGINT):
            previous_signal_handlers[signal_number] = signal.getsignal(signal_number)
            signal.signal(signal_number, lambda *_args: group.shutdown(wait=False))
    try:
        for server in servers:
            server.event_bus = event_bus
        _write_startup_signal({"ready": True, "port": actual_port})
        if idle_timeout > 0:
            handler_class.touch_activity()
            _start_idle_watchdog(group, handler_class, idle_timeout)
        if owner_pid and owner_pid > 1:
            _start_owner_watchdog(
                group,
                owner_pid,
                handler_class,
                grace_seconds=owner_grace,
                idle_timeout=idle_timeout,
            )
        _start_comments_file_watcher(root, event_bus)
        _start_document_file_watcher(document_revision_tracker)
        for index, server in enumerate(servers[1:], start=1):
            threading.Thread(
                target=server.serve_forever,
                name=f"preview-listener-{index}",
                daemon=True,
            ).start()
        servers[0].serve_forever()
    finally:
        group.shutdown()
        group.server_close()
        _remove_auth_token_file(auth_token_file)
        for signal_number, previous_handler in previous_signal_handlers.items():
            signal.signal(signal_number, previous_handler)


class _PreviewServerGroup:
    """複数listenerを単一sessionとして停止する。"""

    def __init__(self, servers: list[ThreadingHTTPServer]) -> None:
        self.servers = servers
        self._shutdown_started = False
        self._shutdown_threads: list[threading.Thread] = []
        self._lock = threading.Lock()

    def shutdown(self, *, wait: bool = True) -> None:
        start_threads = False
        with self._lock:
            if not self._shutdown_started:
                self._shutdown_started = True
                self._shutdown_threads = [
                    threading.Thread(target=server.shutdown, daemon=True)
                    for server in self.servers
                ]
                start_threads = True
            threads = tuple(self._shutdown_threads)
        if start_threads:
            for thread in threads:
                thread.start()
        if wait:
            for thread in threads:
                if thread is not threading.current_thread():
                    thread.join(timeout=5)

    def server_close(self) -> None:
        for server in self.servers:
            server.server_close()


def _read_auth_token(path: Path | None) -> str | None:
    if path is None:
        return None
    try:
        if path.stat().st_mode & 0o777 != 0o600:
            raise OSError("preview auth token file permissions are invalid")
        token = path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError) as exc:
        raise RuntimeError("preview authentication could not be initialized") from exc
    if not token:
        raise RuntimeError("preview authentication could not be initialized")
    return token


def _remove_auth_token_file(path: Path | None) -> None:
    if path is None:
        return
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def _write_startup_signal(payload: dict[str, object]) -> None:
    """親プロセスへ秘密情報を含まない起動状態だけを通知する。"""
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _content_length(handler: SimpleHTTPRequestHandler) -> int:
    header = handler.headers.get("Content-Length")
    try:
        length = int(header or "0")
    except ValueError as exc:
        raise CommentStoreError("Content-Length must be an integer") from exc
    if length <= 0:
        raise CommentStoreError("request body is required")
    return length


def _resolve_sse_cursor(raw_last_event_id: str | None, event_bus: EventBus) -> int:
    """新規接続では過去を流さず、明示された再接続cursorだけを尊重する。"""
    if raw_last_event_id is None:
        return event_bus.last_id
    try:
        return max(0, int(raw_last_event_id))
    except ValueError:
        return event_bus.last_id


def _start_owner_watchdog(
    server: ThreadingHTTPServer,
    owner_pid: int,
    handler_class: type[ReviewPreviewHandler],
    grace_seconds: float = 300.0,
    idle_timeout: float = DEFAULT_PREVIEW_IDLE_TIMEOUT_SECONDS,
    interval_seconds: float = 2.0,
) -> None:
    def watch() -> None:
        while True:
            if not pid_is_alive(owner_pid):
                if idle_timeout > 0 and grace_seconds > 0:
                    time.sleep(grace_seconds)
                    return
                _run_grace_period(server, handler_class, grace_seconds, interval_seconds)
                return
            time.sleep(interval_seconds)

    thread = threading.Thread(target=watch, name="preview-owner-watchdog", daemon=True)
    thread.start()


def _run_grace_period(
    server: ThreadingHTTPServer,
    handler_class: type[ReviewPreviewHandler],
    grace_seconds: float,
    check_interval: float,
) -> None:
    if grace_seconds <= 0:
        server.shutdown()
        return

    grace_start = time.monotonic()
    effective_interval = min(check_interval, max(grace_seconds / 2, 0.1))
    while True:
        time.sleep(effective_interval)
        elapsed = time.monotonic() - grace_start
        idle = handler_class.seconds_since_last_activity()
        if handler_class._last_activity > 0 and idle >= grace_seconds:
            server.shutdown()
            return
        if handler_class._last_activity == 0.0 and elapsed >= grace_seconds:
            server.shutdown()
            return


def _start_idle_watchdog(
    server: ThreadingHTTPServer,
    handler_class: type[ReviewPreviewHandler],
    timeout: float,
    check_interval: float = 30.0,
) -> None:
    effective_interval = min(check_interval, max(timeout / 2, 0.1))

    def watch() -> None:
        while True:
            time.sleep(effective_interval)
            idle = handler_class.seconds_since_last_activity()
            if handler_class._last_activity > 0 and idle >= timeout:
                server.shutdown()
                return

    thread = threading.Thread(target=watch, name="preview-idle-watchdog", daemon=True)
    thread.start()


def _start_comments_file_watcher(
    root: Path,
    event_bus: EventBus,
    interval: float = 2.0,
) -> None:
    comments_path = root / "annotations" / "comments.json"

    def watch() -> None:
        last_mtime = 0.0
        try:
            last_mtime = comments_path.stat().st_mtime
        except OSError:
            pass
        while True:
            time.sleep(interval)
            try:
                current_mtime = comments_path.stat().st_mtime
            except OSError:
                continue
            if current_mtime != last_mtime:
                last_mtime = current_mtime
                event_bus.publish("comment_updated", {"source": "file_watcher"})

    thread = threading.Thread(target=watch, name="comments-file-watcher", daemon=True)
    thread.start()


def _start_document_file_watcher(
    tracker: DocumentRevisionTracker,
    interval: float = 2.0,
    stability_delay: float = 0.2,
) -> None:
    """index.html の安定した実内容変更を自動検知する。"""

    def watch() -> None:
        while True:
            time.sleep(interval)
            tracker.publish_if_changed(
                source="file_watcher",
                stability_delay=stability_delay,
            )

    thread = threading.Thread(target=watch, name="document-file-watcher", daemon=True)
    thread.start()
