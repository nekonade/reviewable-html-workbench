from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.html_review_workbench.model_builder import build_model
from scripts.html_review_workbench.model_quality import check_model_quality


class ModelQualityTest(unittest.TestCase):
    def test_check_model_rejects_source_capture_draft(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            model_path = Path(tmp) / "model.json"
            model_path.write_text(json.dumps(build_model("raw input"), ensure_ascii=False), encoding="utf-8")

            result = check_model_quality(model_path)

            self.assertFalse(result.ok)
            self.assertIn("source-capture draft is not a final HTML document model", result.errors)

    def test_check_model_rejects_renderer_unsupported_types(self) -> None:
        result = check_model_quality(
            _write_model({"id": "table-block", "type": "table", "heading_level": 2, "content": "A | B"})
        )

        self.assertFalse(result.ok)
        self.assertIn("block table-block uses renderer-unsupported type: table", result.errors)

    def test_check_model_rejects_callout_html_content(self) -> None:
        result = check_model_quality(
            _write_model({"id": "callout", "type": "callout", "heading_level": 2, "content": "<strong>重要</strong>"})
        )

        self.assertFalse(result.ok)
        self.assertIn("callout block callout must use plain text content", result.errors)

    def test_check_model_rejects_html_without_structure(self) -> None:
        result = check_model_quality(
            _write_model({"id": "plain-html", "type": "html", "heading_level": 2, "content": "plain text"})
        )

        self.assertFalse(result.ok)
        self.assertIn("html block plain-html has no HTML structure", result.errors)

    def test_check_model_accepts_agent_designed_html_model(self) -> None:
        result = check_model_quality(
            _write_model(
                {
                    "id": "comparison",
                    "type": "html",
                    "heading_level": 2,
                    "content": "<table><tbody><tr><th>軸</th><td>値</td></tr></tbody></table>",
                }
            )
        )

        self.assertTrue(result.ok, result.errors)

    def test_check_model_accepts_inline_script_for_interactive_controls(self) -> None:
        """操作部品 (スライダー・並べ替え等) のための inline script を通す。

        Artifact は CSP 下の inline JavaScript を許しており、同じことを書けるようにする。
        """
        result = check_model_quality(
            _write_model(
                {
                    "id": "slider",
                    "type": "html",
                    "heading_level": 2,
                    "content": (
                        '<label>duration <input type="range" id="dur" min="0" max="2000"></label>'
                        "<script>document.getElementById('dur')"
                        ".addEventListener('input', function () {});</script>"
                    ),
                },
                trusted_html=True,
            )
        )

        self.assertTrue(result.ok, result.errors)

    def test_check_model_accepts_inline_event_handler(self) -> None:
        result = check_model_quality(
            _write_model(
                {
                    "id": "toggle",
                    "type": "html",
                    "heading_level": 2,
                    "content": '<button type="button" onclick="void 0">切り替え</button>',
                },
                trusted_html=True,
            )
        )

        self.assertTrue(result.ok, result.errors)

    def test_check_model_rejects_inline_script_without_trusted_html(self) -> None:
        result = check_model_quality(
            _write_model(
                {
                    "id": "untrusted-script",
                    "type": "html",
                    "heading_level": 2,
                    "content": "<div><script>window.evil = true;</script></div>",
                }
            )
        )

        self.assertFalse(result.ok)
        self.assertTrue(any("contains script without trusted_html" in error for error in result.errors))

    def test_check_model_rejects_inline_event_without_trusted_html(self) -> None:
        result = check_model_quality(
            _write_model(
                {
                    "id": "untrusted-event",
                    "type": "html",
                    "heading_level": 2,
                    "content": '<button onclick="void 0">実行</button>',
                }
            )
        )

        self.assertFalse(result.ok)
        self.assertTrue(any("contains inline event handler without trusted_html" in error for error in result.errors))

    def test_check_model_rejects_javascript_url_attributes_without_trusted_html(self) -> None:
        cases = {
            "href": '<a href="&#x6a;ava\tscript&#x3a;alert(1)">link</a>',
            "xlink:href": '<svg><a xlink:href="&#x09;JaVa\nScRiPt:alert(1)">link</a></svg>',
            "formaction": '<form><button formaction="&#x6a; a v a s c r i p t&#x3a;alert(1)">send</button></form>',
            "action": '<form action="\u0000javascript:alert(1)"><button>send</button></form>',
        }
        for attribute, content in cases.items():
            with self.subTest(attribute=attribute):
                result = check_model_quality(
                    _write_model(
                        {
                            "id": f"unsafe-{attribute.replace(':', '-')}",
                            "type": "html",
                            "heading_level": 2,
                            "content": content,
                        }
                    )
                )
                self.assertFalse(result.ok)
                self.assertTrue(any("contains javascript URL without trusted_html" in error for error in result.errors))

    def test_check_model_accepts_safe_url_schemes_without_trusted_html(self) -> None:
        result = check_model_quality(
            _write_model(
                {
                    "id": "safe-links",
                    "type": "html",
                    "heading_level": 2,
                    "content": (
                        '<a href="https://example.test">https</a>'
                        '<a href="/relative">relative</a>'
                        '<a href="mailto:review@example.test">mail</a>'
                        '<form action="/submit"><button formaction="/submit">send</button></form>'
                    ),
                }
            )
        )
        self.assertTrue(result.ok, result.errors)

    def test_check_model_rejects_untrusted_embedded_execution_surfaces(self) -> None:
        cases = {
            "srcdoc": '<iframe srcdoc="&lt;script&gt;alert(1)&lt;/script&gt;"></iframe>',
            "iframe": '<iframe src="https://example.test/frame"></iframe>',
            "frame": '<frame src="https://example.test/frame">',
            "object": '<object data="document.html"></object>',
            "embed": '<embed src="movie.swf">',
            "base": '<base href="https://example.test/">',
            "meta-refresh": '<meta http-equiv="&#x72;EfReSh" content="0;url=https://example.test">',
        }
        for name, content in cases.items():
            with self.subTest(name=name):
                result = check_model_quality(
                    _write_model(
                        {
                            "id": f"unsafe-{name}",
                            "type": "html",
                            "heading_level": 2,
                            "content": content,
                        }
                    )
                )
                self.assertFalse(result.ok)
                self.assertTrue(
                    any("embedded execution surface without trusted_html" in error for error in result.errors)
                )

    def test_check_model_rejects_external_script_src(self) -> None:
        """外部 host からの読み込みは bundle が手元で完結しなくなるので弾く。"""
        result = check_model_quality(
            _write_model(
                {
                    "id": "cdn",
                    "type": "html",
                    "heading_level": 2,
                    "content": '<div><script src="https://cdn.example.com/chart.js"></script></div>',
                },
                trusted_html=True,
            )
        )

        self.assertFalse(result.ok)
        self.assertIn("html block cdn loads an external script", result.errors)

    def test_check_model_rejects_relative_script_src(self) -> None:
        """相対 path の外部 file 読み込みも bundle に含まれないので弾く。"""
        result = check_model_quality(
            _write_model(
                {
                    "id": "local-src",
                    "type": "html",
                    "heading_level": 2,
                    "content": '<div><script src="./my-widget.js"></script></div>',
                }
            )
        )

        self.assertFalse(result.ok)
        self.assertIn("html block local-src loads an external script", result.errors)

    def test_check_model_rejects_external_stylesheet(self) -> None:
        result = check_model_quality(
            _write_model(
                {
                    "id": "web-font",
                    "type": "html",
                    "heading_level": 2,
                    "content": (
                        '<div><link rel="stylesheet" '
                        'href="https://fonts.googleapis.com/css2?family=Inter"></div>'
                    ),
                }
            )
        )

        self.assertFalse(result.ok)
        self.assertIn("html block web-font loads an external stylesheet", result.errors)

    def test_check_model_rejects_entity_and_protocol_relative_external_stylesheets(self) -> None:
        cases = [
            '<link rel="stylesheet" href="&#x68;ttps://cdn.example.test/style.css">',
            '<link rel="stylesheet" href="//cdn.example.test/style.css">',
            '<link rel="stylesheet" href="https:\n//cdn.example.test/style.css">',
            '<link rel="stylesheet" href="data:text/css,body%7Bcolor%3Ared%7D">',
            '<link rel="stylesheet" href="file:///tmp/style.css">',
            '<link rel="stylesheet" href="ftp://cdn.example.test/style.css">',
            '<link rel="stylesheet" href="blob:https://example.test/style">',
            '<link rel="stylesheet" href="/assets/style.css">',
            '<link rel="stylesheet" href="../assets/style.css">',
            '<link rel="stylesheet" href="theme:style.css">',
            r'<link rel="stylesheet" href="https:\\evil.example.test/style.css">',
            r'<link rel="stylesheet" href="http:\\evil.example.test/style.css">',
            r'<link rel="stylesheet" href="&#x68;ttps:\\&#x5c;evil.example.test/style.css">',
            '<style>@import url(&#x68;ttps://cdn.example.test/theme.css);</style>',
            '<style>@import url(//cdn.example.test/theme.css);</style>',
            '<style>@import url(https:\n//cdn.example.test/theme.css);</style>',
            '<style>body { background-image: url(https://cdn.example.test/bg.png); }</style>',
            '<div style="background-image: url(&#x68;ttps:\n//cdn.example.test/bg.png)">bad</div>',
            '<style>@font-face { src: url(//cdn.example.test/font.woff2); }</style>',
            '<style>body { background-image: url(file:///tmp/bg.png); }</style>',
            '<style>body { background-image: url(/assets/bg.png); }</style>',
            '<style>body { background-image: url(../assets/bg.png); }</style>',
            '<style>body { background-image: url(blob:https://example.test/bg); }</style>',
            '<style>@import "../theme.css";</style>',
        ]
        for content in cases:
            with self.subTest(content=content):
                result = check_model_quality(
                    _write_model(
                        {
                            "id": "external-style",
                            "type": "html",
                            "heading_level": 2,
                            "content": content,
                        }
                    )
                )
                self.assertFalse(result.ok)
                self.assertTrue(any("loads an external stylesheet" in error for error in result.errors))

    def test_check_model_accepts_inline_style_without_external_import(self) -> None:
        result = check_model_quality(
            _write_model(
                {
                    "id": "inline-style",
                    "type": "html",
                    "heading_level": 2,
                    "content": (
                        "<style>.safe { color: red; background-image: url(assets/safe.png); }</style>"
                        '<div style="background-image: url(data:image/png;base64,AAAA)">safe</div>'
                        "<p>safe</p>"
                    ),
                }
            )
        )
        self.assertTrue(result.ok, result.errors)

    def test_check_model_accepts_safe_relative_stylesheet_link(self) -> None:
        result = check_model_quality(
            _write_model(
                {
                    "id": "relative-style",
                    "type": "html",
                    "heading_level": 2,
                    "content": '<link rel="stylesheet" href="assets/local.css"><p>safe</p>',
                }
            )
        )
        self.assertTrue(result.ok, result.errors)

    def test_check_model_rejects_external_resource_load_attributes(self) -> None:
        cases = [
            '<img src="https://cdn.example.test/image.png">',
            '<img srcset="assets/local.png 1x, https://cdn.example.test/image.png 2x">',
            '<video poster="//cdn.example.test/poster.png"></video>',
            '<audio src="file:///tmp/audio.mp3"></audio>',
            '<source src="ftp://cdn.example.test/audio.mp3">',
            '<track src="blob:https://example.test/track">',
            '<embed src="https://cdn.example.test/movie.swf">',
            '<object data="/outside/object.html"></object>',
            '<iframe src="../outside/frame.html"></iframe>',
            '<link rel="icon" href="https://cdn.example.test/favicon.ico">',
            '<link rel="preload" href="blob:https://example.test/preload">',
            '<div data-src="https://cdn.example.test/lazy.png">lazy</div>',
            '<svg><feImage href="https://cdn.example.test/filter.png"></feImage></svg>',
            '<svg><feImage xlink:href="&#x68;ttps://cdn.example.test/filter.png"></feImage></svg>',
            '<img lowsrc="//cdn.example.test/low.png">',
            '<body background="\u0000https:\n//cdn.example.test/bg.png">bad</body>',
            '<link imagesrcset="https://cdn.example.test/hero.png 1x">',
        ]
        for content in cases:
            with self.subTest(content=content):
                result = check_model_quality(
                    _write_model(
                        {
                            "id": "external-resource",
                            "type": "html",
                            "heading_level": 2,
                            "content": content,
                        }
                    )
                )
                self.assertFalse(result.ok)
                self.assertTrue(any("disallowed resource URL" in error for error in result.errors))

    def test_check_model_rejects_external_resource_load_attributes_with_trusted_html(self) -> None:
        result = check_model_quality(
            _write_model(
                {
                    "id": "trusted-external-image",
                    "type": "html",
                    "heading_level": 2,
                    "content": '<img src="https://cdn.example.test/image.png">',
                },
                trusted_html=True,
            )
        )
        self.assertFalse(result.ok)
        self.assertTrue(any("disallowed resource URL" in error for error in result.errors))

    def test_check_model_rejects_base_element_even_with_trusted_html(self) -> None:
        for content in (
            '<base href="https://evil.example/"><img src="assets/a.png">',
            '<base href="assets/subdir/"><img src="assets/a.png">',
        ):
            with self.subTest(content=content):
                result = check_model_quality(
                    _write_model(
                        {
                            "id": "forbidden-base",
                            "type": "html",
                            "heading_level": 2,
                            "content": content,
                        },
                        trusted_html=True,
                    )
                )
                self.assertFalse(result.ok)
                self.assertTrue(any("forbidden base element" in error for error in result.errors))

    def test_check_model_rejects_external_svg_presentation_urls(self) -> None:
        cases = [
            '<svg><rect fill="url(https://cdn.example.test/paint.svg)"></rect></svg>',
            '<svg><rect filter="url(&#x68;ttps:\n//cdn.example.test/filter.svg)"></rect></svg>',
            '<svg><rect mask="url(\u0000//cdn.example.test/mask.svg)"></rect></svg>',
        ]
        for content in cases:
            with self.subTest(content=content):
                result = check_model_quality(
                    _write_model(
                        {
                            "id": "external-svg-presentation",
                            "type": "html",
                            "heading_level": 2,
                            "content": content,
                        },
                        trusted_html=True,
                    )
                )
                self.assertFalse(result.ok)
                self.assertTrue(any("disallowed resource URL" in error for error in result.errors))

    def test_check_model_rejects_svg_presentation_css_escapes(self) -> None:
        cases = [
            r'<svg><rect filter="u\72l(https://evil.example/filter.svg)"></rect></svg>',
            r'<svg><rect fill="u\72l(//evil.example/paint.svg)"></rect></svg>',
            r'<svg><rect mask="u\72l(&#x68;ttps:\n//evil.example/mask.svg)"></rect></svg>',
        ]
        for trusted_html in (False, True):
            for content in cases:
                with self.subTest(content=content, trusted_html=trusted_html):
                    result = check_model_quality(
                        _write_model(
                            {
                                "id": "svg-css-escape",
                                "type": "html",
                                "heading_level": 2,
                                "content": content,
                            },
                            trusted_html=trusted_html,
                        )
                    )
                    self.assertFalse(result.ok)
                    self.assertTrue(any("CSS backslash escape" in error for error in result.errors))

    def test_check_model_accepts_local_svg_presentation_urls(self) -> None:
        result = check_model_quality(
            _write_model(
                {
                    "id": "safe-svg-presentation",
                    "type": "html",
                    "heading_level": 2,
                    "content": (
                        '<svg><defs><filter id="local"></filter></defs>'
                        '<rect fill="url(#local)" filter="url(assets/filter.svg)"></rect></svg>'
                    ),
                },
                trusted_html=True,
            )
        )
        self.assertTrue(result.ok, result.errors)

    def test_check_model_accepts_safe_resource_load_attributes(self) -> None:
        result = check_model_quality(
            _write_model(
                {
                    "id": "safe-resources",
                    "type": "html",
                    "heading_level": 2,
                    "content": (
                        '<img src="assets/image.png" srcset="assets/image.png 1x, '
                        'data:image/png;base64,AAAA 2x">'
                        '<video src="assets/video.mp4" poster="data:image/png;base64,AAAA"></video>'
                        '<link rel="icon" href="data:image/png;base64,AAAA">'
                        '<link rel="preload" href="assets/app.js">'
                        '<svg><feImage href="assets/filter.png"></feImage></svg>'
                        '<img lowsrc="data:image/png;base64,AAAA">'
                        '<body background="assets/background.png"></body>'
                        '<link imagesrcset="assets/hero.png 1x, data:image/png;base64,AAAA 2x">'
                    ),
                }
            )
        )
        self.assertTrue(result.ok, result.errors)

    def test_check_model_rejects_css_backslash_escapes_without_trusted_html(self) -> None:
        cases = [
            r"<style>.unsafe { background: u\72l(https://cdn.example.test/bg.png); }</style>",
            r"<style>@font-face { src: \75\72\6c(//cdn.example.test/font.woff2); }</style>",
            r'<div style="background: u\72l(https://cdn.example.test/bg.png)">unsafe</div>',
        ]
        for content in cases:
            with self.subTest(content=content):
                result = check_model_quality(
                    _write_model(
                        {
                            "id": "css-escape",
                            "type": "html",
                            "heading_level": 2,
                            "content": content,
                        }
                    )
                )
                self.assertFalse(result.ok)
                self.assertTrue(
                    any("CSS backslash escape" in error for error in result.errors)
                )

    def test_check_model_rejects_css_backslash_escapes_with_trusted_html(self) -> None:
        cases = [
            r"<style>.unsafe { background: u\72l(https://cdn.example.test/bg.png); }</style>",
            r"<style>@\69mport url(//cdn.example.test/theme.css);</style>",
            r"<style>@font-face { src: \75\72\6c(https://cdn.example.test/font.woff2); }</style>",
            r'<div style="background: u\72l(&#x68;ttps:\\//cdn.example.test/bg.png)">unsafe</div>',
        ]
        for content in cases:
            with self.subTest(content=content):
                result = check_model_quality(
                    _write_model(
                        {
                            "id": "trusted-css-escape",
                            "type": "html",
                            "heading_level": 2,
                            "content": content,
                        },
                        trusted_html=True,
                    )
                )
                self.assertFalse(result.ok)
                self.assertTrue(any("CSS backslash escape" in error for error in result.errors))

    def test_check_model_accepts_mermaid_v11_diagram_prefixes(self) -> None:
        prefixes = [
            "flowchart",
            "graph",
            "sequenceDiagram",
            "stateDiagram",
            "classDiagram",
            "erDiagram",
            "gantt",
            "journey",
            "timeline",
            "mindmap",
            "quadrantChart",
            "C4Context",
            "pie",
            "gitGraph",
            "requirementDiagram",
            "sankey",
            "xychart",
            "architecture",
            "block",
            "packet",
            "kanban",
            "radar",
            "treemap",
            "zenuml",
        ]
        for prefix in prefixes:
            with self.subTest(prefix=prefix):
                result = check_model_quality(
                    _write_model(
                        {
                            "id": f"diagram-{prefix.lower()}",
                            "type": "diagram",
                            "heading_level": 2,
                            "content": f"{prefix}\n  A --> B",
                        }
                    )
                )
                self.assertTrue(result.ok, result.errors)
                self.assertEqual(result.warnings, [])


def _write_model(block: dict[str, object], *, trusted_html: bool = False) -> Path:
    tmp_dir = tempfile.TemporaryDirectory()
    path = Path(tmp_dir.name) / "model.json"
    payload = {
        "schema_version": "1.0",
        "document_id": "quality-test",
        "title": "Quality Test",
        "generated_at": "2026-05-17T00:00:00+09:00",
        "metadata": {"trusted_html": trusted_html},
        "blocks": [block],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    _TEMP_DIRS.append(tmp_dir)
    return path


_TEMP_DIRS: list[tempfile.TemporaryDirectory[str]] = []


if __name__ == "__main__":
    unittest.main()
