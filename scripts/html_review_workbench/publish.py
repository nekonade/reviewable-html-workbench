"""render 済み HTML バンドルからレビュー UI を除去した公開用 standalone HTML を生成する。

renderer が出力する HTML は構造が既知のため、stdlib の文字列操作と regex で
レビュー要素を除去し、CSS インライン化・画像 embed 済みの単一 HTML を出力する。
外部依存なし（Python stdlib のみ）。
"""

from __future__ import annotations

import base64
import json
import mimetypes
import re
from html import escape
from pathlib import Path
from typing import Any

from scripts.html_review_workbench.common import (
    INTERACTIVE_STATE_JS_PATH,
    MERMAID_INIT_JS,
    PUBLISH_OVERRIDES_CSS_PATH,
    REPO_ROOT,
    TASK_CHECKLIST_JS_PATH,
)
from scripts.html_review_workbench.image_review import (
    ALLOWED_IMAGE_EXTENSIONS,
    IMAGE_REVIEWS_DIR,
)

ROOT = REPO_ROOT
DIAGRAM_ZOOM_JS_PATH = ROOT / "templates" / "assets" / "diagram-zoom.js"


class PublishError(Exception):
    pass


def publish_bundle(root: Path, output: Path) -> dict[str, Any]:
    """render 済みバンドルから公開用 standalone HTML を生成する。

    renderer 出力の index.html から article 部分を抽出し、レビュー UI を除去、
    CSS をインライン化、画像を base64 data URI に変換して単一 HTML を出力する。

    Args:
        root: render 済みバンドルのディレクトリ（index.html を含む）
        output: 出力先ディレクトリ

    Returns:
        {"status": "ok", "output": "<path>"} 形式の dict

    Raises:
        PublishError: バンドルが不正な場合
    """
    index_path = root / "index.html"
    style_path = root / "assets" / "style.css"

    if not index_path.is_file():
        raise PublishError(f"index.html not found in {root}")
    if not style_path.is_file():
        raise PublishError(f"assets/style.css not found in {root}")

    source_html = index_path.read_text(encoding="utf-8")
    css = style_path.read_text(encoding="utf-8")
    publish_overrides = _load_publish_overrides(root)

    lang = _extract_attr(source_html, r'<html[^>]*\blang="([^"]*)"') or "ja"
    density = _extract_attr(source_html, r'data-density="([^"]*)"') or "compact"

    canvas_match = re.search(r'<main[^>]*class="canvas([^"]*)"', source_html)
    is_focus = bool(canvas_match and "is-focus" in canvas_match.group(1))

    article = _extract_article(source_html)
    article = _strip_review_attrs(article)
    article = _strip_review_elements(article)
    article = _embed_images(article, root)
    review_record = _build_review_record(root)
    mermaid_script = _inline_mermaid_script(source_html, article, root)
    checklist_script = _inline_checklist_script(article, root)
    interactive_state_script = _inline_interactive_state_script(article, root)
    document_id = _extract_attr(source_html, r'data-document-id="([^"]*)"') or ""

    title = _extract_text(article, r'<h1 class="doc-title">(.*?)</h1>') or "document"
    description = _extract_description(article)

    html = _assemble(
        lang=lang,
        density=density,
        title=title,
        description=description,
        css=css,
        publish_overrides=publish_overrides,
        article=article,
        review_record=review_record,
        is_focus=is_focus,
        mermaid_script=mermaid_script,
        checklist_script=checklist_script,
        interactive_state_script=interactive_state_script,
        document_id=document_id,
    )

    output.mkdir(parents=True, exist_ok=True)
    output_path = output / "index.html"
    output_path.write_text(html, encoding="utf-8")
    return {"status": "ok", "output": str(output_path)}


def _extract_attr(html: str, pattern: str) -> str | None:
    m = re.search(pattern, html)
    return m.group(1) if m else None


def _extract_article(html: str) -> str:
    """<article class="doc-main">...</article> を抽出する。"""
    start_marker = '<article class="doc-main">'
    start = html.find(start_marker)
    if start == -1:
        raise PublishError("article.doc-main not found in index.html")
    end = html.find("</article>", start)
    if end == -1:
        raise PublishError("closing </article> not found")
    return html[start : end + len("</article>")]


def _strip_review_attrs(html: str) -> str:
    """レビュー用 data 属性を除去する。"""
    html = re.sub(
        r'(<(?:section|header)\b(?=[^>]*\bdata-review-block=)[^>]*)\s+tabindex="0"',
        r"\1",
        html,
    )
    for attr in ("data-review-block", "data-review-required", "data-block-type", "data-review-requests"):
        html = re.sub(rf'\s+{attr}="[^"]*"', "", html)
    return html


