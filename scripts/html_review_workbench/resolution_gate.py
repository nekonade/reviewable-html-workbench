"""Resolution gate: block document edits while clarification threads are unresolved."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.html_review_workbench.comment_store import CommentStore, resolve_expected_document_id
from scripts.html_review_workbench.ingest_review import DEFAULT_STATE_PATH, classify_thread


@dataclass(frozen=True)
class GateResult:
    gate: str
    blocking_threads: list[dict[str, Any]]
    resolved_actionable: list[dict[str, Any]]
    error_code: str | None = None

    def to_payload(self) -> dict[str, Any]:
        result: dict[str, Any] = {"gate": self.gate}
        if self.error_code:
            result["error_code"] = self.error_code
        if self.blocking_threads:
            result["blocking_threads"] = self.blocking_threads
        if self.resolved_actionable:
            result["resolved_actionable"] = self.resolved_actionable
        return result


def check_gate(
    root: Path,
    comments_path: str = "annotations/comments.json",
    state_path: str = DEFAULT_STATE_PATH,
) -> GateResult:
    """Check whether the resolution gate is open or blocked.

    The gate is **blocked** when any thread classified as ``needs_clarification``
    has a status other than ``resolved``.  When the gate is open, the result
    includes the list of resolved threads that were classified ``actionable``
    (candidates for document modification).
    """
    root = root.resolve()
    expected_document_id = resolve_expected_document_id(root)
    store = CommentStore(root, comments_path)
    payload = store.read(expected_document_id)

    state = _load_state(root, state_path)

    if not payload.get("comments"):
        verification = state.get("review_verification") if isinstance(state, dict) else None
        confirmation_status = verification.get("status") if isinstance(verification, dict) else None
        if confirmation_status == "confirmed_empty" and state.get("document_id") == expected_document_id:
            return GateResult(gate="open", blocking_threads=[], resolved_actionable=[])
        return GateResult(
            gate="blocked",
            blocking_threads=[],
            resolved_actionable=[],
            error_code="review_not_verified",
        )

    blocking: list[dict[str, Any]] = []
    resolved_actionable: list[dict[str, Any]] = []

    for thread in payload.get("comments", []):
        if thread.get("draft") is True:
            # 下書きは保存されるまでレビュー取り込み・解決ゲートの対象外
            continue
        thread_id = thread.get("id", "")
        status = thread.get("status", "")
        classification_entry = _get_classification_entry(thread, state)
        classification = classification_entry.get("classification", "")

        if classification == "needs_clarification" and status != "resolved":
            blocking.append({"thread_id": thread_id, "status": status})
        elif classification == "actionable" and status == "resolved":
            item: dict[str, Any] = {"thread_id": thread_id}
            choice_response = classification_entry.get("choice_response")
            if isinstance(choice_response, dict):
                item["choice_response"] = choice_response
            resolved_actionable.append(item)

    gate = "blocked" if blocking else "open"
    return GateResult(
        gate=gate,
        blocking_threads=blocking,
        resolved_actionable=resolved_actionable,
    )


def try_check_gate(
    root: Path,
    comments_path: str = "annotations/comments.json",
    state_path: str = DEFAULT_STATE_PATH,
) -> GateResult | None:
    try:
        return check_gate(root, comments_path=comments_path, state_path=state_path)
    except Exception:
        return None


def _get_classification_entry(thread: dict[str, Any], state: dict[str, Any] | None) -> dict[str, Any]:
    """state cacheを使い、choice snapshotがある場合は最新threadから再分類する。"""
    if isinstance(thread.get("choice_response"), dict):
        return classify_thread(thread)
    if state:
        for entry in state.get("classifications", []):
            if isinstance(entry, dict) and entry.get("comment_id") == thread.get("id"):
                return entry
    return classify_thread(thread)


def _load_state(root: Path, state_path: str) -> dict[str, Any] | None:
    path = root / state_path
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
