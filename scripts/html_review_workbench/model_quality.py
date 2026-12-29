"""Quality checks for agent-designed document models."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from scripts.html_review_workbench.diagram_planner import diagram_source
from scripts.html_review_workbench.palette import validate_palette
from scripts.html_review_workbench.review_requests import validate_document_review_requests
from scripts.html_review_workbench.schema_validation import validate


DEPRECATED_RENDERER_TYPES = frozenset({"section", "text", "table"})
HTML_TAG_RE = re.compile(r"<[A-Za-z][^>]*>")
_URL_SCHEME_ATTRIBUTES = frozenset({"href", "xlink:href", "action", "formaction"})
_UNTRUSTED_EMBED_TAGS = frozenset({"iframe", "frame", "frameset", "object", "embed", "base"})
_RESOURCE_ATTRIBUTES = {
    "img": frozenset({"src", "srcset"}),
    "video": frozenset({"src", "srcset", "poster"}),
    "audio": frozenset({"src", "srcset", "poster"}),
    "source": frozenset({"src", "srcset"}),
    "track": frozenset({"src"}),
    "iframe": frozenset({"src"}),
    "frame": frozenset({"src"}),
    "embed": frozenset({"src"}),
    "object": frozenset({"data"}),
    "image": frozenset({"href", "xlink:href"}),
    "feimage": frozenset({"href", "xlink:href"}),
    "use": frozenset({"href", "xlink:href"}),
}
# HTML/SVGのlegacy・lazy resource属性も未知要素上で見落とさない。
_GENERIC_RESOURCE_ATTRIBUTES = frozenset(
    {"src", "srcset", "poster", "data-src", "data-srcset", "data-poster", "background", "lowsrc", "imagesrcset"}
)
# SVG presentation属性はCSSのurl()を値として受け取るため、escapeも許可しない。
_CSS_PRESENTATION_ATTRIBUTES = frozenset(
    {
        "alignment-baseline", "baseline-shift", "clip", "clip-path", "clip-rule", "color",
        "color-interpolation", "color-interpolation-filters", "color-profile", "color-rendering",
        "cursor", "direction", "display", "dominant-baseline", "fill", "fill-opacity", "fill-rule",
        "filter", "flood-color", "flood-opacity", "font-family", "font-size", "font-size-adjust",
        "font-stretch", "font-style", "font-variant", "font-weight", "glyph-orientation-horizontal",
        "glyph-orientation-vertical", "image-rendering", "kerning", "letter-spacing", "lighting-color",
        "marker-end", "marker-mid", "marker-start", "mask", "opacity", "overflow", "paint-order",
        "pointer-events", "shape-rendering", "stop-color", "stop-opacity", "stroke", "stroke-dasharray",
        "stroke-dashoffset", "stroke-linecap", "stroke-linejoin", "stroke-miterlimit", "stroke-opacity",
        "stroke-width", "text-anchor", "text-decoration", "text-rendering", "unicode-bidi", "vector-effect",
        "visibility", "word-spacing", "writing-mode",
    }
)
_HTML_LEADING_WHITESPACE = "\u0000\u0001\u0002\u0003\u0004\u0005\u0006\u0007\u0008\u0009\u000a\u000b\u000c\u000d\u000e\u000f\u0010\u0011\u0012\u0013\u0014\u0015\u0016\u0017\u0018\u0019\u001a\u001b\u001c\u001d\u001e\u001f\u0020"
_CSS_URL_RE = re.compile(
    r"url\s*\(\s*(?:(['\"])(.*?)\1|([^)]*))\s*\)",
    flags=re.IGNORECASE | re.DOTALL,
)
_CSS_IMPORT_RE = re.compile(r"@import\b([^;]*)", flags=re.IGNORECASE | re.DOTALL)
DOCUMENT_MODEL_SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas" / "document-model.schema.json"


@dataclass(frozen=True)
class ModelQualityResult:
    ok: bool
    errors: list[str]
    warnings: list[str]

    def to_payload(self) -> dict[str, object]:
        return {
            "ok": self.ok,
            "errors": self.errors,
            "warnings": self.warnings,
        }


def check_model_quality(model_path: Path) -> ModelQualityResult:
    errors: list[str] = []
    warnings: list[str] = []

    try:
        model = json.loads(model_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return ModelQualityResult(ok=False, errors=[f"document model is invalid JSON: {exc}"], warnings=[])
    except OSError as exc:
        return ModelQualityResult(ok=False, errors=[f"document model cannot be read: {exc}"], warnings=[])

    if not isinstance(model, dict):
        return ModelQualityResult(ok=False, errors=["document model must be an object"], warnings=[])

    try:
        schema = json.loads(DOCUMENT_MODEL_SCHEMA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return ModelQualityResult(ok=False, errors=[f"document model schema cannot be read: {exc}"], warnings=[])
    errors.extend(f"document model schema error at {error.path}: {error.message}" for error in validate(model, schema))
    errors.extend(validate_document_review_requests(model))

    metadata = model.get("metadata")
    if isinstance(metadata, dict) and metadata.get("planner") == "source-capture-draft":
        errors.append("source-capture draft is not a final HTML document model")
    errors.extend(validate_palette(metadata))
    trusted_html = isinstance(metadata, dict) and metadata.get("trusted_html") is True

    blocks = model.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        errors.append("document model must contain a non-empty blocks array")
        return ModelQualityResult(ok=False, errors=errors, warnings=warnings)

    for index, block in enumerate(blocks, start=1):
        if not isinstance(block, dict):
            errors.append(f"block {index} must be an object")
            continue
        block_id = str(block.get("id") or f"#{index}")
        block_type = block.get("type")
        content = block.get("content", "")
        content_text = content if isinstance(content, str) else ""

        if block_type in DEPRECATED_RENDERER_TYPES:
            errors.append(f"block {block_id} uses renderer-unsupported type: {block_type}")
        if block_type == "html":
            _check_html_block(block_id, content_text, errors, trusted_html=trusted_html)
        elif block_type == "callout":
            _check_callout_block(block_id, content_text, errors)
        elif block_type == "image":
            _check_image_block(block_id, block, errors)
        elif block_type == "diagram":
            _check_diagram_block(block_id, block, content_text, errors, warnings)

    return ModelQualityResult(ok=not errors, errors=errors, warnings=warnings)


def _check_html_block(
    block_id: str,
    content: str,
    errors: list[str],
    *,
    trusted_html: bool,
) -> None:
    if not HTML_TAG_RE.search(content):
        errors.append(f"html block {block_id} has no HTML structure")
    if not trusted_html and re.search(r"<script\b", content, flags=re.IGNORECASE):
        errors.append(f"html block {block_id} contains script without trusted_html")
    if not trusted_html and re.search(r"\bon[a-z][a-z0-9_-]*\s*=", content, flags=re.IGNORECASE):
        errors.append(f"html block {block_id} contains inline event handler without trusted_html")
    if not trusted_html and _contains_javascript_url(content):
        errors.append(f"html block {block_id} contains javascript URL without trusted_html")
    if not trusted_html and _contains_untrusted_embed(content):
        errors.append(f"html block {block_id} contains embedded execution surface without trusted_html")
    if _contains_base_element(content):
        errors.append(f"html block {block_id} contains forbidden base element")
    if _contains_css_escape_in_html(content):
        errors.append(f"html block {block_id} contains CSS backslash escape")
    if re.search(r"<script[^>]*\bsrc\s*=", content, flags=re.IGNORECASE):
        errors.append(f"html block {block_id} loads an external script")
    if _contains_external_stylesheet(content):
        errors.append(f"html block {block_id} loads an external stylesheet")
    if _contains_disallowed_resource_url(content):
        errors.append(f"html block {block_id} contains disallowed resource URL")


class _UrlAttributeParser(HTMLParser):
    """HTML属性を正規化前の値で収集する最小Parser。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.javascript_url = False
        self.untrusted_embed = False
        self.base_element = False
        self.external_stylesheet = False
        self.external_script = False
        self.disallowed_resource_url = False
        self.css_escape = False
        self._in_style = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        normalized_tag = tag.casefold()
        if normalized_tag in _UNTRUSTED_EMBED_TAGS:
            self.untrusted_embed = True
        if normalized_tag == "base":
            self.base_element = True
        if normalized_tag == "style":
            self._in_style = True
        if normalized_tag == "link":
            attrs_by_name = {
                name.casefold(): value
                for name, value in attrs
                if value is not None
            }
            rel = _normalize_attribute_text(attrs_by_name.get("rel", "")).casefold()
            href = attrs_by_name.get("href")
            if "stylesheet" in rel.split() and href is not None and not _is_allowed_bundle_relative_css_url(href, allow_data_image=False):
                self.external_stylesheet = True
            elif href is not None and not _is_allowed_bundle_relative_css_url(href, allow_data_image=True):
                self.disallowed_resource_url = True
        if any(name.casefold() == "style" and value is not None for name, value in attrs):
            style_value = next(value for name, value in attrs if name.casefold() == "style" and value is not None)
            if _contains_external_css_reference(style_value):
                self.external_stylesheet = True
            if _css_value_has_escape(style_value):
                self.css_escape = True
        for name, value in attrs:
            normalized_name = name.casefold()
            if value is not None and normalized_name in _CSS_PRESENTATION_ATTRIBUTES and _css_value_has_escape(value):
                self.css_escape = True
            if value is not None and _CSS_URL_RE.search(unescape(value)):
                # SVG presentation属性などのCSS url()も同じallowlistで検査する。
                if _contains_external_css_reference(value):
                    self.disallowed_resource_url = True
            if value is not None and (
                normalized_name in _RESOURCE_ATTRIBUTES.get(normalized_tag, frozenset())
                or normalized_name in _GENERIC_RESOURCE_ATTRIBUTES
            ):
                if normalized_tag == "script" and normalized_name == "src":
                    self.external_script = True
                elif normalized_name in {"srcset", "data-srcset", "imagesrcset"}:
                    if any(
                        not _is_allowed_bundle_relative_url(candidate.strip().split(None, 1)[0], allow_data_image=True)
                        for candidate in value.split(",")
                        if candidate.strip()
                    ):
                        self.disallowed_resource_url = True
                elif not _is_allowed_bundle_relative_url(value, allow_data_image=True):
                    self.disallowed_resource_url = True
            if normalized_name == "srcdoc":
                # HTMLParserは属性内の&#...;を展開するため、entity化されたscriptも
                # srcdoc属性の存在だけで実行面として拒否できる。
                self.untrusted_embed = True
            if (
                normalized_tag == "meta"
                and normalized_name == "http-equiv"
                and value is not None
                and _normalize_attribute_text(value).casefold() == "refresh"
            ):
                self.untrusted_embed = True
            if normalized_name in _URL_SCHEME_ATTRIBUTES and value is not None and _is_javascript_url(value):
                self.javascript_url = True

    def handle_data(self, data: str) -> None:
        if self._in_style:
            if _contains_external_css_reference(data):
                self.external_stylesheet = True
            if _css_value_has_escape(data):
                self.css_escape = True

    def handle_endtag(self, tag: str) -> None:
        if tag.casefold() == "style":
            self._in_style = False


