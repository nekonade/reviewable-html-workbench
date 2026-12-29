from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from scripts.html_review_workbench.comment_store import CommentStoreError, validate_comments_payload
from scripts.html_review_workbench.ingest_review import ingest_review
from scripts.html_review_workbench.model_quality import check_model_quality
from scripts.html_review_workbench.publish import publish_bundle
from scripts.html_review_workbench.render import render_bundle
from scripts.html_review_workbench.review_requests import validate_document_review_requests


class CommentContractTest(unittest.TestCase):
    def test_legacy_range_comment_remains_valid_without_rewrite(self) -> None:
        thread = _thread(comment="Keep the legacy range.")
        thread["anchor"] = {"start": 2, "end": 8}

        validate_comments_payload(_comments(thread))

        self.assertEqual(thread["anchor"], {"start": 2, "end": 8})

    def test_position_comments_accept_start_and_end_utf16_offsets(self) -> None:
        for offset, prefix, suffix in [(0, "", "先頭"), (12, "末尾", "")]:
            with self.subTest(offset=offset):
                thread = _thread(selected_text="", comment="ここで改行してください。")
                thread.update(
                    {
                        "prefix": prefix,
                        "suffix": suffix,
                        "anchor": {"kind": "position", "offset": offset, "unit": "utf16-code-unit"},
                    }
                )
                validate_comments_payload(_comments(thread))

    def test_invalid_position_and_range_anchors_are_rejected(self) -> None:
        invalid_anchors = [
            {"kind": "position", "offset": -1, "unit": "utf16-code-unit"},
            {"kind": "position", "offset": 0, "unit": "code-point"},
            {"start": 5, "end": 5},
            {"start": 5},
        ]
        for anchor in invalid_anchors:
            with self.subTest(anchor=anchor):
                thread = _thread(selected_text="" if anchor.get("kind") == "position" else "target")
                thread["anchor"] = anchor
                with self.assertRaises(CommentStoreError):
                    validate_comments_payload(_comments(thread))

    def test_single_and_multiple_choice_snapshots_are_valid(self) -> None:
        single = _thread(comment="")
        single["choice_response"] = _choice("single", ["adopt"])
        multiple = _thread(comment="補足")
        multiple["choice_response"] = _choice("multiple", ["adopt", "revise"])

        validate_comments_payload(_comments(single, multiple))

    def test_invalid_choice_snapshots_are_rejected(self) -> None:
        cases: list[dict[str, object]] = []
        unknown = _choice("single", ["missing"])
        cases.append(unknown)
        duplicate_options = _choice("single", ["adopt"])
        duplicate_options["options"].append(copy.deepcopy(duplicate_options["options"][0]))
        cases.append(duplicate_options)
        duplicate_selection = _choice("multiple", ["adopt", "adopt"])
        cases.append(duplicate_selection)
        empty = _choice("multiple", [])
        cases.append(empty)
        too_many_single = _choice("single", ["adopt", "revise"])
        cases.append(too_many_single)

        for choice in cases:
            with self.subTest(choice=choice):
                thread = _thread(comment="")
                thread["choice_response"] = choice
                with self.assertRaises(CommentStoreError):
                    validate_comments_payload(_comments(thread))

    def test_position_comment_cannot_carry_choice_response(self) -> None:
        thread = _thread(selected_text="", comment="")
        thread["anchor"] = {"kind": "position", "offset": 0, "unit": "utf16-code-unit"}
        thread["choice_response"] = _choice("single", ["adopt"])

        with self.assertRaisesRegex(CommentStoreError, "position comments cannot"):
            validate_comments_payload(_comments(thread))

    def test_position_comment_requires_both_context_fields(self) -> None:
        thread = _thread(selected_text="", comment="改行してください。")
        thread["anchor"] = {"kind": "position", "offset": 0, "unit": "utf16-code-unit"}
        thread.pop("prefix")

        with self.assertRaisesRegex(CommentStoreError, "require prefix and suffix"):
            validate_comments_payload(_comments(thread))


