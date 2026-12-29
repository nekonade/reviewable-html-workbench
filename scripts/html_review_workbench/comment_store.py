"""Read and write review comments inside a generated HTML bundle."""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.html_review_workbench.common import (
    COMMENTS_SCHEMA_PATH,
    now_iso,
    resolve_bundle_json_path as _resolve_bundle_json_path,
    write_json,
)
from scripts.html_review_workbench.image_review import IMAGE_REVIEWS_DIR
from scripts.html_review_workbench.schema_validation import validate


DEFAULT_COMMENTS_PATH = "annotations/comments.json"
DEFAULT_STATUS = "needs_agent_review"


class CommentStoreError(ValueError):
    """Raised when comment data or storage configuration is invalid."""

    def __init__(self, message: str, *, error_code: str | None = None) -> None:
        super().__init__(message)
        self.error_code = error_code


@dataclass(frozen=True)
class CommentStore:
    root: Path
    comments_path: str = DEFAULT_COMMENTS_PATH

    def __post_init__(self) -> None:
        object.__setattr__(self, "root", self.root.resolve())
        object.__setattr__(self, "path", resolve_comments_path(self.root, self.comments_path))

    def read(self, document_id: str) -> dict[str, Any]:
        if not self.path.is_file():
            return empty_comments(document_id)
        payload = self._read_existing()
        validate_comments_identity(payload, document_id)
        return payload

    def initialize(self, document_id: str) -> Path:
        """新規作成または安全な空ファイル移行で期待IDを確立する。"""
        if not self.path.is_file():
            self.write(empty_comments(document_id), expected_document_id=document_id)
            return self.path

        payload = self._read_existing()
        current_document_id = payload["document_id"]
        comments = payload["comments"]
        if current_document_id == document_id:
            validate_comments_identity(payload, document_id)
            return self.path
        if comments:
            raise _document_id_mismatch(document_id, current_document_id)

        migrated = dict(payload)
        migrated["document_id"] = document_id
        self.write(migrated, expected_document_id=document_id)
        return self.path

    def write(
        self,
        payload: dict[str, Any],
        *,
        expected_document_id: str | None = None,
    ) -> Path:
        validate_comments_payload(payload)
        validate_comments_identity(payload, expected_document_id or str(payload["document_id"]))
        _write_json_atomic(self.path, payload)
        return self.path

    def _read_existing(self) -> dict[str, Any]:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise CommentStoreError("comments file is invalid JSON") from exc
        validate_comments_payload(payload)
        return payload

    def add_thread(
        self,
        *,
        document_id: str,
        block_id: str,
        selected_text: str,
        comment: str,
        prefix: str = "",
        suffix: str = "",
        status: str = DEFAULT_STATUS,
        created_at: str | None = None,
    ) -> dict[str, Any]:
        payload = self.read(document_id)
        thread = make_thread(
            document_id=document_id,
            block_id=block_id,
            selected_text=selected_text,
            comment=comment,
            prefix=prefix,
            suffix=suffix,
            status=status,
            created_at=created_at,
        )
        payload["comments"].append(thread)
        self.write(payload)
        return thread

    def add_image_review(
        self,
        *,
        document_id: str,
        block_id: str,
        image_id: str,
        relative_path: str,
        extension: str,
        comment: str = "",
        status: str = DEFAULT_STATUS,
        created_at: str | None = None,
    ) -> dict[str, Any]:
        """画像レビュー用の下書きスレッドを追加する。"""
        payload = self.read(document_id)
        thread = make_image_review_thread(
            document_id=document_id,
            block_id=block_id,
            image_id=image_id,
            relative_path=relative_path,
            extension=extension,
            comment=comment,
            status=status,
            created_at=created_at,
        )
        payload["comments"].append(thread)
        self.write(payload)
        return thread

    def add_reply(
        self,
        *,
        document_id: str,
        thread_id: str,
        author: str,
        role: str,
        kind: str,
        body: str,
        created_at: str | None = None,
    ) -> dict[str, Any]:
        payload = self.read(document_id)
        thread = _find_thread(payload, thread_id)
        reply = make_reply(author=author, role=role, kind=kind, body=body, created_at=created_at)
        thread["replies"].append(reply)
        thread["status"] = _status_after_reply(role)
        self.write(payload)
        return reply

    def update_status(self, *, document_id: str, thread_id: str, status: str) -> dict[str, Any]:
        payload = self.read(document_id)
        thread = _find_thread(payload, thread_id)
        thread["status"] = status
        self.write(payload)
        return thread


def empty_comments(document_id: str) -> dict[str, Any]:
    if not isinstance(document_id, str) or not document_id:
        raise CommentStoreError("document_id is required")
    return {
        "schema_version": "1.0",
        "document_id": document_id,
        "comments": [],
    }


