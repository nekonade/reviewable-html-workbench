---
name: visual-html-renderer
description: |
  HTMLを最終成果物として生成・検証・プレビューしたい時に使う共通レンダラー。Use this shared renderer when the user wants content turned into a final, validated, previewable HTML artifact. 現行rendererの表現能力を前提にagentが文書モデルを直接設計し、表・リスト・コード・注記・図・生成画像を選んだHTML bundleとセッション限定のプレビューURLを提示する。Triggers: html出力して, HTMLにして, HTMLで出して, この内容をHTMLで出して, HTMLでプレビューして, HTMLレンダラー, HTML出力を共通化, 図示つきHTML, visual HTML renderer, render this as HTML, turn this into HTML, create an HTML preview, generate a visual HTML report, make this a reviewable HTML document, diagrammed HTML report。使用しない場面: Plan Mode 中の計画確認プレビュー、設計内容そのものの作成、Notion投稿だけ、既存HTMLの軽微な見た目修正だけ。Do not use for: Plan Mode proposal previews, creating the design content itself, Notion-only publishing, or minor visual tweaks to existing HTML.
argument-hint: "[document-model.json] [--output output/<date>_<slug>] [--preview auto|tailscale|local|lan|off]"
strict_procedure: true
---

# visual-html-renderer

## 役割

HTML出力系skillの共通レンダラーとして、個別HTML生成ロジックを置き換える。

重い処理は `scripts/html_review_workbench/` のPython実装に委譲し、このskillは入力確認、呼び出し順、ガード、検証を担当する。

## Role

Use this skill as the shared renderer for HTML-output workflows. It replaces one-off HTML generation logic with a fixed flow: understand the requested content, design the document model, run the shared CLI, validate the bundle, and return a preview URL. Heavy implementation stays in `scripts/html_review_workbench/`; this skill owns input handling, workflow order, gates, and verification.

Plan Mode 中の計画確認プレビューには、このskillを使わない。その場合は `plan-preview` を使い、一時HTML previewとして扱う。`visual-html-renderer` は通常の最終HTML成果物、レポート、レビュー可能な文書のbundle生成だけを担当する。

Do not use this skill for Plan Mode proposal previews. Route those requests to `plan-preview`; this skill is only for final HTML artifacts, reports, and reviewable document bundles.

## Strict procedure profile

- Strictness: strict-procedure。HTML表現設計、文書モデルread-back、render、validate、preview URL提示までがこのskillの成果。
- Hard gates: 外部サービス送信、画像生成、外部アップロード、shared state変更は該当する承認ゲートに従う。
- Forcing function: rendererブロック対応表、render前自己レビュー、`check-model` CLI、Completion receipt。
- Completion receipt: HTML表現設計、生成物、検証、preview、未実施層を最終応答に必ず含める。

## 言語方針 / Language behavior

Follow the language of the latest user request for progress updates, final responses, preview handoff text, and user-facing summaries. 日本語の依頼には日本語で、英語の依頼には英語で返す。入力本文や引用内容は、ユーザーが翻訳を求めない限り勝手に翻訳しない。HTML内の見出しや本文は、元資料の言語、ユーザーの指定、レビュー対象読者に合わせる。

## 基本手順

0. Plan Mode 中の計画確認プレビュー、`<proposed_plan>` の視覚確認、計画URLの追加が目的なら、このskillではなく `plan-preview` を使う。
1. 文書モデルとレンダリングオプションを確認する。
2. 文書モデルが未指定の場合は、直前の成果物またはユーザー指定内容を読み、HTML表現設計フェーズで構成を決める。
3. 現行rendererのブロック型に合わせて、agentが `document-model.json` を直接作る。
4. 一時的な入力退避が必要な場合だけ `build-model` で source-capture draft を作ってよい。ただし draft は最終モデルではないため、そのまま `render` へ渡さない。
5. render前に `document-model.json` を読み返し、未再構成テキストの流し込みやrenderer非対応型の使用がないことを確認する。
6. `image.generation_status=requested` のブロックがある場合は、`imagegen` skillで画像を生成し、`attach-image` CLIで文書モデルへ添付する。
7. `check-model` CLIで最終render前の文書モデル品質を検査する。
8. `render` CLIでHTML bundleを生成する。
9. `validate` CLIでHTML、asset、comment schema、図・画像の非空を検証する。
10. ユーザー向け最終HTMLでは `--mode` を省略して共有設定（既定はローカル）で `preview` CLIを起動し、返却JSONの `url` と `stop_command` を最終応答に必ず書く。
11. preview 起動直後に、Monitor ツールで `watch-comments` を開始する。これによりブラウザからのコメントを自動検知できるようになる。Monitor 起動コマンド: `python3 -m scripts.html_review_workbench.cli watch-comments --root <output-dir>`。自前の polling スクリプトではなく、この CLI を使うこと。イベント受信後の処理は `reviewable-design-doc` skill の「コメント自動回答と解決待ちゲート」セクションに従う。

## Basic Workflow

0. If the request is a Plan Mode proposal preview, `<proposed_plan>` visual check, or plan preview URL request, use `plan-preview` instead of this skill.
1. Check the document model and rendering options.
2. If no `document-model.json` is provided, inspect the user's content or the latest artifact and design the HTML structure yourself.
3. Create the final `document-model.json` directly using the renderer-supported block types.
4. Use `build-model` only as a source-capture draft when temporary input storage is needed; never pass that draft straight to `render`.
5. Read back the model before rendering and confirm that raw or unsupported content was not dumped into the model.
6. If image blocks request generation, use the `imagegen` skill and attach images with `attach-image`.
7. Run `check-model`, then `render`, then `validate`, then `preview`.
8. For user-facing artifacts, omit `--mode` so the shared setting (local by default) is used, and include the returned `url` and `stop_command` in the final response.
9. Start `watch-comments` immediately after preview startup so browser comments can be detected.

## HTML情報設計の規約

HTML出力はテキスト変換ではなく、最終HTML bundleの情報設計として扱う。

- 入力本文の記号や行構造をそのまま表示へ流し込まない。
- まず内容の意味、用途、読者、比較軸、時系列、依存関係、操作手順、注意点を読み取り、HTML上の表現を選ぶ。
- 比較は表、手順は番号付きリスト、並列項目はリスト、注意・決定・前提はcallout、処理や依存関係はdiagramブロック、画面イメージや説明画像が有効な箇所はimageブロック、コマンドやログはコードブロックにする。
- diagramブロックはMermaid sourceを構造保存用に残し、既定では生成画像を主表示にする。生成画像が未添付の場合、全diagram kindを同梱 mermaid.js でブラウザ描画する。Mermaid v11系の記法に準拠してsourceを書く。CDNは使わず、standalone publishでは mermaid.js と図の拡大用scriptをHTMLへinline化する。
- Mermaidで描画される図は、図右上の拡大ボタンから全画面表示に切り替え、pan / zoom で詳細を確認できる。
- 現行rendererのブロック型で表現が足りない場合、未再構成テキストへ戻さず、必要なブロック型やレンダリング拡張を検討する。
<!-- BEGIN SHARED: md-file-prohibition -->
- 一時入力ファイルが必要な場合も `.md` は使わない。`source.txt`, `input.txt`, `source-content.txt` のようなプレーンテキスト名を使う。
- ユーザーへの進捗・最終報告では、`.md` やMarkdownという語をHTML出力の前提として扱わない。
<!-- END SHARED: md-file-prohibition -->

