Use `--mode lan` only when the user explicitly asks to review from a phone or another device on the same LAN.

```bash
python3 -m scripts.html_review_workbench.cli preview \
  --root <output-dir> \
  --mode lan
```

Return the `share_urls` from the CLI JSON. Each URL contains a token only for the first request; the browser receives an authentication cookie and is redirected to a clean URL. Do not make `auto` publish to the LAN, and do not use `0.0.0.0` or a manually supplied address. Use LAN mode only on a trusted private network, never guest Wi-Fi or a network with untrusted devices, and tell the user that it is HTTP rather than HTTPS. For `bind_not_permitted` only, retry the same `preview --mode lan` command once in an approved environment outside the sandbox; do not switch to `auto`. If no LAN address is available, the error is `bind_failed`, or any individual bind fails, stop instead of exposing a partial listener set.
