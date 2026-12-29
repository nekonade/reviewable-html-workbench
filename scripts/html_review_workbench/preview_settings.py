"""Plugin同梱のpreview既定設定を厳格に読み込む。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

from scripts.html_review_workbench.image_review import is_valid_editor_app_name


DefaultPreviewMode = Literal["auto", "tailscale", "local", "lan"]
PLUGIN_ROOT = Path(__file__).resolve().parents[2]
PREVIEW_SETTINGS_PATH = PLUGIN_ROOT / "preview-settings.json"
EXPECTED_SCHEMA_VERSION = "1.2"
ALLOWED_DEFAULT_PREVIEW_MODES = frozenset({"auto", "tailscale", "local", "lan"})
EXPECTED_KEYS = frozenset(
    {
        "schema_version",
        "default_preview_mode",
        "image_editor_app",
        "gemini_model",
        "allow_shared_viewer_execution",
        "secret_broker_profile",
        "trusted_browser_ttl_days",
        "access_request_ttl_minutes",
    }
)
MAX_SETTINGS_BYTES = 4096
MIN_TRUSTED_BROWSER_TTL_DAYS = 1
MAX_TRUSTED_BROWSER_TTL_DAYS = 365
MIN_ACCESS_REQUEST_TTL_MINUTES = 1
MAX_ACCESS_REQUEST_TTL_MINUTES = 60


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
    image_editor_app: str
    gemini_model: str
    allow_shared_viewer_execution: bool
    secret_broker_profile: str
    trusted_browser_ttl_days: int
    access_request_ttl_minutes: int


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
    image_editor_app = payload.get("image_editor_app")
    if not isinstance(image_editor_app, str) or not is_valid_editor_app_name(image_editor_app):
        raise _invalid_settings("preview settings are invalid")
    gemini_model = payload.get("gemini_model")
    if not isinstance(gemini_model, str) or not gemini_model:
        raise _invalid_settings("preview settings are invalid")
    allow_shared = payload.get("allow_shared_viewer_execution")
    if not isinstance(allow_shared, bool):
        raise _invalid_settings("preview settings are invalid")
    secret_broker_profile = payload.get("secret_broker_profile")
    if not isinstance(secret_broker_profile, str) or not secret_broker_profile:
        raise _invalid_settings("preview settings are invalid")
    trusted_browser_ttl_days = payload.get("trusted_browser_ttl_days")
    if (
        isinstance(trusted_browser_ttl_days, bool)
        or not isinstance(trusted_browser_ttl_days, int)
        or not MIN_TRUSTED_BROWSER_TTL_DAYS <= trusted_browser_ttl_days <= MAX_TRUSTED_BROWSER_TTL_DAYS
    ):
        raise _invalid_settings("preview settings are invalid")
    access_request_ttl_minutes = payload.get("access_request_ttl_minutes")
    if (
        isinstance(access_request_ttl_minutes, bool)
        or not isinstance(access_request_ttl_minutes, int)
        or not MIN_ACCESS_REQUEST_TTL_MINUTES <= access_request_ttl_minutes <= MAX_ACCESS_REQUEST_TTL_MINUTES
    ):
        raise _invalid_settings("preview settings are invalid")
    return PreviewSettings(
        schema_version=schema_version,
        default_preview_mode=cast(DefaultPreviewMode, default_mode),
        image_editor_app=image_editor_app,
        gemini_model=gemini_model,
        allow_shared_viewer_execution=allow_shared,
        secret_broker_profile=secret_broker_profile,
        trusted_browser_ttl_days=trusted_browser_ttl_days,
        access_request_ttl_minutes=access_request_ttl_minutes,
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