def make_thread(
    *,
    document_id: str,
    block_id: str,
    selected_text: str,
    comment: str,
    prefix: str = "",
    suffix: str = "",
    status: str = DEFAULT_STATUS,
    created_at: str | None = None,
) -> dict[str, Any]:
    payload = {
        "id": f"cmt_{_new_id()}",
        "document_id": document_id,
        "block_id": block_id,
        "selected_text": selected_text,
        "prefix": prefix,
        "suffix": suffix,
        "comment": comment,
        "status": status,
        "created_at": created_at or now_iso(),
        "replies": [],
    }
    validate_comments_payload({"schema_version": "1.0", "document_id": document_id, "comments": [payload]})
    return payload


def make_image_review_thread(
    *,
    document_id: str,
    block_id: str,
    image_id: str,
    relative_path: str,
    extension: str,
    comment: str = "",
    status: str = DEFAULT_STATUS,
    created_at: str | None = None,
) -> dict[str, Any]:
    """画像レビュー用の下書きスレッドを作る。"""
    payload = {
        "id": f"cmt_{_new_id()}",
        "document_id": document_id,
        "block_id": block_id,
        "selected_text": "",
        "prefix": "",
        "suffix": "",
        "anchor": {"kind": "image", "image_id": image_id},
        "image_review": {
            "image_id": image_id,
            "relative_path": relative_path,
            "extension": extension,
        },
        "comment": comment,
        "status": status,
        "draft": True,
        "created_at": created_at or now_iso(),
        "replies": [],
    }
    validate_comments_payload({"schema_version": "1.0", "document_id": document_id, "comments": [payload]})
    return payload


def make_reply(*, author: str, role: str, kind: str, body: str, created_at: str | None = None) -> dict[str, Any]:
    payload = {
        "id": f"reply_{_new_id()}",
        "author": author,
        "role": role,
        "kind": kind,
        "body": body,
        "created_at": created_at or now_iso(),
    }
    schema = _comments_schema()["properties"]["comments"]["items"]["properties"]["replies"]["items"]
    errors = validate(payload, schema)
    if errors:
        raise CommentStoreError("; ".join(f"{error.path}: {error.message}" for error in errors))
    return payload


def validate_comments_payload(payload: dict[str, Any]) -> None:
    errors = validate(payload, _comments_schema())
    if errors:
        raise CommentStoreError("; ".join(f"{error.path}: {error.message}" for error in errors))
    semantic_errors = _validate_comment_semantics(payload)
    if semantic_errors:
        raise CommentStoreError("; ".join(semantic_errors))


def _validate_comment_semantics(payload: dict[str, Any]) -> list[str]:
    """JSON Schemaだけでは表しにくいanchor種別と選択肢の整合性を検証する。"""
    errors: list[str] = []
    comments = payload.get("comments")
    if not isinstance(comments, list):
        return errors
    for index, thread in enumerate(comments):
        if not isinstance(thread, dict):
            continue
        path = f"$.comments[{index}]"
        selected_text = thread.get("selected_text")
        comment = thread.get("comment")
        anchor = thread.get("anchor")
        is_position = isinstance(anchor, dict) and anchor.get("kind") == "position"
        is_image = isinstance(anchor, dict) and anchor.get("kind") == "image"
        choice = thread.get("choice_response")
        image_review = thread.get("image_review")
        is_draft = thread.get("draft") is True

        if is_position:
            if selected_text != "":
                errors.append(f"{path}.selected_text: position comments must use an empty selected_text")
            if not isinstance(thread.get("prefix"), str) or not isinstance(thread.get("suffix"), str):
                errors.append(f"{path}: position comments require prefix and suffix context strings")
            if choice is not None:
                errors.append(f"{path}.choice_response: position comments cannot contain a choice response")
            if image_review is not None:
                errors.append(f"{path}.image_review: position comments cannot contain an image review")
        elif is_image:
            if selected_text != "":
                errors.append(f"{path}.selected_text: image comments must use an empty selected_text")
            if choice is not None:
                errors.append(f"{path}.choice_response: image comments cannot contain a choice response")
            if not isinstance(image_review, dict):
                errors.append(f"{path}.image_review: image comments require an image_review object")
            else:
                image_id = image_review.get("image_id")
                anchor_image_id = anchor.get("image_id") if isinstance(anchor, dict) else None
                if image_id != anchor_image_id:
                    errors.append(f"{path}.image_review.image_id: must match anchor.image_id")
                if not isinstance(image_review.get("relative_path"), str) or not image_review.get("relative_path"):
                    errors.append(f"{path}.image_review.relative_path: is required")
                else:
                    relative_path = image_review["relative_path"]
                    candidate = Path(relative_path)
                    if candidate.is_absolute() or any(part == ".." for part in candidate.parts):
                        errors.append(
                            f"{path}.image_review.relative_path: must be a relative path without parent traversal"
                        )
                    else:
                        review_dir = Path(IMAGE_REVIEWS_DIR)
                        try:
                            candidate.relative_to(review_dir)
                        except ValueError:
                            errors.append(
                                f"{path}.image_review.relative_path: must stay under {IMAGE_REVIEWS_DIR}/"
                            )
                if not isinstance(image_review.get("extension"), str) or not image_review.get("extension"):
                    errors.append(f"{path}.image_review.extension: is required")
            if not is_draft and (not isinstance(comment, str) or not comment.strip()):
                errors.append(f"{path}.comment: a saved image review requires a comment body")
        elif not isinstance(selected_text, str) or not selected_text:
            errors.append(f"{path}.selected_text: range and block comments require selected text")

        if isinstance(anchor, dict) and not is_position:
            start = anchor.get("start")
            end = anchor.get("end")
            if isinstance(start, int) and isinstance(end, int) and end <= start:
                errors.append(f"{path}.anchor: range anchor end must be greater than start")

        if choice is None and not is_image:
            if not isinstance(comment, str) or not comment.strip():
                errors.append(f"{path}.comment: a normal comment body is required")
            continue
        if not isinstance(choice, dict):
            continue

        options = choice.get("options")
        selected_ids = choice.get("selected_option_ids")
        selection_mode = choice.get("selection_mode")
        if not isinstance(options, list) or not isinstance(selected_ids, list):
            continue
        option_ids: list[str] = []
        for option_index, option in enumerate(options):
            if not isinstance(option, dict):
                continue
            option_id = option.get("id")
            if isinstance(option_id, str):
                if option_id in option_ids:
                    errors.append(
                        f"{path}.choice_response.options[{option_index}].id: duplicate option id {option_id!r}"
                    )
                option_ids.append(option_id)
        if len(selected_ids) != len(set(item for item in selected_ids if isinstance(item, str))):
            errors.append(f"{path}.choice_response.selected_option_ids: duplicate selections are not allowed")
        unknown_ids = [item for item in selected_ids if item not in option_ids]
        if unknown_ids:
            errors.append(
                f"{path}.choice_response.selected_option_ids: unknown option ids {unknown_ids!r}"
            )
        if selection_mode == "single" and len(selected_ids) != 1:
            errors.append(f"{path}.choice_response.selected_option_ids: single choice requires exactly one selection")
        if selection_mode == "multiple" and not selected_ids:
            errors.append(f"{path}.choice_response.selected_option_ids: multiple choice requires at least one selection")
    return errors


