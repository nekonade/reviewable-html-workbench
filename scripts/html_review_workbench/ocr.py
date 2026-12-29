"""Gemini Interactions API を使った画像OCR。

保存済みの画像レビューコピーを Gemini へ送信し、画像内の文字を原文・改行優先で
返す。APIキーは Secret Broker 経由で一時注入され、キー・画像内容がログや返却値に
出ないようにする。失敗時は fail-closed でエラーを返す。
"""

from __future__ import annotations

import base64
import ctypes
import hashlib
import hmac
import json
import mimetypes
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_GEMINI_MODEL = "gemini-3.7-flash"
GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
MAX_IMAGE_BYTES = 20 * 1024 * 1024
OCR_PROMPT = (
    "この画像に手書きで書き込まれているレビューコメントをすべて読み取ってください。"
    "各コメントは、画像内のおおよその位置とコメント原文を対応づけて、"
    "「位置 : コメント原文」の形式で1行ずつ返してください。"
    "位置は画像内のおおよその場所（例: 右下の水面の暗部、左上の空、中央の人物など）で表現してください。"
    "コメント原文は改行や表記揺れを維持してください。"
    "説明や補足は不要です。形式以外の前置き・後置きは書かないでください。"
)
_DECORATIVE_BACKTICK_DELIMITERS = (chr(96) * 3, chr(96) * 2, chr(96))
OCR_SECRET_PROFILE_ID = "reviewable-html-workbench"
_SECRET_PROFILE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_DEFAULT_SECRET_APPROVAL_ROOT = Path("/nonexistent/approval-root")
_DEFAULT_SECRET_APPROVAL_CHECKER = (
    _DEFAULT_SECRET_APPROVAL_ROOT
    / "scripts/security/secret_broker/check_secret_profile_approval.py"
)
_DEFAULT_SECRET_MANIFEST = _DEFAULT_SECRET_APPROVAL_ROOT / "secret-broker-manifest.toml"
_SECRET_APPROVAL_PROJECT_ID = "approval-project"
_SECRET_APPROVAL_REGISTRY_RELATIVE = "docs/security/registries/script-approval-registry.md"
_SECRET_APPROVAL_CHECKER_RELATIVE = "scripts/security/secret_broker/check_secret_profile_approval.py"
_SECRET_TEMP_DIR_PREFIX = "sb_secrets_"
_SECRET_FILE_NAME = "GEMINI_API_KEY_FILE.file"
_MAX_SECRET_FILE_BYTES = 4096
_SECRET_APPROVAL_TIMEOUT_SECONDS = 15.0
_BROKER_ATTESTATION_FD_ENV = "SECRET_BROKER_ATTESTATION_FD"
_BROKER_PARENT_PID_ENV = "SECRET_BROKER_PARENT_PID"
_BROKER_PARENT_START_ENV = "SECRET_BROKER_PARENT_START_TIME"
_BROKER_ENTRYPOINT_FD_ENV = "SECRET_BROKER_ENTRYPOINT_FD"
_BROKER_ATTESTATION_KEY_FD_ENV = "SECRET_BROKER_ATTESTATION_KEY_FD"
_LEGACY_BROKER_ATTESTATION_SECRET_FD_ENV = "SECRET_BROKER_ATTESTATION_SECRET_FD"
_BROKER_KEY_VERSION_ENV = "SECRET_BROKER_KEY_VERSION_REF"
_BROKER_ATTESTATION_SIZE = 32
_BROKER_DERIVED_KEY_SIZE = 32
_FORK_RUNTIME_FILES = (
    Path("scripts/html_review_workbench/cli.py"),
    Path("scripts/html_review_workbench/ocr.py"),
    Path("preview-settings.json"),
    Path("scripts/html_review_workbench/preview_runtime.py"),
    Path("scripts/html_review_workbench/preview_server.py"),
    Path("scripts/html_review_workbench/image_review.py"),
    Path("scripts/html_review_workbench/access_registry.py"),
)
# Secret Brokerの子プロセスが実際に実行されるPython実体を承認台帳へ固定する。
# 環境変数・argvからこの値を受け取らない。
_BROKER_EXECUTABLE_PATH = ""
_BROKER_EXECUTABLE_SHA256 = ""
_BROKER_EXECUTABLE_INODE = -1
_PREVIEW_EXECUTABLE_PATH = ""
_PREVIEW_EXECUTABLE_SHA256 = ""
_PREVIEW_EXECUTABLE_INODE = -1
_BROKER_ENTRYPOINT_PATH = ""
_BROKER_ENTRYPOINT_SHA256 = ""
_BROKER_ENTRYPOINT_INODE = -1
_API_KEY_FD_ENV = "SECRET_BROKER_API_KEY_FD"
_CAPABILITY_PREFIX = "reviewable-html-workbench-capability-v2"
_CAPABILITY_TTL_SECONDS = 60
_BROKER_ANCESTOR_MAX_DEPTH = 8


