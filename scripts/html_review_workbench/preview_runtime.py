"""Runtime HTTP serving primitives for preview sessions."""

from __future__ import annotations

import errno
import hashlib
import ipaddress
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
from urllib.parse import urlparse

from scripts.html_review_workbench.comment_store import (
    CommentStore,
    CommentStoreError,
    resolve_expected_document_id,
)
from scripts.html_review_workbench.common import pid_is_alive
from scripts.html_review_workbench.event_bus import EventBus, format_sse
from scripts.html_review_workbench.image_review import (
    ImageReviewError,
    create_image_review_from_registered_asset,
    open_image_review_copy,
    resolve_image_review_copy,
)
from scripts.html_review_workbench.ocr import OcrError, run_ocr
from scripts.html_review_workbench.preview_settings import PreviewConfigurationError, load_preview_settings
from scripts.html_review_workbench.access_registry import (
    AccessRegistry,
    AccessRegistryCapacityError,
    AccessRegistryError,
    DEVICE_COOKIE_NAME,
    REQUEST_ID_RE,
)

DEFAULT_PREVIEW_IDLE_TIMEOUT_SECONDS = 24 * 60 * 60
MAX_JSON_BODY_BYTES = 1024 * 1024
MAX_ACCESS_REQUEST_BODY_BYTES = 1024
ACCESS_REQUEST_RATE_WINDOW_SECONDS = 60.0
ACCESS_REQUEST_RATE_LIMIT = 10
# 認証済みpreviewにも同一origin境界を適用する。inlineはRHWのレビュー操作部品
# に必要だが、外部への接続・送信・埋め込みは許可しない。
PREVIEW_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "connect-src 'self'; "
    "form-action 'self'; "
    "object-src 'none'; "
    "base-uri 'none'; "
    "frame-src 'none'"
)


