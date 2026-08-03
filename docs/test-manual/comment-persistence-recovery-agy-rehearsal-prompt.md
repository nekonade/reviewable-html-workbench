# コメント保存整合・復旧リハーサル依頼

フォーク版Reviewable HTML Workbenchのリポジトリルートで、次のHuman Testリハーサルを実行してください。

```bash
scripts/human-test/comment-persistence-recovery-local-rehearsal.sh
```

成功時は、出力された `evidence_dir`、`summary.json` の内容、テスト件数を報告してください。失敗時は修正せず、失敗コマンド、`stdout.log`、`stderr.log`、`summary.json` の絶対パスを報告してください。`/Users/iris/Downloads/comments.json` は読み込みも変更もしないでください。