class OcrError(ValueError):
    """OCR処理の失敗を表す。"""

    def __init__(self, message: str, *, error_code: str | None = None) -> None:
        super().__init__(message)
        self.error_code = error_code


@dataclass(frozen=True)
class OcrResult:
    text: str
    model: str

    def to_payload(self) -> dict[str, object]:
        return {"text": self.text, "model": self.model}


def run_ocr(
    image_path: Path,
    *,
    api_key: str,
    model: str = DEFAULT_GEMINI_MODEL,
    timeout: float = 60.0,
    url_opener: Any | None = None,
) -> OcrResult:
    """画像内の文字を Gemini で読み取る。

    Args:
        image_path: 画像ファイルのパス。
        api_key: Gemini APIキー（Secret Broker から一時注入）。
        model: Geminiモデル名。
        timeout: タイムアウト秒数。
        url_opener: テスト用のURL opener（既定は urllib.request.urlopen）。

    Raises:
        OcrError: 画像読込失敗・API呼び出し失敗・空応答。
    """
    if not api_key:
        raise OcrError("Gemini API key is unavailable", error_code="ocr_api_key_unavailable")
    if not image_path.is_file():
        raise OcrError("image file not found", error_code="ocr_image_not_found")
    if image_path.stat().st_size > MAX_IMAGE_BYTES:
        raise OcrError("image is too large for OCR", error_code="ocr_image_too_large")

    mime, _ = mimetypes.guess_type(str(image_path))
    if not mime:
        mime = "application/octet-stream"
    image_data = base64.b64encode(image_path.read_bytes()).decode("ascii")

    payload = {
        "model": model,
        "input": [
            {"type": "image", "data": image_data, "mime_type": mime},
            {"type": "text", "text": OCR_PROMPT},
        ],
        "store": False,
        "generation_config": {
            "temperature": 0.0,
            "max_output_tokens": 4096,
        },
    }
    request_body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        GEMINI_API_URL,
        data=request_body,
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )
    opener = url_opener or urllib.request.urlopen
    try:
        with opener(request, timeout=timeout) as response:
            status = _response_status(response)
            if status is not None and not 200 <= status < 300:
                _raise_http_status(status)
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise OcrError("Gemini authentication failed", error_code="ocr_auth_failed") from exc
        raise OcrError(f"Gemini request failed: HTTP {exc.code}", error_code="ocr_http_error") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise OcrError("Gemini request timed out or failed", error_code="ocr_network_error") from exc
    except UnicodeDecodeError as exc:
        raise OcrError("Gemini returned an invalid response", error_code="ocr_invalid_response") from exc

    try:
        result = json.loads(body)
    except json.JSONDecodeError as exc:
        raise OcrError("Gemini returned an invalid response", error_code="ocr_invalid_response") from exc

    if result.get("status") == "incomplete":
        raise OcrError("Gemini interaction is incomplete", error_code="ocr_incomplete")
    if result.get("status") != "completed":
        raise OcrError("Gemini interaction did not complete", error_code="ocr_invalid_response")
    text = normalize_ocr_text(_extract_interaction_text(result))
    if not text:
        raise OcrError("Gemini returned an empty OCR result", error_code="ocr_empty_result")
    return OcrResult(text=text, model=model)


def _response_status(response: Any) -> int | None:
    """URL openerの応答からHTTP statusを取得する。"""
    status = getattr(response, "status", None)
    if status is None:
        getcode = getattr(response, "getcode", None)
        if callable(getcode):
            status = getcode()
    try:
        return int(status) if status is not None else None
    except (TypeError, ValueError):
        return None


def _raise_http_status(status: int) -> None:
    """2xx以外の応答をOcrErrorへ変換する。"""
    if status in (401, 403):
        raise OcrError("Gemini authentication failed", error_code="ocr_auth_failed")
    raise OcrError(f"Gemini request failed: HTTP {status}", error_code="ocr_http_error")


