---
name: reviewable-design-doc
description: |
  要求・設計・アーキテクチャ・未決事項を整理し、レビュー可能な設計資料HTMLを作りたい時に使う。Use this skill to structure requirements, design, architecture, alternatives, decisions, and unresolved issues into a review-ready HTML design document. レビュー完了後はHTMLコメントを読み込み、設計へ反映し、確認が必要な場合はHTMLコメントスレッドへagent返信を書き戻す。Triggers: レビュー可能な設計資料, 設計資料をHTMLで, design doc, reviewable design doc, レビュー終わったので確認して, コメントを反映して, create a reviewable design doc, make a design doc in HTML, build a review-ready design document, ingest review comments, process review comments, reply to review comments, apply resolved comments。使用しない場面: 汎用HTMLレンダリングだけ、Notion投稿だけ、既存HTMLの見た目修正だけ。Do not use for: generic HTML rendering, Notion-only publishing, or small visual tweaks to existing HTML.
argument-hint: "[設計対象またはdocument-model.json] [--review-mode standalone|review-server] [--preview auto|tailscale|local|off]"
---

# reviewable-design-doc

## 役割

設計資料としてレビューできる構造を作り、最終HTML生成は `visual-html-renderer` に渡す。

レビュー完了後は `annotations/comments.json` を読み、明確な指摘は設計へ反映し、確認・回答が必要な指摘は `add-reply` CLI でHTMLの同じコメントスレッドへ書き戻す（チャットへの回答ではなくHTML上の返信として）。

## Role

Create a design document that can be reviewed in the browser. This skill owns design structure, review intent, comment ingestion, and comment-thread replies. Final HTML rendering is delegated to `visual-html-renderer`. After review, read `annotations/comments.json`, apply clear resolved feedback, and write clarification replies back into the same HTML comment thread with `add-reply`.

## 言語方針 / Language behavior

Follow the language of the latest user request for progress updates, final responses, and review handoff text. レビューコメントへの返信は、原則としてそのコメント本文の言語に合わせる。日本語コメントには日本語で、英語コメントには英語で返信する。設計本文や引用内容は、ユーザーが翻訳を求めない限り勝手に翻訳しない。

## 基本手順

1. 設計対象、読者、レビュー目的、完了条件を整理する。
2. 要求、制約、アーキテクチャ、代替案、意思決定、未決事項へ分解する。
3. レビュー観点とコメントしてほしい範囲を明示する。
4. 最初から `document-model.json` を作る。設計本文の下書きや中間成果物として `.md` を作らない。
5. 文書モデルには、要求、制約、アーキテクチャ、代替案、意思決定、未決事項、レビュー観点を、それぞれ現行rendererで有効なHTML表現を選んだblockとして入れる。
6. `image.generation_status=requested` のブロックがある場合は、`imagegen` skillで画像を生成し、`attach-image` CLIで文書モデルへ添付する。
7. `check-model` CLIで最終render前の文書モデル品質を検査する。
8. `render` CLIでHTML bundleを生成する。
9. `validate` CLIでHTML bundleを検証する。
10. ユーザー向け最終HTMLでは `--mode` を省略して共有設定（既定はローカル）で `preview` CLIを起動し、返却JSONの `url` と `stop_command` を最終応答に必ず書く。
11. preview 起動直後に、Monitor ツールで `watch-comments` を開始する。これによりブラウザからのコメントを自動検知できるようになる。Monitor 起動コマンド: `python3 -m scripts.html_review_workbench.cli watch-comments --root <output-dir>`。イベント受信後の処理は「コメント自動回答と解決待ちゲート」セクションに従う。
12. ユーザーがコメントを入れたら「レビューコメントへの対応」セクションに従う。

## Basic Workflow

