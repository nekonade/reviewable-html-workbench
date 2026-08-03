#!/usr/bin/env bash
set -u

project_root="$(cd "$(dirname "$0")/../.." && pwd)"
timestamp="$(date +%Y%m%d-%H%M%S)"
evidence_dir="${project_root}/docs/evidence/comment-persistence-recovery/${timestamp}"
mkdir -p "${evidence_dir}"

stdout_log="${evidence_dir}/stdout.log"
stderr_log="${evidence_dir}/stderr.log"
commands_log="${evidence_dir}/commands.log"
before_status="${evidence_dir}/before-status.txt"
after_status="${evidence_dir}/after-status.txt"
summary_json="${evidence_dir}/summary.json"
pycache_dir="${evidence_dir}/pycache"
mkdir -p "${pycache_dir}"

cd "${project_root}" || exit 2
git status --porcelain --untracked-files=all | awk '$2 !~ /^docs\/evidence\//' > "${before_status}"

python_bin=""
for candidate in "${PYTHON_BIN:-}" python3.13 python3.12 python3.11 python3; do
  [ -n "${candidate}" ] || continue
  command -v "${candidate}" >/dev/null 2>&1 || continue
  if "${candidate}" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
    python_bin="$(command -v "${candidate}")"
    break
  fi
done

if [ -z "${python_bin}" ]; then
  /usr/bin/printf '%s\n' 'Python 3.11以上が見つかりません。' > "${stderr_log}"
  /usr/bin/printf '{\n  "status": "failed",\n  "evidence_dir": "%s",\n  "steps": {"python": 1},\n  "warnings": ["Python 3.11 or newer is required"]\n}\n' \
    "${evidence_dir}" > "${summary_json}"
  /usr/bin/printf 'evidence_dir=%s\n' "${evidence_dir}"
  exit 1
fi

/usr/bin/printf '%s\n' \
  "${python_bin} -m unittest tests.test_comment_store tests.test_renderer_bundle tests.test_preview_server tests.test_add_reply tests.test_ingest_review tests.test_resolution_gate tests.test_review_comments_js tests.test_project_layout" \
  "node --check templates/review-comments.js" \
  "${python_bin} scripts/build_skill_docs.py --check" > "${commands_log}"

PYTHONPYCACHEPREFIX="${pycache_dir}" "${python_bin}" -m unittest \
  tests.test_comment_store \
  tests.test_renderer_bundle \
  tests.test_preview_server \
  tests.test_add_reply \
  tests.test_ingest_review \
  tests.test_resolution_gate \
  tests.test_review_comments_js \
  tests.test_project_layout > "${stdout_log}" 2> "${stderr_log}"
test_status=$?

node --check templates/review-comments.js >> "${stdout_log}" 2>> "${stderr_log}"
node_status=$?

PYTHONPYCACHEPREFIX="${pycache_dir}" "${python_bin}" scripts/build_skill_docs.py --check \
  >> "${stdout_log}" 2>> "${stderr_log}"
docs_status=$?

git status --porcelain --untracked-files=all | awk '$2 !~ /^docs\/evidence\//' > "${after_status}"
tree_status=0
cmp -s "${before_status}" "${after_status}" || tree_status=1

status="passed"
exit_code=0
if [ "${test_status}" -ne 0 ] || [ "${node_status}" -ne 0 ] || [ "${docs_status}" -ne 0 ] || [ "${tree_status}" -ne 0 ]; then
  status="failed"
  exit_code=1
fi

/usr/bin/printf '{\n  "status": "%s",\n  "evidence_dir": "%s",\n  "steps": {"tests": %s, "node_syntax": %s, "skill_docs": %s, "worktree_unchanged": %s},\n  "warnings": []\n}\n' \
  "${status}" \
  "${evidence_dir}" \
  "${test_status}" \
  "${node_status}" \
  "${docs_status}" \
  "${tree_status}" > "${summary_json}"

/usr/bin/printf 'evidence_dir=%s\n' "${evidence_dir}"
exit "${exit_code}"