## rendererブロック対応表

現行rendererで最終HTMLに使う表現は、実装上の描画挙動に合わせて選ぶ。

| block type | rendererの扱い | contentに書くもの |
|---|---|---|
| `html` | HTML片をそのまま挿入する | agentが設計した `<p>`, `<table>`, `<ul>`, `<ol>`, `<pre><code>` 等の構造化HTML |
| `callout` | HTML escapeしてcallout表示する | 決定、注意、前提などの短いプレーンテキスト。HTMLタグは書かない |
| `diagram` | Mermaid sourceを保存し、同梱 mermaid.js のブラウザ描画、または生成画像を表示する | `diagram_source` または `diagram.source` にMermaid v11系のsource。sourceに無い関係を画像側で追加しない |
| `image` | 添付済み生成画像を表示する | `image.prompt`, `image.alt`, `image.caption`, `image.source_path` |
| `section` / `text` / `table` | 専用描画なし。通常段落へescapeされる | 最終HTMLモデルでは使わない。表は `html` block内の `<table>` で表現する |

`html` blockはraw insertされるため、外部入力をそのまま混ぜない。入力由来の文字列はagentが意味単位へ再構成し、必要な箇所だけescape済みHTMLとして入れる。

<!-- BEGIN SHARED: review-requests -->
## 位置コメントとAI選択肢レビュー

レビュー画面では、文字範囲を選ばず本文または段落間をクリックして挿入位置へコメントできる。位置コメントは「ここで改行」「この間に図を追加」など、文字列そのものではなく境界を指摘する場合に使う。agentが選択肢を用意する必要はない。

ユーザーに複数の判断候補から回答してほしい箇所だけ、対象blockへ `review_requests` を宣言する。固定の「採用／不採用」を使い回さず、レビューしてほしい内容に合わせて質問・候補を設計する。

```json
{
  "review_requests": [
    {
      "id": "opening-direction",
      "target": {
        "text": "この導入文を採用します。",
        "prefix": "前の文。",
        "suffix": "次の文。"
      },
      "question": "導入の方向性として、どの案を採りますか？",
      "selection_mode": "single",
      "options": [
        {"id": "keep", "label": "現案を採用", "description": "文章は変更しません。"},
        {"id": "soften", "label": "柔らかく修正", "description": "意味を保って語調を調整します。"}
      ]
    }
  ]
}
```

- `id` は文書全体で一意、option `id` はrequest内で一意にする。
- `target.text` は画面に表示される文字列と完全一致させる。同じ文字列がblock内に複数ある場合は `prefix` / `suffix` で1箇所に特定する。
- `selection_mode` は1件だけ選ばせる `single`、1件以上を選ばせる `multiple` のどちらかにする。
- 選択肢を使わない自由記述レビューでは `review_requests` を追加しない。ユーザーは選択肢表示から通常コメントへ切り替えられる。
- 回答は `choice_response` に当時の質問・候補・選択IDをsnapshot保存する。`ingest-review` 後は `comment` だけでなく `choice_response.selected_options` のIDとlabelを読み、解決済みなら `check-gates` の `resolved_actionable` から反映する。
- 公開用HTMLには位置マーカー、選択肢UI、`review_requests` metadataを残さない。

## Position comments and AI-defined choice reviews

Reviewers can click body text or a gap between paragraphs without selecting text, then attach a comment to that insertion position. Use this for boundary feedback such as “insert a line break here” or “add a figure between these paragraphs”; no model declaration is needed.

Only when the user should answer a bounded decision, add `review_requests` to the target block. Define the question and options for that specific review instead of reusing a fixed approve/reject pair. Each request ID must be unique across the document, option IDs must be unique within the request, `target.text` must exactly match visible text, and repeated target text must be disambiguated with `prefix` / `suffix`. Use `single` for exactly one selection or `multiple` for one or more selections. Do not add a request for ordinary free-form feedback; reviewers can also switch a matched request back to a regular comment.

Choice answers snapshot the original question, options, and selected IDs in `choice_response`. After `ingest-review`, read `choice_response.selected_options` IDs and labels in addition to `comment`; apply resolved choices from `check-gates.resolved_actionable`. Published HTML must not retain position markers, choice controls, or `review_requests` metadata.
<!-- END SHARED: review-requests -->

<!-- BEGIN SHARED: image-review-ocr -->
## 画像書き込みレビューとOCR

HTML内の登録済み画像（`assets/images/` 配下）を右クリックすると「コピー&レビュー」が表示される。クリックするとサーバー側（配信Mac）で画像を `annotations/image-reviews/<review-id>.<ext>` へ複製し、検証済み `preview-settings.json` の `image_editor_app` で開く。「画像を開く」も同じコピーと起動条件を使う。`--disable-image-editor-launch` 指定時、または非loopback待受・LAN sessionの共有経路で `allow_shared_viewer_execution=false` の場合は、コピーを保持して起動抑止の理由を表示する。設定不正はコピー前に拒否する。アプリ不在・起動失敗・タイムアウトでもコピーと下書きを保持して警告を表示し、再試行できる。元画像は変更されない。自動テストは起動処理をモック化するか明示的に抑止する。

画像レビューは下書き（draft）として保存され、サムネイル・相対パス・本文編集欄・「画像を開く」「OCR」「保存」ボタンが表示される。保存されるまでレビュー取り込み（`ingest-review`）と解決ゲート（`check-gates`）の対象外になる。レビュー欄の一覧から、画像ファイル・テキストコメントを再編集できる。

OCRは保存済みの画像レビューコピーを Gemini Interactions API へ送信し、画像内の文字を原文・改行優先で返す。結果は本文編集欄へ代入し、既存本文がある場合だけ上書き確認を表示する。失敗時は本文を変えずにエラーを表示する。APIキーは Secret Broker 経由で一時注入され、承認・hash検証に失敗した場合は OCR を fail-closed で拒否する。キー・画像内容がログや返却値に出ないようにする。

`publish` は画像レビュー記録をサムネイル（data URI）・相対パス・本文付きで公開HTMLへ内包し、単体HTMLでもレビュー記録を読めるようにする。

## Image write-in review and OCR

Right-clicking a registered image (under `assets/images/`) in the HTML shows "Copy & Review". Clicking it copies the image to `annotations/image-reviews/<review-id>.<ext>` on the serving Mac and opens it with `image_editor_app` from validated `preview-settings.json`. "Open image" reuses the same copy and launch policy. `--disable-image-editor-launch`, or `allow_shared_viewer_execution=false` on a non-loopback listener or LAN session, preserves the copy and displays why launching was suppressed. Invalid settings are rejected before copying. Missing apps, launch failures, and timeouts preserve the copy and draft, show a warning, and allow retrying. The original image is never modified. Automated tests mock or explicitly disable editor launching.

An image review is saved as a draft and shows a thumbnail, relative path, body editor, and "Open image", "OCR", and "Save" buttons. Until saved, it is excluded from review ingestion (`ingest-review`) and the resolution gate (`check-gates`). Image files and text comments can be re-edited from the review list.

