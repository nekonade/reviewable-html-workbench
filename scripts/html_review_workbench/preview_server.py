"""Session-scoped preview server for generated HTML bundles."""

from __future__ import annotations

import json
import argparse
import os
import re
import socket
import subprocess
import sys
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Literal

from scripts.html_review_workbench.common import now_iso, pid_is_alive, write_json
from scripts.html_review_workbench.preview_host_resolve import (
    detect_lan_ipv4s,
    detect_tailscale_ipv4,
    is_rfc1918_lan_ipv4,
)
from scripts.html_review_workbench.preview_settings import (
    PreviewConfigurationError,
    resolve_preview_mode,
)
from scripts.html_review_workbench.preview_runtime import (
    DocumentRevisionTracker,
    ReviewPreviewHandler,
    _content_length,
    _run_grace_period,
    _start_comments_file_watcher,
    _start_document_file_watcher,
    _start_idle_watchdog,
    _start_owner_watchdog,
    serve,
)


PreviewMode = Literal["auto", "tailscale", "local", "lan"]
ResolvedMode = Literal["tailscale", "local", "lan"]
DEFAULT_PREVIEW_IDLE_TIMEOUT_SECONDS = 24 * 60 * 60
SESSION_ID_RE = re.compile(r"^[0-9a-f]{32}$")
_BROKER_FD_ENV_NAMES = (
    "SECRET_BROKER_ATTESTATION_FD",
    "SECRET_BROKER_API_KEY_FD",
    "SECRET_BROKER_ATTESTATION_KEY_FD",
    # サーバー孫プロセスからBroker実体を検証するための固定entrypoint FD。
    "SECRET_BROKER_ENTRYPOINT_FD",
)


@dataclass(frozen=True)
class PreviewSession:
    schema_version: str
    session_id: str
    root: str
    bind: str
    port: int
    url: str
    pid: int
    owner_pid: int | None
    created_at: str
    mode: ResolvedMode
    status: str
    owner_session: str
    manifest: str
    stop_command: str
    idle_timeout: float
    binds: tuple[str, ...]
    share_urls: tuple[str, ...]
    process: subprocess.Popen[bytes] | None

    def to_payload(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "schema_version": self.schema_version,
            "session_id": self.session_id,
            "root": self.root,
            "bind": self.bind,
            "port": self.port,
            "url": self.url,
            "pid": self.pid,
            "owner_pid": self.owner_pid,
            "created_at": self.created_at,
            "mode": self.mode,
            "status": self.status,
            "owner_session": self.owner_session,
            "manifest": self.manifest,
            "stop_command": self.stop_command,
            "idle_timeout": self.idle_timeout,
        }
        if self.mode == "lan":
            payload["binds"] = list(self.binds)
            payload["share_urls"] = list(self.share_urls)
        return payload

    def manifest_payload(self) -> dict[str, object]:
        payload = self.to_payload()
        payload.pop("manifest")
        payload.pop("stop_command")
        if self.mode == "lan":
            payload["share_urls"] = list(self.share_urls)
        return payload


def _wait_for_ready_signal(
    process: subprocess.Popen[bytes], timeout: float = 5.0
) -> int:
    """サーバーの ready シグナルを読み、実ポートを返す。

    子プロセスの stdout から ready 行（ポート情報の JSON）を timeout 付きで読む。
    パイプに対する ``select()`` は POSIX 専用で Windows では ``OSError``
    (WinError 10038) になるため、クロスプラットフォームなブロッキング
    ``readline()`` をワーカースレッドで実行し、``join(timeout)`` で待機する。
    """
    result: dict[str, object] = {}

    def _read_ready_line() -> None:
        try:
            result["line"] = process.stdout.readline()
        except Exception as exc:  # pragma: no cover - defensive
            result["error"] = exc

    reader = threading.Thread(target=_read_ready_line, daemon=True)
    reader.start()
    reader.join(timeout)
    try:
        if reader.is_alive():
            raise PreviewConfigurationError(
                "preview server did not become ready within timeout"
            )
        if "error" in result:
            raise PreviewConfigurationError(
                "preview server failed before becoming ready"
            ) from result["error"]  # type: ignore[misc]
        line = result.get("line") or b""
        if not line:
            raise PreviewConfigurationError(
                "preview server exited before becoming ready"
            )
        try:
            signal = json.loads(line)
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError):
            raise PreviewConfigurationError(
                "preview server returned an invalid readiness signal"
            ) from None
        if not isinstance(signal, dict):
            raise PreviewConfigurationError(
                "preview server returned an invalid readiness signal"
            )
        keys = set(signal)
        if keys == {"ready", "error_code"} and signal.get("ready") is False:
            error_code = signal.get("error_code")
            messages = {
                "bind_not_permitted": (
                    "preview server failed before becoming ready: bind_not_permitted"
                ),
                "bind_failed": "preview server failed before becoming ready: bind_failed",
                "auth_failed": "preview server failed before becoming ready: auth_failed",
            }
            if isinstance(error_code, str) and error_code in messages:
                raise PreviewConfigurationError(
                    messages[error_code],
                    error_code=error_code,
                )
            raise PreviewConfigurationError(
                "preview server returned an invalid readiness signal"
            )
        is_legacy_success = keys == {"port"}
        is_current_success = keys == {"ready", "port"} and signal.get("ready") is True
        if not is_legacy_success and not is_current_success:
            raise PreviewConfigurationError(
                "preview server returned an invalid readiness signal"
            )
        port = signal["port"]
        if (
            isinstance(port, bool)
            or not isinstance(port, int)
            or not 1 <= port <= 65535
        ):
            raise PreviewConfigurationError(
                "preview server returned an invalid readiness signal"
            )
        return port
    finally:
        # Only close stdout once the reader thread has finished. Closing a
        # BufferedReader while another thread is blocked inside readline()
        # deadlocks on the buffer lock. On timeout the caller terminates the
        # process, which releases the pipe and lets the daemon thread exit.
        if not reader.is_alive() and process.stdout:
            process.stdout.close()


