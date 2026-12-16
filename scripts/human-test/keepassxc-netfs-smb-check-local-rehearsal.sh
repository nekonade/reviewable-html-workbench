#!/usr/bin/env bash
# ローカルのソースだけを確認する。外部通信や資格情報の取得は行わない。
set -eu
cd "$(dirname "$0")/../.."
test -s docs/test-manual/keepassxc-netfs-smb-check.md
if git grep -qi -w ocr -- scripts/html_review_workbench; then
  echo 'OCR関連の記述あり。画面と利用条件は別途確認してください。'
else
  rc=$?
  [ "$rc" -eq 1 ] || exit "$rc"
  echo '対象外候補。プレビュー実装にOCRの記述がありません。'
fi