OCR sends the saved image-review copy to the Gemini Interactions API and returns the text written in the image, preserving the original text and line breaks. The result is inserted into the body editor; an overwrite confirmation is shown only when a body already exists. On failure the body is left unchanged and an error is shown. The API key is injected temporarily through Secret Broker; OCR fails closed when approval or hash verification fails. The key and image content never appear in logs or return values.

`publish` embeds image-review records (thumbnail as data URI, relative path, and body) into the published HTML so the review record remains readable in a single HTML file.
<!-- END SHARED: image-review-ocr -->

<!-- BEGIN SHARED: html-style-classes -->
## html block で使える表現部品

同梱の `style.css` には、`html` block 内でそのまま使える表現 class が実装済みである。比較・評価・推奨・決定がある内容では、素の `<table>` / `<p>` で終えず、該当する部品を選ぶ。

| 用途 | class | 書き方 |
|---|---|---|
| 表番号 + 表題 | `table-wrap` / `table-cap` / `t-no` / `t-title` / `table-scroll` | `<figure class="table-wrap"><figcaption class="table-cap"><span class="t-no">表 1</span><span class="t-title">3 案の比較</span></figcaption><div class="table-scroll"><table>…</table></div></figure>` |
| 表ヘッダの補助説明 | `axis-sub` | `<th scope="col">実装量<span class="axis-sub">行数の目安</span></th>` |
| 5 段階評価 | `rate` + `good`/`mid`/`low` + `r1`〜`r5` + `pips` / `pip` | `<span class="rate good r4"><span class="pips"><i class="pip"></i><i class="pip"></i><i class="pip"></i><i class="pip"></i><i class="pip"></i></span>容易</span>` (pip は常に 5 個。`rN` が塗る数、`good`/`mid`/`low` が色) |
| 可否・対応状況 | `tag-yes` / `tag-no` / `tag-cell-note` | `<td><span class="tag-yes">対応</span><span class="tag-cell-note">v2.0 以降</span></td>` |
| 桁揃え数値 | `num` | `<td><span class="num">1,024</span></td>` (表中の数値列に使う) |
| 推奨パネル | `reco` / `reco-tag` | `<div class="reco"><span class="reco-tag">推奨</span><p>案 B を採る。理由は…</p></div>` |
| 決定の枠囲み | `decision-panel` | `<div class="decision-panel"><p>…</p></div>` |
| コード内の着色 | `tok-k` (keyword) / `tok-f` (function) / `tok-s` (string) / `tok-c` (comment) / `tok-n` (number) | `<pre><code><span class="tok-k">def</span> <span class="tok-f">main</span>():</code></pre>` |

### 多軸の比較表 (`table.cmp`)

軸が 3 つ以上ある比較、または行数が多くて横スクロールが要る比較には `<table class="cmp">` を使う。通常の `<table>` と違い、ヘッダ行と最初の列 (比較軸) がスクロール中も固定され、推奨案の列を緑で浮かせられる。

| class | 効果 |
|---|---|
| `cmp` (table に付ける) | 比較表本体。`thead th` が sticky ヘッダになる。最小幅 720px のため `table-scroll` の中に入れる |
| `axis` (最初の列の `th` / `td` に付ける) | 比較軸の列が横スクロール中も左端に残る |
| `pick` (`<col>` / `th` / `td` に付ける) | 推奨する案の列を緑系で強調する。`<colgroup><col><col class="pick"></colgroup>` で列単位、または個別セルに付ける |

```html
<figure class="table-wrap">
  <figcaption class="table-cap"><span class="t-no">表 1</span><span class="t-title">3 案の比較</span></figcaption>
  <div class="table-scroll">
    <table class="cmp">
      <colgroup><col><col><col class="pick"><col></colgroup>
      <thead><tr>
        <th scope="col" class="axis">評価軸</th>
        <th scope="col">案 A</th><th scope="col" class="pick">案 B</th><th scope="col">案 C</th>
      </tr></thead>
      <tbody>
        <tr><th scope="row" class="axis">実装量<span class="axis-sub">行数の目安</span></th>
            <td><span class="num">40</span></td><td class="pick"><span class="num">180</span></td><td><span class="num">920</span></td></tr>
      </tbody>
    </table>
  </div>
</figure>
```

軸が 2 つだけ、または行が少なく横スクロールが不要な表では、`cmp` を使わず素の `<table>` にする。sticky と最小幅は狭い表では邪魔になる。

使い分けの基準:

- 比較表には `table-wrap` + `table-cap` で番号と表題を付ける。本文からの参照は「表 1」で行う。
- 軸が 3 つ以上あるなら `table.cmp` + `axis` を使い、推奨案の列に `pick` を付ける。
- 評価軸 (容易さ・成熟度・リスク等) は文字だけでなく `rate` の点表示でも符号化する。
- 推奨・決定は本文の段落に埋めず、`reco` または `decision-panel` で独立させる。
- 段落を文字の大きさで強調しない。強調したい段落があるなら、それは推奨・決定・注意のいずれかなので、`reco` / `decision-panel` / `callout` block のうち内容に合うものを使う。文書全体の導入は `metadata.deck` が担うので、節ごとに導入段落を作らない。
- これらは class 指定だけで効く。`style` 属性の直書きで同等の見た目を再実装しない。
- 色は `metadata.palette` の `brand` / `brand_soft` だけ主題に合わせて上書きできる。コントラスト比は `check-model` / `render` / `validate` が WCAG 4.5:1 で検査し、不足すると error で止まる (brand は最も薄い地色との比、brand_soft は本文色との比、両方指定時は 2 色の相互比も見る)。

## Style Classes Available in html Blocks

The bundled `style.css` ships ready-to-use presentation classes for `html` blocks. When the content contains comparisons, ratings, recommendations, or decisions, do not stop at bare `<table>` / `<p>`: use `table-wrap` + `table-cap` (numbered table captions), `axis-sub` (header sub-labels), `rate good|mid|low r1..r5` with five `pip` elements (dot ratings), `tag-yes` / `tag-no` / `tag-cell-note` (availability cells), `num` (tabular figures), `reco` + `reco-tag` (recommendation panel), `decision-panel` (decision box), and `tok-k` / `tok-f` / `tok-s` / `tok-c` / `tok-n` (code token coloring). Reference numbered tables from body text as "表 1" / "Table 1". These work by class alone; do not re-implement the same look with inline `style` attributes. Do not emphasize a paragraph by making its type larger — if a paragraph deserves emphasis it is a recommendation, a decision, or a warning, so use `reco`, `decision-panel`, or a `callout` block instead. The document-level intro is `metadata.deck`; do not add a per-section intro paragraph.

For comparisons with three or more axes, use `<table class="cmp">` inside `table-scroll`: the header row stays sticky while scrolling, `axis` on the first column keeps the comparison axis pinned during horizontal scroll, and `pick` on a `<col>`, `th`, or `td` tints the recommended option's column green. Keep plain `<table>` for narrow two-column comparisons — the sticky behavior and 720px minimum width get in the way there.
<!-- END SHARED: html-style-classes -->

<!-- BEGIN SHARED: html-design-guidance -->
## 表現の質の指針

