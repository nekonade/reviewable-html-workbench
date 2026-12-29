# スマホ向けLANプレビュー Human Test

## このテストで確認すること

同じ信頼できる私設LANに接続したスマホからレビュー画面を開き、コメントと状態が作業PCと共有されることを確認します。

## 作業者が判断すること

- 使用中のWi-Fi／有線LANが自宅・作業場など信頼できるネットワークである。
- 未承認端末には「アクセスを申請」だけが表示され、作業者が明示承認するまでレビュー本文を開けない。
- 承認済みの同一ブラウザは90日間、新しいLANプレビューにも申請なしでアクセスできる。
- レビュー画面とコメント保存が正常に見える。LANではagentのHTTP通知経路を使わず、preview serverのブラウザ側ファイル監視でPC側へ反映される。

## スクリプトが確認すること

`scripts/human-test/lan-preview-smartphone-local-rehearsal.sh` はLAN検出、端末承認台帳、申請・承認・取消、資格情報非露出、manifest、symlink遮断、schema互換の自動テストを実行します。スマホ実機の画面確認は自動化しません。

## 準備

1. 作業PCとスマホを同じ信頼できる私設LANへ接続します。ゲストWi-Fiでは実施しません。
2. レビュー対象bundleに `index.html` と `renderer-manifest.json` があることを確認します。
3. 作業PCのファイアウォール確認が表示された場合は、Pythonの受信を私設ネットワークだけ許可します。

## 標準手順

1. agentへ「このレビュー画面を同じLANのスマホから開けるようにして」と依頼します。
2. agentが `preview` の `--mode` を省略して実行し、共有設定 `preview-settings.json` の既定 `lan` で返したtokenなしの `share_urls` のうちスマホから到達できるURLを開きます。
3. スマホに「アクセス権なし」と「アクセスを申請」ボタンだけが表示されることを確認し、ボタンを押します。資格情報は画面・URL・クリップボードに表示されません。
4. agentに保留申請の一覧表示を依頼します。作業者が番号を選んで明示承認した場合だけ、agentが `access-requests approve --request-id ... --requested-at ... --user-approved` を実行します。AIは独断で許可・拒否しません。
5. スマホが自動再読み込みされ、レビュー本文を開けることを確認します。スマホでコメントを1件保存し、作業PC側のレビュー画面に反映されることを確認します。
6. 新しいLANプレビューを起動し、同じブラウザが申請画面を経ずに開けることを確認します。
7. 必要に応じて作業者が `trusted-devices revoke --request-id ... --user-approved` を明示実行し、同じブラウザの並走中を含む全preview sessionが直ちに申請画面へ戻ることを確認します。
8. 返却された `stop_command` でpreviewを停止します。

## OKの見え方

- URLは `192.168.x.x`、`10.x.x.x`、または `172.16.x.x`〜`172.31.x.x` のいずれかで、`192.168.13.0` や `0.0.0.0` ではありません。
- 初回URL、HTTPレスポンス、ログ、SQLiteに端末・セッション資格情報の本文は含まれません。
- 承認済みの同一ブラウザは90日間、新しいプレビューでセッションCookieを自動登録して表示できます。Cookie削除・別ブラウザ・90日経過後は再申請になります。
- コメントと操作状態が両端末で共有されます。
- LANの `watch-comments` / `notify-update` はagentからLAN HTTPへ接続せず、comments/indexのローカルファイル監視・revision判定だけを行います。ブラウザ由来の変更はpreview server既存のファイル監視で画面へ反映されます。agentのLAN HTTP通知を期待しないでください。
- 状態変更のブラウザ通信は`application/json`とsame-originのOrigin/Fetch Metadataを使います。cross-origin、simple content type、Origin欠落は拒否されます。local/Tailscaleのagent CLI通知は既存互換のためOriginなしを許可しますが、LANではHTTP通知を行いません。
- 停止後はURLへ接続できません。

## NGのときにAIへ渡すもの

- agentが返したエラーコード。URLは資格情報を含まないためIP・portだけを添えます。
- スマホのOS／ブラウザ名、作業PCとスマホが同じSSIDかどうか。
- `scripts/human-test/lan-preview-smartphone-local-rehearsal.sh` が返したevidenceディレクトリのパス。
- 「接続不能」「申請が一覧に出ない」「承認後も開けない」「コメントが共有されない」のどこで失敗したか。

## 補足: 詳細確認

- LAN modeはHTTPで、TLS暗号化はありません。信頼できないネットワークではTailscale modeを使用します。
- 初回アクセス申請時だけdevice/sessionのraw値をBrowser→serverの`application/json` request bodyへ送信し、その後の認証時はCookie request headerだけで送信します。raw値はURL・HTTP response body/header・stdout・log・evidence・SQLiteへ出ません。ブラウザ生成のためCookieは`HttpOnly`ではありません。HTTPは盗聴・改ざん・replayに耐えないため、必要ならmTLSまたはTailscale ACLへ移行します。
- `auto` modeは従来どおりTailscale優先・localhost fallbackで、暗黙にLAN公開しません。
- 通常の `preview` だけは `--mode local|auto|tailscale|lan|off` で共有設定を明示上書きできます。`plan-preview` は `off` を受理しないため、不要な場合は実行しません。
- 一部のLAN IPだけbindできない場合も部分公開せず、session全体が安全に停止します。