def _is_javascript_url(value: str) -> bool:
    """HTML entity/control/whitespaceを正規化してjavascript schemeを判定する。"""
    normalized = unescape(value).lstrip(_HTML_LEADING_WHITESPACE)
    scheme, separator, _rest = normalized.partition(":")
    if not separator:
        return False
    compact_scheme = "".join(character for character in scheme if character not in _HTML_LEADING_WHITESPACE)
    return compact_scheme.casefold() == "javascript"


def _contains_javascript_url(content: str) -> bool:
    parser = _UrlAttributeParser()
    try:
        parser.feed(content)
        parser.close()
    except (AssertionError, ValueError):
        # malformed HTMLは属性境界を安全に確定できないため拒否する。
        return True
    return parser.javascript_url


def _normalize_attribute_text(value: str) -> str:
    return unescape(value).strip(_HTML_LEADING_WHITESPACE)


def _contains_untrusted_embed(content: str) -> bool:
    parser = _UrlAttributeParser()
    try:
        parser.feed(content)
        parser.close()
    except (AssertionError, ValueError):
        return True
    return parser.untrusted_embed


def _contains_base_element(content: str) -> bool:
    parser = _UrlAttributeParser()
    try:
        parser.feed(content)
        parser.close()
    except (AssertionError, ValueError):
        return True
    return parser.base_element