def _broker_inherited_fds(environ: dict[str, str] | None = None) -> tuple[int, ...]:
    """Broker childのcapability/API key/entrypoint FDを次のserver childへ渡す。"""
    values = os.environ if environ is None else environ
    if "SECRET_BROKER_ATTESTATION_SECRET_FD" in values:
        raise PreviewConfigurationError("Legacy Broker attestation secret FD is rejected")
    descriptors: set[int] = set()
    for name in _BROKER_FD_ENV_NAMES:
        raw = values.get(name)
        if raw is None:
            continue
        if not raw.isdecimal():
            raise PreviewConfigurationError("Broker capability FD is invalid")
        descriptor = int(raw, 10)
        if descriptor < 3:
            raise PreviewConfigurationError("Broker capability FD is invalid")
        try:
            os.fstat(descriptor)
        except OSError as exc:
            raise PreviewConfigurationError("Broker capability FD is unavailable") from exc
        descriptors.add(descriptor)
    return tuple(sorted(descriptors))


def _preview_child_env(
    environ: dict[str, str] | None = None,
    *,
    extra: dict[str, str] | None = None,
) -> dict[str, str]:
    """server childへ必要な実行環境だけを渡し、手動secret envを捨てる。"""
    values = os.environ if environ is None else environ
    blocked = {
        "GEMINI_API_KEY",
        "KPX_MASTER_PASSWORD",
        "KPX_KEY_FILE",
        "SECRET_BROKER_KDBX_PATH",
    }
    child = {
        key: value
        for key, value in values.items()
        if key not in blocked
        and (not key.startswith("SECRET_") or key.startswith("SECRET_BROKER_"))
    }
    if extra:
        child.update(extra)
    return child


def start_preview(
    root: Path,
    mode: PreviewMode | None = None,
    owner_session: str | None = None,
    owner_pid: int | None = None,
    idle_timeout: float = DEFAULT_PREVIEW_IDLE_TIMEOUT_SECONDS,
    owner_grace: float = 300.0,
    port: int = 0,
    disable_image_editor_launch: bool = False,
) -> PreviewSession:
    """preview server を起動する。

    port に 0 を渡すと OS が空き port を割り当てる。URL を起動ごとに変えたくない
    場合 (ブラウザ側の保存領域は origin 単位のため) は明示的な port を渡す。
    """
    mode = resolve_preview_mode(mode)
    root = root.resolve()
    if not root.is_dir():
        raise PreviewConfigurationError("preview root does not exist")

    binds, resolved_mode = resolve_binds(mode)
    bind = binds[0]
    session_id = uuid.uuid4().hex
    owner_session = owner_session or current_owner_session() or "unknown"
    created_at = now_iso()

    command = [
        sys.executable,
        "-m",
        "scripts.html_review_workbench.preview_server",
        "--serve",
        str(port),
        "--owner-session",
        owner_session,
        "--idle-timeout",
        str(idle_timeout),
        "--owner-grace",
        str(owner_grace),
    ]
    for listen_address in binds:
        command.extend(["--bind", listen_address])
    if resolved_mode == "lan":
        # 子プロセスへ渡すのは非秘密のsession idだけに限定する。
        command.extend(["--session-id", session_id])
    if owner_pid:
        command.extend(["--owner-pid", str(owner_pid)])
    if disable_image_editor_launch:
        command.append("--disable-image-editor-launch")
    command.append(str(root))
    inherited_fds = _broker_inherited_fds()

    try:
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            close_fds=True,
            pass_fds=inherited_fds,
            env=_preview_child_env(),
        )
    except OSError as exc:
        raise PreviewConfigurationError(
            "preview server failed before becoming ready"
        ) from exc
    try:
        port = _wait_for_ready_signal(process)
    except Exception:
        _terminate_preview_process(process)
        raise
    base_urls = tuple(f"http://{listen_address}:{port}/index.html" for listen_address in binds)
    share_urls = base_urls
    url = share_urls[0]
    manifest_path = root / "annotations" / f"preview-session-{session_id}.json"
    session = PreviewSession(
        schema_version="1.0",
        session_id=session_id,
        root=str(root),
        bind=bind,
        port=port,
        url=url,
        pid=process.pid,
        owner_pid=owner_pid,
        created_at=created_at,
        mode=resolved_mode,
        status="running",
        owner_session=owner_session,
        manifest=str(manifest_path),
        stop_command=f"bin/kill-review-preview.sh {process.pid}",
        idle_timeout=idle_timeout,
        binds=binds,
        share_urls=share_urls,
        process=process,
    )
    write_session_manifest(manifest_path, session)
    return session