def validate_comments_identity(payload: dict[str, Any], expected_document_id: str) -> None:
    """親IDと全スレッドIDが期待IDに一致することを検証する。"""
    if not isinstance(expected_document_id, str) or not expected_document_id:
        raise CommentStoreError(
            "expected document_id is required",
            error_code="comments_document_id_unavailable",
        )
    actual_document_id = payload.get("document_id")
    if actual_document_id != expected_document_id:
        raise _document_id_mismatch(expected_document_id, actual_document_id)
    for thread in payload.get("comments", []):
        if isinstance(thread, dict) and thread.get("document_id") != expected_document_id:
            raise _document_id_mismatch(expected_document_id, thread.get("document_id"))


def resolve_expected_document_id(root: Path, model_path: Path | None = None) -> str:
    """model指定時はmodel、未指定時はmanifestから正本IDを解決する。"""
    if model_path is not None:
        return _read_model_document_id(model_path.resolve())
    manifest_path = root.resolve() / "renderer-manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CommentStoreError(
            "renderer manifest does not contain a valid document_id",
            error_code="comments_document_id_unavailable",
        ) from exc
    document = manifest.get("document") if isinstance(manifest, dict) else None
    document_id = document.get("id") if isinstance(document, dict) else None
    if not isinstance(document_id, str) or not document_id:
        raise CommentStoreError(
            "renderer manifest does not contain a valid document_id",
            error_code="comments_document_id_unavailable",
        )
    return document_id


def _read_model_document_id(model_path: Path) -> str:
    try:
        model = json.loads(model_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CommentStoreError(
            "document model does not contain a valid document_id",
            error_code="comments_document_id_unavailable",
        ) from exc
    document_id = model.get("document_id") if isinstance(model, dict) else None
    if not isinstance(document_id, str) or not document_id:
        raise CommentStoreError(
            "document model does not contain a valid document_id",
            error_code="comments_document_id_unavailable",
        )
    return document_id


def _document_id_mismatch(expected: str, actual: object) -> CommentStoreError:
    return CommentStoreError(
        f"comments document_id mismatch: expected {expected!r}, found {actual!r}",
        error_code="comments_document_id_mismatch",
    )


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    """同一ディレクトリ内の一時ファイルから原子的に置換する。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        write_json(temporary, payload)
        os.replace(temporary, path)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def resolve_comments_path(root: Path, comments_path: str = DEFAULT_COMMENTS_PATH) -> Path:
    return _resolve_bundle_json_path(root, comments_path, label="comments", error=CommentStoreError)


def _comments_schema() -> dict[str, Any]:
    return json.loads(COMMENTS_SCHEMA_PATH.read_text(encoding="utf-8"))


def _find_thread(payload: dict[str, Any], thread_id: str) -> dict[str, Any]:
    for thread in payload.get("comments", []):
        if isinstance(thread, dict) and thread.get("id") == thread_id:
            return thread
    raise CommentStoreError(f"comment thread not found: {thread_id}")


def _status_after_reply(role: str) -> str:
    if role == "agent":
        return "needs_user_reply"
    if role == "user":
        return "needs_agent_review"
    return DEFAULT_STATUS


def _new_id() -> str:
    return uuid.uuid4().hex[:12]
