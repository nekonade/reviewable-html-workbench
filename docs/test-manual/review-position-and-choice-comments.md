# 位置コメント・AI選択肢コメント Human Test

## このテストで確認すること

文字を選択しなくても「ここに改行を入れたい」という位置コメントを残せることと、AIエージェントが用意した案件固有の選択肢へ回答できることを確認します。通常の文字選択コメント、画像コメント、公開用HTMLも壊れていないことを確認します。

## 作業者が判断すること

- 本文または段落間をクリックすると「この位置にコメント」と表示され、保存後の番号が意図した境界に見える。
- AIが質問を設定した文だけに、その質問と候補が表示される。
- 単一選択では1件、複数選択では1件以上を選べ、候補を選ばないまま保存できない。
- 選択肢から通常コメントへ切り替えられ、自由記述コメントも従来どおり使える。
- 公開用HTMLに質問metadata、選択肢UI、位置マーカー、レビュー欄が残らない。

## スクリプトが確認すること

`scripts/human-test/review-position-and-choice-comments-local-rehearsal.sh` は、comments/model schema、旧範囲コメント互換、位置アンカー、単一・複数選択、候補外回答の拒否、ingest/gate、公開出力、JavaScript構文、skill文書同期を検査します。確認用bundleと公開用HTMLを `docs/evidence/review-position-and-choice-comments/<timestamp>/` に作ります。クリック位置や見た目は人が確認します。

## 準備

1. フォーク版プラグイン v1.23.0 を利用します。
2. リポジトリルートで次を実行します。

```bash
scripts/human-test/review-position-and-choice-comments-local-rehearsal.sh
```

3. 最後に表示された `evidence_dir` を控え、`summary.json` の `status` が `passed` であることを確認します。
4. `summary.json` の `preview_bundle` を使い、信頼できる私設LAN上で次を実行します。返されたURLは資格情報を含みません。未承認ブラウザはアクセス申請後にHumanの明示承認を受けます。画面はHTTPです。

```bash
python3.12 -m scripts.html_review_workbench.cli preview --root <preview_bundle>
```

## 標準手順

1. 「この段落の前後をクリックして…」の段落と、上下の段落との間をクリックします。「この位置にコメント」を押し、「ここで改行してください」と保存します。本文に丸番号、レビュー欄に「挿入位置」と前後文脈が表示されることを確認します。
2. ページを再読み込みし、位置マーカーが同じ境界へ復元されることを確認します。対象文を編集して復元できない検証を行う場合は、マーカーが別位置へ誤移動せずblockの `Comment N` 表示へ退避することを確認します。
3. Tabキーで「レビュー対象」blockへ移動し、Option+Enter（Alt+Enter）を押します。位置コメント入力が開くことを確認します。Escapeで閉じ、フォーカスが元のblockへ戻ることを確認します。
4. 「一つ目の判断対象です。」だけを選択します。固有の質問とラジオボタン2件が表示されることを確認します。未選択で「回答を保存」を押し、エラー表示とフォーカス移動を確認してから1件を選び、任意の補足を書いて保存します。
5. 同じ文をもう一度選び、「通常コメント」へ切り替えます。自由記述だけでコメントを保存できることを確認します。
6. 「複数候補の判断対象です。」だけを選択します。チェックボックスを2件選び、保存後のカードに質問、全候補、選択済みの候補ID・表示名が残ることを確認します。
7. 選択肢回答のスレッドを解決し、次を実行します。`resolved_actionable` に選択したIDと表示名が含まれることを確認します。

```bash
python3.12 -m scripts.html_review_workbench.cli ingest-review --root <preview_bundle> --model tests/fixtures/review_requests_document_model.json
python3.12 -m scripts.html_review_workbench.cli check-gates --root <preview_bundle>
```

8. 公開プレビューを開き、レビュー欄、位置番号、選択肢UIが見えないことを確認します。「公開用HTMLを書き出し」でも同じことを確認します。
9. CLI公開結果も開き、本文だけが残ることを確認します。

```bash
python3.12 -m scripts.html_review_workbench.cli publish --root <preview_bundle> --output <evidence_dir>/published-manual
```

## OKの見え方

- 位置コメントは意図した境界に番号付きで残り、再読み込み後も復元されます。
- 質問対象以外の文字選択には通常コメントだけが表示されます。
- 単一・複数選択、任意補足、通常コメント切替、解決・再読み込みがすべて動作します。
- `ingest-review` と `check-gates` で選択ID・表示名を読み取れます。
- ブラウザ書き出しとCLI publishのどちらにもレビュー専用情報が残りません。

## NGのときにAIへ渡すもの

- 失敗した標準手順の番号と、選んだ文字列またはクリックした位置。
- ブラウザ名・バージョン、画面幅、問題が分かるスクリーンショットまたは短い画面収録。
- `evidence_dir` の絶対パスと、その中の `summary.json`、`stdout.log`、`stderr.log`。
- コメント保存後の問題では、プレビューURLとコメント番号。端末・セッション資格情報は記録しないでください。

## 補足: 詳細確認

- 位置offsetはブラウザのUTF-16 code unit単位で保存されます。Python側の文字数へ変換しません。
- 位置復元は前後48 code unitが完全一致する境界だけを使います。繰り返し文で候補を一意にできない場合は、誤配置せずblock単位表示へ退避します。
- 選択肢回答は、回答時点の質問・全候補・選択IDをsnapshot保存します。後で文書モデルの候補が変わっても、当時の判断をカードとreview-cycle stateで読めます。