def normalize_ocr_text(text: str) -> str:
    """OCR本文から装飾用の区切り文字だけを除去する。

    位置とコメントの区切り、改行、コメント内部の区切り文字は維持する。
    コメント全体を囲む区切り文字が応答に付いていた場合だけ、対応する外側を取り除く。
    """
    if not isinstance(text, str):
        return ""

    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    lines = _remove_outer_fence_lines(lines)
    normalized: list[str] = []
    active_delimiter: str | None = None
    pending_opening_index: int | None = None
    pending_opening_replacement: str | None = None

    for line in lines:
        if active_delimiter is not None:
            cleaned, closed = _strip_closing_delimiter(line, active_delimiter)
            if closed:
                if pending_opening_index is not None and pending_opening_replacement is not None:
                    normalized[pending_opening_index] = pending_opening_replacement
                normalized.append(cleaned)
                active_delimiter = None
                pending_opening_index = None
                pending_opening_replacement = None
            else:
                normalized.append(line)
            continue

        # 位置とコメント全体を1組の区切り文字で囲んだ応答にも対応する。
        line, _ = _strip_inline_delimiter(line, allow_opening=False)
        separator = line.find(":")
        if separator > 0:
            prefix = line[: separator + 1]
            comment = line[separator + 1 :]
            cleaned, opening = _strip_inline_delimiter(comment, allow_opening=True)
            if opening is not None:
                # 対応する閉じ文字が見つかるまでは、開き文字を本文として保持する。
                pending_opening_index = len(normalized)
                pending_opening_replacement = prefix + cleaned
                active_delimiter = opening
                normalized.append(line)
            else:
                normalized.append(prefix + cleaned)
            continue

        cleaned, _ = _strip_inline_delimiter(line, allow_opening=False)
        normalized.append(cleaned)

    return "\n".join(normalized).strip()


def _remove_outer_fence_lines(lines: list[str]) -> list[str]:
    """応答全体を囲むMarkdown風の区切り文字を除去する。"""
    start = 0
    end = len(lines)
    while start < end and not lines[start].strip():
        start += 1
    while end > start and not lines[end - 1].strip():
        end -= 1

    if end - start >= 2:
        first = lines[start].strip()
        last = lines[end - 1].strip()
        if first in _DECORATIVE_BACKTICK_DELIMITERS and first == last:
            return lines[start + 1 : end - 1]
    return lines


def _strip_inline_delimiter(value: str, *, allow_opening: bool) -> tuple[str, str | None]:
    """値の両端にある同一の装飾区切り文字だけを除去する。"""
    leading_length = len(value) - len(value.lstrip())
    trailing_length = len(value) - len(value.rstrip())
    leading = value[:leading_length]
    trailing = value[len(value) - trailing_length :] if trailing_length else ""
    core_end = len(value) - trailing_length if trailing_length else len(value)
    core = value[leading_length:core_end]

    for delimiter in _DECORATIVE_BACKTICK_DELIMITERS:
        if not _starts_with_exact_delimiter(core, delimiter):
            continue
        if _ends_with_exact_delimiter(core, delimiter) and len(core) >= len(delimiter) * 2:
            return leading + core[len(delimiter) : -len(delimiter)] + trailing, None
        if allow_opening and len(core) > len(delimiter):
            return leading + core[len(delimiter) :] + trailing, delimiter
        break
    return value, None


def _strip_closing_delimiter(value: str, delimiter: str) -> tuple[str, bool]:
    """複数行コメントの末尾にある開き区切り文字に対応する閉じ文字を除去する。"""
    trailing_length = len(value) - len(value.rstrip())
    trailing = value[len(value) - trailing_length :] if trailing_length else ""
    core_end = len(value) - trailing_length if trailing_length else len(value)
    core = value[:core_end]
    if _ends_with_exact_delimiter(core, delimiter) and len(core) >= len(delimiter):
        return core[: -len(delimiter)] + trailing, True
    return value, False


def _starts_with_exact_delimiter(value: str, delimiter: str) -> bool:
    """区切り文字の直後が同じ文字でないことを確認する。"""
    return value.startswith(delimiter) and (
        len(value) == len(delimiter) or value[len(delimiter)] != delimiter[0]
    )


def _ends_with_exact_delimiter(value: str, delimiter: str) -> bool:
    """区切り文字の直前が同じ文字でないことを確認する。"""
    return value.endswith(delimiter) and (
        len(value) == len(delimiter) or value[-len(delimiter) - 1] != delimiter[0]
    )


def _extract_interaction_text(result: dict[str, Any]) -> str:
    """Interactions APIのoutput_textまたはmodel_output stepから本文を抽出する。"""
    try:
        output_text = result.get("output_text")
        if isinstance(output_text, str):
            return output_text
        texts: list[str] = []
        for step in result.get("steps") or []:
            if not isinstance(step, dict) or step.get("type") != "model_output":
                continue
            for part in step.get("content") or []:
                if isinstance(part, dict) and part.get("type") == "text":
                    value = part.get("text")
                    if isinstance(value, str):
                        texts.append(value)
        return "".join(texts)
    except (AttributeError, IndexError, TypeError):
        return ""