def _strip_review_elements(html: str) -> str:
    """レビュー専用の DOM 要素を除去する。

    byline: <div class="byline">...(span のみ)...</div>
    doc-status: <span class="doc-status ...">...</span>
    """
    html = re.sub(
        r'<div class="byline">.*?</div>', "", html, flags=re.DOTALL
    )
    html = re.sub(
        r'<span class="doc-status[^"]*">.*?</span>', "", html, flags=re.DOTALL
    )
    html = re.sub(
        r'<button[^>]*(?:class="[^"]*review-position-marker[^"]*"|data-position-marker(?:="[^"]*")?)[^>]*>.*?</button>',
        "",
        html,
        flags=re.DOTALL,
    )
    html = re.sub(
        r'<script[^>]*(?:id="reviewRequestsData"|data-review-runtime)[^>]*>.*?</script>',
        "",
        html,
        flags=re.DOTALL,
    )
    return html


def _embed_images(html: str, root: Path) -> str:
    """<img src="..."> の画像をファイルから読み取り base64 data URI に変換する。"""

    def _replace(match: re.Match[str]) -> str:
        src = match.group(1)
        if src.startswith("data:"):
            return match.group(0)
        img_path = root / src
        if not img_path.is_file():
            return match.group(0)
        mime, _ = mimetypes.guess_type(str(img_path))
        if not mime:
            mime = "application/octet-stream"
        data = base64.b64encode(img_path.read_bytes()).decode("ascii")
        return f'src="data:{mime};base64,{data}"'

    return re.sub(r'src="([^"]*)"', _replace, html)