1. Clarify the design target, audience, review purpose, and completion criteria.
2. Split the material into requirements, constraints, architecture, alternatives, decisions, unresolved issues, and review points.
3. Create `document-model.json` from the start; do not create a `.md` draft as the design body.
4. Choose renderer-supported HTML blocks for each design unit.
5. Generate requested images with `imagegen` and attach them before rendering.
6. Run `check-model`, `render`, `validate`, and `preview`.
7. Start `watch-comments` after preview startup.
8. When the user adds comments, ingest them, classify them, reply in the HTML thread, and apply resolved feedback only after gates allow it.

## 設計資料モデル作成の規約

<!-- BEGIN SHARED: md-file-prohibition -->
設計資料作成は、`.md` 原稿をHTMLへ変換する作業ではない。`reviewable-design-doc` は、設計内容を最初からレビュー可能なHTML bundleの情報設計として作る。

- 新規に設計資料を作る場合、最初の保存対象は `output/tmp/<purpose>/document-model.json` または `output/<YYYY-MM-DD>_<name>/document-model.json` にする。
- `.md` ファイルを設計本文の下書き、中間成果物、HTML化対象として作らない。
- 一時的に自然文入力を保存する必要がある場合だけ、`source.txt`, `input.txt`, `source-content.txt` のようなプレーンテキスト名を使う。
<!-- END SHARED: md-file-prohibition -->
- 設計資料の本文は、見出し記号を含む原稿ではなく、`blocks[].title`, `blocks[].type`, `blocks[].heading_level`, `blocks[].content`, `review_required` を持つ文書モデルとして表現する。
- 大区分のブロック（背景・要求、アーキテクチャ、代替案比較、意思決定、未決事項など）には `heading_level: 2` を設定し、その配下の詳細ブロックには `heading_level: 3` を使う。各章の冒頭にはその章で扱う内容を示す導入段落を置く。
- 比較・代替案・評価軸は `html` block内の `<table>`、手順は `<ol>`、並列項目は `<ul>`、操作例・ログ・コマンドは `<pre><code>`、処理・依存・構成はdiagramブロック、決定・前提・注意はplain textのcallout、レビューしてほしい論点は専用のレビュー観点blockにする。
- `section`, `text`, `table` block typeは現行rendererに専用描画がないため、最終モデルでは使わない。
- diagramブロックはMermaid sourceを構造保存用に残し、生成画像を主表示にする。生成画像が未添付の場合、全diagram kindを同梱 mermaid.js でブラウザ描画し、standalone publishでは mermaid.js と図の拡大用scriptをHTMLへinline化する。Mermaid v11系の記法に準拠してsourceを書く。sourceに無い関係や判断を画像側で追加しない。
- Mermaidで描画される図は、図右上の拡大ボタンから全画面表示に切り替え、pan / zoom で詳細を確認できる。
- 既存資料を取り込む場合も、既存ファイルをそのまま表示へ流し込まず、`visual-html-renderer` のHTML情報設計規約に従って文書モデルへ再構成する。
- `build-model` は最終HTMLモデルを作るplannerではなく、入力退避用のsource-capture draftに限る。既存本文やユーザー指定内容を取り込む場合も、そのdraftをそのままrenderせず、agentが設計構造を判断して文書モデルを直接作る。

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

## Design Document Model Rules

This skill does not convert a `.md` draft into HTML. It designs a reviewable HTML bundle from the beginning. Store new models under `output/tmp/<purpose>/document-model.json` or `output/<YYYY-MM-DD>_<name>/document-model.json`. If temporary natural-language input must be saved, use plain text filenames such as `source.txt`, `input.txt`, or `source-content.txt`. Use `heading_level: 2` for major sections and `heading_level: 3` for detailed subsections. Represent comparisons with tables, steps with ordered lists, parallel items with lists, commands and logs with code blocks, flows and dependencies with diagrams, and decisions or cautions with callouts.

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

## レビューコメントへの対応

ユーザーが「コメント入れた」「レビューした」「ingest review comments」「process review comments」「reply to review comments」「apply resolved comments」等でコメントの存在を知らせた時に開始する。文書作成（手順 1-10）とは独立したインタラクションであり、以下を毎回実行する。

