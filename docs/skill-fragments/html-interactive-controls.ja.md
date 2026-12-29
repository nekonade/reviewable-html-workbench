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