見た目の判断に迷った時は、次の 4 つに従う。ユーザーが見た目の方向を明示した場合は、その指定が常に優先する。

1. **AI が作りがちな見た目を避ける。** 次の定番の組み合わせは、指定が無い限り選ばない: cream 地 (#F4F1EA) + serif 見出し + terracotta accent / near-black 地 + acid-green や vermilion の一点差し / 絵文字を節の目印にする / 全要素センタリング / 一様な大きい角丸 / 角丸カードの左端 accent バー。
2. **構造装飾は内容の事実を符号化する。** 01 / 02 / 03 のような番号は、内容が本当に順序を持つ時 (手順・時系列) だけ使う。区切り線・eyebrow・ラベルも、内容の区分を実際に表す時だけ入れ、装飾目的では入れない。
3. **読む文書と操作する画面で作法を変える。** 一覧・ダッシュボード的な内容は上から順に読まれず走査される。要約を詳細より先に置き、状態は数値だけでなく形 (rate の点、tag-yes の色、callout の左帯) でも符号化して、注意が要る箇所が一目で分かるようにする。
4. **余白は layout で作る。** 兄弟要素の間隔は `gap` を持つ flex / grid で作り、要素ごとの margin を積まない。幅の広い表・コード・図は自前の `overflow-x: auto` コンテナ (表は `table-scroll`) に入れ、ページ全体を横スクロールさせない。

## Design Quality Guidance

When unsure about visual choices, follow four rules; explicit user direction always wins. (1) Avoid stereotypical AI-generated looks — cream (#F4F1EA) with serif display and terracotta accent, near-black with a lone acid-green pop, emoji as section markers, centering everything, uniformly large border radii, accent bars on rounded cards. (2) Structural devices must encode facts: numbered markers (01/02/03) only when the content truly is a sequence; rules, eyebrows, and labels only when they mark real divisions. (3) Documents are read, dashboards are scanned: put summaries before detail and encode state in form (rating dots, tag colors, callout stripes), not numbers alone. (4) Create spacing with `gap` in flex/grid rather than stacked per-element margins, and give wide tables/code/diagrams their own `overflow-x: auto` container (`table-scroll` for tables) so the page body never scrolls sideways.
<!-- END SHARED: html-design-guidance -->

<!-- BEGIN SHARED: html-interactive-controls -->
## 操作部品 (触って試す / 触った結果を作業へ戻す)

読むだけでなく触って決める資料では、`html` block に操作部品を直接書ける。値を試すスライダー、切り替えのトグル、並べ替えできるカードなどが対象。

### 書ける範囲

- `<script>` または `onclick=` 等の inline event handler を含む `html` block は、document model の `metadata.trusted_html: true` を**明示**した場合だけ書ける。未指定の既定値は `false` であり、`check-model` と `render` の両方が拒否する。
- `trusted_html: true` は同一originで実行される特権コード境界である。レビュー済みでリポジトリ内に作成した静的な操作部品だけに使い、ユーザー入力、外部文書、Webから取得したHTMLをそのまま入れてはならない。
- 外部 host からの読み込みは `check-model` がerrorにする。`<script src>`、entity化・protocol-relative・改行混入・backslashを含む`<link rel="stylesheet">`、`<style>@import url(...)</style>`、style属性や`@font-face`のCSS `url()`外部参照を拒否し、bundleをself-containedに保つ。CSS `url()`は`data:image/*`またはbundle内の安全な相対path（先頭`/`なし、`..`なし、backslashなし、schemeなし）だけを許可する。link stylesheetは安全な相対pathだけを許可し、`data:`も拒否する。`file:`, `ftp:`, `blob:`, `http(s):`、unknown scheme、絶対path、親directory参照は拒否する。trusted_htmlの有無にかかわらずstyle block/style属性のCSS backslash escape（例: `u\\72l(...)`）は禁止する。安全なinline styleの通常記法は許可する。図表の描画ライブラリが要る場合はMermaidの`diagram` blockを使う。
- 未trusted (`trusted_html` 未指定または `false`) の `href` / `xlink:href` / `action` / `formaction` に `javascript:` scheme を書かない。HTML entity、大小文字、先頭の制御文字・HTML whitespaceを正規化した後も fail-closed で拒否する。`https:`, 相対URL、`mailto:` などの通常リンクは許可される。
- `img/src`・`srcset`・`lowsrc`、video/audio/source/trackの`src`・`srcset`・`poster`、embed/object/iframeの`src`/`data`、SVG `feImage href`/`xlink:href`、legacy `background`、linkの`href`/`imagesrcset`（relを問わない）などresource URL消費属性も同じallowlistで検査する。`data:image/*`または安全なbundle内相対pathだけを許可し、entity/C0/HTML whitespace、backslash、scheme、絶対path、`..`を使った外部取得はtrusted_htmlでも拒否する。
- SVGのpresentation属性（`fill` / `filter` / `mask` / `clip-path`等）に含まれる`url(...)`も同じallowlistで検査する。fragment (`url(#id)`) と安全なbundle内相対pathだけを許可し、外部origin、entity/C0/改行混入、protocol-relativeはtrusted_htmlでも拒否する。CSS backslash escape（例: `u\\72l(...)`）もtrusted_htmlの有無にかかわらず禁止する。`<base>`は相対URLの解決先を変更するためtrusted_htmlでも常に禁止する。
- LAN previewはCSPで外部接続・埋め込み・form送信を制限するが、`trusted_html` を信用境界の代替にしてはならない。部品の見た目は既存の class (`rate` / `tag-yes` / `num` 等) と揃える。inline `style` の直書きは最小限にする。

### 触った結果を保存する

同梱の `RHWState` を使う。preview server があれば `PUT /annotations/state/<name>.json` で保存し、端末をまたいで同じ状態を見せる。server が無い場合 (publish した standalone、`file://` で開いた場合) は localStorage に落ち、どちらも使えない環境ではメモリ上だけで動く。操作そのものは止まらない。

```html
<label>duration <input type="range" id="dur" min="0" max="2000" value="300"></label>
<output id="durOut">300</output>ms
<script>
  (async function () {
    var dur = document.getElementById("dur");
    var out = document.getElementById("durOut");
    // 保存済みの値があれば復元する
    var saved = await window.RHWState.load("tuning");
    if (saved && saved.duration) { dur.value = saved.duration; out.textContent = saved.duration; }
    dur.addEventListener("input", function () {
      out.textContent = dur.value;
      // 動かしている間の表示更新と一緒に呼んでよい。debounce が server への PUT をまとめる
      window.RHWState.save("tuning", { duration: dur.value }, { debounce: 300 });
    });
  })();
</script>
```

`<name>` は英数字とハイフン・アンダースコアだけ (最大 64 文字)。保存した内容は agent が `annotations/state/<name>.json` として読める。触って決めた結果を作業へ戻す経路がこれになる。文書の中で用途ごとに名前を分ける (`tuning` / `priority-order` など)。

連続して動く部品 (スライダー、テキスト入力) では `{ debounce: 300 }` を渡す。手元の保存 (localStorage) は毎回すぐ行い、server への書き込みだけを入力が止まってから 1 回にまとめる。これを渡さずに `input` で呼ぶと、つまみを端から端まで動かすだけで PUT が 100 回以上飛ぶ。

逆に `debounce` を渡さないのは、操作が 1 回で完結する部品 (ボタン、`dragend`、チェックボックス) のとき。その場で保存され、戻り値の `saved` が `remote` / `local` / `memory` のどれかになる。

`debounce` 付きで待っている間の戻り値は `superseded` になる (新しい値で予約が取り直された、という意味)。最後の呼び出しだけが実際の保存結果を返す。画面に保存状態を出す場合は `superseded` を「保存中」として扱う。

### 使う判断

- 値の範囲を試したい、順序を決めたい、選択肢を絞りたい場面で使う。読んで終わる資料には入れない。
- 操作した結果を agent が受け取る必要があるなら `RHWState.save()` を必ず呼ぶ。呼ばないと結果は画面上だけで消える。
- 操作部品を入れた資料は、`preview` で server 越しに開いて動作を確認する。`file://` で開くと状態が端末間で共有されない状態の確認になる。

## Interactive Controls (Try Values, Return the Result to the Session)

For documents where the reader decides by manipulating rather than only reading, write controls directly into an `html` block: sliders for trying values, toggles, reorderable cards.

Resource URL attributes such as `img/src`/`srcset`/`lowsrc`, `video`/`audio`/`source`/`track` `src`/`srcset`/`poster`, `embed`/`object`/`iframe` `src`/`data`, SVG `feImage` `href`/`xlink:href`, legacy `background`, and `link` `href`/`imagesrcset` (regardless of `rel`) use the same allowlist. Only `data:image/*` or safe bundle-local relative paths are allowed; entity/C0/HTML-whitespace obfuscation, backslashes, schemes, absolute paths, and `..` external loads are rejected even with `trusted_html`.
SVG presentation attributes such as `fill`, `filter`, `mask`, and `clip-path` are also checked for `url(...)` references. Only fragments (`url(#id)`) and safe bundle-local relative paths are allowed; external origins, entity/C0/newline obfuscation, and protocol-relative URLs are rejected even with `trusted_html`. CSS backslash escapes (for example `u\\72l(...)`) are rejected with or without `trusted_html`. `<base>` is always rejected, including with `trusted_html`, because it changes the resolution origin for relative resources.

To persist what the reader manipulated, use the bundled `RHWState`. With a preview server it saves through `PUT /annotations/state/<name>.json` so state is shared across devices; without one (published standalone, opened via `file://`) it falls back to localStorage, and to memory when neither is available. The interaction never breaks.

```html
<label>duration <input type="range" id="dur" min="0" max="2000" value="300"></label>
<output id="durOut">300</output>ms
<script>
  (async function () {
    var dur = document.getElementById("dur");
    var out = document.getElementById("durOut");
    var saved = await window.RHWState.load("tuning");
    if (saved && saved.duration) { dur.value = saved.duration; out.textContent = saved.duration; }
    dur.addEventListener("input", function () {
      out.textContent = dur.value;
      window.RHWState.save("tuning", { duration: dur.value }, { debounce: 300 });
    });
  })();
</script>
```

`<name>` accepts alphanumerics, hyphens, and underscores (64 chars max). Saved state is readable by the agent at `annotations/state/<name>.json` — that is the path by which a decision made in the browser returns to the session. Use distinct names per purpose (`tuning`, `priority-order`). For continuously moving controls (sliders, text inputs) pass `{ debounce: 300 }`: local storage is written on every call, while the server write is coalesced into one after input stops. Omit `debounce` for one-shot interactions (buttons, `dragend`, checkboxes). While a debounced write is waiting, `save()` resolves with `saved: "superseded"` — treat that as "saving" in any status display; only the final call reports the real result.

Add controls only when the reader needs to try values, decide an order, or narrow options; leave them out of read-only documents. If the agent must receive the outcome, `RHWState.save()` is required — otherwise the result stays on screen and disappears. Verify interactive documents through `preview` over the server, since opening via `file://` exercises the fallback path instead.
<!-- END SHARED: html-interactive-controls -->

<!-- BEGIN SHARED: mermaid-kinds -->
## Mermaid 対応 kind と最小サンプル

diagramブロックのMermaid sourceは、mermaid.js v11系が対応する記法から選ぶ。同梱済み `mermaid.min.js` がHTML上でSVGに置換する。

主要 kind:

| kind | 用途 |
|---|---|
| `flowchart` / `graph` | 処理・依存関係のフロー |
| `sequenceDiagram` | 相互作用・時系列メッセージ |
| `stateDiagram-v2` | 状態遷移 |
| `classDiagram` | クラス構造・継承・関連 |
| `erDiagram` | エンティティ関係 |
| `gantt` | 期間・スケジュール |
| `journey` | ユーザー体験の順序 |
| `timeline` | 時系列イベント |
| `mindmap` | 概念マップ・分類 |
| `pie` | 割合 |
| `gitGraph` | ブランチ・マージ |
| `requirementDiagram` | 要件・トレーサビリティ |
| `quadrantChart` | 2軸マトリクス |
| `sankey` | フロー量 |
| `xychart-beta` | 2次元数値プロット |
| `architecture-beta` | システム構成 |
| `block-beta` | ブロック配置 |
| `packet-beta` | パケット構造 |
| `kanban` | カンバンボード |
| `radar` | レーダーチャート |
| `treemap` | 階層構造の面積表現 |
| `zenuml` | ZenUML記法 |

最小サンプル:

`erDiagram`

    erDiagram
        CUSTOMER ||--o{ ORDER : places
        CUSTOMER {
            string id PK
            string name
        }
        ORDER {
            string id PK
            string customer_id FK
        }

`sequenceDiagram`

    sequenceDiagram
        participant User
        participant API
        User->>API: request
        API-->>User: response

`stateDiagram-v2`

    stateDiagram-v2
        [*] --> Idle
        Idle --> Running: start
        Running --> Idle: stop

`flowchart LR`

    flowchart LR
        A[Input] --> B{Decide}
        B -->|yes| C[Do it]
        B -->|no| D[Skip]

sourceの記法が不確かな場合は mermaid.js 公式docs (https://mermaid.js.org/) を参照する。schemaの `diagram_kind` は表示ラベル用のグループ名で、Mermaidの内部kind名と一致させる必要はない。

## Mermaid Kinds and Minimal Samples

Use Mermaid source supported by mermaid.js v11. The bundled `mermaid.min.js` renders diagram blocks into SVG in the browser, and rendered Mermaid diagrams can be opened from the zoom button for full-screen pan / zoom inspection. Common kinds include `flowchart` / `graph`, `sequenceDiagram`, `stateDiagram-v2`, `classDiagram`, `erDiagram`, `gantt`, `journey`, `timeline`, `mindmap`, `pie`, `gitGraph`, `requirementDiagram`, `quadrantChart`, `sankey`, `xychart-beta`, `architecture-beta`, `block-beta`, `packet-beta`, `kanban`, `radar`, `treemap`, and `zenuml`. If syntax is uncertain, check the Mermaid docs. The schema `diagram_kind` is a display grouping label and does not need to match Mermaid's internal kind name.
<!-- END SHARED: mermaid-kinds -->

## 見出し階層

rendererは `<h1>` を文書タイトルに使う。本文ブロックの見出しは `heading_level` フィールドで制御する。

| heading_level | HTML タグ | 用途 |
|---|---|---|
| `2` | `<h2>` | 章見出し。文書を大きく区切る上位セクション。読者が目次で選ぶ単位 |
| `3` | `<h3>` | 節見出し。章の中を細分化するサブセクション |

- `heading_level` は必須。`2`（章）または `3`（直前の章の配下の節）を指定する。
- content 内に `<h2>` や `<h3>` を直接書かない。小見出しが必要な場合は `<h4>` を使う（renderer が content 内の見出しを自動シフトする）。

## html block 内の HTML 品質

`html` block の content に書く HTML は、セマンティックな構造を意識する。

- 表は `<table>` に `<thead>` と `<tbody>` を含め、ヘッダセルは `<th scope="col">` または `<th scope="row">` にする。
- 手順は `<ol>`、並列項目は `<ul>`、用語と説明の対は `<dl>` にする。
- 長い本文は `<p>` で段落分けし、`<div>` に流し込まない。
- 強調は `<strong>`（重要）と `<em>`（ニュアンス）を使い分ける。

## HTML表現設計フェーズ

文書モデルを作る前に、agentは次を決める。

- 読者と用途。
- 章構成。文書全体を概要→各論→結論のような読み手を誘導する流れに分ける。どのブロックが章（`heading_level: 2`）でどのブロックが節（`heading_level: 3`）かを先に決める。1つの章に節が偏りすぎないようバランスを取る。
- 主要な情報単位。
- 比較軸、時系列、依存関係、操作手順、決定、前提、未決事項。
- 各blockの `type`, `title`, `heading_level`, `content`, `review_required`。
- 各 `heading_level: 2` ブロックの冒頭に、その章で扱う内容の文脈を示す導入段落を置く。
- `html` block内で使う表、番号付きリスト、箇条書き、コードブロック、通常本文の構成。
- 図示または画像が必要な箇所と、Mermaid sourceまたは生成画像prompt。
- accent 色。主題の世界にある色 (対象領域の道具・素材・慣習色) から 1 色選び、`metadata.palette` に `light` / `dark` 別の `brand` / `brand_soft` として書く。決められない場合は `palette` を書かず既定 (青系) のままにする。大胆さは 1 箇所に集中させ、周囲は静かに保つ。accent が地色と競う場合は、色相を近づけるか彩度を落とす。コントラスト比 (WCAG 4.5:1) は `check-model` / `render` / `validate` が機械検査し、不足は error で止まる。

```json
"metadata": {
  "palette": {
    "light": { "brand": "#2f6093", "brand_soft": "#e8eff7" },
    "dark":  { "brand": "#7fb0e6", "brand_soft": "#1b2b3d" }
  }
}
```

上書きできるのは `brand` / `brand_soft` だけ。中立色・地色・レビュー状態色 (open / reply / resolved) は固定で、変更できない。

入力がMarkdownや箇条書きで整理されていても、記号構造をそのまま変換しない。最終HTMLで読みやすい単位へ組み替えてから文書モデルにする。

## HTML Information Design Rules

Treat HTML output as information design for the final bundle, not as text conversion. Identify the audience, purpose, comparison axes, chronology, dependencies, steps, decisions, assumptions, and unresolved issues before writing the model. Use tables for comparisons, ordered lists for procedures, lists for parallel items, callouts for decisions or cautions, diagrams for flows and dependencies, images for useful visual explanations, and code blocks for commands or logs. Even when the input is Markdown or a list, restructure it into readable HTML blocks instead of mechanically converting the symbols.

## 入力モデル未指定時の規約

ユーザーが「html出力して」「HTMLにして」「HTMLで出して」「render this as HTML」「turn this into HTML」「create an HTML preview」「generate a visual HTML report」「make this a reviewable HTML document」「diagrammed HTML report」のように自然文で依頼し、`document-model.json` を指定していない場合も、このskillを発火させる。

その場合は、次の順で入力を決める。

1. ユーザーが明示した対象ファイル、本文、直前の成果物をHTML化対象にする。
2. 対象が曖昧で、直前の成果物も特定できない場合だけ、短く確認する。
3. 対象を特定できる場合は、確認で止めずにHTML表現設計フェーズへ進み、`output/tmp/<purpose>/document-model.json` または `output/<YYYY-MM-DD>_<name>/document-model.json` を直接作る。
4. 作成する文書モデルは `schema_version`, `document_id`, `title`, `generated_at`, `blocks` を必ず持つ。
5. `image.generation_status=requested` のブロックがある場合は画像生成と `attach-image` を完了してから、`check-model` → `render` → `validate` → `preview` まで進める。

`build-model` は最終HTMLモデルを作るplannerではない。入力を安全に保持する source-capture draft を作るだけで、Markdown表・リスト・コード等の機械変換や、内容に応じた表現選択は行わない。最終HTML出力では、agentがHTML表現設計フェーズで文書モデルを直接設計する。画像生成が外部サービス送信・機密情報・ユーザー承認を要する条件に当たる場合は、該当する承認ゲートに従う。設計判断、要求整理、レビュー観点の作成が主目的の場合は `reviewable-design-doc` を使う。

## When No Input Model Is Provided

Natural requests such as `render this as HTML`, `turn this into HTML`, `create an HTML preview`, `generate a visual HTML report`, `make this a reviewable HTML document`, and `diagrammed HTML report` should still trigger this skill. Use the explicitly named file, pasted content, or latest artifact as the HTML source. Ask only when the target cannot be identified. If the target is clear, proceed into HTML information design and create `output/tmp/<purpose>/document-model.json` or `output/<YYYY-MM-DD>_<name>/document-model.json` directly.

## render前自己レビュー

`render` CLIを呼ぶ前に、文書モデルを読み返して次を確認する。

- `heading_level: 2` のブロックが少なくとも1つある。`heading_level: 3` のブロックが最初の `heading_level: 2` ブロックより前に出現していない。
- 各 `heading_level: 2` ブロックの content が導入段落で始まっている。
- `html` block の `<table>` に `<thead>` と `<th>` がある。content 内に `<h2>` や `<h3>` を直接書いていない。
- `html` blockが未再構成テキストを `<p>` または `<pre>` だけで抱えていない。
- 比較対象がある場合は、`html` block内の `<table>` 等で比較軸を明示している。
- 手順がある場合は、`html` block内の `<ol>` 等で順序を明示している。
- 決定、前提、注意は `callout` または専用の `html` blockとして本文に埋もれないようにしている。
- `callout` blockの `content` にHTMLタグを書いていない。
- `section`, `text`, `table` block typeを最終モデルで使っていない。
- `diagram` blockは有効なMermaid sourceを持ち、画像生成promptはsourceに無い事実を追加していない。
- `image` blockは `source_path` が添付済みになるまで `render` しない。
- 比較を出す箇所は `table-wrap` + `table-cap` で表に番号と表題を付けている。評価軸があるなら `rate` 等で視覚化している。
- 推奨・決定は本文の段落に埋めず、`reco` または `decision-panel` で独立させている。

## Pre-render Self Review

Before calling `render`, read the model back and confirm the heading hierarchy, introductory paragraphs, supported block types, table semantics, ordered steps, callouts, diagram sources, attached images, and absence of raw unstructured dumps. Do not render until requested images have been attached and unsupported block types have been removed.

## 生成画像promptの規約

- diagramブロックの生成画像は、Mermaid sourceのノード、ラベル、矢印方向、関係を保持する。sourceに無い事実、指標、関係、ブランド要素、装飾を追加しない。
- diagramブロックではMermaid sourceを `assets/diagrams/*.mmd` に保存し、HTML上は生成画像を主表示にする。生成画像が未添付の場合だけMermaid fallbackを表示する。
- imageブロックの生成画像は、白背景、十分な余白、資料向けの落ち着いた見た目、必要最小限の文字量を基本にする。
- 画面イメージは実在スクリーンショットではなくmockupとして生成する。公式ロゴ、ブランド名、UIラベル、数値、根拠を入力に無い形で作らない。
- 概念画像は直感理解の補助に限定する。事実関係、依存関係、数値、判断順を説明する場合はdiagramブロックを優先する。

## CodexでのCLI呼び出し

このskillは、低レベル実装へ直接importせず、共通CLIだけを呼ぶ。

<!-- BEGIN SHARED: repo-root-resolution -->
CLI実行前に、この `SKILL.md` の配置から renderer repo root を決める。
`skills/visual-html-renderer/SKILL.md` の2階層上が renderer repo root であり、
そこに `scripts/html_review_workbench/cli.py` が存在することを確認する。
すべての `python3 -m scripts.html_review_workbench.cli ...` は renderer repo root を
作業ディレクトリにして実行する。現在のチャットやworkspaceのcwdをrepo rootとして扱わない。
cwdに `scripts/html_review_workbench/cli.py` が無い場合は、代替HTMLを作らず、
renderer repo rootへ移動してCLIを実行する。
<!-- END SHARED: repo-root-resolution -->

<!-- BEGIN SHARED: cli-commands-core -->
```bash
python3 -m scripts.html_review_workbench.cli build-model \
  --text "<content>" \
  --output <document-model.json>

python3 -m scripts.html_review_workbench.cli attach-image \
  --model <document-model.json> \
  --block-id <generated-image-block-id> \
  --image <generated-image-path>

python3 -m scripts.html_review_workbench.cli check-model \
  --model <document-model.json>

python3 -m scripts.html_review_workbench.cli render \
  --model <document-model.json> \
  --output <output-dir>

python3 -m scripts.html_review_workbench.cli validate \
  --root <output-dir>

python3 -m scripts.html_review_workbench.cli preview \
  --root <output-dir>

python3 -m scripts.html_review_workbench.cli publish \
  --root <rendered-bundle-dir> \
  --output <publish-output-dir>
```
<!-- END SHARED: cli-commands-core -->

<!-- BEGIN SHARED: preview-owner-pid-note -->
Codex / Claude では preview コマンドを一回限りの shell から起動することがあるため、標準手順では `--owner-pid` を渡さない。preview server は 24時間アクセスが無い場合に idle timeout で自動停止する。
<!-- END SHARED: preview-owner-pid-note -->

<!-- BEGIN SHARED: tailscale-sandbox-fallback -->
標準previewは `--mode` を省略し、plugin rootの `preview-settings.json` にある `default_preview_mode` を使う。既定の `local` で `bind_not_permitted` が出た場合は、同じ省略モードのコマンドだけを承認済みのsandbox外実行として再試行する。`0.0.0.0`、独自server、静的HTMLへの切替は行わない。

ユーザーが明示的に `--mode auto` を選び、Codex sandbox内で `tailscale ip -4` の読み取りに失敗する場合は、preview本体をsandbox内で起動したまま、IPだけを小さいresolverで先に取得して渡す。

```bash
python3 -m scripts.html_review_workbench.preview_host_resolve

HTML_REVIEW_WORKBENCH_TAILSCALE_IP=<tailscale-ip> \
  python3 -m scripts.html_review_workbench.cli preview \
    --root <output-dir> \
    --mode auto
```
<!-- END SHARED: tailscale-sandbox-fallback -->

<!-- BEGIN SHARED: lan-preview -->
plugin rootの `preview-settings.json` で `default_preview_mode` は `local` に設定されている。標準のpreviewでは `--mode` を省略し、共有設定を使う。

```bash
python3 -m scripts.html_review_workbench.cli preview \
  --root <output-dir>
```

返却JSONのtokenなし `share_urls` をユーザーへ渡す。未承認ブラウザは最小の「アクセス権なし」画面と「アクセスを申請」ボタンだけを受け取る。初回アクセス申請時だけ、ブラウザが生成したdevice/session raw資格情報をBrowser→serverの`application/json` request bodyへ送る。サーバーは受信直後にhash化し、その後の認証ではCookie request headerだけを使う。raw値はURL、HTTP response body/header、stdout、log、evidence、SQLiteへ残さない。保留申請は設定値の `access_request_ttl_minutes`（既定10分）で失効する。

agentは `access-requests list` の番号・申請ID・日時だけをHumanへ提示し、Humanが選んだ場合だけ `approve` / `reject` / `trusted-devices revoke` を `--user-approved` 付きで実行する。agentは独断で承認・拒否しない。`trusted-devices revoke` は同じ端末資格情報に紐づく全preview sessionを即時失効する。明示的な `--mode local|auto|tailscale|lan|off` は共有設定より優先する。`0.0.0.0` や任意の手入力IPを使わない。信頼できる私設LAN専用であり、ゲストWi-Fiや不特定端末が参加するネットワークでは起動しない。HTTPでありHTTPSではないことを伝える。`bind_not_permitted` の場合だけ、同じモード省略コマンドを承認済みのsandbox外実行として1回再試行する。LAN IPが無い、`bind_failed`、またはいずれかの個別bindに失敗した場合は部分公開せず停止する。設定ファイルが欠落・破損・不正な場合は `preview_config_invalid` で停止し、別モードへ暗黙fallbackしない。
初回アクセス申請時だけdevice/sessionのraw値をBrowser→serverの`application/json` request bodyへ送り、その後の認証時はCookie request headerだけに送る。raw値はURL、HTTP response body/header、stdout、log、evidence、SQLiteには載せない。Browser生成が必要なためCookieは意図的に `HttpOnly` ではなく、未trustedのraw値は表示・ログ化しない。このHTTP方式は盗聴・改ざん・replayには耐えないため、その要件がある環境ではmTLSまたはTailscale ACLへ移行する。
LANのagent `watch-comments` / `notify-update` はLAN HTTPへ接続せず、comments/indexのローカルファイル監視・revision判定だけを行う。ブラウザ側のpreview serverが既存のファイル監視で画面へ反映するため、agentからLAN HTTP通知がPushされないことは仕様である。
LANの状態変更JSON（access request、コメント、画像レビュー、OCR、state、checklist、event）は `Content-Type: application/json` とsame-originの `Origin` / Fetch Metadataを必須とし、cross-origin・simple content type・Origin欠落をfail-closedで拒否する。local/tailscaleのagent CLI通知だけは既存互換のためOriginなしを許可し、LANではHTTP通知を行わない。

The plugin-root `preview-settings.json` sets `default_preview_mode` to `local`. Omit `--mode` for the standard preview so the shared setting is used.

```bash
python3 -m scripts.html_review_workbench.cli preview \
  --root <output-dir>
```

Return the token-free `share_urls` from the CLI JSON. An unapproved browser receives only a minimal access-denied page and an access-request button. Only the initial access request sends the browser-generated raw device/session credentials in the Browser-to-server `application/json` request body. The server hashes them immediately; subsequent authentication sends them only in the Cookie request header. Raw values never appear in URLs, HTTP response bodies or headers, stdout, logs, evidence, or SQLite. Pending requests expire after `access_request_ttl_minutes` (10 by default).

The agent must show a Human the numbered output of `access-requests list` and may execute `approve`, `reject`, or `trusted-devices revoke` with `--user-approved` only after the Human selects it. The agent must never approve or reject on its own. `trusted-devices revoke` immediately invalidates every preview session bound to that device credential. Explicit `--mode local|auto|tailscale|lan|off` values override the shared setting. Do not use `0.0.0.0` or a manually supplied address. Use LAN mode only on a trusted private network, never guest Wi-Fi or a network with untrusted devices, and tell the user that it is HTTP rather than HTTPS. For `bind_not_permitted` only, retry the same mode-omitted preview command once in an approved environment outside the sandbox. If no LAN address is available, the error is `bind_failed`, or any individual bind fails, stop instead of exposing a partial listener set. Missing, malformed, or invalid settings must stop with `preview_config_invalid` and must not silently fall back to another mode.
Only the initial access request sends raw device/session values in the Browser-to-server `application/json` request body; subsequent authentication sends them only in the HTTP request `Cookie` header. Raw values are never placed in URLs, HTTP response bodies, response headers, stdout, logs, evidence, or SQLite. Cookies are intentionally not `HttpOnly` because browser-side generation is required. Never display or log raw values from an untrusted browser. This HTTP design does not resist interception, tampering, or replay; environments requiring those properties must move to mTLS or Tailscale ACLs.
For LAN sessions, the agent `watch-comments` and `notify-update` commands do not connect to LAN HTTP; they only monitor local comments/index files and perform local revision checks. The browser-side preview server's existing file watchers update the page, so the agent not pushing LAN HTTP notifications is intentional.
LAN state-changing JSON endpoints (access request, comments, image review, OCR, state, checklist, and events) require `Content-Type: application/json` plus same-origin `Origin` / Fetch Metadata, and fail closed for cross-origin, simple content types, or missing Origin. Existing local/Tailscale agent CLI notifications may omit Origin for compatibility; LAN agent HTTP notification is disabled.
<!-- END SHARED: lan-preview -->

長寿命の所有プロセスが明確に分かる場合だけ `--owner-pid <pid>` を使ってよい。一回限りの shell の `$$` や `$PPID` は短命プロセスを指すため使わない。

ユーザーが明示的にプレビュー不要と言った場合、または自動テスト・fixture検証で副作用を抑える場合だけ `--mode off` を使う。ユーザー向け成果物では `--mode off` を既定にしない。
成果物はユーザーが直接読む最終HTMLなら `output/<YYYY-MM-DD>_<name>/`、再利用しない検証なら `output/tmp/<purpose>/` に置く。

## CLI Usage in Codex

Call only the shared CLI. Resolve the renderer repo root from this `SKILL.md`: two levels above `skills/visual-html-renderer/SKILL.md`. Run every `python3 -m scripts.html_review_workbench.cli ...` command from that repo root. If the current workspace does not contain `scripts/html_review_workbench/cli.py`, move to the renderer repo root instead of creating fallback HTML. Use `--mode off` only for explicit no-preview requests or tests; user-facing artifacts should omit `--mode` and use the shared setting.

## Preview URL提示とライフサイクル

- `preview` が `status: running` を返した場合、最終応答に `url` を必ず含める。ファイルパスだけで完了しない。
- `preview` が `status: off` または `status: failed` の場合、URLが無い理由を明示する。共有設定を別モードで暗黙上書きせず、明示指定は利用者の意図がある場合だけ行う。
- 標準では `--owner-pid` を渡さず、24時間アクセスが無い場合に idle timeout で自動停止させる。長寿命の所有プロセスが明確な場合だけ `--owner-pid <pid>` を使う。
- 手動停止が必要な時だけ、返却JSONの `stop_command` を使う。PIDなしで全previewを停止しない。

## Preview URL and Lifecycle

When `preview` returns `status: running`, include the `url` in the final response; a file path alone is not completion. If preview is off or failed, state the reason and do not silently override the shared mode. Do not pass `--owner-pid` by default; the preview server stops after 24 hours without access. Use the returned `stop_command` only when manual cleanup is needed.

## 完了時の確認

- `index.html` と `renderer-manifest.json` が生成されている。
- `validate` が `status: ok` を返している。
- preview 有効時は提示URL、bind先、PID、停止方法をユーザーへ伝える。
- preview は `0.0.0.0` にbindしていない。
- LAN共有時は `share_urls` を提示し、信頼できる同一私設LANであることを確認している。

## 実シナリオ検証

自動テスト pass と CLI の JSON 出力確認は、実シナリオ検証ではない。「動作確認」を求められた場合、以下を実行する。

1. 実際の内容について `document-model.json` を作り、`render` → `validate` → `preview` を実行する。
2. preview URL をユーザーに提示し、ブラウザで表示を確認してもらう。
3. 表示に問題がある場合は、文書モデルを修正して再 render する。

検証の完了条件: ユーザーがブラウザ上で最終 HTML の表示を確認した時点。`validate` が `status: ok` を返したことではない。

## Real Scenario Verification

Passing unit tests and receiving valid CLI JSON are prerequisites, not real scenario verification. When the user asks for an operational check, create a real `document-model.json`, run `render` -> `validate` -> `preview`, provide the preview URL, and have the user confirm the rendered HTML in the browser. Verification is complete only after the browser-visible result is accepted.

## Completion receipt

最終応答には次を含める。

- HTML表現設計: 使用した主要block型と、その表現にした理由。
- 生成物: `index.html` と `renderer-manifest.json` の場所。
- 検証: `validate` の結果。
- preview: URL、bind先、PID、`stop_command`。
- 未実施: 画像生成、manual-acceptance-testing 等の未実施層があれば理由。

Final responses must include: HTML design choices, generated `index.html` and `renderer-manifest.json` paths, validation result, preview URL/bind/PID/`stop_command`, and any unperformed verification layers with reasons.

## ガード

- レンダラーは内容判断を作らない。
- 図示は入力された構造を補助する目的に限定する。
- ブラウザを自動で開かない。URL提示までを責務とする。
- Preview Runtime は `0.0.0.0` にbindしない。
- モード省略時は共有設定を使う。初期値はローカルで、LAN共有には `--mode lan` を指定する。明示的な `--mode local|auto|tailscale|lan|off` だけが設定を上書きする。
- 外部サービスへ投稿・アップロードする場合は別途承認ゲートを通す。

## Guards

The renderer does not invent content decisions. Diagrams only support the provided structure. Do not open the browser automatically; return the URL. Never bind Preview Runtime to `0.0.0.0`. Any external posting, upload, or service transmission requires the appropriate approval gate.