IMPORTANT: レビューコメントへの回答は、必ず `add-reply` CLI で HTML コメントスレッドに書き戻す。チャットだけで回答を返して終わりにしてはならない。チャットでは補足や次のアクション提案のみ行い、コメントへの実質的な回答は HTML 側に書く。

### 手順

1. 必ず元の `document-model.json` を `--model` で指定して `ingest-review` CLIを実行し、コメントを分類して `annotations/review-cycle-state.json` に状態を保存する。`ingest-review` はコメントスレッドへ返信を書かない。
2. 分類結果に関係なく、各コメントの `comment`、`selected_text`、任意の `choice_response` を読み、設計資料の該当箇所の文脈を踏まえてコメントの意図を理解する。
3. 回答・受領・確認依頼が必要なコメントには、実質的な回答を `add-reply` CLI で HTML コメントスレッドに書き戻す。
4. `actionable` なコメントは、解決待ちゲートが開いてから設計へ反映し、必要に応じて再 render する。
5. ユーザーにブラウザでの確認を依頼する。

### なぜチャット回答ではなく add-reply か

- ユーザーはブラウザ上でコメントと回答をセットで読む。チャットに書いた回答は、コメントの文脈から切り離される。
- 複数コメントがある場合、チャットでは各コメントへの回答の対応関係が崩れる。
- HTML 上の回答はコメントスレッドに紐づいて永続化される。チャットの回答はセッション終了で消える。

## Handling Review Comments

Start this workflow when the user says comments were added or asks to `ingest review comments`, `process review comments`, `reply to review comments`, or `apply resolved comments`. Always run `ingest-review` to classify comments and write review-cycle state only, inspect each comment's `comment`, `selected_text`, and optional `choice_response`, write substantive answers with `add-reply` when a thread needs a response, and apply actionable feedback only when the review gates allow it. Do not answer only in chat; the durable answer belongs in the HTML comment thread.

## コメント自動回答と解決待ちゲート

preview server 起動後に必ず実行する。手順 11 で Monitor ツールによる `watch-comments` を起動し、以下のフローでコメントの自動検知・回答・解決待ちを行う。

### watch-comments の起動

preview server 起動後、以下で SSE イベント監視を開始する。

```bash
python3 -m scripts.html_review_workbench.cli watch-comments \
  --root <output-dir>
```

agent は Monitor ツールでこのプロセスの stdout を監視する。各行は 1 行 JSON のイベント。

### 自動回答フロー

`watch-comments` から `comment_updated` イベントを受信したら:

1. `ingest-review --root <dir> --model <document-model.json>` でコメントを分類し、状態だけを保存する。`ingest-review` の実行だけで返信が追加されることはない。
2. `comment` と `selected_text` を読み、設計資料の文脈を踏まえて実質的な回答を作成する。
3. 回答・受領・確認依頼が必要なコメントにだけ `add-reply --root <dir> --thread-id <id> --body "<reply>"` で HTML コメントスレッドに書き戻す。
4. 回答本文をコンソール（会話）にも出力する。ユーザーはブラウザとコンソールの両方で回答を確認できる。
5. `actionable` コメントにはまだ設計変更を適用しない。回答で受領を伝え、スレッド解決後に反映する旨を書く。
6. 自動回答が完了したら、設計変更には進まず停止する。`ingest-review` と `watch-comments` の出力に含まれる `gate` フィールドが `blocked` の場合、`document-model.json` を含むいかなる設計ファイルも変更してはならない。ゲートが `open` になるまで待機する。

### 解決待ちゲート

IMPORTANT: 未解決の `needs_clarification` スレッドがある間は、設計反映（ドキュメント修正）に進まない。

修正判断の前に以下でゲートを確認する:

```bash
python3 -m scripts.html_review_workbench.cli check-gates \
  --root <output-dir>
```

- `{"gate": "blocked", ...}` → 設計修正を行わない。コメントへの回答に専念する。
- `{"gate": "open", "resolved_actionable": [...]}` → 解決済みの actionable スレッド内容を document model に反映してよい。

