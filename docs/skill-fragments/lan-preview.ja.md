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