def _is_allowed_bundle_relative_css_url(value: str, *, allow_data_image: bool) -> bool:
    normalized = _compact_css_url(value)
    folded = normalized.casefold()
    if not normalized:
        return True
    if allow_data_image and folded.startswith("data:image/"):
        return True
    if "\\" in normalized or normalized.startswith("/") or ".." in normalized:
        return False
    # scheme付きURL（file:, ftp:, blob:, http(s):、未知scheme）を拒否する。
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", normalized):
        return False
    if folded.startswith("data:"):
        return False
    return True


def _is_allowed_bundle_relative_url(value: str, *, allow_data_image: bool) -> bool:
    """CSS/HTML resource共通のbundle内URL allowlist。"""
    return _is_allowed_bundle_relative_css_url(value, allow_data_image=allow_data_image)


def _compact_css_url(value: str) -> str:
    return "".join(character for character in unescape(value) if character not in _HTML_LEADING_WHITESPACE)


def _is_disallowed_css_url(value: str, *, allow_data_image: bool = True) -> bool:
    return not _is_allowed_bundle_relative_css_url(value, allow_data_image=allow_data_image)


def _contains_external_css_reference(value: str) -> bool:
    normalized = unescape(value)
    for match in _CSS_URL_RE.finditer(normalized):
        css_url = match.group(2) if match.group(1) else (match.group(3) or "")
        if _is_disallowed_css_url(css_url):
            return True
    for match in _CSS_IMPORT_RE.finditer(normalized):
        segment = match.group(1).strip()
        url_match = _CSS_URL_RE.search(segment)
        if url_match is not None:
            imported = url_match.group(2) if url_match.group(1) else (url_match.group(3) or "")
        else:
            quoted = re.match(r"(['\"])(.*?)\1", segment, flags=re.DOTALL)
            imported = quoted.group(2) if quoted else segment.split(None, 1)[0] if segment else ""
        # @importのdata:imageもstylesheetではないため許可しない。
        if _is_disallowed_css_url(imported, allow_data_image=False):
            return True
    return False


