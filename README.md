# Reviewable HTML Workbench

[![Test](https://github.com/nekonade/reviewable-html-workbench/actions/workflows/test.yml/badge.svg)](https://github.com/nekonade/reviewable-html-workbench/actions/workflows/test.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

A Claude Code / Codex CLI plugin that lets you review agent-generated HTML documents with inline comments — and have the agent read those comments, reply, and improve the document in the next iteration.

**OCR deployment:** This public build has no trusted broker installation configured.
Image review and manual comments work without broker credentials. Broker-backed
OCR requires a separately reviewed deployment with pinned executables and an
approved runtime manifest. Environment variables alone cannot enable it.


This repository is the `nekonade` fork of
[`u-ichi/reviewable-html-workbench`](https://github.com/u-ichi/reviewable-html-workbench).
Its marketplace, plugin, and skill namespace use the independent
`reviewable-html-workbench-nekonade` identifier so it can coexist with the upstream plugin.

![Overview](docs/images/overview.png)

## Overview

Agent workflows produce reports, design documents, and comparison tables — but turning those outputs into something you actually trust requires back-and-forth review. Chat-based feedback loses context: "fix the table in section 3" works once, but doesn't scale when you have dozens of comments across a long document.

Reviewable HTML Workbench solves this by putting the review conversation **inside the document itself**:

1. **Generate** — The agent produces an HTML bundle with structured sections, diagrams, and images.
2. **Review** — You open the preview, select any text or image, and leave a comment right where the issue is.
3. **Ingest** — The agent reads your comments, classifies each one, and writes replies explaining what it will change.
4. **Improve** — The agent updates the document, re-renders, and you see the changes in context.
5. **Repeat** — Keep commenting and refining until the document is ready.

Comments are attached to exact document ranges and persisted as structured JSON, so nothing is lost between iterations. When you're satisfied, export the final document as a single self-contained HTML file.

The plugin includes three skills. `visual-html-renderer` creates reviewable visual HTML documents. `reviewable-design-doc` builds review-ready design documents and feeds browser comments back into the agent workflow. `plan-preview` gives Plan Mode proposals a temporary HTML preview URL before implementation starts.

## Features

- **Inline Review Comments**: select any text or image in the preview to leave a comment. Comments are highlighted in the document with margin cards showing status, replies, and threading.
- **Automatic Agent Replies**: when you add a comment in the browser, the agent can read the selected text and surrounding document context, then write its reply back into the same thread.
- **Resolution-Gated Updates**: clarification threads stay in the document until you resolve them. Once the thread is resolved, the agent can apply the agreed document changes and notify the browser.
- **Plan Preview URLs**: when a plan needs visual review, the agent can include a temporary Reviewable HTML Workbench preview URL directly in the plan text.
- **Review Ingestion**: comments are classified as actionable, clarification, already addressed, and related states so the review conversation stays structured across iterations.
- **Publish & Download**: switch to a clean reading view with no review UI, then download a single self-contained HTML file with all CSS and images embedded. The exported file auto-detects OS light/dark theme.
- **Document Model**: schema-driven document input for predictable HTML generation.
- **HTML Rendering**: produces `index.html`, copied assets, and `renderer-manifest.json`.
- **Private Preview Sharing**: the bundled `preview-settings.json` defaults to `local` on this device. Explicit `auto`, `tailscale`, `local`, `lan`, or `off` mode overrides it. `0.0.0.0` bind is rejected.
- **Dark/Light Theme**: UI support for theme switching in rendered review documents.
- **Diagram + Image Support**: stores Mermaid sources, renders fallback diagrams, and attaches generated image assets to document model blocks.

## Installation

### Claude Code

Add the GitHub repository as a plugin marketplace and install:

```bash
claude plugin marketplace add nekonade/reviewable-html-workbench
claude plugin install reviewable-html-workbench-nekonade
```

Alternatively, clone the repository and install locally:

```bash
git clone https://github.com/nekonade/reviewable-html-workbench.git
cd reviewable-html-workbench
claude plugins install .
```

For local development, run Claude Code with this plugin directory:

```bash
claude --plugin-dir /path/to/reviewable-html-workbench
```

#### Turning off the built-in Artifact tool

Claude Code ships an `Artifact` tool that publishes a page to `claude.ai`. When you ask for
HTML output, Claude may reach for that tool instead of this plugin's skills, which sends your
content to an external host. If you want HTML to stay local, disable the tool in
`~/.claude/settings.json`:

```json
{
  "disableArtifact": true
}
```

Claude Code checks this key together with the `CLAUDE_CODE_DISABLE_ARTIFACT` environment
variable, so either one works. Unlike `permissions.deny`, this removes the tool from the
session entirely rather than rejecting calls to it. The `/config` screen has an equivalent
`Artifacts` toggle, but that writes to `~/.claude.json` instead, which is outside version
control — prefer `settings.json` when you want the choice recorded in your dotfiles.

### Codex CLI

Add the GitHub repository as a plugin marketplace, then add the plugin. This
repository's marketplace name is `reviewable-html-workbench-nekonade`:

```bash
codex plugin marketplace add nekonade/reviewable-html-workbench
codex plugin add reviewable-html-workbench-nekonade@reviewable-html-workbench-nekonade
```

To verify the configured marketplace name, check the left column:

```bash
codex plugin marketplace list
```

Or clone and register locally:

```bash
git clone https://github.com/nekonade/reviewable-html-workbench.git
codex plugin marketplace add ./reviewable-html-workbench
codex plugin add reviewable-html-workbench-nekonade@reviewable-html-workbench-nekonade
```

Codex installs plugins as a whole plugin. It does not currently install only one language variant of this plugin. This plugin keeps one shared runtime and includes both English and Japanese skill instructions.

## Quick Start

You use Reviewable HTML Workbench by asking Claude Code or Codex CLI for a reviewable artifact. You do not normally run the Python commands yourself; the agent uses them behind the scenes and gives you a browser URL.

### 1. Ask for a reviewable HTML document

Use a natural request in your agent session:

```text
Create a reviewable design doc in HTML
```

or:

```text
Render this as a visual HTML report
```

The agent creates the document, validates it, starts a session-scoped preview, and returns a URL.

### 2. Review in the browser

Open the preview URL. Select text or images, add comments where the issue appears, and keep the review context inside the document instead of scattering it across chat messages.

The bundled `preview-settings.json` starts UI-only previews on this device by default. Every returned LAN `share_url` is token-free. An unapproved browser sees only an access-request page; its browser-generated device credential is approved or rejected by a Human through the CLI and is stored only as a hash in the owner-only runtime SQLite registry. A trusted browser remains valid for 90 days by default, while each preview has a separate session cookie. LAN mode listens only on detected active RFC1918 addresses, never `0.0.0.0`. Explicit `--mode local|auto|tailscale|lan|off` overrides the setting; LAN is HTTP, not HTTPS.

An `html` block is data by default. Inline scripts and event handlers require the document-level `metadata.trusted_html: true` boundary and must be reviewed repository-authored code; never pass user or external HTML through that boundary. Authenticated previews also set a restrictive same-origin CSP as defense in depth.

### 3. Let the agent answer comments

When comments are added, the agent can read them, classify what needs action or clarification, and then write substantive replies into the same browser threads with `add-reply`. You can read the agent reply beside the original selected text.

### 4. Resolve threads to trigger updates

If the agent needs clarification, answer in the thread. When the thread is resolved, the agent can apply the agreed document changes, re-render the HTML, and show a browser notification so you can reload when ready.

### Comment persistence and recovery

`comments.json` is tied to the rendered document's `document_id`. A newly rendered bundle initializes an empty comment file with the same ID, and the preview rejects mismatched comment writes instead of silently treating them as an empty review.

When the page shows **“Comments are saved only in this browser. Export them for safekeeping.”**, the server did not confirm the write. Export the comments before closing or reloading the tab. After the server is available again, use **Import** in the same document to explicitly retry the saved export; only an export whose document and thread IDs match the open document is accepted. Do not copy or edit `annotations/comments.json` by hand.

Agents should run `ingest-review` with the source model. A `comments_document_id_mismatch` or `review_not_verified` result is a stop condition: do not update the document model or treat the review gate as open. An intentionally empty review requires a human confirmation through `--confirm-empty-review`.

### 5. Preview plans before implementation

For implementation plans, ask for a visual plan preview:

```text
Preview this plan as HTML
```

The plan text can include a temporary `Plan preview:` URL. The preview preserves the full proposed plan text and adds supplemental sections for phases, dependencies, review context, and test coverage that are hard to inspect in CLI text.

### Language behavior

The skills are bilingual. If you ask in English, the agent should use English for progress updates, preview handoff text, review replies, and final responses. If you ask in Japanese, it should use Japanese. Source material and quoted text are not translated unless you explicitly ask for translation.

## Skills

| Skill | Purpose | Trigger examples |
|---|---|---|
| `visual-html-renderer` | Turn content into a polished, reviewable HTML preview with diagrams, images, comments, and publish/download controls. | `visual HTML renderer`, `render this as HTML`, `turn this into HTML`, `create an HTML preview`, `generate a visual HTML report`, `make this a reviewable HTML document`, `diagrammed HTML report` |
| `reviewable-design-doc` | Create a review-ready design document, watch browser comments, reply in-thread, and apply resolved feedback. | `design doc`, `reviewable design doc`, `create a reviewable design doc`, `make a design doc in HTML`, `build a review-ready design document`, `ingest review comments`, `process review comments`, `reply to review comments`, `apply resolved comments` |
| `plan-preview` | Add a temporary Reviewable HTML Workbench preview URL that preserves the full proposed plan and adds supplemental visual context before implementation starts. | `graphical plan review`, `graphical plan preview`, `preview this plan as HTML`, `show this plan visually`, `add a plan preview URL`, `preview the proposed plan`, `この計画をHTMLでプレビューして`, `計画をHTMLで確認したい` |

## Agent / Developer CLI Reference

These commands are the internal interface used by the skills and by plugin developers. End users normally interact through Claude Code or Codex prompts and browser review.

All commands are exposed through:

```bash
python3 -m scripts.html_review_workbench.cli <command>
```

| Command | Description |
|---|---|
| `build-model` | Build a document model from natural content. |
| `render` | Generate an HTML bundle from a document model. |
| `check-model` | Check whether a document model is ready for final HTML rendering. |
| `attach-image` | Attach a generated image asset to an image-capable block in a document model. |
| `preview` | Start or describe a session-scoped preview runtime. |
| `plan-preview` | Create an ephemeral HTML preview for a proposed plan. |
| `plan-preview-stop` | Stop and clean up an ephemeral plan preview. |
| `ingest-review` | Read review comments, classify them, and save review-cycle state. |
| `validate` | Validate a generated HTML bundle. |
| `add-reply` | Add an agent reply to a comment thread in `comments.json`. |
| `check-gates` | Check whether unresolved clarification threads block document updates. |
| `watch-comments` | Stream browser comment change events from a running preview. |
| `notify-update` | Check the actual `index.html` revision and notify the browser only when it changed. |

## Schemas

The workbench is schema-driven:

- `schemas/document-model.schema.json`
- `schemas/comments.schema.json`
- `schemas/preview-session.schema.json`

These schemas define the rendered document model, persisted review comments, and preview session metadata.

When `--mode` is omitted, `preview-settings.json` selects `local` mode. An explicit `--mode local|auto|tailscale|lan|off` overrides that default. LAN output includes `binds` and token-free `share_urls`; the persisted session manifest contains no browser credential. Use `access-requests list` to show pending requests, and run `approve` or `reject` with `--user-approved` only after a Human chooses the request. If a sandbox returns `bind_not_permitted`, retry the same selected mode in an approved socket-capable environment rather than switching modes implicitly.

HTTP previewの「コピー&レビュー」は、検証済み `preview-settings.json` の `image_editor_app` でレビューコピーを開きます。「画像を開く」も同じコピーと起動条件を使います。`--disable-image-editor-launch`、または非loopback待受・LAN sessionの共有経路で `allow_shared_viewer_execution=false` の場合は起動を抑止し、理由を表示します。設定不正はコピー前に拒否し、起動失敗時はコピーと下書きを保持して警告を表示します。自動テストでは起動をモック化するか明示的に抑止します。実際にCSPで画像が開き、保存した描画がレビューへ戻ることは [Human Test](docs/test-manual/image-review-and-ocr.md) で確認します。

## Development

Requirements:

- Python 3.11+
- No Python package dependencies for the core runtime
- Standard library tests with `unittest`

Run tests:

```bash
PYTHONPYCACHEPREFIX="$PWD/tmp/python-pycache" python3 -m unittest discover -s tests
```

Validate plugin manifests:

```bash
python3 -m json.tool .claude-plugin/plugin.json >/dev/null
python3 -m json.tool .codex-plugin/plugin.json >/dev/null
```

Validate the Claude Code plugin manifest:

```bash
claude plugins validate .
```

Check the CLI entrypoint:

```bash
python3 -m scripts.html_review_workbench.cli --help
```

## License

MIT

<details>
<summary>日本語</summary>

Reviewable HTML Workbench は、Claude Code / Codex CLI 向けの HTML レビュー用プラグインです。agent が生成した設計資料・調査レポート・比較表を HTML で出力し、本文の任意の箇所にレビューコメントを書き込めます。agent はそのコメントを読み取り、返信し、内容を改善して再出力します。コメントと改善を繰り返して、ドキュメントを一緒に磨き上げるワークフローを実現します。

完成したら、レビュー要素を除いた読者向けの HTML を 1 ファイルでダウンロードできます（CSS・画像埋め込み済み、OS テーマ自動検知対応）。

英語と日本語の両方の依頼に対応します。英語で依頼した場合は進捗、preview案内、レビューコメントへの返信、最終応答も英語に追従します。日本語で依頼した場合は日本語で返します。元資料や引用は、明示的に翻訳を依頼しない限り翻訳しません。

3つの skill を含みます。

- `visual-html-renderer`: HTML生成、図示、Preview Runtime、bundle検証。
- `reviewable-design-doc`: レビュー可能な設計資料作成、コメント自動検知、agent返信、解決後の設計反映。
- `plan-preview`: Plan Mode の計画本文に一時HTMLプレビューURLを追加。

## 日本語での使い方

通常は Python コマンドを直接実行せず、Claude Code や Codex CLI のチャットで自然に依頼します。agent が HTML bundle を生成し、検証し、ブラウザで開ける preview URL を返します。

### 1. レビュー可能な HTML を作る

設計資料をレビュー用 HTML として作りたい場合:

```text
設計資料をレビュー可能なHTMLで作って
```

```text
レビュー可能な設計資料
```

```text
設計資料をHTMLで
```

調査結果や比較表を図示つき HTML にしたい場合:

```text
この調査結果を図示つきHTMLでプレビューして
```

```text
html出力して
```

```text
HTMLにして
```

```text
HTMLで出して
```

```text
HTMLでプレビューして
```

```text
図示つきHTML
```

### 2. ブラウザでレビューする

agent が返した preview URL をブラウザで開きます。本文や画像を選択して、修正してほしい箇所にコメントします。チャットではなく HTML 上にコメントを残すことで、指摘箇所と文脈が失われません。

初期設定ではこの端末だけでプレビューできます。`--mode lan` でLAN共有を選択できます。`share_urls` は常に資格情報を含みません。未承認ブラウザには申請画面だけが表示され、HumanがCLIで明示承認した端末だけが閲覧できます。端末承認は既定90日、previewごとのCookieはsession IDごとに分離されます。待受先は検出したRFC1918の個別IPだけで、`0.0.0.0` は使いません。明示的な `--mode local|auto|tailscale|lan|off` は共有設定より優先します。

### 3. コメントを agent に確認・返信させる

コメントを入れ終わったら、次のように依頼します。

```text
レビュー終わったので確認して
```

```text
コメントを反映して
```

agent はコメント本文と選択範囲を読み、回答・受領・確認依頼が必要なコメントには `add-reply` で同じ HTML コメントスレッドへ返信します。チャットだけで回答して終わるのではなく、ブラウザ上のコメントと回答が対応する形で残ります。解決済みになった指摘は、document model に反映して再 render します。

### コメント保存と復旧

`comments.json` は、生成した資料の `document_id` と必ず対応します。新規renderは同じIDの空コメントファイルを作成し、previewはIDが食い違うコメント保存を、空レビューとして続行せず拒否します。

画面に **「コメントはこのブラウザ内にのみ保存されています。Exportして退避してください」** と表示された場合、サーバー側への保存は確認できていません。タブを閉じたり再読み込みしたりする前にExportしてください。サーバーが復旧した後、同じ資料の画面で **Import** を使い、そのExportを明示的に再送します。開いている資料と親ID・全コメントのIDが一致するExportだけが受理されます。`annotations/comments.json` をコピー・直接編集して復旧してはいけません。

agentは必ず元のdocument modelを指定して `ingest-review` を実行します。`comments_document_id_mismatch` または `review_not_verified` が返ったら、資料modelを変更せず、gateをopenとして扱わずに停止します。コメントなしでレビュー完了とする場合だけ、人が確認した上で `--confirm-empty-review` を使います。

### 4. 実装前に計画を HTML で確認する

計画の段階、依存関係、検証範囲を視覚的に確認したい場合:

```text
この計画をHTMLでプレビューして
```

```text
計画をHTMLで確認したい
```

```text
planをグラフィカルに見たい
```

```text
planを図で確認したい
```

```text
proposed_planをプレビューして
```

```text
計画URLを入れて
```

計画本文には一時的な `Plan preview:` URL が入り、元の計画本文を全文表示したうえで、CLI本文だけでは読み取りにくいフェーズ、依存関係、判断材料、検証観点を補助表示できます。

### 5. 日本語依頼時の言語方針

日本語で依頼した場合、進捗、preview 案内、レビューコメントへの返信、最終応答は日本語になります。元資料や引用は、明示的に翻訳を依頼しない限り翻訳しません。

### 6. インストール

```bash
# Claude Code（GitHub から直接）
claude plugin marketplace add nekonade/reviewable-html-workbench
claude plugin install reviewable-html-workbench-nekonade

# Codex CLI（GitHub から直接）
codex plugin marketplace add nekonade/reviewable-html-workbench
codex plugin add reviewable-html-workbench-nekonade@reviewable-html-workbench-nekonade
```

Codex CLI で marketplace 名を確認したい場合は `codex plugin marketplace list` の左列を見ます。

#### Claude Code 内蔵の Artifact tool を止める

Claude Code には、生成したページを `claude.ai` 上に公開する `Artifact` tool が組み込まれています。「HTML で出して」と依頼したときに、この plugin の skill ではなく Artifact tool が発火することがあり、その場合は内容が外部へ送られます。HTML を手元に留めたい場合は `~/.claude/settings.json` の top-level に次を追加します。

```json
{
  "disableArtifact": true
}
```

環境変数 `CLAUDE_CODE_DISABLE_ARTIFACT` でも同じ判定になるため、どちらか一方で足ります。`permissions.deny` と違い、呼び出しを拒否するのではなく tool 自体がセッションに現れなくなります。`/config` 画面の `Artifacts` トグルでも切り替えられますが、そちらは `~/.claude.json` へ書かれて version 管理の外に出るため、設定を dotfiles に残したい場合は `settings.json` を使ってください。

Codex CLI は plugin 全体を導入する形で、現行の公開操作では言語だけを選んでインストールする方式ではありません。この plugin は同じ runtime に英語・日本語の skill 文書を同梱します。

テストは次のコマンドで実行します。

```bash
PYTHONPYCACHEPREFIX="$PWD/tmp/python-pycache" python3 -m unittest discover -s tests
```

</details>
