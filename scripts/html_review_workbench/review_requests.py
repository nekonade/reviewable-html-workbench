"""AI定義の選択肢レビュー要求を検証し、安全にブラウザへ渡す。"""

from __future__ import annotations

import json
from html.parser import HTMLParser
from typing import Any


class _VisibleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._ignored_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style"}:
            self._ignored_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style"} and self._ignored_depth:
            self._ignored_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self._ignored_depth:
            self.parts.append(data)


def validate_document_review_requests(model: object) -> list[str]:
    """request ID、候補ID、対象文字列の一意な位置を検証する。"""
    if not isinstance(model, dict):
        return []
    blocks = model.get("blocks")
    if not isinstance(blocks, list):
        return []

    errors: list[str] = []
    request_locations: dict[str, str] = {}
    for block_index, block in enumerate(blocks):
        if not isinstance(block, dict):
            continue
        requests = block.get("review_requests")
        if requests is None:
            continue
        block_id = str(block.get("id") or f"#{block_index + 1}")
        if not isinstance(requests, list):
            continue
        block_text = _block_visible_text(block)
        for request_index, request in enumerate(requests):
            path = f"block {block_id} review_requests[{request_index}]"
            if not isinstance(request, dict):
                continue
            request_id = request.get("id")
            if isinstance(request_id, str) and request_id:
                previous = request_locations.get(request_id)
                if previous is not None:
                    errors.append(f"{path} duplicates review request id {request_id!r} from {previous}")
                else:
                    request_locations[request_id] = path

            options = request.get("options")
            if isinstance(options, list):
                option_ids: set[str] = set()
                for option_index, option in enumerate(options):
                    if not isinstance(option, dict):
                        continue
                    option_id = option.get("id")
                    if isinstance(option_id, str) and option_id:
                        if option_id in option_ids:
                            errors.append(f"{path} duplicates option id {option_id!r} at options[{option_index}]")
                        option_ids.add(option_id)

            target = request.get("target")
            if not isinstance(target, dict):
                continue
            target_text = target.get("text")
            if not isinstance(target_text, str) or not target_text:
                continue
            prefix = target.get("prefix", "")
            suffix = target.get("suffix", "")
            if not isinstance(prefix, str) or not isinstance(suffix, str):
                continue
            occurrences = _occurrences(block_text, target_text)
            matches = [
                offset
                for offset in occurrences
                if block_text[:offset].endswith(prefix)
                and block_text[offset + len(target_text) :].startswith(suffix)
            ]
            if not occurrences:
                errors.append(f"{path} target text was not found in the rendered block text")
            elif len(matches) != 1:
                errors.append(
                    f"{path} target is ambiguous; prefix/suffix must identify exactly one occurrence (matched {len(matches)})"
                )
    return errors


def review_requests_payload(model: object) -> dict[str, object]:
    """ブラウザ用のblock別request payloadを返す。"""
    blocks_payload: dict[str, list[dict[str, Any]]] = {}
    if isinstance(model, dict) and isinstance(model.get("blocks"), list):
        for block in model["blocks"]:
            if not isinstance(block, dict):
                continue
            block_id = block.get("id")
            requests = block.get("review_requests")
            if isinstance(block_id, str) and isinstance(requests, list) and requests:
                blocks_payload[block_id] = requests
    return {"schema_version": "1.0", "blocks": blocks_payload}


def review_requests_json(model: object) -> str:
    """HTML script要素内で終端解釈されないJSONを生成する。"""
    serialized = json.dumps(review_requests_payload(model), ensure_ascii=False, separators=(",", ":"))
    return serialized.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")


def _block_visible_text(block: dict[str, Any]) -> str:
    parts = [str(block.get("title") or "")]
    if block.get("type") == "html":
        parser = _VisibleTextParser()
        parser.feed(str(block.get("content") or ""))
        parser.close()
        parts.extend(parser.parts)
    else:
        if block.get("type") == "callout":
            parts.append(str(block.get("callout_title") or ""))
        parts.append(str(block.get("content") or ""))
    return "".join(parts)


def _occurrences(text: str, needle: str) -> list[int]:
    offsets: list[int] = []
    start = text.find(needle)
    while start >= 0:
        offsets.append(start)
        start = text.find(needle, start + 1)
    return offsets