class ReviewRequestModelTest(unittest.TestCase):
    def test_review_request_target_and_ids_are_validated(self) -> None:
        model = _model()
        self.assertEqual(validate_document_review_requests(model), [])

        duplicate = copy.deepcopy(model)
        duplicate["blocks"].append(
            {
                "id": "second",
                "type": "html",
                "heading_level": 2,
                "title": "Second",
                "content": "<p>another target</p>",
                "review_requests": [
                    {
                        **copy.deepcopy(model["blocks"][0]["review_requests"][0]),
                        "target": {"text": "another target"},
                    }
                ],
            }
        )
        errors = validate_document_review_requests(duplicate)
        self.assertTrue(any("duplicates review request id" in error for error in errors))

    def test_repeated_target_requires_disambiguating_context(self) -> None:
        model = _model()
        model["blocks"][0]["content"] = "<p>target / target</p>"
        model["blocks"][0]["review_requests"][0]["target"] = {"text": "target"}

        errors = validate_document_review_requests(model)

        self.assertTrue(any("target is ambiguous" in error for error in errors))

    def test_empty_options_stop_check_model(self) -> None:
        model = _model()
        model["blocks"][0]["review_requests"][0]["options"] = []
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "model.json"
            path.write_text(json.dumps(model, ensure_ascii=False), encoding="utf-8")

            result = check_model_quality(path)

        self.assertFalse(result.ok)
        self.assertTrue(any("expected at least 1 items" in error for error in result.errors))

    def test_request_context_is_limited_to_captured_48_code_units(self) -> None:
        model = _model()
        model["blocks"][0]["review_requests"][0]["target"]["prefix"] = "x" * 49
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "model.json"
            path.write_text(json.dumps(model, ensure_ascii=False), encoding="utf-8")

            result = check_model_quality(path)

        self.assertFalse(result.ok)
        self.assertTrue(any("expected length <= 48" in error for error in result.errors))

    def test_renderer_emits_safe_request_metadata_and_manifest_snapshot(self) -> None:
        model = _model()
        model["blocks"][0]["review_requests"][0]["question"] = "UNIQUE_PRIVATE_REVIEW_QUESTION </script>"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model_path = root / "model.json"
            output = root / "bundle"
            model_path.write_text(json.dumps(model, ensure_ascii=False), encoding="utf-8")

            index = render_bundle(model_path, output)
            html = index.read_text(encoding="utf-8")
            manifest = json.loads((output / "renderer-manifest.json").read_text(encoding="utf-8"))

        self.assertIn('id="reviewRequestsData"', html)
        self.assertNotIn("UNIQUE_PRIVATE_REVIEW_QUESTION </script>", html)
        self.assertIn("UNIQUE_PRIVATE_REVIEW_QUESTION \\u003c/script\\u003e", html)
        self.assertEqual(manifest["review_blocks"][1]["review_requests"][0]["id"], "wording-decision")


