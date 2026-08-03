# スマホ向けLANプレビュー Human Test

## このテストで確認すること

同じ信頼できる私設LANに接続したスマホからレビュー画面を開き、コメントと状態が作業PCと共有されることを確認します。

## 作業者が判断すること

- 使用中のWi-Fi／有線LANが自宅・作業場など信頼できるネットワークである。
- スマホのアドレスバーから初回URLのtokenが消える。
- レビュー画面、コメント保存、PC側への通知が正常に見える。

## スクリプトが確認すること

`scripts/human-test/lan-preview-smartphone-local-rehearsal.sh` はLAN検出、複数bind、認証、manifest非露出、symlink遮断、schema互換の自動テストを実行します。スマホ実機の画面確認は自動化しません。

## 準備

1. 作業PCとスマホを同じ信頼できる私設LANへ接続します。ゲストWi-Fiでは実施しません。
2. レビュー対象bundleに `index.html` と `renderer-manifest.json` があることを確認します。
3. 作業PCのファイアウォール確認が表示された場合は、Pythonの受信を私設ネットワークだけ許可します。

## 標準手順

1. agentへ「このレビュー画面を同じLANのスマホから開けるようにして」と依頼します。
2. agentが `preview` の `--mode` を省略して実行し、共有設定 `preview-settings.json` の既定 `lan` で返した `share_urls` のうちスマホから到達できるURLを開きます。
3. 初回表示後、アドレスバーに `rhw_access_token` が残っていないことを確認します。
4. スマホでコメントを1件保存し、作業PC側のレビュー画面とagentの `watch-comments` に反映されることを確認します。
5. 作業PC側で更新通知を送り、スマホ側に通知が表示されることを確認します。
6. 返却された `stop_command` でpreviewを停止します。

## OKの見え方

- URLは `192.168.x.x`、`10.x.x.x`、または `172.16.x.x`〜`172.31.x.x` のいずれかで、`192.168.13.0` や `0.0.0.0` ではありません。
- 初回アクセスは自動的にtokenなしURLへ移動し、再読み込みしても表示できます。
- コメントと操作状態が両端末で共有されます。
- 停止後はURLへ接続できません。

## NGのときにAIへ渡すもの

- agentが返したエラーコード。ただしtoken付きURLそのものは貼らず、IP・port・token部分を伏せます。
- スマホのOS／ブラウザ名、作業PCとスマホが同じSSIDかどうか。
- `scripts/human-test/lan-preview-smartphone-local-rehearsal.sh` が返したevidenceディレクトリのパス。
- 「接続不能」「tokenが消えない」「コメントが共有されない」のどこで失敗したか。

## 補足: 詳細確認

- LAN modeはHTTPで、TLS暗号化はありません。信頼できないネットワークではTailscale modeを使用します。
- `auto` modeは従来どおりTailscale優先・localhost fallbackで、暗黙にLAN公開しません。
- 通常の `preview` だけは `--mode local|auto|tailscale|lan|off` で共有設定を明示上書きできます。`plan-preview` は `off` を受理しないため、不要な場合は実行しません。
- 一部のLAN IPだけbindできない場合も部分公開せず、session全体が安全に停止します。
