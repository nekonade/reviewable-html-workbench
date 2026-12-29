"""画像書き込みレビューのサーバー側処理。

HTML内の登録済み画像を annotations/image-reviews/<review-id>.<ext> へ複製し、
設定された画像編集ソフト（既定: CLIP STUDIO PAINT.app）を配信Macで起動する。
元画像は変更しない。画像ID・相対パス・拡張子を検証し、任意ファイル指定・
symlink経由・パストラバーサル・任意コマンド実行を拒否する。
"""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path


IMAGE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
EXTENSION_RE = re.compile(r"^[A-Za-z0-9]{1,8}$")
IMAGE_REVIEWS_DIR = "annotations/image-reviews"
ALLOWED_IMAGE_EXTENSIONS = frozenset({"png", "jpg", "jpeg", "gif", "webp", "bmp", "tif", "tiff"})
DEFAULT_EDITOR_APP = "CLIP STUDIO PAINT.app"


class ImageReviewError(ValueError):
    """画像レビュー処理の失敗を表す。"""

    def __init__(self, message: str, *, error_code: str | None = None) -> None:
        super().__init__(message)
        self.error_code = error_code


@dataclass(frozen=True)
class ImageReviewResult:
    review_id: str
    image_id: str
    relative_path: str
    extension: str
    copy_path: str
    launched: bool
    warning: str = ""

    def to_payload(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "review_id": self.review_id,
            "image_id": self.image_id,
            "relative_path": self.relative_path,
            "extension": self.extension,
            "copy_path": self.copy_path,
            "launched": self.launched,
        }
        if self.warning:
            payload["warning"] = self.warning
        return payload