### スレッド解決時の反映フロー

ユーザーがスレッドを「解決」した `comment_updated` イベントを受信したら:

1. `check-gates` でゲートが `open` であることを確認する。
2. `resolved_actionable` の各スレッドについて、スレッド全体の議論を読み、修正が必要か判断する。
3. 必要な修正を document model に適用する。
4. `render` CLI で再生成する。
5. `notify-update --root <dir> --message "コメント反映済み"` で、再生成後の `index.html` が実際に変化したことをpreview serverへ確認させる。

### 修正完了のブラウザ通知

preview serverは `index.html` の実内容を自動監視する。内容のリビジョンが変化した場合だけSSEイベントを一度送り、画面上部にバナーを表示する。`notify-update` は同じ判定を即時実行する互換コマンドであり、内容が変わっていない場合は `changed: false`, `reason: document_not_changed` の安全なno-opになる。コメント、返信、解決状態だけの更新ではバナーを表示せず、既存の `comment_updated` で画面内同期する。ユーザーは自分のタイミングでリロードして確認でき、自動リロードはしない。

```bash
python3 -m scripts.html_review_workbench.cli notify-update \
  --root <output-dir> \
  --message "コメント反映済み。リロードして確認してください"
```

## Automatic Comment Reply and Resolution Gate

After preview startup, monitor browser comment events with `watch-comments`. On each `comment_updated` event, run `ingest-review`, identify clarification threads, write same-thread replies with `add-reply`, and avoid design edits while unresolved clarification threads remain. Before applying any document changes, run `check-gates`. Apply resolved actionable feedback to the document model and re-render. The preview server shows a manual reload notice only when the actual `index.html` content revision changes; `notify-update` performs the same revision check immediately and is a safe no-op when the document is unchanged. Comment-only changes stay in the existing in-page `comment_updated` synchronization path.

## CodexでのCLI呼び出し

HTML生成時は、`visual-html-renderer` と同じ共通CLI入口を使う。
<!-- BEGIN SHARED: repo-root-resolution -->
CLI実行前に、この `SKILL.md` の配置から renderer repo root を決める。
`skills/reviewable-design-doc/SKILL.md` の2階層上が renderer repo root であり、
そこに `scripts/html_review_workbench/cli.py` が存在することを確認する。
すべての `python3 -m scripts.html_review_workbench.cli ...` は renderer repo root を
作業ディレクトリにして実行する。現在のチャットやworkspaceのcwdをrepo rootとして扱わない。
cwdに `scripts/html_review_workbench/cli.py` が無い場合は、代替HTMLを作らず、
renderer repo rootへ移動してCLIを実行する。
<!-- END SHARED: repo-root-resolution -->

<!-- BEGIN SHARED: cli-commands-core -->
```bash
python3 -m scripts.html_review_workbench.cli build-model \
  --text "<existing content when converting an existing source>" \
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
```
<!-- END SHARED: cli-commands-core -->

<!-- BEGIN SHARED: preview-owner-pid-note -->
Codex / Claude では preview コマンドを一回限りの shell から起動することがあるため、標準手順では `--owner-pid` を渡さない。preview server は 24時間アクセスが無い場合に idle timeout で自動停止する。長寿命の所有プロセスが明確に分かる場合だけ `--owner-pid <pid>` を使ってよい。一回限りの shell の `$$` や `$PPID` は短命プロセスを指すため使わない。
<!-- END SHARED: preview-owner-pid-note -->

<!-- BEGIN SHARED: tailscale-sandbox-fallback -->
標準previewは `--mode` を省略し、plugin rootの `preview-settings.json` にある `default_preview_mode` を使う。既定の `local` で `bind_not_permitted` が出た場合は、同じ省略モードのコマンドだけを承認済みのsandbox外実行として再試行する。`0.0.0.0`、独自server、静的HTMLへの切替は行わない。