def _terminate_preview_process(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    try:
        process.terminate()
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def current_owner_session(environ: dict[str, str] | None = None) -> str | None:
    if environ is None:
        environ = os.environ
    for key in ("CODEX_THREAD_ID", "CLAUDE_SESSION_ID", "CODEX_COMPANION_SESSION_ID", "SESSION_ID"):
        value = environ.get(key)
        if value:
            return value
    return None


def resolve_bind(
    mode: PreviewMode,
    tailscale_ip_getter: Callable[[], str | None] | None = None,
) -> tuple[str, ResolvedMode]:
    if tailscale_ip_getter is None:
        tailscale_ip_getter = detect_tailscale_ipv4

    if mode == "local":
        return "127.0.0.1", "local"
    if mode == "tailscale":
        tailscale_ip = tailscale_ip_getter()
        if tailscale_ip is None:
            raise PreviewConfigurationError("tailscale mode requested but no Tailscale IPv4 was detected")
        return _validate_bind(tailscale_ip), "tailscale"
    if mode == "auto":
        tailscale_ip = tailscale_ip_getter()
        if tailscale_ip is not None:
            return _validate_bind(tailscale_ip), "tailscale"
        return "127.0.0.1", "local"
    raise PreviewConfigurationError(f"unsupported preview mode: {mode}")


def resolve_binds(
    mode: PreviewMode,
    tailscale_ip_getter: Callable[[], str | None] | None = None,
    lan_ip_getter: Callable[[], tuple[str, ...]] | None = None,
) -> tuple[tuple[str, ...], ResolvedMode]:
    """モードを安全な個別bind一覧へ解決する。"""

    if mode != "lan":
        bind, resolved_mode = resolve_bind(mode, tailscale_ip_getter)
        return (bind,), resolved_mode
    if lan_ip_getter is None:
        lan_ip_getter = detect_lan_ipv4s
    binds: list[str] = []
    for candidate in lan_ip_getter():
        if not is_rfc1918_lan_ipv4(candidate):
            continue
        validated = _validate_bind(candidate)
        if validated not in binds:
            binds.append(validated)
    if not binds:
        raise PreviewConfigurationError(
            "lan mode requested but no private LAN IPv4 was detected",
            error_code="lan_not_available",
        )
    return tuple(binds), "lan"


def write_session_manifest(path: Path, session: PreviewSession) -> None:
    write_json(path, session.manifest_payload(), ensure_parent=True)


def _validate_bind(bind: str) -> str:
    if bind == "0.0.0.0":
        raise PreviewConfigurationError("0.0.0.0 bind is not allowed for preview runtime")
    try:
        socket.inet_aton(bind)
    except OSError as exc:
        raise PreviewConfigurationError("invalid IPv4 bind address") from exc
    return bind


def find_active_session(root: Path) -> dict[str, object] | None:
    """Return the manifest of the most recently created running preview session under *root*, or None."""
    annotations = root / "annotations"
    if not annotations.is_dir():
        return None
    newest: dict[str, object] | None = None
    newest_ts = ""
    for manifest_path in annotations.glob("preview-session-*.json"):
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        pid = manifest.get("pid")
        if isinstance(pid, int) and pid_is_alive(pid):
            ts = str(manifest.get("created_at", ""))
            if ts > newest_ts:
                newest_ts = ts
                newest = manifest
    return newest


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="preview_server")
    parser.add_argument("--serve", type=int, metavar="PORT")
    parser.add_argument("--bind", action="append", dest="binds")
    parser.add_argument("--owner-session", default="unknown")
    parser.add_argument("--owner-pid", type=int)
    parser.add_argument("--idle-timeout", type=float, default=DEFAULT_PREVIEW_IDLE_TIMEOUT_SECONDS)
    parser.add_argument("--owner-grace", type=float, default=300.0)
    parser.add_argument("--session-id")
    parser.add_argument("--disable-image-editor-launch", action="store_true")
    parser.add_argument("root", nargs="?")
    return parser


def main() -> int:
    parser = _build_parser()
    args = parser.parse_args()
    if args.serve is None or args.root is None:
        parser.error("--serve PORT and root are required")
    serve(
        Path(args.root),
        tuple(args.binds or ("127.0.0.1",)),
        args.serve,
        owner_pid=args.owner_pid,
        idle_timeout=args.idle_timeout,
        owner_grace=args.owner_grace,
        session_id=args.session_id,
        disable_image_editor_launch=args.disable_image_editor_launch,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