def _contains_external_stylesheet(content: str) -> bool:
    parser = _UrlAttributeParser()
    try:
        parser.feed(content)
        parser.close()
    except (AssertionError, ValueError):
        return True
    return parser.external_stylesheet


def _contains_disallowed_resource_url(content: str) -> bool:
    parser = _UrlAttributeParser()
    try:
        parser.feed(content)
        parser.close()
    except (AssertionError, ValueError):
        return True
    return parser.disallowed_resource_url


def _css_value_has_escape(value: str) -> bool:
    return "\\" in unescape(value)


def _contains_css_escape_in_html(content: str) -> bool:
    parser = _UrlAttributeParser()
    try:
        parser.feed(content)
        parser.close()
    except (AssertionError, ValueError):
        return True
    return parser.css_escape




def _check_callout_block(block_id: str, content: str, errors: list[str]) -> None:
    if HTML_TAG_RE.search(content):
        errors.append(f"callout block {block_id} must use plain text content")


def _check_image_block(block_id: str, block: dict[str, Any], errors: list[str]) -> None:
    image = block.get("image")
    if not isinstance(image, dict):
        errors.append(f"image block {block_id} must contain image metadata")
        return
    if image.get("generation_status") == "requested" or not image.get("source_path"):
        errors.append(f"image block {block_id} must attach a generated image before render")


def _check_diagram_block(
    block_id: str,
    block: dict[str, Any],
    content: str,
    errors: list[str],
    warnings: list[str],
) -> None:
    source = diagram_source({**block, "content": content})
    if not source.strip():
        errors.append(f"diagram block {block_id} must contain Mermaid source")
    elif not _looks_like_mermaid(source):
        warnings.append(f"diagram block {block_id} does not look like standard Mermaid source")
    image = block.get("image")
    if isinstance(image, dict) and image.get("generation_status") == "requested":
        errors.append(f"diagram block {block_id} must attach a generated image before render")


def _looks_like_mermaid(source: str) -> bool:
    compact = source.strip().lower()
    # This startswith validation is intentionally separate from diagram_planner._classify_diagram.
    return compact.startswith(
        (
            "flowchart",
            "graph",
            "sequencediagram",
            "statediagram",
            "classdiagram",
            "erdiagram",
            "gantt",
            "journey",
            "timeline",
            "mindmap",
            "quadrantchart",
            "c4context",
            "pie",
            "gitgraph",
            "requirementdiagram",
            "sankey",
            "xychart",
            "architecture",
            "block",
            "packet",
            "kanban",
            "radar",
            "treemap",
            "zenuml",
        )
    )