def resolve_gemini_api_key(
    secret_file_env: str = "GEMINI_API_KEY_FILE",
    *,
    profile_id: str | None = None,
) -> str | None:
    """承認済みSecret Brokerプロファイルから注入されたAPIキーだけを読む。

    承認検証と一時ファイルの所有者・権限・配置を確認するまで、環境変数が指す
    ファイルを開かない。profile_idを省略した呼び出しはfail-closedで拒否する。
    """
    if secret_file_env != "GEMINI_API_KEY_FILE":
        return None
    if profile_id != OCR_SECRET_PROFILE_ID or not _SECRET_PROFILE_ID_RE.fullmatch(profile_id or ""):
        return None

    for marker_name in ("SECRET_BROKER_PROFILE", "SECRET_BROKER_PROFILE_ID"):
        if marker_name in os.environ and os.environ[marker_name] != profile_id:
            return None
    if not _has_broker_child_attestation():
        return None

    project_root = _DEFAULT_SECRET_APPROVAL_ROOT
    if not _secret_profile_is_approved(profile_id, project_root):
        return None
    if not _verify_fork_runtime_attestation():
        return None

    file_path = os.environ.get(secret_file_env)
    if not file_path:
        return None
    return _read_approved_secret_file(file_path)


def _has_broker_child_attestation() -> bool:
    """Secret Brokerが同一child lifetimeで渡した継承FDだけを受け付ける。"""
    # 旧実装はKDBX Notesの長期secretをForkへ渡していた。互換フォールバック
    # は許可せず、旧FDが混入した経路もfail-closedとする。
    if _LEGACY_BROKER_ATTESTATION_SECRET_FD_ENV in os.environ:
        return False
    raw_fd = os.environ.get(_BROKER_ATTESTATION_FD_ENV)
    raw_parent_pid = os.environ.get(_BROKER_PARENT_PID_ENV)
    if not raw_fd or not raw_fd.isdecimal():
        return False
    if not raw_parent_pid or not raw_parent_pid.isdecimal():
        return False
    try:
        broker_pid = int(raw_parent_pid, 10)
    except (OSError, ValueError):
        return False
    # preview serverはBrokerの孫になる。固定Broker PIDを起点に、実OSの
    # ancestor chainだけをboundedに辿る（psの表示文字列は使用しない）。
    if not _broker_ancestor_chain_contains_fixed_broker(broker_pid):
        return False
    if not _entrypoint_fd_is_approved():
        return False
    try:
        fd = int(raw_fd, 10)
        if fd < 0:
            return False
        metadata = os.fstat(fd)
        current_uid = getattr(os, "getuid", lambda: -1)()
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_uid != current_uid
            or stat.S_IMODE(metadata.st_mode) != 0o600
            or metadata.st_nlink != 1
            or metadata.st_size < _BROKER_ATTESTATION_SIZE
        ):
            return False
        if hasattr(os, "pread"):
            challenge = os.pread(fd, 4096, 0)
        else:  # pragma: no cover - macOS/POSIXではpreadを使用する
            current_offset = os.lseek(fd, 0, os.SEEK_CUR)
            os.lseek(fd, 0, os.SEEK_SET)
            challenge = os.read(fd, 4096)
            os.lseek(fd, current_offset, os.SEEK_SET)
    except (OSError, ValueError):
        return False
    key_fd_raw = os.environ.get(_API_KEY_FD_ENV)
    derived_key_fd_raw = os.environ.get(_BROKER_ATTESTATION_KEY_FD_ENV)
    if not key_fd_raw or not key_fd_raw.isdecimal() or not derived_key_fd_raw or not derived_key_fd_raw.isdecimal():
        return False
    try:
        key_fd = int(key_fd_raw, 10)
        derived_key_fd = int(derived_key_fd_raw, 10)
        key_metadata = os.fstat(key_fd)
        if (
            not stat.S_ISREG(key_metadata.st_mode)
            or key_metadata.st_uid != current_uid
            or stat.S_IMODE(key_metadata.st_mode) != 0o600
            or key_metadata.st_nlink != 1
            or key_metadata.st_size <= 0
            or key_metadata.st_size > _MAX_SECRET_FILE_BYTES
        ):
            return False
        key_bytes = os.pread(key_fd, _MAX_SECRET_FILE_BYTES, 0)
        if len(key_bytes) != key_metadata.st_size:
            return False
        derived_key_metadata = os.fstat(derived_key_fd)
        if (
            not stat.S_ISREG(derived_key_metadata.st_mode)
            or derived_key_metadata.st_uid != current_uid
            or stat.S_IMODE(derived_key_metadata.st_mode) != 0o600
            or derived_key_metadata.st_nlink != 1
            or derived_key_metadata.st_size != _BROKER_DERIVED_KEY_SIZE
        ):
            return False
        derived_key = os.pread(derived_key_fd, _BROKER_DERIVED_KEY_SIZE + 1, 0)
        if len(derived_key) != _BROKER_DERIVED_KEY_SIZE:
            return False
        fields = challenge.decode("ascii").split("|")
        if len(fields) != 10:
            return False
        prefix, profile, pid, parent_start, issued_at, nonce, key_version, key_inode, key_digest, tag = fields
        if (
            prefix != _CAPABILITY_PREFIX
            or profile != OCR_SECRET_PROFILE_ID
            or pid != raw_parent_pid
            or parent_start != os.environ.get(_BROKER_PARENT_START_ENV)
            or not nonce or len(nonce) != 64 or not re.fullmatch(r"[0-9a-f]{64}", nonce)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", key_version)
            or not re.fullmatch(r"[0-9a-f]{64}", key_digest)
            or not re.fullmatch(r"[0-9a-f]{64}", tag)
            or key_inode != str(key_metadata.st_ino)
            or key_version != os.environ.get(_BROKER_KEY_VERSION_ENV)
            or not hmac.compare_digest(hashlib.sha256(key_bytes).hexdigest(), key_digest)
        ):
            return False
        issued = int(issued_at, 10)
        if issued > int(time.time()) + 5 or int(time.time()) - issued > _CAPABILITY_TTL_SECONDS:
            return False
        expected = _fixed_broker_attestation()
        if key_version != expected.get("key_version_ref"):
            return False
        payload = "|".join(fields[:-1]).encode("ascii")
        expected_tag = hmac.new(derived_key, payload, hashlib.sha256).hexdigest()
        return hmac.compare_digest(tag, expected_tag)
    except (OSError, ValueError, UnicodeDecodeError, TypeError):
        return False