def create_image_review(
    root: Path,
    *,
    image_id: str,
    relative_path: str,
    extension: str,
    editor_app: str | None = None,
    launch_editor: bool = True,
) -> ImageReviewResult:
    """登録済み画像を複製し、画像編集ソフトで開く。"""
    root = Path(root)
    if root.is_symlink():
        raise ImageReviewError("bundle root must not be a symlink", error_code="image_review_symlink_rejected")
    if not IMAGE_ID_RE.fullmatch(image_id or ""):
        raise ImageReviewError("invalid image_id", error_code="image_review_invalid_image_id")
    if not isinstance(relative_path, str) or not relative_path:
        raise ImageReviewError("relative_path is required", error_code="image_review_invalid_path")
    requested = Path(relative_path)
    if requested.is_absolute() or any(part == ".." for part in requested.parts):
        raise ImageReviewError("relative_path must be a safe relative path", error_code="image_review_invalid_path")
    if requested.parts[:2] != ("assets", "images"):
        raise ImageReviewError("image must be a registered bundle asset under assets/images/", error_code="image_review_not_registered")
    _reject_symlink_components(root, requested)
    requested_source = root / requested
    if requested_source.is_file():
        try:
            if requested_source.stat().st_nlink != 1:
                raise ImageReviewError(
                    "registered image source must not be a hardlink",
                    error_code="image_review_hardlink_rejected",
                )
        except OSError as exc:
            raise ImageReviewError("failed to inspect image source", error_code="image_review_copy_failed") from exc
    registered_path, registered_extension, registered_mime = resolve_registered_image_asset(root, image_id)
    extension = _validate_extension(extension)
    if relative_path != registered_path or extension != registered_extension:
        raise ImageReviewError(
            "client image path or extension does not match the approved asset manifest",
            error_code="image_review_asset_mismatch",
        )
    relative_path = registered_path

    candidate = Path(relative_path)
    if candidate.is_absolute():
        raise ImageReviewError("relative_path must be relative", error_code="image_review_invalid_path")
    if any(part == ".." for part in candidate.parts):
        raise ImageReviewError(
            "relative_path must not contain parent traversal",
            error_code="image_review_invalid_path",
        )

    _reject_symlink_components(root, candidate)
    _reject_symlink_components(root, Path(IMAGE_REVIEWS_DIR))
    raw_source = root / candidate
    root = root.resolve()
    source = raw_source.resolve()
    try:
        source.relative_to(root)
    except ValueError:
        raise ImageReviewError(
            "relative_path must stay inside the bundle root",
            error_code="image_review_invalid_path",
        ) from None

    if not source.is_file():
        raise ImageReviewError("image file not found", error_code="image_review_image_not_found")
    try:
        source_stat = source.stat()
    except OSError as exc:
        raise ImageReviewError(
            f"failed to inspect image source: {exc}",
            error_code="image_review_copy_failed",
        ) from exc
    if source_stat.st_nlink != 1:
        raise ImageReviewError(
            "registered image source must not be a hardlink",
            error_code="image_review_hardlink_rejected",
        )

    detected_mime = _detect_image_mime(source)
    if detected_mime != registered_mime:
        raise ImageReviewError(
            "registered image MIME does not match source bytes",
            error_code="image_review_mime_mismatch",
        )

    try:
        source.relative_to(root / "assets" / "images")
    except ValueError:
        raise ImageReviewError(
            "image must be a registered bundle asset under assets/images/",
            error_code="image_review_not_registered",
        ) from None

    review_id = f"img_{uuid.uuid4().hex[:12]}"
    reviews_dir = root / IMAGE_REVIEWS_DIR
    reviews_dir.mkdir(parents=True, exist_ok=True)
    copy_path = reviews_dir / f"{review_id}.{extension.lower()}"
    _validate_new_copy_destination(copy_path)
    try:
        shutil.copy2(source, copy_path)
    except OSError as exc:
        raise ImageReviewError(f"failed to copy image: {exc}", error_code="image_review_copy_failed") from exc
    _verify_copy_integrity(source, copy_path)
    sidecar_path = copy_path.with_suffix(".json")
    sidecar_path.write_text(
        json.dumps(
            {
                "image_id": image_id,
                "source_path": registered_path,
                "extension": registered_extension,
                "mime": registered_mime,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    sidecar_path.chmod(0o600)

    launched = False
    warning = ""
    if launch_editor:
        launched, warning = _launch_editor(copy_path, editor_app)

    return ImageReviewResult(
        review_id=review_id,
        image_id=image_id,
        relative_path=relative_path,
        extension=extension,
        copy_path=f"{IMAGE_REVIEWS_DIR}/{review_id}.{extension}",
        launched=launched,
        warning=warning,
    )


def create_image_review_from_registered_asset(
    root: Path,
    *,
    image_id: str,
    editor_app: str | None = None,
    launch_editor: bool = True,
) -> ImageReviewResult:
    """renderer manifestで確定した表示画像だけをコピーする。

    HTTP境界ではクライアントのパス・拡張子を受け取らず、この関数だけを使う。
    """

    relative_path, extension, _ = resolve_registered_image_asset(root, image_id)
    return create_image_review(
        root,
        image_id=image_id,
        relative_path=relative_path,
        extension=extension,
        editor_app=editor_app,
        launch_editor=launch_editor,
    )


def open_image_review_copy(
    root: Path,
    *,
    image_id: str,
    relative_path: str,
    extension: str,
    editor_app: str | None = None,
    launch_editor: bool = True,
) -> ImageReviewResult:
    """保存済みの画像レビューコピーを検証し、画像編集ソフトで開く。"""
    if not IMAGE_ID_RE.fullmatch(image_id or ""):
        raise ImageReviewError("invalid image_id", error_code="image_review_invalid_image_id")
    normalized_extension = _validate_extension(extension)
    copy_path = resolve_image_review_copy(root, relative_path, expected_image_id=image_id)
    if copy_path.suffix.lower().lstrip(".") != normalized_extension:
        raise ImageReviewError(
            "image review copy extension does not match request",
            error_code="image_review_invalid_extension",
        )

    launched = False
    warning = ""
    if launch_editor:
        launched, warning = _launch_editor(copy_path, editor_app)

    return ImageReviewResult(
        review_id=copy_path.stem,
        image_id=image_id,
        relative_path=relative_path,
        extension=normalized_extension,
        copy_path=relative_path,
        launched=launched,
        warning=warning,
    )


def is_image_review_copy_path(relative_path: str) -> bool:
    """相対パスが保存済み画像レビューコピー配下を指すか判定する。"""
    candidate = Path(relative_path)
    try:
        candidate.relative_to(Path(IMAGE_REVIEWS_DIR))
    except ValueError:
        return False
    return True


def resolve_registered_image_asset(root: Path, image_id: str) -> tuple[str, str, str]:
    """renderer-manifestのimage_idから承認済みsourceだけを解決する。"""
    if not IMAGE_ID_RE.fullmatch(image_id or ""):
        raise ImageReviewError("invalid image_id", error_code="image_review_invalid_image_id")
    root = Path(root)
    manifest_path = root / "renderer-manifest.json"
    index_path = root / "index.html"
    if root.is_symlink() or manifest_path.is_symlink() or not manifest_path.is_file() or not index_path.is_file():
        raise ImageReviewError("renderer image manifest is unavailable", error_code="image_review_manifest_missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ImageReviewError("renderer image manifest is invalid", error_code="image_review_manifest_invalid") from exc
    records = [
        item for item in manifest.get("image_assets", [])
        if isinstance(item, dict) and item.get("image_id") == image_id
    ]
    if len(records) != 1:
        raise ImageReviewError("image_id is not a displayed bundle asset", error_code="image_review_not_registered")
    record = records[0]
    relative_path = record.get("path")
    extension = record.get("extension")
    mime = record.get("mime")
    if not isinstance(relative_path, str) or not isinstance(extension, str) or not isinstance(mime, str):
        raise ImageReviewError("renderer image manifest record is invalid", error_code="image_review_manifest_invalid")
    normalized_extension = _validate_extension(extension)
    candidate = Path(relative_path)
    if candidate.is_absolute() or ".." in candidate.parts or candidate.parts[:2] != ("assets", "images"):
        raise ImageReviewError("renderer image manifest path is invalid", error_code="image_review_invalid_path")
    if candidate.suffix.lower().lstrip(".") != normalized_extension:
        raise ImageReviewError("renderer image extension is inconsistent", error_code="image_review_invalid_extension")
    _reject_symlink_components(root, candidate)
    source = root / candidate
    try:
        resolved_root = root.resolve(strict=True)
        resolved_source = source.resolve(strict=True)
        resolved_source.relative_to(resolved_root / "assets" / "images")
        metadata = resolved_source.stat()
        html = index_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError, ValueError) as exc:
        raise ImageReviewError("renderer image asset is unavailable", error_code="image_review_image_not_found") from exc
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1 or metadata.st_uid != os.getuid():
        raise ImageReviewError("renderer image asset has unsafe file identity", error_code="image_review_hardlink_rejected")
    if f'src="{relative_path}"' not in html:
        raise ImageReviewError("renderer image asset is not displayed", error_code="image_review_not_registered")
    if _detect_image_mime(resolved_source) != mime:
        raise ImageReviewError("renderer image asset MIME is invalid", error_code="image_review_mime_mismatch")
    return relative_path, normalized_extension, mime


def _detect_image_mime(path: Path) -> str:
    """拡張子ではなく内容signatureから画像MIMEを判定する。"""
    data = path.read_bytes()[:16]
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"BM"):
        return "image/bmp"
    if data.startswith((b"II*\x00", b"MM\x00*")):
        return "image/tiff"
    return "application/octet-stream"


def _launch_editor(copy_path: Path, editor_app: str | None) -> tuple[bool, str]:
    """設定された画像編集ソフトを起動する。

    戻り値は (起動成功, 警告メッセージ)。失敗しても例外は投げず、
    失敗理由を文字列で返す。

    ``image_editor_app`` はアプリ名だけを受け付け、LaunchServices に解決を
    委ねる。絶対パスやパス区切り文字を受け付けないことで、設定値から
    任意のファイルを指定できないようにする。
    """
    app_name = _normalized_editor_app_name(editor_app)
    if app_name is None:
        invalid_value = editor_app or DEFAULT_EDITOR_APP
        return False, f"invalid editor application: {invalid_value!r}"
    return _run_open(app_name, copy_path)


def is_valid_editor_app_name(value: object) -> bool:
    """設定値が安全なアプリ名（必要なら `.app` を補完可能）か判定する。"""
    return isinstance(value, str) and bool(value) and _normalized_editor_app_name(value) is not None


def _normalized_editor_app_name(editor_app: str | None) -> str | None:
    """アプリ名を正規化する。不正値は `None` を返す。"""
    app_name = editor_app or DEFAULT_EDITOR_APP
    if not isinstance(app_name, str):
        return None
    if not app_name.endswith(".app"):
        app_name = f"{app_name}.app"
    if not _safe_app_component(app_name):
        return None
    return app_name


def _verify_copy_integrity(source: Path, copy_path: Path) -> None:
    """コピー先ファイルの整合性を検証する。

    コピー先が存在し、サイズが 0 より大きく、コピー元とバイト列が一致する
    ことを確認する。不一致なら ImageReviewError を投げる。
    """
    try:
        if not copy_path.is_file():
            raise ImageReviewError(
                "copied image file not found",
                error_code="image_review_copy_failed",
            )
        if copy_path.stat().st_size == 0:
            raise ImageReviewError(
                "copied image file is empty",
                error_code="image_review_copy_failed",
            )
        if source.read_bytes() != copy_path.read_bytes():
            raise ImageReviewError(
                "copied image bytes do not match source",
                error_code="image_review_copy_failed",
            )
    except OSError as exc:
        raise ImageReviewError(f"failed to copy image: {exc}", error_code="image_review_copy_failed") from exc


def _reject_symlink_components(root: Path, relative_path: Path) -> None:
    """rootから相対パスまでの既存componentにsymlinkがないことを確認する。"""
    current = root
    for part in relative_path.parts:
        current /= part
        if current.is_symlink():
            raise ImageReviewError(
                "image review path must not contain symlinks",
                error_code="image_review_symlink_rejected",
            )


def _validate_new_copy_destination(copy_path: Path) -> None:
    """UUID衝突・既存hardlink・非regular宛先をcopy前に拒否する。"""
    if copy_path.is_symlink():
        raise ImageReviewError(
            "image review copy destination must not be a symlink",
            error_code="image_review_symlink_rejected",
        )
    try:
        destination_stat = copy_path.stat()
    except FileNotFoundError:
        return
    except OSError as exc:
        raise ImageReviewError(
            f"failed to inspect image review destination: {exc}",
            error_code="image_review_copy_failed",
        ) from exc
    if not stat.S_ISREG(destination_stat.st_mode):
        raise ImageReviewError(
            "image review copy destination must be a regular file",
            error_code="image_review_copy_collision",
        )
    if destination_stat.st_nlink != 1:
        raise ImageReviewError(
            "image review copy destination must not be a hardlink",
            error_code="image_review_hardlink_rejected",
        )
    raise ImageReviewError(
        "image review copy destination already exists",
        error_code="image_review_copy_collision",
    )


def _validate_extension(extension: str) -> str:
    """画像拡張子を検証して小文字で返す。"""
    if not EXTENSION_RE.fullmatch(extension or ""):
        raise ImageReviewError("invalid extension", error_code="image_review_invalid_extension")
    normalized = extension.lower()
    if normalized not in ALLOWED_IMAGE_EXTENSIONS:
        raise ImageReviewError(
            f"unsupported image extension: {extension}",
            error_code="image_review_unsupported_extension",
        )
    return normalized


def _safe_app_component(value: str) -> bool:
    """アプリ名にパス区切り・親参照・シェルメタ文字がないことを確認する。"""
    if not value or ".." in value or "/" in value or "\\" in value:
        return False
    # 許可文字をアプリ名で通常使う文字に限定し、シェルメタ文字をまとめて拒否する。
    return all(character.isalnum() or character in " ._-" for character in value)


def _run_open(app_name: str, copy_path: Path) -> tuple[bool, str]:
    """`open` を実行し、(成功, 警告) を返す。"""
    try:
        completed = subprocess.run(
            ["/usr/bin/open", "-a", app_name, str(copy_path.resolve())],
            shell=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
            check=False,
            timeout=30,
        )
        if completed.returncode == 0:
            return True, ""
    except subprocess.TimeoutExpired:
        return False, "画像編集ソフトの起動がタイムアウトしました。コピーは保持されています。「画像を開く」で再試行してください。"
    except (OSError, ValueError):
        pass
    # OSのstderrや例外に含まれ得るローカルパスをブラウザへ転送しない。
    return False, "画像編集ソフトの起動に失敗しました。設定したアプリが利用可能か確認し、「画像を開く」で再試行してください。コピーは保持されています。"


def resolve_image_review_copy(
    root: Path,
    relative_path: str,
    *,
    expected_image_id: str | None = None,
) -> Path:
    """保存済み画像レビューコピーのパスを検証して返す。"""
    root = Path(root)
    if root.is_symlink():
        raise ImageReviewError("bundle root must not be a symlink", error_code="image_review_symlink_rejected")
    candidate = Path(relative_path)
    if candidate.is_absolute():
        raise ImageReviewError("relative_path must be relative", error_code="image_review_invalid_path")
    if any(part == ".." for part in candidate.parts):
        raise ImageReviewError(
            "relative_path must not contain parent traversal",
            error_code="image_review_invalid_path",
        )
    raw_candidate = root / candidate
    current = root
    for part in candidate.parts:
        current /= part
        if current.is_symlink():
            raise ImageReviewError(
                "image review path must not contain symlinks",
                error_code="image_review_symlink_rejected",
            )

    root = root.resolve()
    resolved = raw_candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        raise ImageReviewError(
            "relative_path must stay inside the bundle root",
            error_code="image_review_invalid_path",
        ) from None
    try:
        resolved.relative_to(root / IMAGE_REVIEWS_DIR)
    except ValueError:
        raise ImageReviewError(
            f"relative_path must stay under {IMAGE_REVIEWS_DIR}/",
            error_code="image_review_invalid_path",
        ) from None
    if not resolved.is_file():
        raise ImageReviewError("image copy not found", error_code="image_review_image_not_found")
    try:
        if resolved.stat().st_nlink != 1:
            raise ImageReviewError(
                "image review copy must not be a hardlink",
                error_code="image_review_hardlink_rejected",
            )
    except OSError as exc:
        raise ImageReviewError(
            f"failed to inspect image review copy: {exc}",
            error_code="image_review_copy_failed",
        ) from exc
    if resolved.suffix.lower().lstrip(".") not in ALLOWED_IMAGE_EXTENSIONS:
        raise ImageReviewError(
            "image review copy must be an allowed image file",
            error_code="image_review_invalid_path",
        )
    sidecar = resolved.with_suffix(".json")
    if sidecar.is_symlink() or not sidecar.is_file():
        raise ImageReviewError(
            "image review authorization sidecar is missing",
            error_code="image_review_authorization_missing",
        )
    try:
        sidecar_metadata = sidecar.stat()
        authorization = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ImageReviewError(
            "image review authorization sidecar is invalid",
            error_code="image_review_authorization_invalid",
        ) from exc
    if sidecar_metadata.st_nlink != 1 or sidecar_metadata.st_uid != os.getuid():
        raise ImageReviewError(
            "image review authorization sidecar identity is unsafe",
            error_code="image_review_authorization_invalid",
        )
    if expected_image_id is not None and authorization.get("image_id") != expected_image_id:
        raise ImageReviewError(
            "image review copy image_id does not match authorization",
            error_code="image_review_authorization_mismatch",
        )
    return resolved
