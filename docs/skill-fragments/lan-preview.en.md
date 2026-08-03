The plugin-root `preview-settings.json` sets `default_preview_mode` to `lan`. Omit `--mode` for the standard preview so the shared setting is used.

```bash
python3 -m scripts.html_review_workbench.cli preview \
  --root <output-dir>
```

Return the `share_urls` from the CLI JSON. Each URL contains a token only for the first request; the browser receives an authentication cookie and is redirected to a clean URL. Explicit `--mode local|auto|tailscale|lan|off` values override the shared setting. Do not use `0.0.0.0` or a manually supplied address. Use LAN mode only on a trusted private network, never guest Wi-Fi or a network with untrusted devices, and tell the user that it is HTTP rather than HTTPS. For `bind_not_permitted` only, retry the same mode-omitted preview command once in an approved environment outside the sandbox. If no LAN address is available, the error is `bind_failed`, or any individual bind fails, stop instead of exposing a partial listener set. Missing, malformed, or invalid settings must stop with `preview_config_invalid` and must not silently fall back to another mode.