def _parent_process_is_broker(parent_pid: int) -> bool:
    """実親の実行体・inode・hash・child-bound start timeをOS境界で確認する。

    psのコマンドラインは偽装可能なため使用しない。macOSではlibprocの
    proc_pidpath、その他のPOSIXでは/procの実体を取得し、manifestに固定した
    実行体と照合する。
    """
    try:
        expected = _fixed_broker_attestation()
        executable = _process_executable_path(parent_pid)
        if not executable:
            return False
        actual_path = Path(executable).resolve(strict=True)
        expected_path = Path(str(expected["broker_executable_path"])).resolve(strict=True)
        if actual_path != expected_path:
            return False
        metadata = actual_path.stat()
        current_uid = getattr(os, "getuid", lambda: -1)()
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_uid != current_uid
            or stat.S_IMODE(metadata.st_mode) != 0o755
            or metadata.st_nlink != 1
        ):
            return False
        if metadata.st_ino != int(expected["broker_executable_inode"]):
            return False
        if _sha256_path(actual_path) != expected["broker_executable_sha256"]:
            return False
        if not _entrypoint_fd_is_approved(expected):
            return False
        supplied_start = os.environ.get(_BROKER_PARENT_START_ENV)
        actual_start = _process_start_identity(parent_pid)
        return bool(supplied_start and actual_start and supplied_start == actual_start)
    except (OSError, KeyError, TypeError, ValueError, RuntimeError):
        return False


def _entrypoint_fd_is_approved(expected: dict[str, object] | None = None) -> bool:
    """継承されたentrypoint FDがmanifest固定の実体であることを検証する。"""
    try:
        expected = expected or _fixed_broker_attestation()
        raw_fd = os.environ.get(_BROKER_ENTRYPOINT_FD_ENV)
        if not raw_fd or not raw_fd.isdecimal():
            return False
        fd = int(raw_fd, 10)
        metadata = os.fstat(fd)
        current_uid = getattr(os, "getuid", lambda: -1)()
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_uid != current_uid
            or stat.S_IMODE(metadata.st_mode) != 0o755
            or metadata.st_nlink != 1
            or metadata.st_ino != int(expected["broker_entrypoint_inode"])
        ):
            return False
        entrypoint_bytes = os.pread(fd, 1024 * 1024, 0)
        return hashlib.sha256(entrypoint_bytes).hexdigest() == str(
            expected["broker_entrypoint_sha256"]
        )
    except (OSError, KeyError, TypeError, ValueError, RuntimeError):
        return False


