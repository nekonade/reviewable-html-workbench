"""Plugin同梱のpreview既定設定を厳格に読み込む。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast


DefaultPreviewMode = Literal["auto", "tailscale", "local", "lan"]
PLUGIN_ROOT = Path(__file__).resolve().parents[2]
PREVIEW_SETTINGS_PATH = PLUGIN_ROOT / "preview-settings.json"
EXPECTED_SCHEMA_VERSION = "1.0"
ALLOWED_DEFAULT_PREVIEW_MODES = frozenset({"auto", "tailscale", "local", "lan"})
EXPECTED_KEYS = frozenset({"schema_version", "default_preview_mode"})
MAX_SETTINGS_BYTES = 4096


class _DuplicateKeyError(ValueError):
    """JSON object内の重複keyを表す内部例外。"""


class PreviewConfigurationError(ValueError):
    """安全でない、または不正なpreview設定を表す。"""

    def __init__(self, message: str, *, error_code: str | None = None) -> None:
        super().__init__(message)
        self.error_code = error_code


@dataclass(frozen=True)
class PreviewSettings:
    schema_version: str
    default_preview_mode: DefaultPreviewMode


def load_preview_settings() -> PreviewSettings:
    """plugin rootの共有設定だけを読み込み、完全一致のschemaで検証する。"""

    try:
        raw = PREVIEW_SETTINGS_PATH.read_bytes()
    except OSError:
        raise _invalid_settings("preview settings are unavailable") from None
    if not raw or len(raw) > MAX_SETTINGS_BYTES:
        raise _invalid_settings("preview settings are invalid")
    try:
        payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_strict_object)
    except (UnicodeDecodeError, json.JSONDecodeError, _DuplicateKeyError):
        raise _invalid_settings("preview settings are invalid") from None
    if not isinstance(payload, dict) or set(payload) != EXPECTED_KEYS:
        raise _invalid_settings("preview settings are invalid")

    schema_version = payload.get("schema_version")
    default_mode = payload.get("default_preview_mode")
    if schema_version != EXPECTED_SCHEMA_VERSION:
        raise _invalid_settings("preview settings are invalid")
    if not isinstance(default_mode, str) or default_mode not in ALLOWED_DEFAULT_PREVIEW_MODES:
        raise _invalid_settings("preview settings are invalid")
    return PreviewSettings(
        schema_version=schema_version,
        default_preview_mode=cast(DefaultPreviewMode, default_mode),
    )


def resolve_preview_mode(explicit_mode: str | None) -> str:
    """明示値を優先し、省略時だけ共有設定を参照する。"""

    if explicit_mode is not None:
        return explicit_mode
    return load_preview_settings().default_preview_mode


def _invalid_settings(message: str) -> PreviewConfigurationError:
    return PreviewConfigurationError(message, error_code="preview_config_invalid")


def _strict_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    payload: dict[str, object] = {}
    for key, value in pairs:
        if key in payload:
            raise _DuplicateKeyError(key)
        payload[key] = value
    return payload
