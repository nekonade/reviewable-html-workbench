スマホなど同一LAN上の別端末からの閲覧をユーザーが明示した場合だけ、`--mode lan` を使う。

```bash
python3 -m scripts.html_review_workbench.cli preview \
  --root <output-dir> \
  --mode lan
```

返却JSONの `share_urls` をユーザーへ渡す。各URLは初回だけtoken付きで、ブラウザは認証cookie設定後にtokenなしURLへ移動する。`auto` をLAN公開へ変更せず、`0.0.0.0` や任意の手入力IPを使わない。信頼できる私設LAN専用であり、ゲストWi-Fiや不特定端末が参加するネットワークでは起動しない。HTTPでありHTTPSではないことを伝える。`bind_not_permitted` の場合だけ、同じ `preview --mode lan` コマンドを承認済みのsandbox外実行として1回再試行する。`auto` へ切り替えない。LAN IPが無い、`bind_failed`、またはいずれかの個別bindに失敗した場合は部分公開せず停止する。