class ChoiceIngestionTest(unittest.TestCase):
    def test_resolved_choice_remains_actionable_and_gate_includes_ids_and_labels(self) -> None:
        thread = _thread(comment="", status="resolved")
        thread["choice_response"] = _choice("single", ["adopt"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_review_bundle(root, _comments(thread))

            result = ingest_review(root)
            state = json.loads((root / "annotations/review-cycle-state.json").read_text(encoding="utf-8"))

        entry = state["classifications"][0]
        self.assertEqual(entry["classification"], "actionable")
        self.assertEqual(entry["reason"], "choice_response")
        self.assertEqual(entry["choice_response"]["selected_options"], [{"id": "adopt", "label": "採用"}])
        self.assertEqual(
            result.payload["gate"]["resolved_actionable"][0]["choice_response"]["selected_options"],
            [{"id": "adopt", "label": "採用"}],
        )

    def test_apply_model_never_treats_choice_note_as_replacement_command(self) -> None:
        thread = _thread(comment='Replace "target" with "changed".')
        thread["choice_response"] = _choice("single", ["adopt"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_review_bundle(root, _comments(thread))
            model_path = root / "model.json"
            model = _model()
            model_path.write_text(json.dumps(model, ensure_ascii=False), encoding="utf-8")
            before = model_path.read_bytes()

            result = ingest_review(root, model_path=model_path, apply_model=True)
            after = model_path.read_bytes()

        self.assertEqual(result.payload["model_updates"]["applied"], 0)
        self.assertEqual(after, before)


class ReviewPublishTest(unittest.TestCase):
    def test_cli_publish_removes_request_metadata_and_position_markers(self) -> None:
        model = _model()
        model["blocks"][0]["review_requests"][0]["question"] = "UNIQUE_PRIVATE_REVIEW_QUESTION"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model_path = root / "model.json"
            bundle = root / "bundle"
            published = root / "published"
            model_path.write_text(json.dumps(model, ensure_ascii=False), encoding="utf-8")
            index = render_bundle(model_path, bundle)
            source = index.read_text(encoding="utf-8").replace(
                "alpha target omega",
                'alpha <button class="cx review-position-marker" data-position-marker="" '
                'data-comment="cmt-position"><span class="cx-num">7</span></button>target omega',
            )
            index.write_text(source, encoding="utf-8")

            publish_bundle(bundle, published)
            html = (published / "index.html").read_text(encoding="utf-8")

        self.assertNotIn("UNIQUE_PRIVATE_REVIEW_QUESTION", html)
        self.assertNotIn("reviewRequestsData", html)
        self.assertNotIn("data-position-marker", html)
        self.assertNotIn("cmt-position", html)
        self.assertIn("alpha target omega", html)

    def test_browser_publish_export_explicitly_removes_review_runtime_nodes(self) -> None:
        script = (Path(__file__).resolve().parents[1] / "templates/assets/publish-export.js").read_text(
            encoding="utf-8"
        )

        self.assertIn(".review-position-marker, [data-position-marker], #reviewRequestsData", script)
        self.assertIn('node.removeAttribute("tabindex")', script)


class ReviewUiContractTest(unittest.TestCase):
    def test_position_comment_ui_uses_utf16_context_and_safe_fallback(self) -> None:
        root = Path(__file__).resolve().parents[1]
        script = (root / "templates/review-comments.js").read_text(encoding="utf-8")
        resolve_block = script[
            script.index("function resolvePositionOffset") : script.index("function insertPositionMarker")
        ]
        clear_block = script[
            script.index("function clearReviewHighlights") : script.index("function clearBlockCommentBadges")
        ]

        self.assertIn('unit: "utf16-code-unit"', script)
        self.assertIn("slice(Math.max(0, offset - 48), offset)", script)
        self.assertIn("exactCandidates.length === 1 ? exactCandidates[0] : null", resolve_block)
        self.assertNotIn("bestScore", resolve_block)
        self.assertIn(".review-position-marker[data-comment]", clear_block)
        self.assertIn("marker.remove();", clear_block)
        self.assertIn("addBlockCommentBadge(block, thread, index + 1)", script)

    def test_position_and_choice_ui_are_keyboard_and_screen_reader_operable(self) -> None:
        root = Path(__file__).resolve().parents[1]
        script = (root / "templates/review-comments.js").read_text(encoding="utf-8")
        renderer = (root / "scripts/html_review_workbench/render_blocks.py").read_text(encoding="utf-8")

        for marker in [
            "<fieldset data-choice-fieldset>",
            "<legend data-choice-question>",
            'role="alert"',
            'setAttribute("aria-invalid", "true")',
            'event.key === "Escape"',
            'event.key !== "Enter" || !event.altKey',
            "state.returnFocusElement.focus({ preventScroll: true })",
            "selection.kind === \"position\" ? t.commentPositionBtn : t.commentSelectionBtn",
        ]:
            self.assertIn(marker, script)
        self.assertIn('tabindex="0"', renderer)

    def test_article_paragraphs_keep_visible_spacing(self) -> None:
        css = (Path(__file__).resolve().parents[1] / "templates/style.css").read_text(encoding="utf-8")

        self.assertIn(".block-content > p + p { margin-top: var(--sp-4); }", css)


def _thread(
    *,
    selected_text: str = "target",
    comment: str = "Review this.",
    status: str = "needs_agent_review",
) -> dict[str, object]:
    return {
        "id": "cmt-choice",
        "document_id": "review-request-doc",
        "block_id": "overview",
        "selected_text": selected_text,
        "prefix": "alpha ",
        "suffix": " omega",
        "comment": comment,
        "status": status,
        "created_at": "2026-08-09T00:00:00+09:00",
        "replies": [],
    }


def _comments(*threads: dict[str, object]) -> dict[str, object]:
    return {"schema_version": "1.0", "document_id": "review-request-doc", "comments": list(threads)}


def _choice(mode: str, selected: list[str]) -> dict[str, object]:
    return {
        "request_id": "wording-decision",
        "question": "どの案を採用しますか？",
        "selection_mode": mode,
        "options": [
            {"id": "adopt", "label": "採用", "description": "そのまま採用します。"},
            {"id": "revise", "label": "修正", "description": "修正して採用します。"},
        ],
        "selected_option_ids": selected,
    }


def _model() -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "document_id": "review-request-doc",
        "title": "Review Request Test",
        "generated_at": "2026-08-09T00:00:00+09:00",
        "blocks": [
            {
                "id": "overview",
                "type": "html",
                "heading_level": 2,
                "title": "Overview",
                "content": "<p>alpha target omega</p>",
                "review_required": True,
                "review_requests": [
                    {
                        "id": "wording-decision",
                        "target": {"text": "target", "prefix": "alpha ", "suffix": " omega"},
                        "question": "どの案を採用しますか？",
                        "selection_mode": "single",
                        "options": [
                            {"id": "adopt", "label": "採用", "description": "そのまま採用します。"},
                            {"id": "revise", "label": "修正", "description": "修正して採用します。"},
                        ],
                    }
                ],
            }
        ],
    }


def _write_review_bundle(root: Path, payload: dict[str, object]) -> None:
    annotations = root / "annotations"
    annotations.mkdir(parents=True)
    (annotations / "comments.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    (root / "renderer-manifest.json").write_text(
        json.dumps({"document": {"id": "review-request-doc"}}), encoding="utf-8"
    )


if __name__ == "__main__":
    unittest.main()