def _broker_ancestor_chain_contains_fixed_broker(broker_pid: int) -> bool:
    """実親から固定Broker PIDまでの実プロセス祖先チェーンを検証する。"""
    if broker_pid <= 0:
        return False
    current = os.getppid()
    seen: set[int] = set()
    for _ in range(_BROKER_ANCESTOR_MAX_DEPTH):
        if current <= 0 or current in seen:
            return False
        seen.add(current)
        # 直接childの場合は固定Broker検証へ委譲する。ここで一般祖先の
        # 実体検査を先に行うと、テスト用の実Broker境界モックを迂回扱いできない。
        if current == broker_pid:
            return _parent_process_is_broker(current)
        executable = _process_executable_path(current)
        start_identity = _process_start_identity(current)
        if not executable or not start_identity:
            return False
        try:
            path = Path(executable).resolve(strict=True)
            metadata = path.stat()
            current_uid = getattr(os, "getuid", lambda: -1)()
            if (
                not stat.S_ISREG(metadata.st_mode)
                or metadata.st_uid != current_uid
                or stat.S_IMODE(metadata.st_mode) != 0o755
                or metadata.st_nlink != 1
                or metadata.st_ino != _PREVIEW_EXECUTABLE_INODE
                or path != Path(_PREVIEW_EXECUTABLE_PATH)
                or _sha256_path(path) != _PREVIEW_EXECUTABLE_SHA256
            ):
                return False
        except (OSError, RuntimeError):
            return False
        try:
            current = _process_parent_pid(current)
        except (OSError, RuntimeError, ValueError):
            return False
    return False


def _process_executable_path(pid: int) -> str | None:
    """shellを経由せず、OSの実プロセス情報から実行体を取得する。"""
    if pid <= 0:
        return None
    if sys.platform == "darwin":
        try:
            libproc = ctypes.CDLL("/usr/lib/libproc.dylib")
            proc_pidpath = libproc.proc_pidpath
            proc_pidpath.argtypes = [ctypes.c_int, ctypes.c_uint, ctypes.c_void_p]
            proc_pidpath.restype = ctypes.c_int
            buffer = ctypes.create_string_buffer(4096)
            length = proc_pidpath(pid, len(buffer), buffer)
            if length > 0:
                return buffer.value.decode("utf-8")
        except (OSError, AttributeError, UnicodeDecodeError):
            return None
    proc_link = Path(f"/proc/{pid}/exe")
    try:
        if proc_link.exists():
            return os.readlink(proc_link)
    except OSError:
        return None
    return None


def _process_start_identity(pid: int) -> str | None:
    """PID再利用を拒否するためのOS取得start identity。"""
    try:
        import psutil  # type: ignore

        return f"{psutil.Process(pid).create_time():.6f}"
    except (ImportError, OSError, RuntimeError, ValueError):
        return None


def _process_parent_pid(pid: int) -> int:
    """OSのプロセス情報から親PIDを取得する。コマンドラインは参照しない。"""
    if pid <= 0:
        raise ValueError("invalid process id")
    try:
        import psutil  # type: ignore

        parent = int(psutil.Process(pid).ppid())
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        raise OSError("process parent identity is unavailable") from exc
    if parent <= 0:
        raise OSError("process parent identity is invalid")
    return parent


