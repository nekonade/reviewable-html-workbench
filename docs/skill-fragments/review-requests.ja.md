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
