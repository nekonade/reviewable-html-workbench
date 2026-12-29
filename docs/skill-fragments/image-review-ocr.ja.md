## 画像書き込みレビューとOCR

HTML内の登録済み画像（`assets/images/` 配下）を右クリックすると「コピー&レビュー」が表示される。クリックするとサーバー側（配信Mac）で画像を `annotations/image-reviews/<review-id>.<ext>` へ複製し、検証済み `preview-settings.json` の `image_editor_app` で開く。「画像を開く」も同じコピーと起動条件を使う。`--disable-image-editor-launch` 指定時、または非loopback待受・LAN sessionの共有経路で `allow_shared_viewer_execution=false` の場合は、コピーを保持して起動抑止の理由を表示する。設定不正はコピー前に拒否する。アプリ不在・起動失敗・タイムアウトでもコピーと下書きを保持して警告を表示し、再試行できる。元画像は変更されない。自動テストは起動処理をモック化するか明示的に抑止する。

画像レビューは下書き（draft）として保存され、サムネイル・相対パス・本文編集欄・「画像を開く」「OCR」「保存」ボタンが表示される。保存されるまでレビュー取り込み（`ingest-review`）と解決ゲート（`check-gates`）の対象外になる。レビュー欄の一覧から、画像ファイル・テキストコメントを再編集できる。

OCRは保存済みの画像レビューコピーを Gemini Interactions API へ送信し、画像内の文字を原文・改行優先で返す。結果は本文編集欄へ代入し、既存本文がある場合だけ上書き確認を表示する。失敗時は本文を変えずにエラーを表示する。APIキーは Secret Broker 経由で一時注入され、承認・hash検証に失敗した場合は OCR を fail-closed で拒否する。キー・画像内容がログや返却値に出ないようにする。

`publish` は画像レビュー記録をサムネイル（data URI）・相対パス・本文付きで公開HTMLへ内包し、単体HTMLでもレビュー記録を読めるようにする。
