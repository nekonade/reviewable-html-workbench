(function () {
  "use strict";

  const I18N = Object.freeze({
    ja: {
      cardState: { open: "未対応", reply: "返信あり", resolved: "解決済み" },
      railLabel: "レビューコメント",
      railHeader: "レビュー",
      resolvedBanner: "解決済みにしました",
      replyPlaceholder: "返信を入力…",
      replyLabel: "返信",
      submitBtn: "送信",
      resolveBtn: "解決",
      reopenBtn: "再オープン",
      deleteBtn: "削除",
      commentCount: function (u, t) { return u + " 件未解決 / " + t + " 件"; },
      focusLabel: "最大化",
      normalLabel: "標準表示",
      filterAll: "すべて",
      filterHideResolved: "未解決のみ",
      filterOnlyOpen: "未対応のみ",
      filterLabel: "レビューフィルタ",
      focusTitle: "最大化モード",
      themeTitle: "テーマ切替",
      tocLabel: "目次",
      tocHeader: "目次",
      publishLabel: "公開プレビュー",
      publishActive: "プレビュー中",
      publishTitle: "公開プレビュー",
      publishStandard: "標準",
      publishMax: "最大化",
      publishDownload: "公開用HTMLを書き出し",
      publishExit: "編集に戻る",
      publishExitLabel: "公開プレビュー",
      publishToast: "公開用HTMLを書き出しました",
      agentReplied: "エージェントが返信しました",
      docUpdated: "ドキュメントが更新されました。リロードして最新版を確認できます",
      savedStatus: "保存済み",
      unsyncedStatus: "このブラウザ内のみ・未同期",
      saveError: "コメントはこのブラウザ内にのみ保存されています。Exportして退避してください",
      importDocumentMismatch: "Importしたコメントの資料IDが、このレビュー画面と一致しません。",
      commentNumberLabel: function (number) { return "本文のコメント番号 " + number; },
      commentSelectionBtn: "コメント",
      commentPositionBtn: "この位置にコメント",
      composerLabel: "レビューコメントを追加",
      commentPlaceholder: "コメントを入力…",
      choiceNotePlaceholder: "補足があれば入力（任意）",
      cancelBtn: "キャンセル",
      saveCommentBtn: "コメントを保存",
      saveChoiceBtn: "回答を保存",
      choiceModeBtn: "選択肢で回答",
      normalModeBtn: "通常コメント",
      choiceRequired: "少なくとも1つ選択してください。",
      positionQuote: function (prefix, suffix) {
        return "挿入位置" + (prefix ? "（直前: " + prefix + "）" : "") + (suffix ? "（直後: " + suffix + "）" : "");
      },
      positionMarkerLabel: function (number) { return "挿入位置のコメント番号 " + number; },
      selectedChoiceLabel: "選択済み",
      choiceSnapshotLabel: "選択肢回答",
      invalidImport: "Importしたコメントの形式または選択肢回答が不正です。",
      reloadBtn: "リロード",
      closeBtn: "閉じる",
      copyReviewBtn: "コピー&レビュー",
      imageReviewLabel: "画像レビュー",
      imageOpenBtn: "画像を開く",
      ocrBtn: "OCR",
      saveImageReviewBtn: "保存",
      imageReviewPlaceholder: "画像へのコメントを入力…",
      imageReviewSaved: "画像レビューを保存しました",
      imageReviewDraft: "下書き",
      ocrRunning: "OCR実行中…",
      ocrDone: "OCR結果を反映しました",
      ocrError: "OCRに失敗しました",
      ocrOverwriteConfirm: "既存の本文をOCR結果で上書きしますか？",
      imageReviewCopyError: "画像のコピーに失敗しました",
      imageReviewOpenError: "画像を開けませんでした",
    },
    en: {
      cardState: { open: "Open", reply: "Has reply", resolved: "Resolved" },
      railLabel: "Review comments",
      railHeader: "Review",
      resolvedBanner: "Marked as resolved",
      replyPlaceholder: "Write a reply…",
      replyLabel: "Reply",
      submitBtn: "Send",
      resolveBtn: "Resolve",
      reopenBtn: "Reopen",
      deleteBtn: "Delete",
      commentCount: function (u, t) { return u + " unresolved / " + t + " total"; },
      focusLabel: "Maximize",
      normalLabel: "Normal",
      filterAll: "All",
      filterHideResolved: "Unresolved only",
      filterOnlyOpen: "Open only",
      filterLabel: "Review filter",
      focusTitle: "Maximize mode",
      themeTitle: "Toggle theme",
      tocLabel: "Table of contents",
      tocHeader: "Contents",
      publishLabel: "Publish preview",
      publishActive: "Previewing",
      publishTitle: "Publish preview",
      publishStandard: "Standard",
      publishMax: "Maximize",
      publishDownload: "Export published HTML",
      publishExit: "Back to edit",
      publishExitLabel: "Published preview",
      publishToast: "Published HTML exported",
      agentReplied: "Agent replied",
      docUpdated: "Document has been updated. Reload to see the latest version.",
      savedStatus: "Saved",
      unsyncedStatus: "Browser only · not synchronized",
      saveError: "Comments are saved only in this browser. Export them for safekeeping.",
      importDocumentMismatch: "The imported comments belong to a different document.",
      commentNumberLabel: function (number) { return "Document comment number " + number; },
      commentSelectionBtn: "Comment",
      commentPositionBtn: "Comment at this position",
      composerLabel: "Add a review comment",
      commentPlaceholder: "Write a comment…",
      choiceNotePlaceholder: "Optional note",
      cancelBtn: "Cancel",
      saveCommentBtn: "Save comment",
      saveChoiceBtn: "Save response",
      choiceModeBtn: "Answer choices",
      normalModeBtn: "Regular comment",
      choiceRequired: "Select at least one option.",
      positionQuote: function (prefix, suffix) {
        return "Insertion position" + (prefix ? " (before: " + prefix + ")" : "") + (suffix ? " (after: " + suffix + ")" : "");
      },
      positionMarkerLabel: function (number) { return "Insertion-position comment number " + number; },
      selectedChoiceLabel: "Selected",
      choiceSnapshotLabel: "Choice response",
      invalidImport: "The imported comments or choice responses are invalid.",
      reloadBtn: "Reload",
      closeBtn: "Close",
      copyReviewBtn: "Copy & Review",
      imageReviewLabel: "Image review",
      imageOpenBtn: "Open image",
      ocrBtn: "OCR",
      saveImageReviewBtn: "Save",
      imageReviewPlaceholder: "Write a comment on the image…",
      imageReviewSaved: "Image review saved",
      imageReviewDraft: "Draft",
      ocrRunning: "Running OCR…",
      ocrDone: "OCR result applied",
      ocrError: "OCR failed",
      ocrOverwriteConfirm: "Overwrite the existing body with the OCR result?",
      imageReviewCopyError: "Failed to copy the image",
      imageReviewOpenError: "Failed to open the image",
    },
  });

  const lang = document.documentElement.lang === "ja" ? "ja" : "en";
  const t = I18N[lang];

  const COMMENTS_URL = "annotations/comments.json";
  const STORAGE_PREFIX = "reviewable-html-comments:";
  const PENDING_SYNC_PREFIX = "reviewable-html-comments-pending:";
  const THEME_STORAGE_KEY = "reviewable-theme";
  const COMMENT_STATUS = Object.freeze({
    needsAgentReview: "needs_agent_review",
    needsUserReply: "needs_user_reply",
    resolved: "resolved",
  });
  const STATUS_VALUES = [
    COMMENT_STATUS.needsAgentReview,
    COMMENT_STATUS.needsUserReply,
    COMMENT_STATUS.resolved,
  ];
  const REVIEW_CONTRACT_ID = /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/;

  const documentId = document.querySelector("[data-document-id]")?.dataset.documentId || "document";
  const reviewRequestsByBlock = loadReviewRequests();
  const storageKey = STORAGE_PREFIX + documentId;
  const pendingSyncKey = PENDING_SYNC_PREFIX + documentId;
  const state = {
    comments: { schema_version: "1.0", document_id: documentId, comments: [] },
    selected: null,
    selectionRect: null,
    serverWritable: false,
    ignoreSelectionChange: false,
    activeCommentId: null,
    filter: "all",
    positionFrame: 0,
    composerMode: "comment",
    returnFocusElement: null,
    imageContextTarget: null,
  };

  initI18nLabels();

  const ui = createUi();
  document.body.appendChild(ui.root);

  initThemeToggle();
  initFilter();
  initFocusToggle();
  initPublishToggle();
  initTocScrollSpy();
  initCommentRailScroll();

  document.addEventListener("selectionchange", scheduleSelectionCapture);
  document.addEventListener("keyup", scheduleSelectionCapture);
  document.addEventListener("mouseup", scheduleSelectionCapture);
  document.addEventListener("pointerup", scheduleSelectionCapture);
  document.addEventListener("scroll", hideFloatingUi, true);
  document.addEventListener("click", handleDocumentClick);
  document.addEventListener("keydown", handleReviewKeyboard);
  document.addEventListener("contextmenu", handleImageContextMenu);
  window.addEventListener("resize", schedulePositionCards);
  window.addEventListener("load", schedulePositionCards);
  document.fonts?.ready?.then(schedulePositionCards);
  ui.toolbar.addEventListener("mousedown", preserveDocumentSelection);
  ui.commentButton.addEventListener("mousedown", preserveDocumentSelection);
  ui.commentButton.addEventListener("click", openComposerForSelection);
  ui.cancelButton.addEventListener("click", () => closeComposer({ restoreFocus: true }));
  ui.saveButton.addEventListener("click", addCommentFromComposer);
  ui.choiceModeButton.addEventListener("click", () => setComposerMode("choice"));
  ui.commentModeButton.addEventListener("click", () => setComposerMode("comment"));
  ui.commentBody.addEventListener("keydown", async (event) => {
    if (isSubmitShortcut(event)) {
      event.preventDefault();
      await addCommentFromComposer();
    }
  });
  ui.exportButton.addEventListener("click", exportComments);
  ui.importInput.addEventListener("change", importComments);

  const imageContextMenu = createImageContextMenu();
  document.body.appendChild(imageContextMenu.root);

  loadComments().then(function () {
    schedulePositionCards();
    initEventSource();
  });

  function createUi() {
    const root = document.createElement("div");
    root.className = "review-comments-root";
    root.innerHTML = [
      '<div class="review-comments-toolbar" data-comments-toolbar hidden>',
      '  <button type="button" data-comment-button>' + t.commentSelectionBtn + '</button>',
      "</div>",
      '<section class="review-comments-composer" data-comments-composer role="dialog" aria-label="' + t.composerLabel + '" hidden>',
      '  <div class="review-comments-mode-switch" data-comment-mode-switch hidden>',
      '    <button type="button" data-use-choice-mode>' + t.choiceModeBtn + '</button>',
      '    <button type="button" data-use-comment-mode>' + t.normalModeBtn + '</button>',
      "  </div>",
      '  <div class="review-choice-panel" data-choice-panel hidden>',
      '    <fieldset data-choice-fieldset>',
      '      <legend data-choice-question></legend>',
      '      <div class="review-choice-options" data-choice-options></div>',
      "    </fieldset>",
      '    <p class="review-choice-error" data-choice-error role="alert" hidden>' + t.choiceRequired + '</p>',
      "  </div>",
      '  <textarea data-comment-body rows="3" placeholder="' + t.commentPlaceholder + '" aria-label="' + t.commentPlaceholder + '"></textarea>',
      '  <div class="review-comments-composer-actions">',
      '    <button type="button" data-cancel-comment>' + t.cancelBtn + '</button>',
      '    <button type="button" data-save-comment>' + t.saveCommentBtn + '</button>',
      "  </div>",
      "</section>",
      '<div class="review-comments-utility">',
      '  <span class="review-comments-status" data-comments-status>standalone</span>',
      '  <button type="button" data-export-comments>Export</button>',
      '  <label class="review-comments-import">Import<input type="file" accept="application/json" data-import-comments></label>',
      "</div>",
    ].join("");
    const commentRail = ensureCommentRail();
    return {
      root,
      toolbar: root.querySelector("[data-comments-toolbar]"),
      commentButton: root.querySelector("[data-comment-button]"),
      composer: root.querySelector("[data-comments-composer]"),
      commentBody: root.querySelector("[data-comment-body]"),
      cancelButton: root.querySelector("[data-cancel-comment]"),
      saveButton: root.querySelector("[data-save-comment]"),
      modeSwitch: root.querySelector("[data-comment-mode-switch]"),
      choiceModeButton: root.querySelector("[data-use-choice-mode]"),
      commentModeButton: root.querySelector("[data-use-comment-mode]"),
      choicePanel: root.querySelector("[data-choice-panel]"),
      choiceFieldset: root.querySelector("[data-choice-fieldset]"),
      choiceQuestion: root.querySelector("[data-choice-question]"),
      choiceOptions: root.querySelector("[data-choice-options]"),
      choiceError: root.querySelector("[data-choice-error]"),
      exportButton: root.querySelector("[data-export-comments]"),
      importInput: root.querySelector("[data-import-comments]"),
      status: root.querySelector("[data-comments-status]"),
      commentRail,
      commentLayer: commentRail.querySelector("#cmtLayer"),
      commentCount: commentRail.querySelector("#cmtCount"),
    };
  }

  function ensureCommentRail() {
    const existingLayer = document.getElementById("cmtLayer");
    if (existingLayer) {
      return existingLayer.closest(".cmt-rail") || existingLayer.parentElement;
    }
    const rail = document.createElement("aside");
    rail.className = "cmt-rail review-comments-margin-rail";
    rail.setAttribute("aria-label", t.railLabel);
    rail.innerHTML = [
      '<div class="cmt-rail-h">',
      "  <span>" + t.railHeader + "</span>",
      '  <span class="cmt-rail-count" id="cmtCount">—</span>',
      "</div>",
      '<div class="cmt-layer" id="cmtLayer"></div>',
    ].join("");
    document.body.appendChild(rail);
    return rail;
  }

  async function loadComments() {
    const local = readLocalComments();
    if (hasPendingSync()) {
      state.comments = local;
      markUnsynced("", false);
      renderComments();
      return;
    }
    try {
      const response = await fetch(COMMENTS_URL, { cache: "no-store" });
      if (response.ok) {
        const remote = normalizeComments(await response.json());
        if (!commentsMatchDocument(remote)) {
          throw new Error("document_id_mismatch");
        }
        if (hasLegacyUnsyncedLocalComments(local, remote)) {
          state.comments = local;
          markUnsynced("");
          renderComments();
          return;
        }
        state.comments = remote;
        markSynced();
      } else {
        state.comments = local;
        markUnsynced("");
      }
    } catch (_error) {
      state.comments = local;
      markUnsynced("");
    }
    writeLocalComments();
    renderComments();
  }

  async function saveComments(options = {}) {
    writeLocalComments();
    if (hasPendingSync() && !options.allowPendingSync) {
      markUnsynced("", false);
      return false;
    }
    try {
      const response = await fetch(COMMENTS_URL, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(state.comments, null, 2),
      });
      var body = null;
      try {
        body = await response.json();
      } catch (_parseErr) { /* malformed or non-JSON failure */ }
      if (response.ok && body?.ok === true) {
        markSynced();
        return true;
      }
      markUnsynced("");
      return false;
    } catch (_error) {
      markUnsynced("");
      return false;
    }
  }

  function scheduleSelectionCapture(event) {
    if (shouldIgnoreSelectionCaptureEvent(event)) {
      return;
    }
    window.setTimeout(captureSelection, 0);
  }

  function shouldIgnoreSelectionCaptureEvent(event) {
    if (!event?.target) {
      return false;
    }
    if (ui.root.contains(event.target) || ui.commentRail?.contains(event.target)) {
      return true;
    }
    return Boolean(event.target.closest?.(".cx[data-comment], [data-comment-badge]"));
  }

  function captureSelection() {
    if (document.body.classList.contains("is-published")) {
      return;
    }
    if (state.ignoreSelectionChange) {
      return;
    }
    if (ui.root.contains(document.activeElement) || ui.commentRail?.contains(document.activeElement)) {
      return;
    }
    const selection = window.getSelection();
    if (!selection || selection.rangeCount === 0 || selection.isCollapsed) {
      setSelected(null);
      return;
    }
    const text = selection.toString().trim();
    if (!text) {
      setSelected(null);
      return;
    }
    const range = selection.getRangeAt(0);
    if (closestCommentHighlight(range.commonAncestorContainer)) {
      ui.toolbar.hidden = true;
      return;
    }
    const block = reviewBlockForRange(range);
    if (!block) {
      setSelected(null);
      return;
    }
    const anchor = selectionAnchorInBlock(block, range);
    const blockText = blockAnchorText(block);
    const offset = anchor?.start ?? blockText.indexOf(text);
    const prefix = offset >= 0 ? blockText.slice(Math.max(0, offset - 48), offset) : "";
    const suffix = offset >= 0 ? blockText.slice(offset + text.length, offset + text.length + 48) : "";
    setSelected(
      {
        kind: "range",
        blockId: block.dataset.reviewBlock,
        selectedText: text,
        prefix,
        suffix,
        anchor,
        reviewRequest: findReviewRequest(block.dataset.reviewBlock, text, prefix, suffix),
        sourceElement: block,
      },
      getRangeRect(range),
    );
  }

  function openComposerForSelection(event) {
    event?.preventDefault();
    event?.stopPropagation();
    if (!state.selected || !state.selectionRect) {
      return;
    }
    ui.toolbar.hidden = true;
    showComposerAt(state.selectionRect);
    ui.commentBody.value = "";
    state.returnFocusElement = state.selected.sourceElement instanceof HTMLElement
      ? state.selected.sourceElement
      : document.activeElement instanceof HTMLElement
      ? document.activeElement
      : null;
    configureComposerForSelection();
    if (state.composerMode === "choice") {
      ui.choiceOptions.querySelector("input")?.focus();
    } else {
      ui.commentBody.focus();
    }
  }

  async function addCommentFromComposer() {
    if (!state.selected) {
      return;
    }
    const comment = ui.commentBody.value.trim();
    let choiceResponse = null;
    if (state.composerMode === "choice" && state.selected.reviewRequest) {
      const selectedIds = Array.from(ui.choiceOptions.querySelectorAll("input:checked")).map((input) => input.value);
      if (!selectedIds.length) {
        ui.choiceFieldset.setAttribute("aria-invalid", "true");
        ui.choiceError.hidden = false;
        ui.choiceOptions.querySelector("input")?.focus();
        return;
      }
      const request = state.selected.reviewRequest;
      choiceResponse = {
        request_id: request.id,
        question: request.question,
        selection_mode: request.selection_mode,
        options: request.options.map((option) => ({
          id: option.id,
          label: option.label,
          ...(typeof option.description === "string" ? { description: option.description } : {}),
        })),
        selected_option_ids: selectedIds,
      };
    } else if (!comment) {
      ui.commentBody.focus();
      return;
    }
    const thread = {
      id: "cmt_" + Date.now().toString(36),
      document_id: documentId,
      block_id: state.selected.blockId,
      selected_text: state.selected.selectedText,
      prefix: state.selected.prefix,
      suffix: state.selected.suffix,
      anchor: state.selected.anchor,
      comment,
      status: COMMENT_STATUS.needsAgentReview,
      created_at: new Date().toISOString(),
      replies: [],
    };
    if (choiceResponse) {
      thread.choice_response = choiceResponse;
    }
    state.comments.comments.push(thread);
    await saveComments();
    renderComments();
    activate(thread.id, true);
    closeComposer();
    window.getSelection()?.removeAllRanges();
  }

  function configureComposerForSelection() {
    const request = state.selected?.reviewRequest;
    ui.choiceOptions.innerHTML = "";
    ui.choiceError.hidden = true;
    ui.choiceFieldset.removeAttribute("aria-invalid");
    if (!request) {
      ui.modeSwitch.hidden = true;
      setComposerMode("comment");
      return;
    }
    ui.modeSwitch.hidden = false;
    ui.choiceQuestion.textContent = request.question;
    const inputType = request.selection_mode === "multiple" ? "checkbox" : "radio";
    request.options.forEach((option, index) => {
      const label = document.createElement("label");
      label.className = "review-choice-option";
      const input = document.createElement("input");
      input.type = inputType;
      input.name = `review-choice-${cssIdentifier(request.id)}`;
      input.value = option.id;
      input.addEventListener("change", () => {
        ui.choiceFieldset.removeAttribute("aria-invalid");
        ui.choiceError.hidden = true;
      });
      const copy = document.createElement("span");
      copy.className = "review-choice-copy";
      const title = document.createElement("strong");
      title.textContent = option.label;
      copy.appendChild(title);
      if (typeof option.description === "string" && option.description) {
        const description = document.createElement("small");
        description.textContent = option.description;
        copy.appendChild(description);
      }
      label.append(input, copy);
      ui.choiceOptions.appendChild(label);
      if (index === 0) {
        input.dataset.firstChoice = "";
      }
    });
    setComposerMode("choice");
  }

  function setComposerMode(mode) {
    const hasChoice = Boolean(state.selected?.reviewRequest);
    state.composerMode = mode === "choice" && hasChoice ? "choice" : "comment";
    const isChoice = state.composerMode === "choice";
    ui.choicePanel.hidden = !isChoice;
    ui.choiceModeButton.setAttribute("aria-pressed", isChoice ? "true" : "false");
    ui.commentModeButton.setAttribute("aria-pressed", isChoice ? "false" : "true");
    ui.commentBody.placeholder = isChoice ? t.choiceNotePlaceholder : t.commentPlaceholder;
    ui.commentBody.setAttribute("aria-label", ui.commentBody.placeholder);
    ui.saveButton.textContent = isChoice ? t.saveChoiceBtn : t.saveCommentBtn;
    if (!isChoice) {
      ui.choiceFieldset.removeAttribute("aria-invalid");
      ui.choiceError.hidden = true;
    }
  }

  function renderComments() {
    clearReviewHighlights();
    clearBlockCommentBadges();
    for (const block of document.querySelectorAll("[data-review-block]")) {
      block.classList.remove("has-review-comments");
      block.classList.remove("has-review-replies");
    }
    state.comments.comments.forEach((thread, index) => {
      const block = document.querySelector(`[data-review-block="${cssEscape(thread.block_id)}"]`);
      if (block && !isResolvedThread(thread)) {
        block.classList.add("has-review-comments");
      }
      if (block && isNeedsUserReply(thread)) {
        block.classList.add("has-review-replies");
      }
      if (block) {
        const highlighted = highlightThreadSelection(block, thread, index + 1);
        if (!highlighted) {
          addBlockCommentBadge(block, thread, index + 1);
        }
      }
    });
    renderCommentCards();
    applyFilterVisibility();
    setSyncStatus();
    schedulePositionCards();
  }

  function clearReviewHighlights() {
    for (const marker of document.querySelectorAll(".review-position-marker[data-comment]")) {
      const parent = marker.parentNode;
      marker.remove();
      parent?.normalize();
    }
    for (const highlight of document.querySelectorAll(".cx[data-comment]:not([data-comment-badge]):not(.review-position-marker)")) {
      const parent = highlight.parentNode;
      if (!parent) {
        continue;
      }
      highlight.querySelectorAll(".cx-num").forEach((badge) => badge.remove());
      while (highlight.firstChild) {
        parent.insertBefore(highlight.firstChild, highlight);
      }
      parent.removeChild(highlight);
      parent.normalize();
    }
  }

  function clearBlockCommentBadges() {
    for (const container of document.querySelectorAll("[data-comment-badges]")) {
      container.remove();
    }
    for (const badge of document.querySelectorAll("[data-comment-badge]")) {
      badge.remove();
    }
  }

  function ensureBlockBadgeContainer(block) {
    let container = block.querySelector(":scope > [data-comment-badges]");
    if (!container) {
      container = document.createElement("div");
      container.className = "review-comment-badges";
      container.dataset.commentBadges = "";
      block.appendChild(container);
    }
    return container;
  }

  function addBlockCommentBadge(block, thread, number) {
    const container = ensureBlockBadgeContainer(block);
    const badge = document.createElement("button");
    badge.type = "button";
    badge.className = "cx review-comment-badge";
    badge.dataset.comment = thread.id || "";
    badge.dataset.commentBadge = thread.id || "";
    badge.dataset.state = threadCardState(thread);
    badge.textContent = `Comment ${number}`;
    badge.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      activate(thread.id, true);
    });
    container.appendChild(badge);
  }

  function highlightThreadSelection(block, thread, number) {
    if (isPositionThread(thread)) {
      return insertPositionMarker(block, thread, number);
    }
    // Re-resolve offsets against the block's CURRENT text so a highlight stays
    // on the words it was attached to even after the body was edited (or after
    // an earlier comment in the same block shifted the text). Falls back to a
    // plain text search, then to a badge, when the text can't be located.
    const resolved = resolveHighlightOffsets(block, thread);
    if (resolved && highlightByOffsets(block, thread, resolved.start, resolved.end, number)) {
      return true;
    }
    const selectedText = typeof thread.selected_text === "string" ? thread.selected_text.trim() : "";
    if (!selectedText) {
      return false;
    }
    const walker = document.createTreeWalker(block, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        if (!node.nodeValue || !node.nodeValue.includes(selectedText)) {
          return NodeFilter.FILTER_REJECT;
        }
        if (isSvgTextNode(node)) {
          return NodeFilter.FILTER_REJECT;
        }
        if (node.parentElement?.closest(".cx[data-comment]")) {
          return NodeFilter.FILTER_REJECT;
        }
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    const node = walker.nextNode();
    if (!node) {
      return false;
    }
    const start = node.nodeValue.indexOf(selectedText);
    const range = document.createRange();
    range.setStart(node, start);
    range.setEnd(node, start + selectedText.length);
    const highlight = createHighlightElement(thread);
    range.surroundContents(highlight);
    appendHighlightNumber(highlight, number);
    return true;
  }

  function highlightByOffsets(block, thread, start, end, number) {
    if (end <= start) {
      return false;
    }
    const textNodes = textNodesIn(block);
    let position = 0;
    let highlighted = false;
    for (const node of textNodes) {
      const text = node.nodeValue || "";
      const nodeStart = position;
      const nodeEnd = position + text.length;
      const overlapStart = Math.max(start, nodeStart);
      const overlapEnd = Math.min(end, nodeEnd);
      position = nodeEnd;
      if (overlapStart >= overlapEnd) {
        continue;
      }
      if (isSvgTextNode(node)) {
        continue;
      }
      const includeNumber = !highlighted;
      highlighted = wrapTextNodeSlice(node, overlapStart - nodeStart, overlapEnd - nodeStart, thread, includeNumber ? number : null) || highlighted;
    }
    return highlighted;
  }

  function wrapTextNodeSlice(node, start, end, thread, number) {
    if (start < 0 || end > node.nodeValue.length || start >= end) {
      return false;
    }
    const range = document.createRange();
    range.setStart(node, start);
    range.setEnd(node, end);
    const highlight = createHighlightElement(thread);
    range.surroundContents(highlight);
    if (number) {
      appendHighlightNumber(highlight, number);
    }
    return true;
  }

  // The concatenated text of the block as seen by highlightByOffsets/anchor
  // math (text already inside a comment highlight is excluded, matching the
  // basis used when the anchor was first captured).
  function blockAnchorText(block) {
    return textNodesIn(block).map((node) => node.nodeValue || "").join("");
  }

  // Decide which character offsets to highlight for a thread. Prefer the stored
  // absolute offsets when they still point at the selected text; otherwise
  // re-locate the selected text by its surrounding context so edits to the body
  // don't leave the highlight stranded on the wrong words.
  function resolveHighlightOffsets(block, thread) {
    const selected = typeof thread.selected_text === "string" ? thread.selected_text : "";
    const anchor = thread.anchor;
    const hasAnchor = anchor && Number.isInteger(anchor.start) && Number.isInteger(anchor.end) && anchor.end > anchor.start;
    if (!selected) {
      return hasAnchor ? { start: anchor.start, end: anchor.end } : null;
    }
    const fullText = blockAnchorText(block);
    if (hasAnchor) {
      const slice = fullText.slice(anchor.start, anchor.end);
      if (slice === selected || slice.trim() === selected) {
        return { start: anchor.start, end: anchor.end };
      }
    }
    return findBestOccurrence(fullText, selected, thread.prefix, thread.suffix);
  }

  function isPositionThread(thread) {
    return Boolean(
      thread?.anchor
      && thread.anchor.kind === "position"
      && thread.anchor.unit === "utf16-code-unit"
      && Number.isInteger(thread.anchor.offset)
    );
  }

  function isImageThread(thread) {
    return Boolean(thread?.anchor && thread.anchor.kind === "image");
  }

  function resolvePositionOffset(block, thread) {
    if (!isPositionThread(thread)) {
      return null;
    }
    const fullText = blockAnchorText(block);
    const storedOffset = thread.anchor.offset;
    const prefix = typeof thread.prefix === "string" ? thread.prefix : "";
    const suffix = typeof thread.suffix === "string" ? thread.suffix : "";
    if (
      storedOffset >= 0
      && storedOffset <= fullText.length
      && fullText.slice(0, storedOffset).endsWith(prefix)
      && fullText.slice(storedOffset).startsWith(suffix)
    ) {
      return storedOffset;
    }

    const exactCandidates = [];
    for (let offset = 0; offset <= fullText.length; offset += 1) {
      if (fullText.slice(0, offset).endsWith(prefix) && fullText.slice(offset).startsWith(suffix)) {
        exactCandidates.push(offset);
      }
    }
    if (exactCandidates.length) {
      return exactCandidates.length === 1 ? exactCandidates[0] : null;
    }
    return null;
  }

  function insertPositionMarker(block, thread, number) {
    const offset = resolvePositionOffset(block, thread);
    if (!Number.isInteger(offset)) {
      return false;
    }
    const marker = createPositionMarker(thread, number);
    const nodes = textNodesIn(block);
    let position = 0;
    for (const node of nodes) {
      const length = (node.nodeValue || "").length;
      const nodeEnd = position + length;
      if (offset <= nodeEnd) {
        const range = document.createRange();
        range.setStart(node, Math.max(0, offset - position));
        range.collapse(true);
        range.insertNode(marker);
        return true;
      }
      position = nodeEnd;
    }
    if (offset === position) {
      block.appendChild(marker);
      return true;
    }
    return false;
  }

  function createPositionMarker(thread, number) {
    const marker = document.createElement("button");
    marker.type = "button";
    marker.className = "cx review-position-marker";
    marker.dataset.comment = thread.id || "";
    marker.dataset.positionMarker = "";
    marker.dataset.state = threadCardState(thread);
    marker.setAttribute("aria-label", t.positionMarkerLabel(number));
    marker.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      activate(thread.id, true);
    });
    marker.addEventListener("focus", () => activate(thread.id, false));
    appendHighlightNumber(marker, number);
    return marker;
  }

  // Locate `selected` inside `fullText`. When it occurs more than once, pick the
  // occurrence whose neighbouring text best matches the stored prefix/suffix.
  function findBestOccurrence(fullText, selected, prefix, suffix) {
    if (!selected) {
      return null;
    }
    const occurrences = [];
    let from = fullText.indexOf(selected);
    while (from !== -1) {
      occurrences.push(from);
      from = fullText.indexOf(selected, from + 1);
    }
    if (occurrences.length === 0) {
      return null;
    }
    if (occurrences.length === 1) {
      return { start: occurrences[0], end: occurrences[0] + selected.length };
    }
    const pref = typeof prefix === "string" ? prefix : "";
    const suff = typeof suffix === "string" ? suffix : "";
    let best = occurrences[0];
    let bestScore = -1;
    for (const start of occurrences) {
      const before = fullText.slice(0, start);
      const after = fullText.slice(start + selected.length);
      const score = commonSuffixLen(before, pref) + commonPrefixLen(after, suff);
      if (score > bestScore) {
        bestScore = score;
        best = start;
      }
    }
    return { start: best, end: best + selected.length };
  }

  function commonPrefixLen(a, b) {
    const max = Math.min(a.length, b.length);
    let count = 0;
    while (count < max && a[count] === b[count]) {
      count += 1;
    }
    return count;
  }

  function commonSuffixLen(a, b) {
    let i = a.length;
    let j = b.length;
    let count = 0;
    while (i > 0 && j > 0 && a[i - 1] === b[j - 1]) {
      i -= 1;
      j -= 1;
      count += 1;
    }
    return count;
  }

  function createHighlightElement(thread) {
    const highlight = document.createElement("span");
    highlight.className = "cx";
    highlight.dataset.comment = thread.id || "";
    highlight.dataset.state = threadCardState(thread);
    highlight.setAttribute("aria-label", thread.comment || "Review comment");
    highlight.tabIndex = 0;
    highlight.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      activate(thread.id, true);
    });
    highlight.addEventListener("focus", () => activate(thread.id, false));
    return highlight;
  }

  function appendHighlightNumber(highlight, number) {
    const badge = document.createElement("span");
    badge.className = "cx-num";
    badge.textContent = String(number);
    highlight.appendChild(badge);
  }

  function renderCommentCards() {
    if (!ui.commentLayer) {
      return;
    }
    ui.commentLayer.innerHTML = "";
    state.comments.comments.forEach((thread, index) => {
      ui.commentLayer.appendChild(createCommentCard(thread, index + 1));
    });
    updateCommentCount();
    if (state.activeCommentId) {
      setActiveClasses(state.activeCommentId);
    }
  }

  function createCommentCard(thread, number) {
    const card = document.createElement("aside");
    const cardState = threadCardState(thread);
    card.className = "cmt";
    card.dataset.cstate = cardState;
    card.dataset.for = thread.id || "";
    card.id = cardId(thread.id);
    card.tabIndex = 0;
    card.innerHTML = cardInner(thread, number);
    bindCommentCard(card, thread);
    return card;
  }

  function cardInner(thread, number) {
    const cardState = threadCardState(thread);
    const cardNumberLabel = t.commentNumberLabel(number);
    const replies = renderReplies(thread);
    const choiceResponse = renderChoiceResponse(thread);
    const imageReview = renderImageReview(thread);
    const mainComment = thread.comment
      ? [
          `<div class="cmt-body review-comment-main-body" data-thread-comment-display tabindex="0">${escapeHtml(thread.comment)}</div>`,
          `<textarea data-thread-comment-editor rows="3" hidden>${escapeHtml(thread.comment)}</textarea>`,
        ].join("")
      : "";
    const resolvedBanner = cardState === "resolved"
      ? '<div class="cmt-resolved-by">' + t.resolvedBanner + '</div>'
      : "";
    const replyInput = cardState === "resolved"
      ? ""
      : [
          '<div class="cmt-foot">',
          '  <textarea class="cmt-input" data-thread-reply rows="2" placeholder="' + t.replyPlaceholder + '" aria-label="' + t.replyLabel + '"></textarea>',
          '  <button type="button" class="btn primary" data-thread-reply-submit>' + t.submitBtn + '</button>',
          "</div>",
        ].join("");
    const statusAction = cardState === "resolved"
      ? '<button type="button" class="btn reopen" data-thread-reopen>' + t.reopenBtn + '</button>'
      : '<button type="button" class="btn resolve" data-thread-resolve>' + t.resolveBtn + '</button>';
    return [
      '<div class="cmt-head">',
      `  <span class="cmt-number"><span aria-hidden="true">${number}</span><span class="visually-hidden">${escapeHtml(cardNumberLabel)}</span></span>`,
      '  <div class="cmt-author"><span class="av">You</span> <span>Reviewer</span></div>',
      `  <span class="cmt-state">${escapeHtml(t.cardState[cardState])}</span>`,
      "</div>",
      `<blockquote class="cmt-quote">${escapeHtml(threadQuote(thread, number))}</blockquote>`,
      choiceResponse,
      imageReview,
      mainComment,
      replies,
      resolvedBanner,
      replyInput,
      '<div class="cmt-foot">',
      `  ${statusAction}`,
      '  <button type="button" class="btn ghost" data-thread-delete>' + t.deleteBtn + '</button>',
      "</div>",
    ].join("");
  }

  function threadQuote(thread, number) {
    if (isImageThread(thread)) {
      return t.imageReviewLabel + " · " + (thread.image_review?.relative_path || thread.block_id || `Comment ${number}`);
    }
    if (!isPositionThread(thread)) {
      return thread.selected_text || thread.block_id || `Comment ${number}`;
    }
    const prefix = typeof thread.prefix === "string" ? thread.prefix.slice(-24) : "";
    const suffix = typeof thread.suffix === "string" ? thread.suffix.slice(0, 24) : "";
    return t.positionQuote(prefix, suffix);
  }

  function renderChoiceResponse(thread) {
    const choice = thread.choice_response;
    if (!choice || !Array.isArray(choice.options) || !Array.isArray(choice.selected_option_ids)) {
      return "";
    }
    const selected = new Set(choice.selected_option_ids);
    const options = choice.options.map((option) => {
      const isSelected = selected.has(option.id);
      const description = option.description
        ? `<small>${escapeHtml(option.description)}</small>`
        : "";
      return [
        `<li data-selected="${isSelected ? "true" : "false"}">`,
        `  <span class="choice-snapshot-mark" aria-hidden="true">${isSelected ? "✓" : "○"}</span>`,
        `  <span><strong>${escapeHtml(option.label)}</strong> <code>${escapeHtml(option.id)}</code>${description}</span>`,
        `  ${isSelected ? `<span class="visually-hidden">${escapeHtml(t.selectedChoiceLabel)}</span>` : ""}`,
        "</li>",
      ].join("");
    }).join("");
    return [
      `<section class="choice-snapshot" aria-label="${escapeHtml(t.choiceSnapshotLabel)}">`,
      `  <p class="choice-snapshot-question">${escapeHtml(choice.question)}</p>`,
      `  <ul data-selection-mode="${escapeHtml(choice.selection_mode)}">${options}</ul>`,
      "</section>",
    ].join("");
  }

  function renderImageReview(thread) {
    const review = thread.image_review;
    if (!review || !review.relative_path) {
      return "";
    }
    const isDraft = thread.draft === true;
    const draftBadge = isDraft
      ? `<span class="image-review-draft-badge">${escapeHtml(t.imageReviewDraft)}</span>`
      : "";
    const editor = isDraft
      ? [
          `<textarea data-image-review-editor rows="3" placeholder="${escapeHtml(t.imageReviewPlaceholder)}" aria-label="${escapeHtml(t.imageReviewPlaceholder)}">${escapeHtml(thread.comment || "")}</textarea>`,
          '<div class="image-review-actions">',
          `  <button type="button" class="btn ghost" data-image-open>${escapeHtml(t.imageOpenBtn)}</button>`,
          `  <button type="button" class="btn ghost" data-image-ocr>${escapeHtml(t.ocrBtn)}</button>`,
          `  <button type="button" class="btn primary" data-image-save>${escapeHtml(t.saveImageReviewBtn)}</button>`,
          "</div>",
        ].join("")
      : "";
    return [
      `<section class="image-review" aria-label="${escapeHtml(t.imageReviewLabel)}">`,
      `  <div class="image-review-thumb">`,
      `    <img src="${escapeHtml(review.relative_path)}" alt="${escapeHtml(t.imageReviewLabel)}" loading="lazy">`,
      "  </div>",
      `  <div class="image-review-meta">`,
      `    <code>${escapeHtml(review.relative_path)}</code>`,
      draftBadge,
      "  </div>",
      editor,
      "</section>",
    ].join("");
  }

  function bindCommentCard(card, thread) {
    card.addEventListener("click", (event) => {
      if (event.target.closest("button, textarea, select")) {
        return;
      }
      activate(thread.id, false);
    });
    card.addEventListener("focus", () => activate(thread.id, false));
    card.querySelector("[data-thread-comment-display]")?.addEventListener("click", (event) => {
      event.stopPropagation();
      const display = event.currentTarget;
      const editor = card.querySelector("[data-thread-comment-editor]");
      enterCommentEditMode(display, editor);
    });
    const commentEditor = card.querySelector("[data-thread-comment-editor]");
    commentEditor?.addEventListener("keydown", async (event) => {
      if (isSubmitShortcut(event)) {
        event.preventDefault();
        await saveEditedComment(thread, commentEditor);
      }
    });
    commentEditor?.addEventListener("blur", async () => {
      await saveEditedComment(thread, commentEditor);
    });
    card.querySelector("[data-thread-reply-submit]")?.addEventListener("click", async () => {
      const replyEditor = card.querySelector("[data-thread-reply]");
      await addReplyFromEditor(thread, replyEditor);
    });
    card.querySelector("[data-thread-reply]")?.addEventListener("keydown", async (event) => {
      if (isReplySubmitShortcut(event)) {
        event.preventDefault();
        await addReplyFromEditor(thread, event.target);
      }
    });
    card.querySelector("[data-thread-resolve]")?.addEventListener("click", async () => {
      await updateThreadStatus(thread, COMMENT_STATUS.resolved);
    });
    card.querySelector("[data-thread-reopen]")?.addEventListener("click", async () => {
      await updateThreadStatus(thread, COMMENT_STATUS.needsAgentReview);
    });
    card.querySelector("[data-thread-delete]")?.addEventListener("click", async () => {
      state.comments.comments = state.comments.comments.filter((item) => item.id !== thread.id);
      if (state.activeCommentId === thread.id) {
        state.activeCommentId = null;
      }
      await saveComments();
      renderComments();
    });
    card.querySelector("[data-image-open]")?.addEventListener("click", async () => {
      await openImageReview(thread);
    });
    card.querySelector("[data-image-ocr]")?.addEventListener("click", async () => {
      await runOcrForImage(thread, card);
    });
    card.querySelector("[data-image-save]")?.addEventListener("click", async () => {
      await saveImageReview(thread, card);
    });
  }

  async function openImageReview(thread) {
    const review = thread.image_review;
    if (!review || !review.relative_path) {
      return;
    }
    try {
      const response = await fetch("/annotations/image-reviews", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: "open",
          image_id: review.image_id,
          copy_path: review.relative_path,
        }),
      });
      const body = await response.json();
      if (!response.ok || body?.ok !== true) {
        showErrorBanner(t.imageReviewOpenError, body?.error || "");
        return;
      }
      if (body.launched === false && body.warning) {
        showErrorBanner(t.imageReviewOpenError, body.warning);
      }
    } catch (_error) {
      showErrorBanner(t.imageReviewOpenError, "");
    }
  }

  async function runOcrForImage(thread, card) {
    const review = thread.image_review;
    if (!review || !review.relative_path) {
      return;
    }
    const ocrButton = card.querySelector("[data-image-ocr]");
    if (ocrButton) {
      ocrButton.disabled = true;
      ocrButton.textContent = t.ocrRunning;
    }

    let text = "";
    try {
      const response = await fetch("/annotations/ocr", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ image_id: review.image_id, relative_path: review.relative_path }),
      });
      const body = await response.json();
      if (!response.ok || body?.ok !== true || typeof body.text !== "string") {
        showErrorBanner(t.ocrError, body?.error || "");
        return;
      }
      text = body.text;
      if (!text) {
        showErrorBanner(t.ocrError, "");
        return;
      }
    } catch (_error) {
      showErrorBanner(t.ocrError, "");
      return;
    } finally {
      if (ocrButton) {
        ocrButton.disabled = false;
        ocrButton.textContent = t.ocrBtn;
      }
    }

    // API成功後の本文反映や通知の例外を「OCR失敗」と誤表示しない。
    try {
      const editor = card.querySelector("[data-image-review-editor]");
      if (editor && editor.value.trim() && !window.confirm(t.ocrOverwriteConfirm)) {
        return;
      }
      if (editor) {
        editor.value = text;
      } else {
        thread.comment = text;
        await saveComments();
        renderComments();
      }
      toast(t.ocrDone);
    } catch (_error) {
      // 本文は既に反映済みのため、API失敗のバナーは表示しない。
    }
  }

  async function saveImageReview(thread, card) {
    const editor = card.querySelector("[data-image-review-editor]");
    if (!editor) {
      return;
    }
    const body = editor.value.trim();
    if (!body) {
      editor.focus();
      return;
    }
    thread.comment = body;
    thread.draft = false;
    await saveComments();
    renderComments();
    activate(thread.id, false);
    toast(t.imageReviewSaved);
  }

  async function updateThreadStatus(thread, status) {
    if (!thread || thread.status === status) {
      return;
    }
    if (!state.serverWritable || hasPendingSync()) {
      markUnsynced("", false);
      return;
    }
    const previousStatus = thread.status;
    thread.status = status;
    if (!await saveComments()) {
      thread.status = previousStatus;
      refreshThreadDisplay(thread);
      return;
    }
    refreshThreadDisplay(thread);
    activate(thread.id, false);
  }

  function refreshThreadDisplay(thread) {
    replaceCommentCard(thread);
    updateThreadAnchors(thread);
    updateBlockCommentState(thread.block_id);
    updateCommentCount();
    applyFilterVisibility();
    setSyncStatus();
    schedulePositionCards();
  }

  function replaceCommentCard(thread) {
    const index = state.comments.comments.findIndex((item) => item.id === thread.id);
    const current = document.getElementById(cardId(thread.id));
    if (!current || index < 0) {
      return;
    }
    current.replaceWith(createCommentCard(thread, index + 1));
  }

  function updateThreadAnchors(thread) {
    document.querySelectorAll(commentSelector(thread.id)).forEach((element) => {
      element.dataset.state = threadCardState(thread);
    });
  }

  function updateBlockCommentState(blockId) {
    const block = document.querySelector(`[data-review-block="${cssEscape(blockId)}"]`);
    if (!block) {
      return;
    }
    const blockThreads = state.comments.comments.filter((thread) => thread.block_id === blockId);
    block.classList.toggle("has-review-comments", blockThreads.some((thread) => !isResolvedThread(thread)));
    block.classList.toggle("has-review-replies", blockThreads.some(isNeedsUserReply));
  }

  function renderReplies(thread) {
    if (!Array.isArray(thread.replies) || thread.replies.length === 0) {
      return '<div class="cmt-thread"></div>';
    }
    const replies = thread.replies.map((reply) => {
      const agentClass = reply.role === "agent" ? " from-agent" : "";
      return [
        `<div class="reply${agentClass}">`,
        `  <div class="av">${escapeHtml(replyInitials(reply))}</div>`,
        "  <div>",
        `    <div class="reply-name">${escapeHtml(replyAuthor(reply))}<span class="reply-time">${escapeHtml(formatDateTime(reply.created_at))}</span></div>`,
        `    <div class="reply-body">${escapeHtml(reply.body)}</div>`,
        "  </div>",
        "</div>",
      ].join("");
    }).join("");
    return `<div class="cmt-thread">${replies}</div>`;
  }

  function enterCommentEditMode(display, editor) {
    if (!(editor instanceof HTMLTextAreaElement)) {
      return;
    }
    display.hidden = true;
    editor.hidden = false;
    editor.focus();
    editor.setSelectionRange(editor.value.length, editor.value.length);
  }

  async function saveEditedComment(thread, editor) {
    if (!(editor instanceof HTMLTextAreaElement) || editor.hidden) {
      return;
    }
    const body = editor.value.trim();
    if (!body) {
      renderComments();
      activate(thread.id, false);
      return;
    }
    if (body !== thread.comment) {
      thread.comment = body;
      await saveComments();
    }
    renderComments();
    activate(thread.id, false);
  }

  async function addReplyFromEditor(thread, editor) {
    if (!(editor instanceof HTMLTextAreaElement)) {
      return;
    }
    const body = editor.value.trim();
    if (!body) {
      editor.focus();
      return;
    }
    thread.replies = Array.isArray(thread.replies) ? thread.replies : [];
    thread.replies.push({
      id: "reply_" + Date.now().toString(36),
      author: "user",
      role: "user",
      kind: "note",
      body,
      created_at: new Date().toISOString(),
    });
    thread.status = COMMENT_STATUS.needsAgentReview;
    await saveComments();
    renderComments();
    activate(thread.id, false);
    window.setTimeout(() => {
      const nextEditor = document.querySelector(`#${cardId(thread.id)} [data-thread-reply]`);
      if (nextEditor instanceof HTMLTextAreaElement) {
        nextEditor.focus();
      }
    }, 0);
  }

  // Cards flow normally inside the independently scrolling rail; here we only
  // order them to follow their anchors' reading order in the document. The
  // document is never scrolled — the rail scrolls on its own (see
  // scrollActiveCardIntoView). Re-ordering happens only when the order actually
  // changed, so an in-progress rail scroll is never interrupted.
  function positionCards() {
    const layer = document.getElementById("cmtLayer");
    if (!layer) {
      return;
    }
    const cards = Array.from(layer.querySelectorAll(".cmt"));
    for (const card of cards) {
      card.style.position = "";
      card.style.top = "";
    }
    if (!isDesktopRail() || cards.length === 0) {
      return;
    }
    const sorted = cards
      .map((card) => {
        const anchor = document.querySelector(commentSelector(card.dataset.for));
        const top = anchor ? anchor.getBoundingClientRect().top : Number.MAX_SAFE_INTEGER;
        return { card, top };
      })
      .sort((a, b) => a.top - b.top)
      .map((entry) => entry.card);
    const sameOrder = sorted.every((card, index) => cards[index] === card);
    if (!sameOrder) {
      for (const card of sorted) {
        layer.appendChild(card);
      }
    }
  }

  // Scroll ONLY the comment rail so the active card is visible. The document
  // itself never moves; the rail is an independent scroll container.
  function scrollActiveCardIntoView(commentId) {
    const layer = document.getElementById("cmtLayer");
    const card = document.getElementById(cardId(commentId));
    if (!layer || !card || !isDesktopRail()) {
      return;
    }
    const margin = 12;
    const cardTop = card.offsetTop;
    const cardBottom = cardTop + card.offsetHeight;
    const viewTop = layer.scrollTop;
    const viewBottom = viewTop + layer.clientHeight;
    let target = viewTop;
    if (cardTop < viewTop + margin) {
      target = cardTop - margin;
    } else if (cardBottom > viewBottom - margin) {
      target = cardBottom - layer.clientHeight + margin;
    } else {
      return;
    }
    target = Math.max(0, target);
    if (typeof layer.scrollTo === "function") {
      layer.scrollTo({ top: target, behavior: "smooth" });
    } else {
      layer.scrollTop = target;
    }
  }

  function schedulePositionCards() {
    if (state.positionFrame) {
      return;
    }
    state.positionFrame = window.requestAnimationFrame(() => {
      state.positionFrame = 0;
      positionCards();
    });
  }

  function isDesktopRail() {
    const viewDoc = document.getElementById("viewDoc");
    return window.matchMedia("(min-width: 901px)").matches && (!viewDoc || viewDoc.classList.contains("active"));
  }

  // Keep wheel scrolling inside the comment rail from leaking to the document,
  // so the comment column and the body column scroll independently.
  function initCommentRailScroll() {
    const layer = document.getElementById("cmtLayer");
    if (!layer) {
      return;
    }
    layer.addEventListener("wheel", (event) => {
      const maxScroll = layer.scrollHeight - layer.clientHeight;
      if (maxScroll <= 0) {
        return;
      }
      const atTop = layer.scrollTop <= 0 && event.deltaY < 0;
      const atBottom = layer.scrollTop >= maxScroll && event.deltaY > 0;
      if (!atTop && !atBottom) {
        event.preventDefault();
        layer.scrollTop += event.deltaY;
      }
    }, { passive: false });
  }

  // scrollCard=true: activation came from the document side (highlight, badge,
  // new comment) — reveal the matching card by scrolling the RAIL to it, never
  // the document. false: the user is already working inside the card.
  function activate(commentId, scrollCard = true) {
    if (!commentId) {
      return;
    }
    state.activeCommentId = commentId;
    setActiveClasses(commentId);
    schedulePositionCards();
    if (scrollCard) {
      window.requestAnimationFrame(() => scrollActiveCardIntoView(commentId));
    }
  }

  function setActiveClasses(commentId) {
    document.querySelectorAll(".cx.is-active, .cmt.is-active").forEach((element) => {
      element.classList.remove("is-active");
    });
    if (!commentId) {
      return;
    }
    document.querySelectorAll(commentSelector(commentId)).forEach((highlight) => {
      highlight.classList.add("is-active");
    });
    const card = document.getElementById(cardId(commentId));
    card?.classList.add("is-active");
  }

  function updateCommentCount() {
    if (!ui.commentCount) {
      return;
    }
    const total = state.comments.comments.length;
    const unresolved = state.comments.comments.filter((thread) => !isResolvedThread(thread)).length;
    ui.commentCount.textContent = t.commentCount(unresolved, total);
  }

  function applyFilterVisibility() {
    const canvas = document.getElementById("canvas") || document.body;
    canvas.classList.toggle("hide-resolved", state.filter === "hide-resolved");
    canvas.classList.toggle("only-open", state.filter === "only-open");
    state.comments.comments.forEach((thread) => {
      const visible = shouldShowThreadByFilter(thread);
      document.querySelectorAll(commentSelector(thread.id)).forEach((highlight) => {
        highlight.querySelectorAll(".cx-num").forEach((badge) => {
          badge.hidden = !visible;
        });
      });
      const card = document.getElementById(cardId(thread.id));
      if (card) {
        card.hidden = !visible;
      }
    });
    schedulePositionCards();
  }

  function shouldShowThreadByFilter(thread) {
    const cardState = threadCardState(thread);
    if (state.filter === "hide-resolved") {
      return cardState !== "resolved";
    }
    if (state.filter === "only-open") {
      return cardState === "open";
    }
    return true;
  }

  function initI18nLabels() {
    document.querySelectorAll("[data-i18n]").forEach(function (el) {
      var key = el.dataset.i18n;
      if (t[key] === undefined) { return; }
      if (el.tagName === "SELECT" || el.tagName === "ASIDE" || el.tagName === "NAV") {
        el.setAttribute("aria-label", t[key]);
      } else {
        el.textContent = t[key];
      }
    });
    document.querySelectorAll("[data-i18n-title]").forEach(function (el) {
      var key = el.dataset.i18nTitle;
      if (t[key] !== undefined) { el.title = t[key]; }
    });
    document.querySelectorAll("[data-i18n] option[data-i18n]").forEach(function (opt) {
      var key = opt.dataset.i18n;
      if (t[key] !== undefined) { opt.textContent = t[key]; }
    });
  }

  function initThemeToggle() {
    const button = document.getElementById("themeToggle");
    const saved = safeLocalStorageGet(THEME_STORAGE_KEY);
    if (saved === "light" || saved === "dark") {
      document.documentElement.dataset.theme = saved;
    } else if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
      document.documentElement.dataset.theme = "dark";
    }
    if (!button) {
      return;
    }
    const label = button.querySelector(".tt-label");
    if (label) {
      const current = document.documentElement.dataset.theme || "light";
      label.textContent = current === "dark" ? "Light" : "Dark";
    }
    button.addEventListener("click", () => {
      const current = document.documentElement.dataset.theme;
      const next = current === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      safeLocalStorageSet(THEME_STORAGE_KEY, next);
      if (label) {
        label.textContent = next === "dark" ? "Light" : "Dark";
      }
      schedulePositionCards();
    });
  }

  function initFilter() {
    const select = document.getElementById("filterSelect");
    if (!select) {
      return;
    }
    const storageKey = "reviewFilter_" + documentId;
    const saved = localStorage.getItem(storageKey);
    if (saved && Array.from(select.options).some((o) => o.value === saved)) {
      select.value = saved;
    }
    state.filter = select.value || "all";
    select.addEventListener("change", () => {
      state.filter = select.value || "all";
      localStorage.setItem(storageKey, state.filter);
      applyFilterVisibility();
    });
  }

  function applyFocusState(canvas, button, isFocus) {
    canvas.classList.toggle("is-focus", isFocus);
    button.setAttribute("aria-pressed", isFocus ? "true" : "false");
    const label = button.querySelector(".ft-label");
    if (label) {
      label.textContent = isFocus ? t.normalLabel : t.focusLabel;
    } else {
      button.textContent = isFocus ? t.normalLabel : t.focusLabel;
    }
  }

  function initFocusToggle() {
    const button = document.getElementById("focusToggle");
    const canvas = document.getElementById("canvas");
    if (!button || !canvas) {
      return;
    }
    const stored = localStorage.getItem("rw:focus");
    if (stored === "true") {
      applyFocusState(canvas, button, true);
      schedulePositionCards();
    }
    button.addEventListener("click", () => {
      const isFocus = !canvas.classList.contains("is-focus");
      applyFocusState(canvas, button, isFocus);
      localStorage.setItem("rw:focus", isFocus ? "true" : "false");
      schedulePositionCards();
    });
  }

  function initPublishToggle() {
    const button = document.getElementById("publishToggle");
    if (!button) {
      return;
    }

    button.addEventListener("click", () => {
      setPublished(!document.body.classList.contains("is-published"));
    });

    const exitButton = document.getElementById("pubExitBtn");
    if (exitButton) {
      exitButton.addEventListener("click", () => setPublished(false));
    }

    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && document.body.classList.contains("is-published")) {
        setPublished(false);
      }
    });

    document.querySelectorAll(".pe-w").forEach((widthButton) => {
      widthButton.addEventListener("click", () => {
        const canvas = document.getElementById("canvas");
        if (!canvas) {
          return;
        }
        const isMax = widthButton.getAttribute("data-pw") === "max";
        canvas.classList.toggle("is-focus", isMax);
        const focusButton = document.getElementById("focusToggle");
        if (focusButton) {
          focusButton.setAttribute("aria-pressed", isMax ? "true" : "false");
          const label = focusButton.querySelector(".ft-label");
          if (label) {
            label.textContent = isMax ? t.normalLabel : t.focusLabel;
          }
        }
        document.querySelectorAll(".pe-w").forEach((buttonItem) => {
          buttonItem.classList.toggle("on", buttonItem === widthButton);
        });
        schedulePositionCards();
      });
    });

    const downloadButton = document.getElementById("pubDownloadBtn");
    if (downloadButton) {
      downloadButton.addEventListener("click", () => {
        if (window.reviewableWorkbenchPublish) {
          window.reviewableWorkbenchPublish.downloadPublishedDoc({ toastMessage: t.publishToast });
        }
      });
    }
  }

  function setPublished(on) {
    if (on) {
      closeImageContextMenu();
    }
    document.body.classList.toggle("is-published", on);
    const button = document.getElementById("publishToggle");
    if (button) {
      button.setAttribute("aria-pressed", on ? "true" : "false");
      const label = button.querySelector(".pt-label");
      if (label) {
        label.textContent = on ? t.publishActive : t.publishLabel;
      }
    }
    if (on) {
      const canvas = document.getElementById("canvas");
      const isFocus = canvas && canvas.classList.contains("is-focus");
      document.querySelectorAll(".pe-w").forEach((widthButton) => {
        const isMax = widthButton.getAttribute("data-pw") === "max";
        widthButton.classList.toggle("on", isMax === Boolean(isFocus));
      });
    }
    schedulePositionCards();
  }

  function initTocScrollSpy() {
    const toc = document.querySelector(".toc");
    if (!toc) {
      return;
    }
    const links = Array.from(toc.querySelectorAll("a[href^='#']"));
    const headings = Array.from(document.querySelectorAll(".prose h2[id], [data-review-block] h2[id], h2[id]"));
    const canvas = document.getElementById("canvas");
    links.forEach((link) => {
      link.addEventListener("click", (event) => {
        event.preventDefault();
        const id = link.getAttribute("href")?.slice(1);
        const target = id ? document.getElementById(id) : null;
        if (!target) {
          return;
        }
        const sc = canvas || document.documentElement;
        sc.scrollTop = target.getBoundingClientRect().top - sc.getBoundingClientRect().top + sc.scrollTop - 72;
      });
    });
    const onScroll = rafThrottle(() => updateCurrentSection(links, headings));
    if (canvas) {
      canvas.addEventListener("scroll", onScroll);
    }
    window.addEventListener("scroll", onScroll);
    updateCurrentSection(links, headings);

    const tocList = toc.querySelector("ol.toc-list");
    if (tocList) {
      tocList.addEventListener("wheel", (e) => {
        const maxScroll = tocList.scrollHeight - tocList.clientHeight;
        if (maxScroll <= 0) { return; }
        const atTop = tocList.scrollTop <= 0 && e.deltaY < 0;
        const atBottom = tocList.scrollTop >= maxScroll && e.deltaY > 0;
        if (!atTop && !atBottom) {
          e.preventDefault();
          tocList.scrollTop += e.deltaY;
        }
      }, { passive: false });
    }
  }

  function updateCurrentSection(links, headings) {
    let current = null;
    for (const heading of headings) {
      if (heading.getBoundingClientRect().top <= 100) {
        current = heading;
      }
    }
    links.forEach((link) => link.classList.remove("current"));
    if (!current) {
      return;
    }
    const link = links.find((item) => item.getAttribute("href") === `#${current.id}`);
    link?.classList.add("current");
  }

  function rafThrottle(callback) {
    let ticking = false;
    return () => {
      if (ticking) {
        return;
      }
      ticking = true;
      window.requestAnimationFrame(() => {
        ticking = false;
        callback();
      });
    };
  }

  function threadCardState(thread) {
    if (isResolvedThread(thread) || thread.status === "addressed") {
      return "resolved";
    }
    if (isNeedsUserReply(thread) || thread.status === "reply") {
      return "reply";
    }
    return "open";
  }

  function isSubmitShortcut(event) {
    return event.key === "Enter" && (event.metaKey || event.ctrlKey);
  }

  function isReplySubmitShortcut(event) {
    if (event.isComposing || event.shiftKey) {
      return false;
    }
    return event.key === "Enter";
  }

  function replyAuthor(reply) {
    if (reply.role === "agent") {
      return reply.author || "Codex";
    }
    if (reply.role === "system") {
      return "System";
    }
    return "You";
  }

  function replyInitials(reply) {
    if (reply.role === "agent") {
      return "AI";
    }
    if (reply.role === "system") {
      return "SYS";
    }
    return "You";
  }

  function isNeedsUserReply(thread) {
    return thread.status === COMMENT_STATUS.needsUserReply;
  }

  function isResolvedThread(thread) {
    return thread.status === COMMENT_STATUS.resolved;
  }

  function handleDocumentClick(event) {
    if (!imageContextMenu.root.contains(event.target)) {
      closeImageContextMenu();
    }
    if (ui.root.contains(event.target) || ui.commentRail?.contains(event.target)) {
      return;
    }
    if (event.target.closest?.(".cx[data-comment]")) {
      return;
    }
    if (captureImageBlockClick(event)) {
      return;
    }
    const selection = window.getSelection();
    if (selection && !selection.isCollapsed && selection.toString().trim()) {
      return;
    }
    if (capturePositionClick(event)) {
      return;
    }
    clearActiveComment();
    closeComposer();
  }

  function handleReviewKeyboard(event) {
    if (event.key === "Escape") {
      if (!imageContextMenu.root.hidden) {
        event.preventDefault();
        closeImageContextMenu();
        return;
      }
      if (!ui.composer.hidden) {
        event.preventDefault();
        closeComposer({ restoreFocus: true });
        return;
      }
    }
    if (event.key !== "Enter" || !event.altKey || document.body.classList.contains("is-published")) {
      return;
    }
    const selection = window.getSelection();
    let range = null;
    let block = null;
    if (selection && selection.rangeCount && selection.isCollapsed) {
      range = selection.getRangeAt(0).cloneRange();
      block = reviewBlockForRange(range);
    }
    if (!block) {
      block = event.target.closest?.("[data-review-block]") || null;
      if (block) {
        range = document.createRange();
        range.selectNodeContents(block);
        range.collapse(true);
      }
    }
    if (!block || !range) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    const rect = caretRect(range, block.getBoundingClientRect());
    setPositionSelection(block, range, rect);
    openComposerForSelection();
  }

  function capturePositionClick(event) {
    if (document.body.classList.contains("is-published") || event.defaultPrevented) {
      return false;
    }
    if (event.target.closest?.("a, button, input, textarea, select, label, [contenteditable], svg, pre, .code, .generated-image")) {
      return false;
    }
    const block = event.target.closest?.("[data-review-block]");
    if (!block) {
      return false;
    }
    const range = paragraphBoundaryRange(block, event.clientX, event.clientY) || caretRangeAtPoint(event.clientX, event.clientY);
    if (!range || !block.contains(range.startContainer)) {
      return false;
    }
    event.preventDefault();
    event.stopPropagation();
    clearDocumentSelectionForNonTextTarget();
    setPositionSelection(block, range, {
      left: event.clientX,
      right: event.clientX,
      top: event.clientY,
      bottom: event.clientY,
      width: 0,
      height: 0,
    });
    return true;
  }

  // 段落間の余白は上半分を前段落末尾、下半分を次段落先頭として扱う。
  function paragraphBoundaryRange(block, clientX, clientY) {
    const content = block.querySelector(":scope > .block-content");
    if (!content) {
      return null;
    }
    const children = Array.from(content.children).filter((child) => !child.matches("script, style"));
    for (let index = 0; index < children.length - 1; index += 1) {
      const before = children[index];
      const after = children[index + 1];
      const beforeRect = before.getBoundingClientRect();
      const afterRect = after.getBoundingClientRect();
      if (clientY < beforeRect.bottom || clientY > afterRect.top || afterRect.top <= beforeRect.bottom) {
        continue;
      }
      const range = document.createRange();
      const midpoint = beforeRect.bottom + (afterRect.top - beforeRect.bottom) / 2;
      range.selectNodeContents(clientY <= midpoint ? before : after);
      range.collapse(clientY > midpoint);
      return range;
    }
    return null;
  }

  function caretRangeAtPoint(clientX, clientY) {
    if (typeof document.caretPositionFromPoint === "function") {
      const position = document.caretPositionFromPoint(clientX, clientY);
      if (position) {
        const range = document.createRange();
        range.setStart(position.offsetNode, position.offset);
        range.collapse(true);
        return range;
      }
    }
    if (typeof document.caretRangeFromPoint === "function") {
      return document.caretRangeFromPoint(clientX, clientY);
    }
    return null;
  }

  function setPositionSelection(block, range, rect) {
    const fullText = blockAnchorText(block);
    const offset = domPointOffsetInBlock(block, range.startContainer, range.startOffset);
    if (!Number.isInteger(offset) || offset < 0 || offset > fullText.length) {
      return;
    }
    setSelected(
      {
        kind: "position",
        blockId: block.dataset.reviewBlock,
        selectedText: "",
        prefix: fullText.slice(Math.max(0, offset - 48), offset),
        suffix: fullText.slice(offset, offset + 48),
        anchor: { kind: "position", offset, unit: "utf16-code-unit" },
        reviewRequest: null,
        sourceElement: block,
      },
      rect,
    );
  }

  function domPointOffsetInBlock(block, container, offset) {
    try {
      const range = document.createRange();
      range.selectNodeContents(block);
      range.setEnd(container, offset);
      const fragment = range.cloneContents();
      return textNodesIn(fragment).reduce((total, node) => total + (node.nodeValue || "").length, 0);
    } catch (_error) {
      return null;
    }
  }

  function caretRect(range, fallback) {
    const rect = getRangeRect(range);
    if (rect && (rect.width || rect.height)) {
      return rect;
    }
    return {
      left: fallback.left,
      right: fallback.left,
      top: fallback.top,
      bottom: fallback.top,
      width: 0,
      height: 0,
    };
  }

  function clearActiveComment() {
    if (!state.activeCommentId) {
      return;
    }
    state.activeCommentId = null;
    setActiveClasses(null);
  }

  function captureImageBlockClick(event) {
    const image = event.target.closest?.(".generated-image img");
    if (!image) {
      return false;
    }
    const block = image.closest("[data-review-block]");
    if (!block) {
      return false;
    }
    event.preventDefault();
    event.stopPropagation();
    clearDocumentSelectionForNonTextTarget();
    const title = block.querySelector("h2")?.textContent?.trim();
    const caption = block.querySelector("figcaption")?.textContent?.trim();
    setSelected(
      {
        kind: "range",
        blockId: block.dataset.reviewBlock,
        selectedText: image.getAttribute("alt") || title || caption || "Image",
        prefix: "",
        suffix: caption || "",
        anchor: null,
        reviewRequest: null,
        sourceElement: block,
      },
      image.getBoundingClientRect(),
    );
    return true;
  }

  function createImageContextMenu() {
    const root = document.createElement("div");
    root.className = "review-image-context-menu";
    root.hidden = true;
    root.innerHTML = [
      '<button type="button" data-copy-review>' + t.copyReviewBtn + '</button>',
    ].join("");
    const copyButton = root.querySelector("[data-copy-review]");
    copyButton.addEventListener("click", async () => {
      const target = state.imageContextTarget;
      closeImageContextMenu();
      if (!target) {
        return;
      }
      await copyAndReviewImage(target);
    });
    return { root, copyButton };
  }

  function closeImageContextMenu() {
    imageContextMenu.root.hidden = true;
    state.imageContextTarget = null;
  }

  function handleImageContextMenu(event) {
    if (document.body.classList.contains("is-published")) {
      closeImageContextMenu();
      return;
    }
    const image = event.target.closest?.(".generated-image img");
    if (!image) {
      closeImageContextMenu();
      return;
    }
    const block = image.closest("[data-review-block]");
    if (!block) {
      closeImageContextMenu();
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    const src = image.getAttribute("src") || "";
    if (!src || src.startsWith("data:")) {
      closeImageContextMenu();
      return;
    }
    state.imageContextTarget = {
      blockId: block.dataset.reviewBlock,
      src,
      image,
      block,
    };
    positionContextMenu(imageContextMenu.root, event.clientX, event.clientY);
  }

  function positionContextMenu(menu, clientX, clientY) {
    menu.hidden = false;
    menu.style.visibility = "hidden";
    const width = menu.offsetWidth || 180;
    const height = menu.offsetHeight || 40;
    const left = Math.min(window.innerWidth - width - 8, Math.max(8, clientX));
    const top = Math.min(window.innerHeight - height - 8, Math.max(8, clientY));
    menu.style.left = `${left}px`;
    menu.style.top = `${top}px`;
    menu.style.visibility = "";
  }

  async function copyAndReviewImage(target) {
    try {
      const response = await fetch("/annotations/image-reviews", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          image_id: cssIdentifier(target.blockId),
        }),
      });
      const body = await response.json();
      if (
        !response.ok
        || body?.ok !== true
        || typeof body.copy_path !== "string"
        || !body.copy_path
      ) {
        showErrorBanner(t.imageReviewCopyError, body?.error || "");
        return;
      }
      if (body.launched === false && body.warning) {
        showErrorBanner(t.imageReviewOpenError, body.warning);
      }
      const thread = {
        id: "cmt_" + Date.now().toString(36),
        document_id: documentId,
        block_id: target.blockId,
        selected_text: "",
        prefix: "",
        suffix: "",
        anchor: { kind: "image", image_id: cssIdentifier(target.blockId) },
        image_review: {
          image_id: cssIdentifier(target.blockId),
          relative_path: body.copy_path,
          extension: body.extension,
        },
        comment: "",
        status: COMMENT_STATUS.needsAgentReview,
        draft: true,
        created_at: new Date().toISOString(),
        replies: [],
      };
      state.comments.comments.push(thread);
      await saveComments();
      renderComments();
      activate(thread.id, true);
    } catch (_error) {
      showErrorBanner(t.imageReviewCopyError, "");
    }
  }

  function preserveDocumentSelection(event) {
    event.preventDefault();
  }

  function closeComposer(options = {}) {
    ui.composer.hidden = true;
    ui.commentBody.value = "";
    ui.choiceOptions.innerHTML = "";
    ui.choiceError.hidden = true;
    ui.choiceFieldset.removeAttribute("aria-invalid");
    if (options.restoreFocus && state.returnFocusElement instanceof HTMLElement) {
      state.returnFocusElement.focus({ preventScroll: true });
    }
    state.returnFocusElement = null;
  }

  function clearDocumentSelectionForNonTextTarget() {
    state.ignoreSelectionChange = true;
    window.getSelection()?.removeAllRanges();
    window.setTimeout(() => {
      state.ignoreSelectionChange = false;
    }, 0);
  }

  function hideFloatingUi(event) {
    if (event?.target && (ui.root.contains(event.target) || ui.commentRail?.contains(event.target))) {
      return;
    }
    ui.toolbar.hidden = true;
    closeComposer();
    schedulePositionCards();
  }

  function exportComments() {
    const blob = new Blob([JSON.stringify(state.comments, null, 2) + "\n"], { type: "application/json" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "comments.json";
    link.click();
    URL.revokeObjectURL(link.href);
  }

  function importComments(event) {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }
    const reader = new FileReader();
    reader.addEventListener("load", async () => {
      const rawImported = JSON.parse(String(reader.result));
      if (!rawCommentsMatchDocument(rawImported)) {
        showImportError();
        return;
      }
      if (!isValidCommentsPayload(rawImported)) {
        showImportError(true);
        return;
      }
      const imported = normalizeComments(rawImported);
      if (!commentsMatchDocument(imported)) {
        showImportError();
        return;
      }
      state.comments = imported;
      await saveComments({ allowPendingSync: true });
      renderComments();
    });
    reader.readAsText(file);
    event.target.value = "";
  }

  function readLocalComments() {
    const raw = safeLocalStorageGet(storageKey);
    if (!raw) {
      return { schema_version: "1.0", document_id: documentId, comments: [] };
    }
    try {
      const comments = normalizeComments(JSON.parse(raw));
      return commentsMatchDocument(comments) ? comments : emptyComments();
    } catch (_error) {
      return emptyComments();
    }
  }

  function writeLocalComments() {
    safeLocalStorageSet(storageKey, JSON.stringify(state.comments));
  }

  function normalizeComments(payload) {
    return {
      schema_version: "1.0",
      document_id: typeof payload.document_id === "string" && payload.document_id ? payload.document_id : documentId,
      comments: Array.isArray(payload.comments) ? payload.comments.map(normalizeThread) : [],
    };
  }

  function emptyComments() {
    return { schema_version: "1.0", document_id: documentId, comments: [] };
  }

  function commentsMatchDocument(payload) {
    return Boolean(
      payload
      && payload.document_id === documentId
      && Array.isArray(payload.comments)
      && payload.comments.every((thread) => thread?.document_id === documentId)
    );
  }

  function hasLegacyUnsyncedLocalComments(local, remote) {
    return Boolean(local?.comments?.length && !remote?.comments?.length);
  }

  function rawCommentsMatchDocument(payload) {
    return Boolean(
      payload
      && payload.document_id === documentId
      && Array.isArray(payload.comments)
      && payload.comments.every((thread) => thread?.document_id === documentId)
    );
  }

  function normalizeThread(thread) {
    return {
      ...thread,
      status: normalizeThreadStatus(thread?.status),
      replies: Array.isArray(thread?.replies) ? thread.replies : [],
    };
  }

  function loadReviewRequests() {
    const element = document.getElementById("reviewRequestsData");
    if (!element) {
      return {};
    }
    try {
      const payload = JSON.parse(element.textContent || "{}");
      return payload && typeof payload.blocks === "object" && !Array.isArray(payload.blocks)
        ? payload.blocks
        : {};
    } catch (_error) {
      return {};
    }
  }

  function findReviewRequest(blockId, selectedText, prefix, suffix) {
    const requests = Array.isArray(reviewRequestsByBlock[blockId]) ? reviewRequestsByBlock[blockId] : [];
    const matches = requests.filter((request) => {
      const target = request?.target;
      if (!target || target.text !== selectedText) {
        return false;
      }
      const expectedPrefix = typeof target.prefix === "string" ? target.prefix : "";
      const expectedSuffix = typeof target.suffix === "string" ? target.suffix : "";
      return prefix.endsWith(expectedPrefix) && suffix.startsWith(expectedSuffix);
    });
    return matches.length === 1 ? matches[0] : null;
  }

  function isValidCommentsPayload(payload) {
    if (
      !payload
      || payload.schema_version !== "1.0"
      || typeof payload.document_id !== "string"
      || !payload.document_id
      || !Array.isArray(payload.comments)
      || !hasOnlyKeys(payload, ["schema_version", "document_id", "comments"])
    ) {
      return false;
    }
    return payload.comments.every((thread) => {
      const allowedThreadKeys = [
        "id", "document_id", "block_id", "selected_text", "prefix", "suffix", "anchor",
        "comment", "choice_response", "image_review", "draft", "status", "created_at", "replies",
      ];
      if (
        !thread
        || typeof thread !== "object"
        || !hasOnlyKeys(thread, allowedThreadKeys)
        || !isNonEmptyString(thread.id)
        || thread.document_id !== payload.document_id
        || !isNonEmptyString(thread.block_id)
        || typeof thread.selected_text !== "string"
        || typeof thread.comment !== "string"
        || ![COMMENT_STATUS.needsAgentReview, COMMENT_STATUS.needsUserReply, COMMENT_STATUS.resolved].includes(thread.status)
        || !isNonEmptyString(thread.created_at)
        || !Array.isArray(thread.replies)
        || (thread.prefix !== undefined && typeof thread.prefix !== "string")
        || (thread.suffix !== undefined && typeof thread.suffix !== "string")
        || (thread.draft !== undefined && typeof thread.draft !== "boolean")
        || !thread.replies.every(isValidReply)
      ) {
        return false;
      }
      const anchor = thread.anchor;
      const isPosition = anchor && anchor.kind === "position";
      const isImage = anchor && anchor.kind === "image";
      if (isImage) {
        if (thread.selected_text !== "" || thread.choice_response) {
          return false;
        }
        if (!hasOnlyKeys(anchor, ["kind", "image_id"]) || !isValidContractId(anchor.image_id)) {
          return false;
        }
        const review = thread.image_review;
        if (
          !review
          || typeof review !== "object"
          || !hasOnlyKeys(review, ["image_id", "relative_path", "extension"])
          || review.image_id !== anchor.image_id
          || !isNonEmptyString(review.relative_path)
          || !isNonEmptyString(review.extension)
        ) {
          return false;
        }
        if (thread.draft !== true && !thread.comment.trim()) {
          return false;
        }
      } else if (isPosition) {
        if (thread.selected_text !== "" || thread.choice_response) {
          return false;
        }
        if (typeof thread.prefix !== "string" || typeof thread.suffix !== "string") {
          return false;
        }
        if (!Number.isInteger(anchor.offset) || anchor.offset < 0 || anchor.unit !== "utf16-code-unit") {
          return false;
        }
        if (!hasOnlyKeys(anchor, ["kind", "offset", "unit"])) {
          return false;
        }
      } else if (anchor !== undefined && anchor !== null) {
        if (
          !anchor
          || typeof anchor !== "object"
          || !hasOnlyKeys(anchor, ["start", "end"])
          || !Number.isInteger(anchor.start)
          || !Number.isInteger(anchor.end)
          || anchor.start < 0
          || anchor.end <= anchor.start
        ) {
          return false;
        }
      }
      if (!isPosition && !thread.selected_text) {
        return false;
      }
      const choice = thread.choice_response;
      if (!choice) {
        return Boolean(thread.comment.trim());
      }
      if (
        !choice
        || typeof choice !== "object"
        || !hasOnlyKeys(choice, ["request_id", "question", "selection_mode", "options", "selected_option_ids"])
        || !isValidContractId(choice.request_id)
        || !isNonEmptyString(choice.question)
        || !Array.isArray(choice.options)
        || !choice.options.length
        || !Array.isArray(choice.selected_option_ids)
        || !choice.options.every((option) => (
          option
          && typeof option === "object"
          && hasOnlyKeys(option, ["id", "label", "description"])
          && isValidContractId(option.id)
          && isNonEmptyString(option.label)
          && (option.description === undefined || typeof option.description === "string")
        ))
        || !choice.selected_option_ids.every(isNonEmptyString)
      ) {
        return false;
      }
      const optionIds = choice.options.map((option) => option?.id);
      const uniqueOptionIds = new Set(optionIds);
      const selectedIds = choice.selected_option_ids;
      if (uniqueOptionIds.size !== optionIds.length || new Set(selectedIds).size !== selectedIds.length) {
        return false;
      }
      if (!selectedIds.length || selectedIds.some((id) => !uniqueOptionIds.has(id))) {
        return false;
      }
      return choice.selection_mode === "single" ? selectedIds.length === 1 : choice.selection_mode === "multiple";
    });
  }

  function isValidReply(reply) {
    return Boolean(
      reply
      && typeof reply === "object"
      && hasOnlyKeys(reply, ["id", "author", "role", "kind", "body", "created_at"])
      && isNonEmptyString(reply.id)
      && isNonEmptyString(reply.author)
      && ["user", "agent", "system"].includes(reply.role)
      && ["note", "answer", "clarification_request", "implementation_note", "status_change"].includes(reply.kind)
      && isNonEmptyString(reply.body)
      && isNonEmptyString(reply.created_at)
    );
  }

  function isNonEmptyString(value) {
    return typeof value === "string" && value.length > 0;
  }

  function isValidContractId(value) {
    return isNonEmptyString(value) && REVIEW_CONTRACT_ID.test(value);
  }

  function hasOnlyKeys(value, allowedKeys) {
    return Object.keys(value).every((key) => allowedKeys.includes(key));
  }

  function normalizeThreadStatus(status) {
    return STATUS_VALUES.includes(status) ? status : COMMENT_STATUS.needsAgentReview;
  }

  function setSelected(selection, rect = null) {
    state.selected = selection;
    state.selectionRect = rect;
    closeComposer();
    if (!selection || !rect) {
      ui.toolbar.hidden = true;
      return;
    }
    ui.commentButton.textContent = selection.kind === "position" ? t.commentPositionBtn : t.commentSelectionBtn;
    ui.commentButton.setAttribute(
      "aria-label",
      selection.kind === "position" ? t.commentPositionBtn : t.commentSelectionBtn,
    );
    positionPopover(ui.toolbar, rect, "above");
    ui.toolbar.hidden = false;
  }

  function showComposerAt(rect) {
    ui.composer.hidden = false;
    positionPopover(ui.composer, rect, "below");
  }

  function setStatus(label) {
    ui.status.textContent = label;
  }

  function setSyncStatus() {
    setStatus(state.serverWritable ? t.savedStatus : t.unsyncedStatus);
  }

  function markSynced() {
    state.serverWritable = true;
    clearPendingSync();
    document.getElementById("reviewSaveError")?.remove();
    setSyncStatus();
  }

  function markUnsynced(errorMessage, remember = true) {
    state.serverWritable = false;
    if (remember && state.comments.comments.length > 0) {
      rememberPendingSync();
    }
    setSyncStatus();
    showSaveError(errorMessage || "");
  }

  function hasPendingSync() {
    return safeLocalStorageGet(pendingSyncKey) === "true";
  }

  function rememberPendingSync() {
    safeLocalStorageSet(pendingSyncKey, "true");
  }

  function clearPendingSync() {
    safeLocalStorageRemove(pendingSyncKey);
  }

  function closestReviewBlock(node) {
    const element = node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement;
    return element?.closest("[data-review-block]");
  }

  function reviewBlockForRange(range) {
    const commonBlock = closestReviewBlock(range.commonAncestorContainer);
    if (commonBlock) {
      return commonBlock;
    }
    const startBlock = closestReviewBlock(range.startContainer);
    const endBlock = closestReviewBlock(range.endContainer);
    if (startBlock && startBlock === endBlock) {
      return startBlock;
    }
    return startBlock || endBlock;
  }

  function closestCommentHighlight(node) {
    const element = node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement;
    return element?.closest(".cx[data-comment]");
  }

  function getRangeRect(range) {
    const rects = Array.from(range.getClientRects()).filter((rect) => rect.width > 0 && rect.height > 0);
    return rects[0] || range.getBoundingClientRect();
  }

  function selectionAnchorInBlock(block, range) {
    const textNodes = textNodesIn(block);
    let position = 0;
    let start = null;
    let end = null;
    for (const node of textNodes) {
      const length = (node.nodeValue || "").length;
      if (node === range.startContainer) {
        start = position + range.startOffset;
      }
      if (node === range.endContainer) {
        end = position + range.endOffset;
      }
      position += length;
    }
    if (start === null || end === null || end <= start) {
      return null;
    }
    return { start, end };
  }

  function textNodesIn(root) {
    const nodes = [];
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        if (!node.nodeValue) {
          return NodeFilter.FILTER_REJECT;
        }
        if (node.parentElement?.closest(".cx[data-comment], .cx-num, script, style, [data-review-runtime]")) {
          return NodeFilter.FILTER_REJECT;
        }
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    let node = walker.nextNode();
    while (node) {
      nodes.push(node);
      node = walker.nextNode();
    }
    return nodes;
  }

  function isSvgTextNode(node) {
    return Boolean(node.parentElement?.closest("svg"));
  }

  function positionPopover(element, rect, placement) {
    element.hidden = false;
    element.style.visibility = "hidden";
    const margin = 8;
    const width = element.offsetWidth || 280;
    const height = element.offsetHeight || 40;
    const viewportTop = window.scrollY + 8;
    const viewportBottom = window.scrollY + window.innerHeight - 16;
    const belowTop = window.scrollY + rect.bottom + margin;
    const aboveTop = window.scrollY + rect.top - height - margin;
    const fitsBelow = belowTop + height <= viewportBottom;
    const fitsAbove = aboveTop >= viewportTop;
    let rawTop = placement === "above" ? aboveTop : belowTop;
    if (placement === "below" && !fitsBelow && (fitsAbove || aboveTop > viewportTop)) {
      rawTop = aboveTop;
    } else if (placement === "above" && !fitsAbove && fitsBelow) {
      rawTop = belowTop;
    }
    const rawLeft = window.scrollX + rect.left + rect.width / 2 - width / 2;
    const left = Math.min(window.scrollX + window.innerWidth - width - 16, Math.max(window.scrollX + 16, rawLeft));
    const top = Math.min(viewportBottom - height, Math.max(viewportTop, rawTop));
    element.style.top = `${top}px`;
    element.style.left = `${left}px`;
    element.style.visibility = "";
  }

  function cardId(commentId) {
    return `card-${cssIdentifier(commentId)}`;
  }

  function commentSelector(commentId) {
    return `.cx[data-comment="${cssEscape(commentId || "")}"]`;
  }

  function cssIdentifier(value) {
    return String(value || "").replace(/[^a-zA-Z0-9_-]/g, "_");
  }

  function cssEscape(value) {
    if (window.CSS && typeof window.CSS.escape === "function") {
      return window.CSS.escape(value);
    }
    return String(value).replace(/\\/g, "\\\\").replace(/"/g, '\\"');
  }

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatDateTime(value) {
    if (!value) {
      return "";
    }
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) {
      return value;
    }
    return date.toLocaleString();
  }

  function safeLocalStorageGet(key) {
    try {
      return window.localStorage.getItem(key);
    } catch (_error) {
      return null;
    }
  }

  function safeLocalStorageSet(key, value) {
    try {
      window.localStorage.setItem(key, value);
    } catch (_error) {
      // localStorage can be disabled in strict browser modes; comments still render.
    }
  }

  function safeLocalStorageRemove(key) {
    try {
      window.localStorage.removeItem(key);
    } catch (_error) {
      // localStorage can be disabled in strict browser modes.
    }
  }

  function initEventSource() {
    if (typeof EventSource === "undefined") {
      return;
    }
    var es = new EventSource("/events");
    es.addEventListener("comment_updated", function (event) {
      try {
        var data = JSON.parse(event.data);
        if (data.source === "browser") {
          return;
        }
      } catch (_error) {
        // continue with refresh
      }
      fetchAndMergeComments();
    });
    es.addEventListener("document_updated", function (event) {
      var message = t.docUpdated;
      try {
        var data = JSON.parse(event.data);
        if (data.message) {
          message = data.message;
        }
      } catch (_error) {
        // use default message
      }
      showUpdateBanner(message);
    });
    es.addEventListener("error", function () {
      // EventSource auto-reconnects; no action needed
    });
  }

  async function fetchAndMergeComments() {
    if (hasPendingSync()) {
      return;
    }
    try {
      var response = await fetch(COMMENTS_URL, { cache: "no-store" });
      if (!response.ok) {
        return;
      }
      var payload = normalizeComments(await response.json());
      mergeRemoteComments(payload);
    } catch (_error) {
      // fetch failed; skip this update
    }
  }

  function mergeRemoteComments(newPayload) {
    var oldThreads = state.comments.comments;
    var newThreads = newPayload.comments;
    var oldMap = {};
    oldThreads.forEach(function (thread) { oldMap[thread.id] = thread; });
    var hasNewAgentReply = false;
    var hasNewThread = false;
    var changed = false;
    var changedExistingThreads = [];

    newThreads.forEach(function (newThread) {
      var old = oldMap[newThread.id];
      if (!old) {
        state.comments.comments.push(newThread);
        hasNewAgentReply = true;
        hasNewThread = true;
        changed = true;
        return;
      }
      var oldReplyCount = (old.replies || []).length;
      var newReplyCount = (newThread.replies || []).length;
      if (newReplyCount > oldReplyCount) {
        var addedReplies = newThread.replies.slice(oldReplyCount);
        old.replies = newThread.replies;
        var hasAgent = addedReplies.some(function (r) { return r.role === "agent"; });
        if (hasAgent) {
          hasNewAgentReply = true;
        }
        if (changedExistingThreads.indexOf(old) === -1) {
          changedExistingThreads.push(old);
        }
        changed = true;
      }
      if (old.status !== newThread.status) {
        old.status = newThread.status;
        if (changedExistingThreads.indexOf(old) === -1) {
          changedExistingThreads.push(old);
        }
        changed = true;
      }
      if (old.comment !== newThread.comment || old.draft !== newThread.draft) {
        old.comment = newThread.comment;
        old.draft = newThread.draft;
        if (changedExistingThreads.indexOf(old) === -1) {
          changedExistingThreads.push(old);
        }
        changed = true;
      }
    });

    if (!changed) {
      return;
    }
    writeLocalComments();
    if (hasNewThread) {
      renderComments();
    } else {
      changedExistingThreads.forEach(refreshThreadDisplay);
    }
    if (hasNewAgentReply) {
      toast(t.agentReplied);
    }
  }

  function showUpdateBanner(message) {
    var existing = document.getElementById("reviewUpdateBanner");
    if (existing) {
      existing.remove();
    }
    var banner = document.createElement("div");
    banner.id = "reviewUpdateBanner";
    banner.className = "review-update-banner";
    banner.innerHTML = [
      '<svg class="rub-icon" viewBox="0 0 16 16" fill="currentColor"><path d="M8 1.5a6.5 6.5 0 100 13 6.5 6.5 0 000-13zM0 8a8 8 0 1116 0A8 8 0 010 8zm6.5-.25A.75.75 0 017.25 7h1a.75.75 0 01.75.75v2.75h.25a.75.75 0 010 1.5h-2a.75.75 0 010-1.5h.25v-2h-.25a.75.75 0 01-.75-.75zM8 6a1 1 0 100-2 1 1 0 000 2z"/></svg>',
      '<span class="rub-message">' + escapeHtml(message) + '</span>',
      '<button type="button" class="rub-reload">' + escapeHtml(t.reloadBtn) + '</button>',
      '<button type="button" class="rub-close" aria-label="close">×</button>',
    ].join("");
    document.body.appendChild(banner);
    banner.querySelector(".rub-reload").addEventListener("click", function () {
      window.location.reload();
    });
    banner.querySelector(".rub-close").addEventListener("click", function () {
      banner.remove();
    });
    window.requestAnimationFrame(function () {
      banner.classList.add("show");
    });
  }

  function showSaveError(errorMessage) {
    showErrorBanner(t.saveError, errorMessage);
  }

  function showImportError(invalidPayload = false) {
    showErrorBanner(invalidPayload ? t.invalidImport : t.importDocumentMismatch, "");
  }

  function toast(message) {
    var existing = document.getElementById("reviewToast");
    if (existing) {
      existing.remove();
    }
    var notice = document.createElement("div");
    notice.id = "reviewToast";
    notice.className = "pub-toast show";
    notice.setAttribute("role", "status");
    notice.textContent = message;
    document.body.appendChild(notice);
    window.setTimeout(function () {
      notice.remove();
    }, 2400);
  }

  function showErrorBanner(message, errorMessage) {
    var existing = document.getElementById("reviewSaveError");
    if (existing) {
      existing.remove();
    }
    var banner = document.createElement("div");
    banner.id = "reviewSaveError";
    banner.className = "review-save-error";
    banner.innerHTML = [
      '<span class="rse-text">' + escapeHtml(message) + (errorMessage ? " " + escapeHtml(errorMessage) : "") + '</span>',
      '<button type="button" class="rse-close" aria-label="close">&times;</button>',
    ].join("");
    banner.querySelector(".rse-close").addEventListener("click", function () {
      banner.remove();
    });
    document.body.prepend(banner);
  }
})();
