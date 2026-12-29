"""publish_bundle のテスト。外部依存なし（stdlib のみ）。"""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from scripts.html_review_workbench.publish import PublishError, _embed_single_image, publish_bundle

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_DIR = ROOT / "templates"


def _create_bundle_with_image_review(bundle_dir: Path) -> None:
    """画像レビュー記録を含むバンドルを作成する。"""
    _create_minimal_bundle(bundle_dir)
    annotations = bundle_dir / "annotations"
    annotations.mkdir(parents=True, exist_ok=True)
    image_reviews = annotations / "image-reviews"
    image_reviews.mkdir(parents=True, exist_ok=True)
    (image_reviews / "img_abc123.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 16)
    (annotations / "comments.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "document_id": "test-doc",
                "comments": [
                    {
                        "id": "cmt-image-1",
                        "document_id": "test-doc",
                        "block_id": "image-block",
                        "selected_text": "",
                        "prefix": "",
                        "suffix": "",
                        "anchor": {"kind": "image", "image_id": "img-block-1"},
                        "image_review": {
                            "image_id": "img-block-1",
                            "relative_path": "annotations/image-reviews/img_abc123.png",
                            "extension": "png",
                        },
                        "comment": "この画像の色を調整してください",
                        "status": "needs_agent_review",
                        "draft": False,
                        "created_at": "2026-08-19T00:00:00+00:00",
                        "replies": [],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def _create_minimal_bundle(bundle_dir: Path) -> None:
    """render 済みバンドルの最小構成を作成する。"""
    assets_dir = bundle_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    css_src = TEMPLATE_DIR / "style.css"
    shutil.copyfile(css_src, assets_dir / "style.css")

    html = (
        '<!doctype html>\n'
        '<html lang="ja" data-theme="light" data-density="compact">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        "  <title>Test</title>\n"
        '  <link rel="stylesheet" href="assets/style.css?v=test">\n'
        "</head>\n"
        "<body>\n"
        '  <div class="app" data-document-id="test-doc">\n'
        '    <header class="topbar">\n'
        '      <div class="toolset">\n'
        '        <select id="filterSelect"><option value="all">All</option></select>\n'
        '        <button id="focusToggle" type="button">Focus</button>\n'
        '        <button id="publishToggle" type="button">Publish</button>\n'
        '        <button id="themeToggle" type="button">Theme</button>\n'
        "      </div>\n"
        "    </header>\n"
        '    <main class="canvas" id="canvas">\n'
        '      <div class="doc-shell">\n'
        '        <div class="doc-grid">\n'
        '          <nav class="toc"><p class="toc-h">Contents</p></nav>\n'
        '          <article class="doc-main">\n'
        '            <div class="paper">\n'
        '              <header class="doc-headrow document-header"'
        ' data-review-block="document-header"'
        ' data-block-type="header" data-review-required="false">\n'
        '                <h1 class="doc-title">Test Document</h1>\n'
        '                <span class="doc-status draft">Draft</span>\n'
        "              </header>\n"
        '              <div class="byline">'
        '<span class="byline-agent">Agent: test</span></div>\n'
        '              <div class="prose document-content" id="content">\n'
        '                <section data-review-block="block-1" data-block-type="html"'
        ' data-review-required="true">\n'
        "                  <h2>Section 1</h2>\n"
        "                  <p>Hello world</p>\n"
        "                </section>\n"
        "              </div>\n"
        "            </div>\n"
        "          </article>\n"
        '          <aside class="cmt-rail">\n'
        '            <div class="cmt-rail-h"><span>Comments</span></div>\n'
        '            <div class="cmt-layer" id="cmtLayer"></div>\n'
        "          </aside>\n"
        "        </div>\n"
        "      </div>\n"
        "    </main>\n"
        '    <div class="pub-exit" id="pubExit" role="status">\n'
        "      <span>Publish mode</span>\n"
        "    </div>\n"
        "  </div>\n"
        '  <script src="assets/review-comments.js?v=test"></script>\n'
        "</body>\n"
        "</html>\n"
    )
    (bundle_dir / "index.html").write_text(html, encoding="utf-8")


class TestPublishBundleErrors(unittest.TestCase):
    def test_missing_index_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "empty"
            root.mkdir()
            output = Path(tmpdir) / "out"
            with self.assertRaises(PublishError):
                publish_bundle(root, output)

    def test_missing_style_css(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "no-css"
            root.mkdir()
            (root / "index.html").write_text("<html></html>")
            output = Path(tmpdir) / "out"
            with self.assertRaises(PublishError):
                publish_bundle(root, output)


class TestPublishBundle(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.mkdtemp()
        self.bundle_dir = Path(self._tmpdir) / "bundle"
        self.output_dir = Path(self._tmpdir) / "published"
        _create_minimal_bundle(self.bundle_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self._tmpdir, ignore_errors=True)

    def test_publish_produces_standalone_html(self) -> None:
        result = publish_bundle(self.bundle_dir, self.output_dir)
        self.assertEqual(result["status"], "ok")

        output_html = self.output_dir / "index.html"
        self.assertTrue(output_html.is_file())
        content = output_html.read_text(encoding="utf-8")

        body_start = content.find("<body")
        self.assertGreater(body_start, 0)
        body_content = content[body_start:]

        # レビュー UI の DOM 要素が除去されていること
        self.assertNotIn('class="cmt-rail"', body_content)
        self.assertNotIn('class="pub-exit"', body_content)
        self.assertNotIn("focusToggle", body_content)
        self.assertNotIn("filterSelect", body_content)
        self.assertNotIn("data-review-block", body_content)
        self.assertNotIn("data-review-required", body_content)
        self.assertNotIn("data-block-type", body_content)

        # レビュー専用要素が除去されていること
        self.assertNotIn('class="byline"', body_content)
        self.assertNotIn('class="doc-status', body_content)

        # コンテンツが保持されていること
        self.assertIn("Section 1", body_content)
        self.assertIn("Hello world", body_content)

        # CSS がインライン化されていること
        self.assertIn("<style>", content)
        self.assertNotIn('<link rel="stylesheet"', content)

        # script タグがないこと
        self.assertNotIn("<script", body_content)

    def test_publish_removes_real_choice_metadata_and_position_marker(self) -> None:
        index_path = self.bundle_dir / "index.html"
        html = index_path.read_text(encoding="utf-8")
        html = html.replace(
            "                  <p>Hello world</p>\n",
            '                  <p>Hello <button class="cx review-position-marker" '
            'data-position-marker="" data-comment="LEAK_MARKER"><span class="cx-num">4</span>'
            "</button>world</p>\n",
        )
        html = html.replace(
            '  <script src="assets/review-comments.js?v=test"></script>\n',
            '  <script id="reviewRequestsData">'
            '{"question":"LEAK_QUESTION","choice_response":"LEAK_CHOICE"}'
            "</script>\n"
            '  <script src="assets/review-comments.js?v=test"></script>\n',
        )
        index_path.write_text(html, encoding="utf-8")

        publish_bundle(self.bundle_dir, self.output_dir)
        content = (self.output_dir / "index.html").read_text(encoding="utf-8")

        self.assertIn("Hello world", content)
        for secret in [
            "LEAK_QUESTION",
            "LEAK_CHOICE",
            "LEAK_MARKER",
            "reviewRequestsData",
            "data-position-marker",
        ]:
            self.assertNotIn(secret, content)

    def test_publish_preserves_authored_keyboard_controls(self) -> None:
        index_path = self.bundle_dir / "index.html"
        html = index_path.read_text(encoding="utf-8").replace(
            "                  <p>Hello world</p>\n",
            '                  <p>Hello <button id="content-control" tabindex="0">world</button></p>\n',
        )
        index_path.write_text(html, encoding="utf-8")

        publish_bundle(self.bundle_dir, self.output_dir)
        content = (self.output_dir / "index.html").read_text(encoding="utf-8")

        self.assertIn('<button id="content-control" tabindex="0">world</button>', content)

    def test_output_is_single_file(self) -> None:
        publish_bundle(self.bundle_dir, self.output_dir)
        files = list(self.output_dir.iterdir())
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].name, "index.html")

    def test_meta_tags(self) -> None:
        publish_bundle(self.bundle_dir, self.output_dir)
        content = (self.output_dir / "index.html").read_text(encoding="utf-8")
        self.assertIn('<title>Test Document</title>', content)
        self.assertIn('og:title', content)
        self.assertIn('data-density="compact"', content)
        self.assertIn('lang="ja"', content)

    def test_dark_mode_overrides(self) -> None:
        publish_bundle(self.bundle_dir, self.output_dir)
        content = (self.output_dir / "index.html").read_text(encoding="utf-8")
        self.assertIn("prefers-color-scheme:dark", content)

    def test_publish_uses_bundle_publish_overrides_when_present(self) -> None:
        overrides_path = self.bundle_dir / "assets" / "publish-overrides.css"
        overrides_path.write_text(".canvas{min-height:42px;}\n", encoding="utf-8")

        publish_bundle(self.bundle_dir, self.output_dir)

        content = (self.output_dir / "index.html").read_text(encoding="utf-8")
        self.assertIn(".canvas{min-height:42px;}", content)

    def test_publish_falls_back_to_template_publish_overrides_for_legacy_bundle(self) -> None:
        self.assertFalse((self.bundle_dir / "assets" / "publish-overrides.css").exists())

        publish_bundle(self.bundle_dir, self.output_dir)

        content = (self.output_dir / "index.html").read_text(encoding="utf-8")
        self.assertIn("html,body{background:var(--bg-app);}", content)
        self.assertIn("prefers-color-scheme:dark", content)

    def test_published_body_class(self) -> None:
        publish_bundle(self.bundle_dir, self.output_dir)
        content = (self.output_dir / "index.html").read_text(encoding="utf-8")
        self.assertIn('class="is-published"', content)

    def test_publish_inlines_mermaid_script(self) -> None:
        mermaid_asset = self.bundle_dir / "assets" / "mermaid.min.js"
        zoom_asset = self.bundle_dir / "assets" / "diagram-zoom.js"
        mermaid_asset.write_text("/*! Mermaid test */\nwindow.mermaid = { initialize() {} };\n", encoding="utf-8")
        zoom_asset.write_text("/*! Diagram zoom test */\nwindow.initDiagramZoom = function() {};\n", encoding="utf-8")
        index_path = self.bundle_dir / "index.html"
        html = index_path.read_text(encoding="utf-8")
        html = html.replace(
            '  <link rel="stylesheet" href="assets/style.css?v=test">\n',
            '  <link rel="stylesheet" href="assets/style.css?v=test">\n'
            '  <script src="assets/mermaid.min.js?v=test"></script>\n'
            "  <script data-role=\"reviewable-mermaid-init\">mermaid.initialize({startOnLoad: true, theme: 'dark', securityLevel: 'strict'})</script>\n"
            '  <script src="assets/diagram-zoom.js?v=test" defer></script>\n',
        )
        html = html.replace(
            "                  <p>Hello world</p>\n",
            '                  <pre class="mermaid">erDiagram\n'
            "  CUSTOMER ||--o{ ORDER : places</pre>\n",
        )
        index_path.write_text(html, encoding="utf-8")

        publish_bundle(self.bundle_dir, self.output_dir)

        content = (self.output_dir / "index.html").read_text(encoding="utf-8")
        self.assertIn("/*! Mermaid test */", content)
        self.assertIn("/*! Diagram zoom test */", content)
        self.assertIn('<script data-role="reviewable-mermaid-init">mermaid.initialize({startOnLoad: true, theme: \'dark\', securityLevel: \'strict\'})</script>', content)
        self.assertIn('<pre class="mermaid">erDiagram', content)
        self.assertNotIn('<script src="assets/mermaid.min.js', content)
        self.assertNotIn('<script src="assets/diagram-zoom.js', content)

    def test_publish_does_not_inline_diagram_zoom_without_mermaid(self) -> None:
        zoom_asset = self.bundle_dir / "assets" / "diagram-zoom.js"
        zoom_asset.write_text("/*! Diagram zoom test */\nwindow.initDiagramZoom = function() {};\n", encoding="utf-8")

        publish_bundle(self.bundle_dir, self.output_dir)

        content = (self.output_dir / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("/*! Diagram zoom test */", content)

    def test_publish_embeds_image_review_record(self) -> None:
        _create_bundle_with_image_review(self.bundle_dir)

        publish_bundle(self.bundle_dir, self.output_dir)

        content = (self.output_dir / "index.html").read_text(encoding="utf-8")
        self.assertIn("画像レビュー記録", content)
        self.assertIn("annotations/image-reviews/img_abc123.png", content)
        self.assertIn("この画像の色を調整してください", content)
        self.assertIn("data:image/png;base64,", content)

    def test_publish_skips_draft_image_reviews(self) -> None:
        _create_bundle_with_image_review(self.bundle_dir)
        comments_path = self.bundle_dir / "annotations" / "comments.json"
        payload = json.loads(comments_path.read_text(encoding="utf-8"))
        payload["comments"][0]["draft"] = True
        payload["comments"][0]["comment"] = ""
        comments_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

        publish_bundle(self.bundle_dir, self.output_dir)

        content = (self.output_dir / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("画像レビュー記録", content)

    def test_embed_single_image_rejects_path_traversal(self) -> None:
        """bundle root 外へのパストラバーサルは data URI 化しない。"""
        outside = self.bundle_dir.parent / "secret.png"
        outside.write_bytes(b"\x89PNG\r\n\x1a\n" + b"1" * 16)
        thumb = _embed_single_image(self.bundle_dir, "../secret.png")
        self.assertEqual(thumb, "")

    def test_embed_single_image_rejects_absolute_path(self) -> None:
        """絶対パスは data URI 化しない。"""
        thumb = _embed_single_image(self.bundle_dir, str(self.bundle_dir / "assets" / "style.css"))
        self.assertEqual(thumb, "")

    def test_embed_single_image_rejects_outside_image_reviews_dir(self) -> None:
        """annotations/image-reviews/ 配下以外のファイルは data URI 化しない。"""
        annotations = self.bundle_dir / "annotations"
        annotations.mkdir(parents=True, exist_ok=True)
        (annotations / "comments.json").write_text("{}", encoding="utf-8")
        thumb = _embed_single_image(self.bundle_dir, "annotations/comments.json")
        self.assertEqual(thumb, "")

    def test_embed_single_image_rejects_symlink(self) -> None:
        """symlink 経由のファイルは data URI 化しない。"""
        outside = self.bundle_dir.parent / "secret.png"
        outside.write_bytes(b"\x89PNG\r\n\x1a\n" + b"1" * 16)
        annotations = self.bundle_dir / "annotations"
        image_reviews = annotations / "image-reviews"
        image_reviews.mkdir(parents=True, exist_ok=True)
        (image_reviews / "link.png").symlink_to(outside)
        thumb = _embed_single_image(self.bundle_dir, "annotations/image-reviews/link.png")
        self.assertEqual(thumb, "")

    def test_embed_single_image_embeds_valid_review_copy(self) -> None:
        """正しい画像レビューコピーは data URI として内包される。"""
        annotations = self.bundle_dir / "annotations"
        image_reviews = annotations / "image-reviews"
        image_reviews.mkdir(parents=True, exist_ok=True)
        (image_reviews / "img_ok.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"2" * 16)
        thumb = _embed_single_image(self.bundle_dir, "annotations/image-reviews/img_ok.png")
        self.assertIn("data:image/png;base64,", thumb)


if __name__ == "__main__":
    unittest.main()
