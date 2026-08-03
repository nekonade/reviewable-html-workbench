plugin rootの `preview-settings.json` で `default_preview_mode` は `lan` に設定されている。標準のpreviewでは `--mode` を省略し、共有設定を使う。

```bash
python3 -m scripts.html_review_workbench.cli preview \
  --root <output-dir>
```

返却JSONの `share_urls` をユーザーへ渡す。各URLは初回だけtoken付きで、ブラウザは認証cookie設定後にtokenなしURLへ移動する。明示的な `--mode local|auto|tailscale|lan|off` は共有設定より優先する。`0.0.0.0` や任意の手入力IPを使わない。信頼できる私設LAN専用であり、ゲストWi-Fiや不特定端末が参加するネットワークでは起動しない。HTTPでありHTTPSではないことを伝える。`bind_not_permitted` の場合だけ、同じモード省略コマンドを承認済みのsandbox外実行として1回再試行する。LAN IPが無い、`bind_failed`、またはいずれかの個別bindに失敗した場合は部分公開せず停止する。設定ファイルが欠落・破損・不正な場合は `preview_config_invalid` で停止し、別モードへ暗黙fallbackしない。
