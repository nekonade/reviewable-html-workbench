# コメント保存整合・復旧 Human Test

## このテストで確認すること

コメントの親IDと各スレッドIDが資料modelと一致して永続化され、保存不能時はブラウザ内だけの未同期状態が明示されることを確認します。今回の復旧入力 `/Users/iris/Downloads/comments.json` は読み込み専用で扱い、移動・上書き・削除をしません。

## 作業者が判断すること

- コメント投稿後、ステータスが「保存済み」となり、再読み込み後も同じコメントが表示される。
- 通信不能時は「コメントはこのブラウザ内にのみ保存されています。Exportして退避してください」と表示され、保存済み・レビュー完了と誤認しない。
- 未同期コメントは再読み込みでサーバーの空データに上書きされない。
- Exportを同じ資料へImportすると保存が再試行される。別資料またはID欠落のJSONは拒否される。
- コメント0件のレビューは、人の明示確認なしに完了扱いにならない。

## スクリプトが確認すること

`scripts/human-test/comment-persistence-recovery-local-rehearsal.sh` は、render時の初期ID、既存空ファイルの安全なID移行、非空不一致での停止、previewのGET/PUT/add-reply、ingestとgate、ブラウザスクリプトの未同期・Importガードを自動テストします。実ブラウザでの通信遮断・Importクリックは自動化しません。

## 準備

1. v1.22.5以降のフォーク版プラグインを利用します。
2. `document-model.json`、`renderer-manifest.json`、`index.html` を含む対象bundleを用意します。
3. 復旧確認をする場合は、`/Users/iris/Downloads/comments.json` を変更せずに残します。

## 標準手順

1. 対象modelを指定してrenderし、bundleの `annotations/comments.json` を生成・検証します。既存が0件かつ親IDだけ不一致なら親IDだけが移行されます。コメントが1件以上ある不一致は停止し、ファイルは変更されません。
2. previewを開き、コメントを1件投稿します。「保存済み」と表示されたことを確認し、ページを再読み込みして同じスレッドIDのコメントが残ることを確認します。
3. 開いたページの通信を一時的に遮断してコメントを追加します。未同期メッセージが表示され、解決状態への変更ができないことを確認します。Exportで退避します。
4. 通信を復旧し、同じページのImportで手順3のExportを選びます。「保存済み」となった後に再読み込みし、コメントが残ることを確認します。
5. IDが違う、または `document_id` が無いJSONをImportし、拒否メッセージが表示され、現在のコメントが変わらないことを確認します。
6. modelを指定して `ingest-review` を実行します。不一致では明確に失敗し、state・modelを変更しないことを確認します。コメント0件なら `review_not_verified` と `gate: blocked` を確認します。人が空レビュー完了を判断した場合だけ `--confirm-empty-review` を実行します。
7. 今回の7件を復旧する場合は、空の不一致bundleを手順1で移行後、同じレビュー画面で `/Users/iris/Downloads/comments.json` をImportします。再読み込み後に7件を確認し、`ingest-review --model <document-model.json>` を実行します。

## OKの見え方

- 保存済みコメントはbundleファイルと再読み込み後の画面で同じIDになっています。
- 通信失敗は成功表示にならず、Exportの案内が常に見えます。
- ID不一致は空コメントとして処理されず、安全に停止します。
- 0件のレビューは明示確認なしにgate openになりません。

## NGのときにAIへ渡すもの

- 失敗した手順番号、画面のスクリーンショット、ブラウザ名とバージョン。
- preview / ingest-review のJSON出力（LAN URLのtokenは伏せる）。
- ExportしたJSONの `document_id` とコメント数だけ。内容そのものは貼らないでください。
- rehearsalが出力したevidenceディレクトリの絶対パス。

## 補足

- 非空のID不一致は自動移行しません。元のコメントの取り違えを防ぐためです。
- 空のコメントファイルだけは、親IDを正しいmodel IDへ移行できます。
- `annotations/comments.json` をエディタで直接変更して復旧してはいけません。