def _sha256_path(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _fixed_broker_attestation() -> dict[str, object]:
    """固定rootのmanifestからBroker実行体の承認値だけを読む。"""
    # 公開版には配備先の固定値を含めない。環境変数での代用は許可しない。
    if not _BROKER_ENTRYPOINT_SHA256 or not _BROKER_EXECUTABLE_SHA256 or not _PREVIEW_EXECUTABLE_SHA256:
        raise OcrError("Secret Broker is not provisioned", error_code="ocr_attestation_unavailable")
    if _DEFAULT_SECRET_MANIFEST.is_symlink() or not _DEFAULT_SECRET_MANIFEST.is_file():
        raise OcrError("Secret Broker manifest is unavailable", error_code="ocr_attestation_unavailable")
    metadata = _DEFAULT_SECRET_MANIFEST.stat()
    current_uid = getattr(os, "getuid", lambda: -1)()
    if metadata.st_nlink != 1 or metadata.st_uid != current_uid:
        raise OcrError("Secret Broker manifest ownership is invalid", error_code="ocr_attestation_unavailable")
    try:
        try:
            import tomllib
        except ModuleNotFoundError:  # pragma: no cover
            import tomli as tomllib  # type: ignore
        with _DEFAULT_SECRET_MANIFEST.open("rb") as handle:
            data = tomllib.load(handle)
    except (OSError, ValueError, TypeError):
        raise OcrError("Secret Broker manifest is invalid", error_code="ocr_attestation_unavailable")
    attestation = data.get("attestation")
    if not isinstance(attestation, dict):
        raise OcrError("Secret Broker attestation is missing", error_code="ocr_attestation_unavailable")
    if (
        attestation.get("profile") != OCR_SECRET_PROFILE_ID
        or attestation.get("broker_executable_path") != _BROKER_EXECUTABLE_PATH
        or attestation.get("broker_executable_sha256") != _BROKER_EXECUTABLE_SHA256
            or int(attestation.get("broker_executable_inode", -1)) != _BROKER_EXECUTABLE_INODE
            or attestation.get("broker_entrypoint_path") != _BROKER_ENTRYPOINT_PATH
            or attestation.get("broker_entrypoint_sha256") != _BROKER_ENTRYPOINT_SHA256
            or int(attestation.get("broker_entrypoint_inode", -1)) != _BROKER_ENTRYPOINT_INODE
            or attestation.get("key_version_ref") != "unprovisioned"
            or attestation.get("attestation_attribute") != "UserName"
            or attestation.get("attestation_secret_attribute") != "Notes"
    ):
        raise OcrError("Secret Broker executable attestation mismatch", error_code="ocr_attestation_unavailable")
    return attestation


def _sha256_fork_runtime() -> str:
    digest = hashlib.sha256()
    root = Path(__file__).parents[2]
    current = Path(root.anchor)
    for part in root.parts[1:]:
        current /= part
        if current.is_symlink():
            raise OcrError("Fork OCR root contains a symlink", error_code="ocr_attestation_unavailable")
    root = root.resolve()
    current_uid = getattr(os, "getuid", lambda: -1)()
    for relative in sorted(_FORK_RUNTIME_FILES, key=lambda item: item.as_posix()):
        target = root / relative
        current = Path(target.anchor)
        for part in target.parts[1:]:
            current /= part
            if current.is_symlink():
                raise OcrError("Fork OCR runtime contains a symlink", error_code="ocr_attestation_unavailable")
        if target.is_symlink() or not target.is_file():
            raise OcrError("Fork OCR runtime is not a regular file", error_code="ocr_attestation_unavailable")
        metadata = target.stat()
        if metadata.st_nlink != 1 or metadata.st_uid != current_uid:
            raise OcrError("Fork OCR runtime ownership is invalid", error_code="ocr_attestation_unavailable")
        digest.update(relative.as_posix().encode("utf-8"))
        digest.update(b"\0")
        with target.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        digest.update(b"\0")
    return digest.hexdigest()


def _verify_fork_runtime_attestation() -> bool:
    try:
        attestation = _fixed_broker_attestation()
        expected = attestation.get("fork_ocr_runtime_sha256")
        files = attestation.get("fork_ocr_runtime_files")
        return (
            isinstance(expected, str)
            and files == [item.as_posix() for item in _FORK_RUNTIME_FILES]
            and expected == _sha256_fork_runtime()
        )
    except (OSError, OcrError, TypeError, ValueError):
        return False


def _secret_profile_is_approved(profile_id: str, project_root: Path) -> bool:
    """固定された承認検証器と承認台帳を再検証する。"""
    checker = _DEFAULT_SECRET_APPROVAL_CHECKER
    if checker.is_symlink() or not checker.is_file():
        return False
    if not _approved_checker_hash(checker, project_root):
        return False

    command = [
        sys.executable,
        str(checker),
        "--project-root",
        str(project_root),
        "--profile",
        profile_id,
        "--check-registry",
        "--expected-project-id",
        _SECRET_APPROVAL_PROJECT_ID,
    ]
    try:
        result = subprocess.run(
            command,
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=_SECRET_APPROVAL_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError, ValueError):
        return False
    return result.returncode == 0


def _approved_checker_hash(checker: Path, project_root: Path) -> bool:
    """固定検証器が承認台帳のscript hashと一致することを確認する。"""
    registry = project_root / _SECRET_APPROVAL_REGISTRY_RELATIVE
    try:
        digest = hashlib.sha256(checker.read_bytes()).hexdigest()
        for line in registry.read_text(encoding="utf-8").splitlines():
            fields = [field.strip().strip("`") for field in line.split("|")]
            if len(fields) < 5:
                continue
            if fields[1] != "secret_profile_approval_check":
                continue
            if fields[2] != _SECRET_APPROVAL_PROJECT_ID:
                continue
            if fields[3] != _SECRET_APPROVAL_CHECKER_RELATIVE:
                continue
            return digest == fields[4]
    except (OSError, UnicodeError):
        return False
    return False


def _read_approved_secret_file(file_path: str) -> str | None:
    """Secret Brokerの一時領域にある所有者限定ファイルを安全に読む。"""
    candidate = Path(file_path)
    if not candidate.is_absolute() or candidate.name != _SECRET_FILE_NAME:
        return None
    if any(part in {".", ".."} for part in candidate.parts):
        return None

    try:
        temp_root_path = Path(tempfile.gettempdir())
        temp_root = temp_root_path.resolve(strict=True)
        resolved = candidate.resolve(strict=True)
        relative = resolved.relative_to(temp_root)
    except (OSError, RuntimeError, ValueError):
        return None

    if len(relative.parts) != 2:
        return None
    temp_directory_name, secret_file_name = relative.parts
    if not temp_directory_name.startswith(_SECRET_TEMP_DIR_PREFIX):
        return None
    if secret_file_name != _SECRET_FILE_NAME:
        return None
    if not _secret_path_has_no_symlinks(candidate, temp_root_path, temp_root):
        return None
    try:
        expected_directory_metadata = os.stat(resolved.parent, follow_symlinks=False)
        expected_file_metadata = os.stat(resolved, follow_symlinks=False)
    except OSError:
        return None

    no_follow = getattr(os, "O_NOFOLLOW", None)
    directory_flag = getattr(os, "O_DIRECTORY", 0)
    current_uid = getattr(os, "getuid", None)
    if no_follow is None or not directory_flag or not callable(current_uid):
        return None

    file_descriptor: int | None = None
    parent_descriptor: int | None = None
    secret_directory_descriptor: int | None = None
    try:
        parent_descriptor = os.open(
            str(temp_root), os.O_RDONLY | directory_flag | no_follow
        )
        secret_directory_descriptor = os.open(
            relative.parts[0],
            os.O_RDONLY | directory_flag | no_follow,
            dir_fd=parent_descriptor,
        )
        file_descriptor = os.open(
            relative.parts[1],
            os.O_RDONLY | no_follow,
            dir_fd=secret_directory_descriptor,
        )
    except OSError:
        if file_descriptor is not None:
            os.close(file_descriptor)
        if secret_directory_descriptor is not None:
            os.close(secret_directory_descriptor)
        if parent_descriptor is not None:
            os.close(parent_descriptor)
        return None

    try:
        directory_metadata = os.fstat(secret_directory_descriptor)
        metadata = os.fstat(file_descriptor)
        if (directory_metadata.st_dev, directory_metadata.st_ino) != (
            expected_directory_metadata.st_dev,
            expected_directory_metadata.st_ino,
        ):
            return None
        if (metadata.st_dev, metadata.st_ino) != (
            expected_file_metadata.st_dev,
            expected_file_metadata.st_ino,
        ):
            return None
        if not stat.S_ISDIR(directory_metadata.st_mode):
            return None
        if directory_metadata.st_uid != current_uid():
            return None
        if stat.S_IMODE(directory_metadata.st_mode) != 0o700:
            return None
        if not stat.S_ISREG(metadata.st_mode):
            return None
        if metadata.st_uid != current_uid():
            return None
        if stat.S_IMODE(metadata.st_mode) != 0o600:
            return None
        if metadata.st_nlink != 1:
            return None
        if metadata.st_size <= 0 or metadata.st_size > _MAX_SECRET_FILE_BYTES:
            return None
        with os.fdopen(file_descriptor, "rb") as handle:
            file_descriptor = None
            raw = handle.read(_MAX_SECRET_FILE_BYTES + 1)
        if len(raw) > _MAX_SECRET_FILE_BYTES:
            return None
        api_key_fd_raw = os.environ.get(_API_KEY_FD_ENV)
        if not api_key_fd_raw or not api_key_fd_raw.isdecimal():
            return None
        api_key_fd = int(api_key_fd_raw, 10)
        api_key_metadata = os.fstat(api_key_fd)
        if (
            (api_key_metadata.st_dev, api_key_metadata.st_ino)
            != (metadata.st_dev, metadata.st_ino)
            or api_key_metadata.st_size != len(raw)
        ):
            return None
        api_key_raw = os.pread(api_key_fd, _MAX_SECRET_FILE_BYTES + 1, 0)
        if api_key_raw != raw:
            return None
        value = raw.decode("utf-8").strip()
    except (OSError, UnicodeError):
        return None
    finally:
        if file_descriptor is not None:
            try:
                os.close(file_descriptor)
            except OSError:
                pass
        if parent_descriptor is not None:
            try:
                os.close(parent_descriptor)
            except OSError:
                pass
        if secret_directory_descriptor is not None:
            try:
                os.close(secret_directory_descriptor)
            except OSError:
                pass
    return value or None


def _secret_path_has_no_symlinks(
    candidate: Path,
    temp_root_path: Path,
    temp_root: Path,
) -> bool:
    """一時ルートから候補までの入力経路にsymlinkがないことを確認する。"""
    relative: tuple[str, ...] | None = None
    validation_root = temp_root_path
    try:
        relative = tuple(candidate.relative_to(temp_root_path).parts)
    except ValueError:
        try:
            relative = tuple(candidate.relative_to(temp_root).parts)
            validation_root = temp_root
        except ValueError:
            return False

    if len(relative) != 2:
        return False

    current = validation_root
    try:
        for part in relative:
            current /= part
            metadata = os.lstat(current)
            if stat.S_ISLNK(metadata.st_mode):
                return False
            if part != relative[-1] and not stat.S_ISDIR(metadata.st_mode):
                return False
    except OSError:
        return False
    return True
