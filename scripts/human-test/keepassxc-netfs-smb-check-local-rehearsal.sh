#!/usr/bin/env bash
set -eu
[[ $# == 0 ]] || exit 2
cd "$(dirname "$0")/../.."
: "${SMB_CHECK_RUNNER:?承認済みの共通実行スクリプトを指定してください}"
[[ "$SMB_CHECK_RUNNER" = /* && -f "$SMB_CHECK_RUNNER" && ! -L "$SMB_CHECK_RUNNER" ]] || exit 2
exec python3 -I -B "$SMB_CHECK_RUNNER" "reviewable-html-workbench"