ユーザーが明示的に `--mode auto` を選び、Codex sandbox内で `tailscale ip -4` の読み取りに失敗する場合は、`visual-html-renderer` と同じく `python3 -m scripts.html_review_workbench.preview_host_resolve` で取得したIPv4を `HTML_REVIEW_WORKBENCH_TAILSCALE_IP` に渡してから `preview --mode auto` を起動する。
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

`preview` が `status: running` を返した場合、レビュー依頼の最終応答に `url` を必ず含める。ファイルパスだけで完了しない。標準では `--owner-pid` を渡さず、24時間アクセスが無い場合に idle timeout で自動停止させる。長寿命の所有プロセスが明確な場合だけ `--owner-pid <pid>` を使う。

レビュー取り込み時は、最新のpreview sessionまたはユーザー指定の成果物rootから `annotations/comments.json` を読み込む。必ずそのbundleをrenderした正本の `document-model.json` を指定し、資料IDとコメント親・各スレッドIDの一致を検証する。

```bash
python3 -m scripts.html_review_workbench.cli ingest-review \
  --root <output-dir> \
  --model <document-model.json>
```

`comments_document_id_mismatch` が返った場合は、`document-model.json` とreview-cycle stateを更新せず停止する。`review_not_verified` は、modelを更新せず、未検証である根拠をreview-cycle stateへ記録してgateをblockedのまま返す。画面に「コメントはこのブラウザ内にのみ保存されています。Exportして退避してください」と表示されている間は、ブラウザ内だけに未同期のコメントがある。Exportして退避し、接続復旧後に同じ資料のImportで明示的に再送する。`annotations/comments.json` を直接編集・コピーして復旧してはならない。コメントが0件で人がレビュー完了を明示確認した場合だけ、次のように空レビューを確認できる。

```bash
python3 -m scripts.html_review_workbench.cli ingest-review \
  --root <output-dir> \
  --model <document-model.json> \
  --confirm-empty-review
```

For review ingestion, always pass the source `document-model.json` with `--model`. `comments_document_id_mismatch` is a stop condition: do not modify the model or review state. `review_not_verified` does not modify the model, records the unverified reason in review state, and keeps the gate blocked. If the browser reports that comments are saved only in that browser, export them and use Import in the same document after the server recovers; never repair `annotations/comments.json` by hand. Use `--confirm-empty-review` only after a human explicitly confirms that an empty review is complete.

回答・受領・確認依頼が必要なコメントへagent replyを書き戻す場合は、`ingest-review` の分類結果から対象thread idを確認し、同じ成果物rootへ `add-reply` を実行する。

```bash
python3 -m scripts.html_review_workbench.cli add-reply \
  --root <output-dir> \
  --thread-id <thread-id> \
  --body "<agent reply body>"
```

document modelへ反映する場合は、完全一致置換に限定して明示的に実行する。

```bash
python3 -m scripts.html_review_workbench.cli ingest-review \
  --root <output-dir> \
  --model <document-model.json> \
  --apply-model
```

解決待ちゲートの確認:

```bash
python3 -m scripts.html_review_workbench.cli check-gates \
  --root <output-dir>
```

コメント変更の SSE 監視（Monitor ツールで stdout を監視する）:

```bash
python3 -m scripts.html_review_workbench.cli watch-comments \
  --root <output-dir>
```

ドキュメント実更新を確認し、必要な場合だけブラウザへ通知:

```bash
python3 -m scripts.html_review_workbench.cli notify-update \
  --root <output-dir> \
  --message "コメント反映済み"
```

## CLI Usage in Codex

Use the same shared CLI as `visual-html-renderer`. Resolve the renderer repo root from this `SKILL.md`: two levels above `skills/reviewable-design-doc/SKILL.md`. Run every `python3 -m scripts.html_review_workbench.cli ...` command from that repo root. If the current workspace does not contain `scripts/html_review_workbench/cli.py`, move to the renderer repo root instead of creating fallback HTML. Use `ingest-review`, `add-reply`, `check-gates`, `watch-comments`, and `notify-update` for review cycles.

