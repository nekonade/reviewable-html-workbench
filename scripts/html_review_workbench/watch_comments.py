"""SSE client for streaming comment change events from the preview server."""

from __future__ import annotations

import http.client
import hashlib
import ipaddress
import json
import signal
import sys
import time
from pathlib import Path
from urllib.parse import urlparse


def _reject_lan_http_url(server_url: str) -> None:
    """LAN previewへ資格情報なしのagent HTTP接続を作らない。"""
    try:
        host = urlparse(server_url).hostname
        address = ipaddress.ip_address(host) if host else None
    except ValueError:
        address = None
    if address is not None and address in ipaddress.ip_network("10.0.0.0/8"):
        raise ValueError("LAN preview agent HTTP transport is disabled")
    if address is not None and address in ipaddress.ip_network("172.16.0.0/12"):
        raise ValueError("LAN preview agent HTTP transport is disabled")
    if address is not None and address in ipaddress.ip_network("192.168.0.0/16"):
        raise ValueError("LAN preview agent HTTP transport is disabled")


def _check_gate_status(root: Path) -> dict[str, object] | None:
    """Return gate payload or None on error."""
    from scripts.html_review_workbench.resolution_gate import try_check_gate

    result = try_check_gate(root)
    if result is None:
        return None
    return result.to_payload()


def run_watch(
    server_url: str,
    root: Path | None = None,
) -> int:
    """Connect to the preview server SSE endpoint and print events to stdout."""
    _reject_lan_http_url(server_url)
    parsed = urlparse(server_url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 80
    last_event_id = "0"

    signal.signal(signal.SIGINT, lambda *_: sys.exit(0))

    while True:
        try:
            conn = http.client.HTTPConnection(host, port, timeout=90)
            headers = {"Accept": "text/event-stream", "Last-Event-ID": last_event_id}
            conn.request(
                "GET",
                "/events",
                headers=headers,
            )
            resp = conn.getresponse()
            if resp.status != 200:
                print(
                    json.dumps({"status": "failed", "error": f"SSE endpoint returned {resp.status}"}),
                    flush=True,
                )
                return 2

            event_type = ""
            event_data = ""
            event_id = ""

            while True:
                line_bytes = resp.readline()
                if not line_bytes:
                    break
                line = line_bytes.decode("utf-8").rstrip("\n")

                if line.startswith("event: "):
                    event_type = line[7:]
                elif line.startswith("data: "):
                    event_data = line[6:]
                elif line.startswith("id: "):
                    event_id = line[4:]
                elif line == "":
                    if event_type and event_type != "heartbeat":
                        try:
                            data = json.loads(event_data)
                        except json.JSONDecodeError:
                            data = {"raw": event_data}
                        output = _comment_event_output(event_type, event_id, data, root)
                        if output is not None:
                            print(json.dumps(output, ensure_ascii=False), flush=True)
                    if event_id:
                        last_event_id = event_id
                    event_type = ""
                    event_data = ""
                    event_id = ""

        except (ConnectionRefusedError, ConnectionResetError, OSError):
            return 1
        except KeyboardInterrupt:
            return 0
        finally:
            try:
                conn.close()
            except Exception:
                pass


def _comment_event_output(
    event_type: str,
    event_id: str,
    data: dict[str, object],
    root: Path | None,
) -> dict[str, object] | None:
    """watch-comments が処理すべきブラウザ由来のコメント更新だけを整形する。"""
    if event_type != "comment_updated" or data.get("source") == "agent":
        return None
    output: dict[str, object] = {"event": event_type, "id": event_id, "data": data}
    if root is not None:
        gate_info = _check_gate_status(root)
        if gate_info is not None:
            output["gate"] = gate_info
    return output


def send_notify(server_url: str, message: str = "") -> int:
    """index.html の実変更を確認し、必要な場合だけ更新イベントを配信する。"""
    try:
        _reject_lan_http_url(server_url)
        result = post_event(
            server_url,
            "document_updated",
            {"message": message},
        )
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result.get("ok") else 2
    except (ConnectionRefusedError, ConnectionResetError, OSError, ValueError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False))
        return 2


def post_event(
    server_url: str,
    event_type: str,
    data: dict[str, object] | None = None,
) -> dict[str, object]:
    """POST an event payload to the preview server and return the JSON response."""
    _reject_lan_http_url(server_url)
    parsed = urlparse(server_url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 80

    payload = {"type": event_type}
    if data:
        payload.update(data)
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    conn: http.client.HTTPConnection | None = None
    try:
        conn = http.client.HTTPConnection(host, port, timeout=10)
        headers = {"Content-Type": "application/json", "Content-Length": str(len(body))}
        conn.request(
            "POST",
            "/events",
            body=body,
            headers=headers,
        )
        resp = conn.getresponse()
        return json.loads(resp.read().decode("utf-8"))
    finally:
        if conn is not None:
            conn.close()


def _file_signature(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _local_comment_event(
    root: Path,
    previous_signature: str | None,
) -> tuple[str | None, dict[str, object] | None]:
    """ローカルcomments.jsonの差分を既存のcomment event形式へ投影する。"""
    signature = _file_signature(root / "annotations" / "comments.json")
    if signature == previous_signature:
        return signature, None
    output = _comment_event_output(
        "comment_updated",
        signature or "local-missing",
        {"source": "file_watcher"},
        root,
    )
    return signature, output


def run_local_watch(
    root: Path,
    *,
    max_iterations: int | None = None,
    poll_interval: float = 2.0,
    sleep_fn: object = time.sleep,
    output: object = sys.stdout,
) -> int:
    """LAN session用のローカルcomments.json監視。HTTP/SSEへ接続しない。"""
    root = root.resolve()
    previous = _file_signature(root / "annotations" / "comments.json")
    iterations = 0
    while max_iterations is None or iterations < max_iterations:
        if poll_interval > 0:
            sleep_fn(poll_interval)  # type: ignore[operator]
        previous, event = _local_comment_event(root, previous)
        if event is not None:
            print(json.dumps(event, ensure_ascii=False), flush=True, file=output)  # type: ignore[arg-type]
        iterations += 1
    return 0


_LOCAL_DOCUMENT_REVISIONS: dict[Path, str | None] = {}


def send_local_notify(root: Path, message: str = "") -> int:
    """LAN session用のローカルindex revision判定。ブラウザへのHTTP通知は行わない。"""
    del message
    root = root.resolve()
    revision = _file_signature(root / "index.html")
    previous = _LOCAL_DOCUMENT_REVISIONS.get(root, revision)
    _LOCAL_DOCUMENT_REVISIONS[root] = revision
    if revision is None:
        payload = {
            "ok": True,
            "event_type": "document_updated",
            "changed": False,
            "reason": "document_unavailable",
            "revision": None,
        }
    else:
        changed = revision != previous
        payload = {
            "ok": True,
            "event_type": "document_updated",
            "changed": changed,
            "reason": "document_changed" if changed else "document_not_changed",
            "revision": revision,
        }
    print(json.dumps(payload, ensure_ascii=False))
    return 0