def _build_review_record(root: Path) -> str:
    """画像レビュー記録を data URI 内包のHTMLとして組み立てる。

    単体HTMLでもレビュー記録を読めるよう、画像レビューのサムネイル・相対パス・
    本文を公開HTMLへ含める。コメントUIは除去されるため、ここで記録だけを残す。
    """
    comments_path = root / "annotations" / "comments.json"
    if not comments_path.is_file():
        return ""
    try:
        payload = json.loads(comments_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    comments = payload.get("comments") if isinstance(payload, dict) else None
    if not isinstance(comments, list):
        return ""
    image_reviews = [
        thread
        for thread in comments
        if isinstance(thread, dict)
        and isinstance(thread.get("image_review"), dict)
        and thread.get("draft") is not True
    ]
    if not image_reviews:
        return ""
    rows: list[str] = []
    for thread in image_reviews:
        review = thread["image_review"]
        relative_path = review.get("relative_path", "")
        comment = thread.get("comment", "")
        thumb = _embed_single_image(root, relative_path)
        rows.append(
            "<tr>"
            f"<td>{thumb}</td>"
            f"<td><code>{escape(relative_path)}</code></td>"
            f"<td>{escape(comment)}</td>"
            "</tr>"
        )
    return (
        '<section class="review-record" aria-label="画像レビュー記録">'
        "<h2>画像レビュー記録</h2>"
        "<table>"
        "<thead><tr><th>画像</th><th>パス</th><th>コメント</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody>"
        "</table>"
        "</section>"
    )


def _embed_single_image(root: Path, relative_path: str) -> str:
    """画像レビューコピーを data URI として内包する。

    bundle root 内の annotations/image-reviews/ 配下に限定し、パストラバーサル・
    絶対パス・symlink・非画像拡張子は拒否する。
    """
    root = root.resolve()
    candidate = Path(relative_path)
    if candidate.is_absolute() or any(part == ".." for part in candidate.parts):
        return ""
    raw_path = root / candidate
    if raw_path.is_symlink():
        return ""
    img_path = raw_path.resolve()
    try:
        img_path.relative_to(root)
    except ValueError:
        return ""
    try:
        img_path.relative_to(root / IMAGE_REVIEWS_DIR)
    except ValueError:
        return ""
    if not img_path.is_file():
        return ""
    if img_path.suffix.lower().lstrip(".") not in ALLOWED_IMAGE_EXTENSIONS:
        return ""
    mime, _ = mimetypes.guess_type(str(img_path))
    if not mime:
        mime = "application/octet-stream"
    data = base64.b64encode(img_path.read_bytes()).decode("ascii")
    return f'<img src="data:{mime};base64,{data}" alt="画像レビュー" loading="lazy">'


def _inline_mermaid_script(source_html: str, article: str, root: Path) -> str:
    """Mermaid 図 bundle の Mermaid / zoom asset を standalone HTML に inline 化する。"""
    needs_mermaid = "assets/mermaid.min.js" in source_html or 'class="mermaid"' in article
    if not needs_mermaid:
        return ""
    mermaid_path = root / "assets" / "mermaid.min.js"
    zoom_path = root / "assets" / "diagram-zoom.js"
    if not mermaid_path.is_file():
        raise PublishError(f"assets/mermaid.min.js not found in {root}")
    if not zoom_path.is_file():
        zoom_path = DIAGRAM_ZOOM_JS_PATH
    if not zoom_path.is_file():
        raise PublishError(f"assets/diagram-zoom.js not found in {root}")
    script = mermaid_path.read_text(encoding="utf-8")
    zoom_script = zoom_path.read_text(encoding="utf-8")
    return (
        f"<script>\n{script}\n</script>\n"
        f'<script data-role="reviewable-mermaid-init">{MERMAID_INIT_JS}</script>\n'
        f"<script>\n{zoom_script}\n</script>\n"
    )


def _inline_checklist_script(article: str, root: Path) -> str:
    """作業チェックリスト asset を standalone HTML に inline 化する。

    チェックボックスを含まない資料では何も差し込まない。
    """
    if "data-task-check" not in article:
        return ""
    path = root / "assets" / "task-checklist.js"
    if not path.is_file():
        path = TASK_CHECKLIST_JS_PATH
    if not path.is_file():
        raise PublishError(f"assets/task-checklist.js not found in {root}")
    return f"<script>\n{path.read_text(encoding='utf-8')}\n</script>\n"


def _inline_interactive_state_script(article: str, root: Path) -> str:
    """操作部品の状態保存ヘルパーを standalone HTML に inline 化する。

    RHWState を使わない資料では何も差し込まない。
    standalone では preview server が無いため、保存は localStorage へ落ちる。
    """
    if "RHWState" not in article:
        return ""
    path = root / "assets" / "interactive-state.js"
    if not path.is_file():
        path = INTERACTIVE_STATE_JS_PATH
    if not path.is_file():
        raise PublishError(f"assets/interactive-state.js not found in {root}")
    return f"<script>\n{path.read_text(encoding='utf-8')}\n</script>\n"


def _load_publish_overrides(root: Path) -> str:
    """公開用 CSS override を bundle asset から読み、旧 bundle では template asset に fallback する。"""
    path = root / "assets" / "publish-overrides.css"
    if not path.is_file():
        path = PUBLISH_OVERRIDES_CSS_PATH
    if not path.is_file():
        raise PublishError(f"assets/publish-overrides.css not found in {root}")
    return path.read_text(encoding="utf-8")


def _extract_text(html: str, pattern: str) -> str:
    """regex でマッチしたタグの text content を返す。"""
    m = re.search(pattern, html, re.DOTALL)
    if not m:
        return ""
    return re.sub(r"<[^>]+>", "", m.group(1)).strip()


def _extract_description(article: str) -> str:
    """OG description 用のテキストを抽出する（最大 200 文字）。"""
    for pattern in [
        r'<section class="summary">.*?<p>(.*?)</p>',
        r'<div class="block-content"[^>]*>.*?<p[^>]*>(.*?)</p>',
    ]:
        text = _extract_text(article, pattern)
        if text:
            return text[:200]
    return ""


def _assemble(
    *,
    lang: str,
    density: str,
    title: str,
    description: str,
    css: str,
    publish_overrides: str,
    article: str,
    review_record: str = "",
    is_focus: bool,
    mermaid_script: str = "",
    checklist_script: str = "",
    interactive_state_script: str = "",
    document_id: str = "",
) -> str:
    """公開用 standalone HTML を組み立てる。"""
    esc_title = escape(title)
    esc_desc = escape(description)
    focus_class = " is-focus" if is_focus else ""
    # チェックリストの保存 key は文書識別子に紐づくため、publish 版でも同じ値を残す
    doc_id_attr = f' data-document-id="{escape(document_id, quote=True)}"' if document_id else ""

    return (
        f'<!DOCTYPE html>\n<html lang="{escape(lang)}" data-density="{escape(density)}">\n'
        f"<head>\n<meta charset=\"utf-8\">\n"
        f'<meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
        f"<title>{esc_title}</title>\n"
        f'<meta property="og:title" content="{esc_title}">\n'
        f'<meta property="og:description" content="{esc_desc}">\n'
        f'<meta property="og:type" content="article">\n'
        f'<meta name="twitter:card" content="summary">\n'
        f'<meta name="twitter:title" content="{esc_title}">\n'
        f'<meta name="twitter:description" content="{esc_desc}">\n'
        f"<style>\n{css}\n"
        f"/* published export overrides */\n"
        f"{publish_overrides}"
        f"</style>\n"
        f"{mermaid_script}"
        # article 内の inline script より先に RHWState を定義する必要があるため head に置く
        f"{interactive_state_script}"
        f"</head>\n"
        f'<body class="is-published"{doc_id_attr}>\n'
        f'<main class="canvas{focus_class}">\n'
        f'<div class="doc-shell">\n<div class="doc-grid">\n'
        f"{article}\n"
        f"{review_record}\n"
        f"</div>\n</div>\n"
        f"</main>\n"
        f"{checklist_script}"
        f"</body>\n</html>\n"
    )