STATE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class RequestBodyTooLargeError(CommentStoreError):
    """JSON HTTP body exceeds the default bounded request size."""

    def __init__(self) -> None:
        super().__init__("request body is too large", error_code="request_body_too_large")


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
    image_review_route = "/annotations/image-reviews"
    ocr_route = "/annotations/ocr"
    _last_activity: float = 0.0
    _lock = threading.Lock()
    _access_rate_lock = threading.Lock()
    _access_rate_buckets: dict[str, tuple[float, int]] = {}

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
        session_id: str | None = None,
        access_registry: AccessRegistry | None = None,
        document_revision_tracker: DocumentRevisionTracker | None = None,
        disable_image_editor_launch: bool = False,
        **kwargs: object,
    ) -> None:
        self.root = root.resolve()
        self.store = CommentStore(self.root)
        self.event_bus = event_bus
        self.session_id = session_id
        self.access_registry = access_registry
        self.disable_image_editor_launch = disable_image_editor_launch
        self.document_revision_tracker = document_revision_tracker or DocumentRevisionTracker(
            self.root,
            event_bus,
        )
        super().__init__(*args, directory=str(self.root), **kwargs)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", PREVIEW_CSP)
        super().end_headers()

    def send_error(
        self,
        code: int,
        message: str | None = None,
        explain: str | None = None,
    ) -> None:
        """未認証LANの未知methodも501本文へ進めずaccess gateへ送る。"""
        if code == HTTPStatus.NOT_IMPLEMENTED and self.session_id:
            if not self._authorize_request():
                return
        super().send_error(code, message, explain)

    def do_GET(self) -> None:
        path = self._path()
        if self.session_id and path == "/__access/status":
            self._handle_access_status()
            return
        if self.session_id and path.startswith("/__access/status/"):
            self._handle_access_status()
            return
        if not self._authorize_request():
            return
        self.touch_activity()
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
        if not self._authorize_request():
            return
        self.touch_activity()
        super().do_HEAD()

    def do_PUT(self) -> None:
        if not self._authorize_request():
            return
        self.touch_activity()
        path = self._path()
        if path in {self.checklist_route, self.comments_route} or path.startswith(self.state_route_prefix):
            if not self._require_json_same_origin():
                return
        if path == self.checklist_route:
            self._handle_checklist_put()
            return
        if path.startswith(self.state_route_prefix):
            self._handle_state_put(path)
            return
        if path != self.comments_route:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        try:
            payload = json.loads(self.rfile.read(_content_length(self)).decode("utf-8"))
        except RequestBodyTooLargeError:
            self._send_json({"ok": False, "error": "request body is too large"}, status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return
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
        path = self._path()
        if self.session_id and path == "/__access/request":
            self._handle_access_request()
            return
        if not self._authorize_request():
            return
        self.touch_activity()
        if path == self.image_review_route:
            if not self._require_json_same_origin():
                return
            self._handle_image_review_post()
            return
        if path == self.ocr_route:
            if not self._require_json_same_origin():
                return
            self._handle_ocr_post()
            return
        if path != self.events_route:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        if not self._require_json_same_origin():
            return
        try:
            body = json.loads(self.rfile.read(_content_length(self)).decode("utf-8"))
        except RequestBodyTooLargeError:
            self._send_json({"ok": False, "error": "request body is too large"}, status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return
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

    def _handle_image_review_post(self) -> None:
        """画像コピー&レビュー要求を処理する。"""
        try:
            body = json.loads(self.rfile.read(_content_length(self)).decode("utf-8"))
        except RequestBodyTooLargeError:
            self._send_json({"ok": False, "error": "request body is too large"}, status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return
        except (UnicodeDecodeError, json.JSONDecodeError, CommentStoreError) as exc:
            self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return
        if not isinstance(body, dict):
            self._send_json({"ok": False, "error": "image review payload must be an object"}, status=HTTPStatus.BAD_REQUEST)
            return
        image_id = body.get("image_id")
        action = body.get("action", "create")
        if not isinstance(image_id, str) or action not in {"create", "open"}:
            self._send_json(
                {"ok": False, "error": "image_id and a valid action are required"},
                status=HTTPStatus.BAD_REQUEST,
            )
            return
        try:
            # 設定はコピー前に検証する。共有判定は実際の待受socketとLAN sessionを使い、
            # Host/Origin等のクライアントが指定できるheaderには依存しない。
            settings = load_preview_settings()
            editor_app = settings.image_editor_app
            shared_viewer = bool(self.session_id) or not ipaddress.ip_address(
                self.server.server_address[0]
            ).is_loopback
            launch_warning = ""
            if self.disable_image_editor_launch:
                launch_warning = "画像編集ソフトの起動は明示的に無効化されています。レビューコピーは保持されています。"
            elif shared_viewer and not settings.allow_shared_viewer_execution:
                launch_warning = "共有閲覧からの画像編集ソフトの起動は設定で許可されていません。レビューコピーは保持されています。"
            launch_editor = not launch_warning
            if action == "open":
                relative_path = body.get("copy_path")
                if not isinstance(relative_path, str) or not relative_path:
                    raise ImageReviewError("copy_path is required", error_code="image_review_invalid_path")
                copy_path = resolve_image_review_copy(
                    self.root,
                    relative_path,
                    expected_image_id=image_id,
                )
                result = open_image_review_copy(
                    self.root,
                    image_id=image_id,
                    relative_path=relative_path,
                    extension=copy_path.suffix.lstrip("."),
                    editor_app=editor_app,
                    launch_editor=launch_editor,
                )
            else:
                result = create_image_review_from_registered_asset(
                    self.root,
                    image_id=image_id,
                    editor_app=editor_app,
                    launch_editor=launch_editor,
                )
        except (ImageReviewError, PreviewConfigurationError) as exc:
            self._send_json(
                {"ok": False, "error": str(exc), "error_code": exc.error_code},
                status=HTTPStatus.BAD_REQUEST,
            )
            return
        payload = {"ok": True, **result.to_payload()}
        if launch_warning:
            payload["warning"] = launch_warning
        self._send_json(payload)

    def _handle_ocr_post(self) -> None:
        """画像OCR要求を処理する。"""
        try:
            body = json.loads(self.rfile.read(_content_length(self)).decode("utf-8"))
        except RequestBodyTooLargeError:
            self._send_json({"ok": False, "error": "request body is too large"}, status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return
        except (UnicodeDecodeError, json.JSONDecodeError, CommentStoreError) as exc:
            self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return
        if not isinstance(body, dict):
            self._send_json({"ok": False, "error": "OCR payload must be an object"}, status=HTTPStatus.BAD_REQUEST)
            return
        image_id = body.get("image_id")
        relative_path = body.get("relative_path")
        if not isinstance(image_id, str) or not isinstance(relative_path, str) or not relative_path:
            self._send_json(
                {"ok": False, "error": "image_id and relative_path are required"},
                status=HTTPStatus.BAD_REQUEST,
            )
            return
        try:
            copy_path = resolve_image_review_copy(
                self.root,
                relative_path,
                expected_image_id=image_id,
            )
        except ImageReviewError as exc:
            self._send_json(
                {"ok": False, "error": str(exc), "error_code": exc.error_code},
                status=HTTPStatus.BAD_REQUEST,
            )
            return
        try:
            settings = load_preview_settings()
            api_key = _resolve_ocr_api_key(settings.secret_broker_profile)
            if not api_key:
                self._send_json(
                    {"ok": False, "error": "Gemini API key is unavailable", "error_code": "ocr_api_key_unavailable"},
                    status=HTTPStatus.FORBIDDEN,
                )
                return
            result = run_ocr(copy_path, api_key=api_key, model=settings.gemini_model)
        except OcrError as exc:
            self._send_json(
                {"ok": False, "error": str(exc), "error_code": exc.error_code},
                status=HTTPStatus.BAD_REQUEST,
            )
            return
        self._send_json({"ok": True, **result.to_payload()})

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

    def _handle_access_request(self) -> None:
        """ブラウザ生成proofを受け、hash化後に申請状態だけを返す。"""
        if self.access_registry is None or self.session_id is None:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        if not self._require_json_same_origin():
            return
        client_address = getattr(self, "client_address", ())
        source = str(client_address[0]) if client_address else "unknown"
        if not type(self)._access_request_allowed(source):
            self._send_json(
                {"ok": False, "error": "access request rate limit exceeded"},
                status=HTTPStatus.TOO_MANY_REQUESTS,
            )
            return
        try:
            length = _content_length(self, maximum=MAX_ACCESS_REQUEST_BODY_BYTES)
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(body, dict):
                raise ValueError("request payload is invalid")
            device_credential = body.get("device_credential")
            session_credential = body.get("session_credential")
            if not isinstance(device_credential, str) or not isinstance(session_credential, str):
                raise ValueError("request payload is invalid")
            item, state = self.access_registry.create_request(
                session_id=self.session_id,
                device_credential=device_credential,
                session_credential=session_credential,
            )
        except RequestBodyTooLargeError:
            self._send_json(
                {"ok": False, "error": "access request body is too large"},
                status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
            )
            return
        except AccessRegistryCapacityError:
            self._send_json(
                {"ok": False, "error": "access request capacity is full"},
                status=HTTPStatus.TOO_MANY_REQUESTS,
            )
            return
        except (AccessRegistryError, ValueError, UnicodeDecodeError, json.JSONDecodeError, CommentStoreError):
            # proof本文や入力値を例外・ログ・応答へ反映しない。
            self._send_json({"ok": False, "error": "access request is invalid"}, status=HTTPStatus.BAD_REQUEST)
            return
        self._send_json(
            {"ok": True, "request_id": item.request_id, "status": state},
            status=HTTPStatus.ACCEPTED,
        )

    @classmethod
    def _access_request_allowed(cls, source: str | None = None) -> bool:
        """送信元IPごとの短時間メモリ制限。永続化・ログ出力はしない。"""
        if source is None:
            source = "unknown"
        now = time.monotonic()
        with cls._access_rate_lock:
            for key, (started_at, _) in tuple(cls._access_rate_buckets.items()):
                if now - started_at >= ACCESS_REQUEST_RATE_WINDOW_SECONDS:
                    cls._access_rate_buckets.pop(key, None)
            started, count = cls._access_rate_buckets.get(source, (now, 0))
            if now - started >= ACCESS_REQUEST_RATE_WINDOW_SECONDS:
                started, count = now, 0
            if count >= ACCESS_REQUEST_RATE_LIMIT:
                cls._access_rate_buckets[source] = (started, count)
                return False
            cls._access_rate_buckets[source] = (started, count + 1)
            return True

    def _handle_access_status(self) -> None:
        if self.access_registry is None:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        request_id = self._path().removeprefix("/__access/status/")
        if request_id == "/__access/status":
            self._send_json(
                {"ok": False, "error": "access request id is invalid"},
                status=HTTPStatus.BAD_REQUEST,
            )
            return
        if REQUEST_ID_RE.fullmatch(request_id) is None:
            self._send_json(
                {"ok": False, "error": "access request id is invalid"},
                status=HTTPStatus.BAD_REQUEST,
            )
            return
        try:
            status = self.access_registry.status_for_request(request_id)
        except AccessRegistryError:
            status = "unknown"
        self._send_json({"ok": True, "request_id": request_id, "status": status})

    def _send_access_gate(self, *, head_only: bool = False) -> None:
        """未認証LANアクセスへ秘密情報を含まない最小HTMLを返す。"""
        session_id = self.session_id or ""
        settings = load_preview_settings()
        device_ttl_seconds = settings.trusted_browser_ttl_days * 24 * 60 * 60
        body = f"""<!doctype html>
<html lang="ja"><meta charset="utf-8"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'">
<title>アクセス権なし</title><style>body{{font:16px sans-serif;margin:2rem}}button{{padding:.6rem 1rem}}</style>
<main><h1>アクセス権なし</h1><p id="status">この端末はまだ承認されていません。</p>
<button id="request" type="button">アクセスを申請</button></main>
<script>
(() => {{
  const sid = {json.dumps(session_id)};
  const accessName = 'rhw_access_' + sid;
  const b64 = bytes => {{ let s=''; for (const b of bytes) s += String.fromCharCode(b); return btoa(s).replace(/\\+/g,'-').replace(/\\//g,'_').replace(/=+$/,''); }};
  const randomProof = () => {{ const bytes = new Uint8Array(32); crypto.getRandomValues(bytes); return b64(bytes); }};
  const read = name => document.cookie.split('; ').find(v => v.startsWith(name + '='))?.slice(name.length + 1) || '';
  const write = (name, value, maxAge) => document.cookie = name + '=' + value + (maxAge ? '; Max-Age=' + maxAge : '') + '; Path=/; SameSite=Strict';
  const status = document.getElementById('status');
  const button = document.getElementById('request');
  async function requestAccess(auto) {{
    let device = read('rhw_device_v1');
    if (!device && auto) return;
    if (!device) {{ device = randomProof(); write('rhw_device_v1', device, {device_ttl_seconds}); }}
    let session = read(accessName);
    if (!session) {{ session = randomProof(); write(accessName, session, ''); }}
    button.disabled = true; status.textContent = 'アクセス申請を送信しています。';
    try {{
      const response = await fetch('/__access/request', {{ method: 'POST', credentials: 'omit', headers: {{'Content-Type':'application/json'}}, body: JSON.stringify({{device_credential:device, session_credential:session}}) }});
      const result = await response.json();
      if (!result.ok) throw new Error('request failed');
      if (result.status === 'approved') {{ location.reload(); return; }}
      status.textContent = '申請を受け付けました。Humanの承認を待っています。';
      const timer = setInterval(async () => {{
        const current = await fetch('/__access/status/' + encodeURIComponent(result.request_id), {{cache:'no-store'}}).then(r => r.json());
        if (current.status === 'approved') {{ clearInterval(timer); location.reload(); }}
        if (['rejected','expired','revoked'].includes(current.status)) {{ clearInterval(timer); button.disabled = false; status.textContent = '申請は承認されませんでした。'; }}
      }}, 3000);
    }} catch (_) {{ button.disabled = false; status.textContent = '申請に失敗しました。もう一度お試しください。'; }}
  }}
  button.addEventListener('click', () => requestAccess(false));
  if (read('rhw_device_v1')) requestAccess(true);
}})();
</script>""".encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if not head_only:
            self.wfile.write(body)

    def _authorize_request(self) -> bool:
        # LAN sessionはブラウザが保持する端末cookieとsession cookieだけを
        # 台帳で照合する。資格情報本文は応答・ログ・永続領域へ戻さない。
        if self.session_id:
            if self.access_registry is not None and self._authorize_access_cookies():
                return True
            self._send_access_gate(head_only=self.command == "HEAD")
            return False
        return True

    def _authorize_access_cookies(self) -> bool:
        if self.access_registry is None or self.session_id is None:
            return False
        device_credential = self._cookie_value(DEVICE_COOKIE_NAME)
        session_credential = self._cookie_value(f"rhw_access_{self.session_id}")
        if not device_credential or not session_credential:
            return False
        return self.access_registry.authorize(
            session_id=self.session_id,
            device_credential=device_credential,
            session_credential=session_credential,
        )

    def _cookie_value(self, name: str) -> str:
        raw_cookie = self.headers.get("Cookie", "")
        if not raw_cookie:
            return ""
        try:
            cookie = SimpleCookie()
            cookie.load(raw_cookie)
            morsel = cookie.get(name)
            return morsel.value if morsel is not None else ""
        except CookieError:
            return ""

    def _require_json_same_origin(self) -> bool:
        """状態変更JSONをsame-origin browser requestに限定する。

        LAN sessionではOriginとFetch Metadataを必須にする。local/tailscaleの
        agent CLI通知はOriginを送らない既存契約を維持するが、Originがある場合は
        同じHostかつsame-originであることを検証する。
        """
        content_type = self.headers.get("Content-Type", "")
        if content_type.split(";", 1)[0].strip().lower() != "application/json":
            self._send_json(
                {"ok": False, "error": "application/json content type is required"},
                status=HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
            )
            return False

        origin = self.headers.get("Origin")
        fetch_site = self.headers.get("Sec-Fetch-Site")
        if self.session_id and (not origin or fetch_site != "same-origin"):
            self._send_json(
                {"ok": False, "error": "same-origin browser request is required"},
                status=HTTPStatus.FORBIDDEN,
            )
            return False
        if fetch_site and fetch_site != "same-origin":
            self._send_json(
                {"ok": False, "error": "same-origin browser request is required"},
                status=HTTPStatus.FORBIDDEN,
            )
            return False
        if origin:
            expected_host = self.headers.get("Host", "")
            parsed = urlparse(origin)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or not expected_host
                or parsed.netloc.casefold() != expected_host.casefold()
            ):
                self._send_json(
                    {"ok": False, "error": "same-origin browser request is required"},
                    status=HTTPStatus.FORBIDDEN,
                )
                return False
        return True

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
        """request headerやURLを通常出力へ残さない。"""
        return

    def _handle_checklist_put(self) -> None:
        """作業チェックリストの状態を保存する。

        読み出しは静的配信をそのまま使うため、ここでは書き込みだけを扱う。
        端末をまたいで同じ状態を見せることが目的で、同時更新は後勝ちとする。
        """
        try:
            payload = json.loads(self.rfile.read(_content_length(self)).decode("utf-8"))
        except RequestBodyTooLargeError:
            self._send_json({"ok": False, "error": "request body is too large"}, status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return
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
        except RequestBodyTooLargeError:
            self._send_json({"ok": False, "error": "request body is too large"}, status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return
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
    session_id: str | None = None,
    disable_image_editor_launch: bool = False,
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
    if session_id is not None and REQUEST_ID_RE.fullmatch(session_id) is None:
        raise PreviewConfigurationError("preview session identifier is invalid")
    access_registry = None
    if session_id:
        settings = load_preview_settings()
        access_registry = AccessRegistry(
            trusted_ttl_days=settings.trusted_browser_ttl_days,
            access_request_ttl_minutes=settings.access_request_ttl_minutes,
        )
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
        session_id=session_id,
        access_registry=access_registry,
        document_revision_tracker=document_revision_tracker,
        disable_image_editor_launch=disable_image_editor_launch,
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


def _write_startup_signal(payload: dict[str, object]) -> None:
    """親プロセスへ秘密情報を含まない起動状態だけを通知する。"""
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _content_length(
    handler: SimpleHTTPRequestHandler,
    *,
    maximum: int = MAX_JSON_BODY_BYTES,
) -> int:
    header = handler.headers.get("Content-Length")
    try:
        length = int(header or "0")
    except ValueError as exc:
        raise CommentStoreError("Content-Length must be an integer") from exc
    if length <= 0:
        raise CommentStoreError("request body is required")
    if length > maximum:
        raise RequestBodyTooLargeError()
    return length


def _resolve_ocr_api_key(secret_broker_profile: str) -> str | None:
    """Secret Broker が注入した一時ファイルから Gemini APIキーを読む。

    Secret Broker プロファイルが未承認・設定不正の場合は fail-closed で None を返す。
    """
    from scripts.html_review_workbench.ocr import resolve_gemini_api_key

    if not secret_broker_profile:
        return None
    return resolve_gemini_api_key(profile_id=secret_broker_profile)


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