## 完了時の確認

- `index.html` と `renderer-manifest.json` が生成され、`validate` が `status: ok` を返している。
- `check-model` が `status: ok` 相当の成功終了を返している。
- preview有効時は、レビュー用URLをユーザーへ提示している。
- レビュー取り込み後、`annotations/review-cycle-state.json` が生成されている。
- 回答・受領・確認依頼が必要なコメントには、`add-reply` によりHTMLコメントスレッド上のagent replyが追加されている。
- コメント反映でユーザー確認が必要な場合は、チャットだけでなくHTMLコメントへ返信済みであることを確認している。

## 実シナリオ検証

自動テスト pass と CLI の JSON 出力確認は、実シナリオ検証ではない。「動作確認」を求められた場合、以下のエンドツーエンドフローを実行する。

### レビュー取り込み・返信の検証

1. ユーザーが HTML 上にコメントを入れたことを確認する（ユーザーからの報告を待つ）。
2. `ingest-review` で `comments.json` を取り込み、分類結果を読む。
3. 各コメントの `comment` と `selected_text` を読み、設計資料の該当箇所の文脈を踏まえて、コメントの意図を理解する。
4. 回答・受領・確認依頼が必要なコメントに対して、コメント内容に対する実質的な返答を考え、`add-reply` で HTML コメントスレッドに書き戻す。
5. ユーザーに返信した旨を伝え、ブラウザで表示と内容の両方を確認してもらう。

検証の完了条件: ユーザーがブラウザ上で agent の返信を読み、内容と表示の両方が意図通りであることを確認した時点。CLI が正しい JSON を返したことではない。

## Real Scenario Verification

Passing unit tests and receiving valid CLI JSON are prerequisites, not real scenario verification. For an operational check, the user must add a browser comment, the agent must ingest it, read `comment` and `selected_text`, write the actual answer with `add-reply`, and the user must confirm in the browser that both the reply text and display are correct.

## ガード

- 設計として未確定の内容は確定事項と分けて書く。
- レビューコメント機能は必須で有効化する。
- IMPORTANT: レビューコメントに回答する時は `add-reply` で HTML コメントスレッドに書き戻す。チャットで回答内容を述べただけでは回答完了にならない。
- HTML低レベル実装をこのskillに重複実装しない。
- IMPORTANT: `comments.json` を Edit ツールや直接のファイル編集で変更してはならない。コメントの追加・返信は必ず `add-reply` CLI 経由で行う。CLI はスキーマ検証を通すため、不正なデータがファイルに書き込まれることを防ぐ。

## Guards

Separate unresolved design ideas from confirmed decisions. Keep review comments enabled. When answering comments, use `add-reply` to write back into the HTML thread; a chat-only answer is not completion. Do not duplicate low-level HTML implementation inside this skill.

IMPORTANT: Never edit `comments.json` directly with the Edit tool or any file-writing tool. All comment mutations must go through the `add-reply` CLI, which enforces schema validation and prevents malformed data from being written.

### 禁止事項 / Prohibited Actions

以下の操作は明示的に禁止する。違反するとデータ破損やレビュープロセスの破綻を引き起こす。

1. `comments.json` を Edit/Write ツールで直接変更すること。reply の追加は `add-reply` CLI のみ。
2. `check-gates` が `blocked` を返している状態で `document-model.json` を変更すること。
3. `ingest-review` の出力に `"gate": {"gate": "blocked", ...}` が含まれている状態で設計変更に着手すること。
4. `render` の stderr 警告を無視して次のステップに進むこと。

The following actions are explicitly prohibited. Violations cause data corruption or review process breakdown.

1. Editing `comments.json` directly with Edit/Write tools. Use `add-reply` CLI only.
2. Modifying `document-model.json` while `check-gates` returns `blocked`.
3. Starting design changes when `ingest-review` output contains `"gate": {"gate": "blocked", ...}`.
4. Ignoring `render` stderr warnings and proceeding to the next step.
