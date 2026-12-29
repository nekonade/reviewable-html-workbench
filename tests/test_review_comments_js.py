from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ReviewCommentsJavaScriptTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node is required for browser-export sanitizer test")
    def test_browser_export_sanitizer_removes_real_review_metadata_and_markers(self) -> None:
        script_path = ROOT / "templates/assets/publish-export.js"
        markup = (
            '<div><p data-review-requests="LEAK_ATTR">Visible body</p>'
            '<script id="reviewRequestsData">'
            '{"question":"LEAK_QUESTION","choice_response":"LEAK_CHOICE"}'
            "</script>"
            '<button class="cx review-position-marker" data-position-marker="" '
            'data-comment="LEAK_MARKER"><span>7</span></button></div>'
        )
        program = (
            "global.window = {};"
            "const fs = require('fs');"
            f"eval(fs.readFileSync({json.dumps(str(script_path))}, 'utf8'));"
            f"process.stdout.write(window.reviewableWorkbenchPublish.stripReviewRuntimeMarkup({json.dumps(markup)}));"
        )

        result = subprocess.run(
            ["node", "-e", program],
            check=True,
            capture_output=True,
            text=True,
        )

        self.assertIn("Visible body", result.stdout)
        for secret in [
            "LEAK_ATTR",
            "LEAK_QUESTION",
            "LEAK_CHOICE",
            "LEAK_MARKER",
            "reviewRequestsData",
            "review-position-marker",
            "data-position-marker",
        ]:
            self.assertNotIn(secret, result.stdout)

    @unittest.skipUnless(shutil.which("node"), "node is required for import ID validation test")
    def test_standalone_import_rejects_invalid_choice_contract_ids(self) -> None:
        script_path = ROOT / "templates/review-comments.js"
        program = (
            "const fs = require('fs');"
            f"const source = fs.readFileSync({json.dumps(str(script_path))}, 'utf8');"
            "const match = source.match(/const REVIEW_CONTRACT_ID = (\\/[^;]+\\/);/);"
            "if (!match) process.exit(2);"
            "const pattern = eval(match[1]);"
            "const valid = ['decision_1', 'keep-option'];"
            "const invalid = ['bad id', '.hidden', '日本語', 'x'.repeat(65)];"
            "if (!valid.every((id) => pattern.test(id))) process.exit(3);"
            "if (!invalid.every((id) => !pattern.test(id))) process.exit(4);"
        )

        subprocess.run(["node", "-e", program], check=True)
        source = script_path.read_text(encoding="utf-8")
        self.assertIn("isValidContractId(choice.request_id)", source)
        self.assertIn("isValidContractId(option.id)", source)

    def test_review_comments_js_keeps_hardening_boundaries_visible(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        publish_script = (ROOT / "templates/assets/publish-export.js").read_text(encoding="utf-8")

        for function_name in [
            "loadComments",
            "saveComments",
            "scheduleSelectionCapture",
            "shouldIgnoreSelectionCaptureEvent",
            "selectionAnchorInBlock",
            "captureImageBlockClick",
            "clearDocumentSelectionForNonTextTarget",
            "reviewBlockForRange",
            "renderCommentCards",
            "positionCards",
            "scrollActiveCardIntoView",
            "initCommentRailScroll",
            "resolveHighlightOffsets",
            "findBestOccurrence",
            "activate",
            "initPublishToggle",
            "setPublished",
            "threadCardState",
            "normalizeThreadStatus",
            "showSaveError",
        ]:
            self.assertIn(f"function {function_name}", script)

        for function_name in [
            "buildPublishedDoc",
            "collectMermaidScripts",
            "fetchAssetText",
            "downloadPublishedDoc",
        ]:
            self.assertIn(f"function {function_name}", publish_script)

    def test_line_selection_uses_deferred_capture_and_range_endpoint_fallback(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")

        self.assertIn('document.addEventListener("pointerup", scheduleSelectionCapture)', script)
        self.assertIn("shouldIgnoreSelectionCaptureEvent(event)", script)
        self.assertIn("ui.root.contains(event.target)", script)
        self.assertIn('.cx[data-comment], [data-comment-badge]', script)
        self.assertIn("window.setTimeout(captureSelection, 0)", script)
        self.assertIn("closestReviewBlock(range.startContainer)", script)
        self.assertIn("closestReviewBlock(range.endContainer)", script)

    def test_image_block_click_creates_commentable_selection(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")

        self.assertIn('event.target.closest?.(".generated-image img")', script)
        self.assertIn("clearDocumentSelectionForNonTextTarget()", script)
        self.assertIn('selectedText: image.getAttribute("alt")', script)
        self.assertIn("image.getBoundingClientRect()", script)

    def test_image_review_saves_the_server_copy_path(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")

        self.assertIn('typeof body.copy_path !== "string"', script)
        self.assertIn("relative_path: body.copy_path", script)

    def test_image_context_menu_is_fixed_and_stacks_above_document_ui(self) -> None:
        css = (ROOT / "templates/style.css").read_text(encoding="utf-8")
        menu_start = css.index(".review-image-context-menu {")
        menu_block = css[menu_start : css.index("}", menu_start) + 1]

        self.assertIn("position: fixed;", menu_block)
        self.assertIn("z-index: 10001;", menu_block)
        self.assertIn("background: var(--paper);", menu_block)
        self.assertIn("box-shadow: var(--sh-3);", menu_block)
        self.assertIn(".review-image-context-menu[hidden] { display: none !important; }", css)
        self.assertIn(".review-image-context-menu button:hover,", css)
        self.assertIn(".review-image-context-menu button:focus-visible", css)

    def test_image_context_menu_closes_when_published_or_dismissed(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        css = (ROOT / "templates/style.css").read_text(encoding="utf-8")

        self.assertIn("function closeImageContextMenu()", script)
        published_block = script[script.index("function setPublished") : script.index("function initTocScrollSpy")]
        self.assertIn("if (on) {\n      closeImageContextMenu();", published_block)
        self.assertIn("if (!imageContextMenu.root.contains(event.target)) {\n      closeImageContextMenu();", script)
        self.assertIn("if (!imageContextMenu.root.hidden) {\n        event.preventDefault();\n        closeImageContextMenu();", script)
        context_menu_block = script[script.index("function handleImageContextMenu") : script.index("function positionContextMenu")]
        self.assertGreaterEqual(context_menu_block.count("closeImageContextMenu();"), 4)
        self.assertIn("body.is-published .review-image-context-menu { display: none !important; }", css)

    def test_comment_click_links_highlight_and_margin_card(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")

        self.assertIn('className = "cx"', script)
        self.assertIn('highlight.dataset.comment = thread.id || ""', script)
        self.assertIn('highlight.dataset.state = threadCardState(thread)', script)
        self.assertIn('card.className = "cmt"', script)
        self.assertIn('card.dataset.cstate = cardState', script)
        self.assertIn('card.dataset.for = thread.id || ""', script)
        self.assertIn('document.querySelectorAll(".cx.is-active, .cmt.is-active")', script)

    def test_comment_card_number_uses_comment_array_index_across_rerenders(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        render_block = script[script.index("function renderCommentCards") : script.index("function createCommentCard")]
        card_inner_block = script[script.index("function cardInner") : script.index("function bindCommentCard")]
        replace_block = script[script.index("function replaceCommentCard") : script.index("function updateThreadAnchors")]
        position_block = script[script.index("function positionCards") : script.index("function scrollActiveCardIntoView")]

        self.assertIn("state.comments.comments.forEach((thread, index) => {", render_block)
        self.assertIn("createCommentCard(thread, index + 1)", render_block)
        self.assertIn("const cardNumberLabel = t.commentNumberLabel(number);", card_inner_block)
        self.assertIn(
            '`  <span class="cmt-number"><span aria-hidden="true">${number}</span><span class="visually-hidden">${escapeHtml(cardNumberLabel)}</span></span>`,',
            card_inner_block,
        )
        self.assertLess(card_inner_block.index('class="cmt-number"'), card_inner_block.index('class="cmt-author"'))
        self.assertIn('class="cmt-state"', card_inner_block)
        self.assertIn("state.comments.comments.findIndex((item) => item.id === thread.id)", replace_block)
        self.assertIn("createCommentCard(thread, index + 1)", replace_block)
        self.assertNotIn("cmt-number", position_block)

    def test_comment_card_number_is_round_and_uses_anchor_state_colors(self) -> None:
        css = (ROOT / "templates/style.css").read_text(encoding="utf-8")
        number_block = css[css.index(".cmt-number {") : css.index("}", css.index(".cmt-number {"))]

        self.assertIn("width: 26px; height: 26px; flex: 0 0 26px;", number_block)
        self.assertIn("border-radius: 50%;", number_block)
        self.assertIn("font-size: 10px;", number_block)
        self.assertIn('.cmt[data-cstate="reply"] .cmt-number,', css)
        self.assertIn('.cmt[data-cstate="resolved"] .cmt-number { color: #000; }', css)
        self.assertIn('[data-theme="dark"] .cmt[data-cstate] .cmt-number { color: var(--surface-dark); }', css)
        for state, color in [
            ("open", "open"),
            ("reply", "reply"),
            ("resolved", "resolved"),
        ]:
            self.assertRegex(
                css,
                rf'\.cmt\[data-cstate="{state}"\] \.cmt-number\s*{{ background: var\(--{color}\); }}',
            )

    def test_comment_card_number_label_is_localized(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        ja_block = script[script.index("ja: {") : script.index("},\n    en: {")]
        en_block = script[script.index("en: {") : script.index("},\n  });")]

        self.assertIn('commentNumberLabel: function (number) { return "本文のコメント番号 " + number; },', ja_block)
        self.assertIn('commentNumberLabel: function (number) { return "Document comment number " + number; },', en_block)

    def test_activation_reveals_card_in_rail_and_never_scrolls_the_document(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        activate_block = script[script.index("function activate") : script.index("function setActiveClasses")]
        reveal_block = script[script.index("function scrollActiveCardIntoView") : script.index("function schedulePositionCards")]

        # Scrolling the document (the body column) on activation is the bug we
        # removed; only the comment rail may scroll.
        self.assertNotIn("scrollIntoView", script)
        self.assertIn("setActiveClasses(commentId);", activate_block)
        self.assertIn("schedulePositionCards();", activate_block)
        self.assertIn("scrollActiveCardIntoView(commentId)", activate_block)
        self.assertIn('document.getElementById("cmtLayer")', reveal_block)
        self.assertIn("layer.scrollTo", reveal_block)
        self.assertNotIn("window.scroll", reveal_block)

    def test_position_cards_orders_by_anchor_without_absolute_layout(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        position_block = script[script.index("function positionCards") : script.index("function scrollActiveCardIntoView")]

        self.assertNotIn("layoutCardTops", script)
        self.assertNotIn("state.pin", script)
        self.assertIn('card.style.position = "";', position_block)
        self.assertIn('card.style.top = "";', position_block)
        self.assertIn("commentSelector(card.dataset.for)", position_block)
        self.assertIn("getBoundingClientRect().top", position_block)
        self.assertIn("layer.appendChild(card)", position_block)

    def test_comment_rail_scrolls_independently(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")

        self.assertIn("initCommentRailScroll();", script)
        rail_block = script[script.index("function initCommentRailScroll") : script.index("function activate")]

        self.assertIn('layer.addEventListener("wheel"', rail_block)
        self.assertIn("event.preventDefault();", rail_block)
        self.assertIn("layer.scrollTop += event.deltaY;", rail_block)

    def test_highlight_reanchors_selected_text_after_body_edits(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")

        for function_name in [
            "resolveHighlightOffsets",
            "findBestOccurrence",
            "commonPrefixLen",
            "commonSuffixLen",
            "blockAnchorText",
        ]:
            self.assertIn(f"function {function_name}", script)

        select_block = script[script.index("function highlightThreadSelection") : script.index("function highlightByOffsets")]
        resolve_block = script[script.index("function resolveHighlightOffsets") : script.index("function findBestOccurrence")]

        # Offsets are resolved against the current text before falling back.
        self.assertIn("resolveHighlightOffsets(block, thread)", select_block)
        self.assertIn("highlightByOffsets(block, thread, resolved.start, resolved.end, number)", select_block)
        # Stored offsets are trusted only while they still cover the selected text.
        self.assertIn("fullText.slice(anchor.start, anchor.end)", resolve_block)
        self.assertIn("findBestOccurrence(fullText, selected, thread.prefix, thread.suffix)", resolve_block)

    def test_filter_visibility_keeps_highlight_text_visible(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        filter_block = script[script.index("function applyFilterVisibility") : script.index("function shouldShowThreadByFilter")]

        self.assertIn('highlight.querySelectorAll(".cx-num").forEach((badge) => {', filter_block)
        self.assertIn("badge.hidden = !visible;", filter_block)
        self.assertNotIn("highlight.hidden = !visible;", filter_block)

    def test_review_comments_js_does_not_mix_ingestion_classification_into_ui_status(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        status_block = script[script.index("const COMMENT_STATUS") : script.index("const STATUS_VALUES")]

        for classification in ["actionable", "needs_clarification", "blocked", "already_addressed"]:
            self.assertNotIn(classification, status_block)

    def test_publish_preview_exports_clean_html_without_review_runtime(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        publish_script = (ROOT / "templates/assets/publish-export.js").read_text(encoding="utf-8")

        self.assertIn("initPublishToggle();", script)
        self.assertIn('document.body.classList.contains("is-published")', script)
        self.assertIn("window.reviewableWorkbenchPublish.downloadPublishedDoc({ toastMessage: t.publishToast });", script)
        self.assertIn('document.querySelector("#canvas .doc-shell")', publish_script)
        self.assertIn('clone.querySelectorAll(".toc, .cmt-rail, .doc-status, .byline, .cx-num")', publish_script)
        self.assertIn('clone.querySelectorAll(".cx")', publish_script)
        self.assertIn('clone.querySelectorAll(".review-comment-highlight")', publish_script)
        self.assertIn('clone.querySelectorAll(".review-comment-badge")', publish_script)
        self.assertIn('"<body class=\\"is-published\\">\\n"', publish_script)
        self.assertIn("const css = await collectCSS();", publish_script)
        self.assertIn('const publishOverrides = await fetchAssetText("assets/publish-overrides.css") || DEFAULT_PUBLISH_OVERRIDES;', publish_script)
        self.assertIn("const mermaidScripts = await collectMermaidScripts(clone);", publish_script)
        self.assertIn('toast((options && options.toastMessage) || "Published HTML exported");', publish_script)

    def test_build_published_doc_inlines_diagram_zoom_script(self) -> None:
        script = (ROOT / "templates/assets/publish-export.js").read_text(encoding="utf-8")
        publish_block = script[script.index("async function collectMermaidScripts") : script.index("async function buildPublishedDoc")]

        self.assertIn('clone.querySelector(".mermaid")', publish_block)
        self.assertIn('fetchAssetText("assets/mermaid.min.js")', publish_block)
        self.assertIn('fetchAssetText("assets/diagram-zoom.js")', publish_block)
        self.assertIn('document.querySelector(\'script[data-role="reviewable-mermaid-init"]\')', script)
        self.assertIn("MERMAID_INIT_JS", script)
        self.assertIn("mermaidScripts +", script)

    def test_published_i18n_keys_exist(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        ja_block = script[script.index("ja: {") : script.index("},\n    en: {")]
        en_block = script[script.index("en: {") : script.index("},\n  });")]

        for key in [
            "publishLabel",
            "publishActive",
            "publishTitle",
            "publishStandard",
            "publishMax",
            "publishDownload",
            "publishExit",
            "publishExitLabel",
            "publishToast",
        ]:
            self.assertIn(f"{key}:", ja_block)
            self.assertIn(f"{key}:", en_block)

    def test_published_escape_handler(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        start = script.index("function initPublishToggle()")
        publish_block = script[start : script.index("function setPublished", start)]

        self.assertIn('event.key === "Escape"', publish_block)
        self.assertIn("is-published", publish_block)

    def test_sse_functions_exist(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        for function_name in [
            "initEventSource",
            "fetchAndMergeComments",
            "mergeRemoteComments",
            "showUpdateBanner",
        ]:
            self.assertIn(f"function {function_name}", script)

    def test_sse_i18n_keys_exist(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        ja_block = script[script.index("ja: {") : script.index("},\n    en: {")]
        en_block = script[script.index("en: {") : script.index("},\n  });")]

        for key in ["agentReplied", "docUpdated", "reloadBtn", "closeBtn"]:
            self.assertIn(f"{key}:", ja_block, f"Missing ja i18n key: {key}")
            self.assertIn(f"{key}:", en_block, f"Missing en i18n key: {key}")

    def test_save_comments_surfaces_server_errors(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        save_block = script[script.index("async function saveComments") : script.index("function scheduleSelectionCapture")]
        ja_block = script[script.index("ja: {") : script.index("},\n    en: {")]
        en_block = script[script.index("en: {") : script.index("},\n  });")]

        self.assertIn("function showSaveError", script)
        self.assertIn("body = await response.json();", save_block)
        self.assertIn("markUnsynced(\"\");", save_block)
        self.assertIn("saveError:", ja_block)
        self.assertIn("saveError:", en_block)

    def test_save_comments_marks_http_and_transport_failures_as_unsynchronized(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        save_block = script[script.index("async function saveComments") : script.index("function scheduleSelectionCapture")]
        ja_block = script[script.index("ja: {") : script.index("},\n    en: {")]
        en_block = script[script.index("en: {") : script.index("},\n  });")]

        self.assertIn("response.ok && body?.ok === true", save_block)
        self.assertGreaterEqual(save_block.count("markUnsynced(\"\");"), 2)
        self.assertIn("return false;", save_block)
        self.assertIn("if (response.ok && body?.ok === true)", save_block)
        self.assertIn("このブラウザ内にのみ保存されています。Exportして退避してください", ja_block)
        self.assertIn("Browser only · not synchronized", en_block)

    def test_pending_local_comments_are_not_replaced_or_automatically_uploaded(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        load_block = script[script.index("async function loadComments") : script.index("async function saveComments")]
        save_block = script[script.index("async function saveComments") : script.index("function scheduleSelectionCapture")]

        self.assertIn("if (hasPendingSync())", load_block)
        self.assertIn("state.comments = local;", load_block)
        self.assertIn("markUnsynced(\"\", false);", load_block)
        self.assertIn("!options.allowPendingSync", save_block)
        self.assertIn("function rememberPendingSync()", script)
        self.assertIn("function clearPendingSync()", script)
        self.assertIn("function commentsMatchDocument(payload)", script)

    def test_legacy_unsynchronized_local_comments_are_preserved_only_against_empty_remote(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        load_block = script[script.index("async function loadComments") : script.index("async function saveComments")]
        sse_block = script[script.index("async function fetchAndMergeComments") : script.index("function mergeRemoteComments")]

        self.assertIn("hasLegacyUnsyncedLocalComments(local, remote)", load_block)
        self.assertIn("state.comments = local;", load_block)
        self.assertIn("markUnsynced(\"\");", load_block)
        self.assertIn("function hasLegacyUnsyncedLocalComments(local, remote)", script)
        self.assertIn("local?.comments?.length && !remote?.comments?.length", script)
        self.assertNotIn("JSON.stringify(thread) !== JSON.stringify(remoteThread)", script)
        self.assertIn("if (hasPendingSync())", sse_block)

    def test_import_rejects_comments_for_a_different_document(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        import_block = script[script.index("function importComments") : script.index("function readLocalComments")]

        self.assertIn("rawCommentsMatchDocument(rawImported)", import_block)
        self.assertIn("commentsMatchDocument(imported)", import_block)
        self.assertIn("showImportError();", import_block)
        self.assertIn("saveComments({ allowPendingSync: true });", import_block)
        self.assertIn("importDocumentMismatch:", script)
        self.assertIn("function rawCommentsMatchDocument(payload)", script)

    def test_unsynchronized_comments_cannot_be_marked_resolved(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        status_block = script[script.index("async function updateThreadStatus") : script.index("function refreshThreadDisplay")]

        self.assertIn("!state.serverWritable || hasPendingSync()", status_block)
        self.assertIn("const previousStatus = thread.status;", status_block)
        self.assertIn("thread.status = previousStatus;", status_block)

    def test_event_source_initialized_after_load(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        load_block = script[script.index("loadComments().then") : script.index("function createUi")]

        self.assertIn("loadComments().then(function ()", load_block)
        self.assertIn("schedulePositionCards();", load_block)
        self.assertIn("initEventSource();", script)

    def test_event_source_opens_events_endpoint(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        init_block = script[script.index("function initEventSource()") : script.index("function fetchAndMergeComments")]

        self.assertIn('if (typeof EventSource === "undefined")', init_block)
        self.assertIn('var es = new EventSource("/events");', init_block)
        self.assertIn('es.addEventListener("comment_updated"', init_block)
        self.assertIn('es.addEventListener("document_updated"', init_block)

    def test_comment_updated_refreshes_remote_comments_except_browser_source(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        init_block = script[script.index("function initEventSource()") : script.index("function fetchAndMergeComments")]
        fetch_block = script[script.index("async function fetchAndMergeComments()") : script.index("function mergeRemoteComments")]

        self.assertIn("var data = JSON.parse(event.data);", init_block)
        self.assertIn('if (data.source === "browser")', init_block)
        self.assertIn("return;", init_block)
        self.assertIn("fetchAndMergeComments();", init_block)
        self.assertIn('fetch(COMMENTS_URL, { cache: "no-store" })', fetch_block)
        self.assertIn("mergeRemoteComments(payload);", fetch_block)

    def test_status_buttons_refresh_thread_without_full_document_rerender(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        resolve_block = script[
            script.index('card.querySelector("[data-thread-resolve]")') :
            script.index('card.querySelector("[data-thread-delete]")')
        ]
        status_block = script[script.index("async function updateThreadStatus") : script.index("function renderReplies")]

        self.assertIn("await updateThreadStatus(thread, COMMENT_STATUS.resolved);", resolve_block)
        self.assertIn("await updateThreadStatus(thread, COMMENT_STATUS.needsAgentReview);", resolve_block)
        self.assertNotIn("renderComments();", resolve_block)
        self.assertIn("if (!await saveComments())", status_block)
        self.assertIn("refreshThreadDisplay(thread);", status_block)
        self.assertIn("function replaceCommentCard(thread)", status_block)
        self.assertIn("current.replaceWith(createCommentCard(thread, index + 1));", status_block)
        self.assertIn("function updateThreadAnchors(thread)", status_block)
        self.assertIn("element.dataset.state = threadCardState(thread);", status_block)
        self.assertIn("function updateBlockCommentState(blockId)", status_block)
        self.assertIn('block.classList.toggle("has-review-comments"', status_block)
        self.assertIn('block.classList.toggle("has-review-replies"', status_block)

    def test_remote_comment_merge_refreshes_existing_threads_without_full_document_rerender(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        merge_block = script[script.index("function mergeRemoteComments") : script.index("function showUpdateBanner")]

        self.assertIn("state.comments.comments.push(newThread);", merge_block)
        self.assertIn("old.replies = newThread.replies;", merge_block)
        self.assertIn("old.status = newThread.status;", merge_block)
        self.assertIn("var hasNewThread = false;", merge_block)
        self.assertIn("var changedExistingThreads = [];", merge_block)
        self.assertIn("var hasAgent = addedReplies.some", merge_block)
        self.assertIn("changed = true;", merge_block)
        self.assertIn("if (hasNewThread) {", merge_block)
        self.assertIn("renderComments();", merge_block)
        self.assertIn("changedExistingThreads.forEach(refreshThreadDisplay);", merge_block)
        self.assertIn("toast(t.agentReplied);", merge_block)
        self.assertNotIn("updateCardStatus(old.id, newThread)", merge_block)

    def test_document_updated_banner_requires_manual_reload(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        document_event_block = script[
            script.index('es.addEventListener("document_updated"') : script.index('es.addEventListener("error"')
        ]
        banner_block = script[script.index("function showUpdateBanner") :]

        self.assertIn("showUpdateBanner(message);", document_event_block)
        self.assertNotIn("window.location.reload()", document_event_block)
        self.assertIn('class="rub-reload"', banner_block)
        self.assertIn('banner.querySelector(".rub-reload").addEventListener("click"', banner_block)
        self.assertIn("window.location.reload();", banner_block)

    def test_ocr_success_does_not_classify_post_response_ui_errors_as_ocr_failure(self) -> None:
        script = (ROOT / "templates/review-comments.js").read_text(encoding="utf-8")
        ocr_block = script[script.index("async function runOcrForImage") : script.index("async function saveImageReview")]
        api_block = ocr_block[: ocr_block.index("    // API成功後の本文反映")]
        post_response_block = ocr_block[ocr_block.index("    // API成功後の本文反映") :]

        self.assertIn("typeof body.text !== \"string\"", api_block)
        self.assertIn("return;", api_block)
        self.assertIn("let text = \"\";", ocr_block)
        self.assertNotIn("showErrorBanner(t.ocrError", post_response_block)
        self.assertIn("function toast(message)", script)
        self.assertIn('notice.className = "pub-toast show";', script)


    def test_image_review_thumbnail_resizes_with_comment_rail_width(self) -> None:
        css = (ROOT / "templates/style.css").read_text(encoding="utf-8")
        thumb_start = css.index(".image-review-thumb {")
        thumb_block = css[thumb_start : css.index("}", thumb_start) + 1]
        img_start = css.index(".image-review-thumb img {")
        img_block = css[img_start : css.index("}", img_start) + 1]

        self.assertIn(".image-review-thumb {", css)
        self.assertIn(".image-review-thumb img {", css)
        self.assertIn("width: 100%;", img_block)
        self.assertIn("height: auto;", img_block)
        self.assertIn("max-width: 100%;", img_block)
        self.assertIn("object-fit: contain;", img_block)
        self.assertIn("min-width: 0;", thumb_block)


if __name__ == "__main__":
    unittest.main()
