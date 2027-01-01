#!/usr/bin/env bash
# Vercel Ignored Build Step.
# Exit 0 → skip this build (commit is behind main).
# Exit 1 → continue building.
set -u

REPO="puruemae1-cloud/briq"
HEAD="${VERCEL_GIT_COMMIT_SHA:-}"
if [ -z "$HEAD" ] && command -v git >/dev/null 2>&1; then
  HEAD="$(git rev-parse HEAD 2>/dev/null || true)"
fi
if [ -z "$HEAD" ]; then
  echo "vercel-skip-stale: no commit SHA — building"
  exit 1
fi

# Catalogue-sync bot commits are batched: catalog-deploy.yml pushes one deploy
# commit after the whole sync batch, so each sync must not build on its own.
MSG="${VERCEL_GIT_COMMIT_MESSAGE:-}"
if [ -z "$MSG" ] && command -v git >/dev/null 2>&1; then
  MSG="$(git log -1 --pretty=%s 2>/dev/null || true)"
fi
MSG="$(printf '%s\n' "$MSG" | head -n 1)"
case "$MSG" in
  *"[catalog-sync]"*)
    echo "vercel-skip-stale: catalogue-sync commit — skipping (batched deploy)"
    exit 0
    ;;
esac

# GitHub compare payloads for large merges exceed ARG_MAX if passed on argv
# ("Argument list too long" on the #25 deploy). Keep the body on disk.
json_file="$(mktemp)"
trap 'rm -f "$json_file"' EXIT
if ! curl -fsS -H "Accept: application/vnd.github+json" -H "User-Agent: briq-vercel-skip-stale" \
  "https://api.github.com/repos/${REPO}/compare/${HEAD}...main" -o "$json_file"; then
  echo "vercel-skip-stale: compare API failed — building"
  exit 1
fi
if [ ! -s "$json_file" ]; then
  echo "vercel-skip-stale: compare API failed — building"
  exit 1
fi

python3 - "$json_file" "$HEAD" <<'PY'
import json, sys
raw_path, head = sys.argv[1], sys.argv[2]
raw = open(raw_path, encoding="utf-8").read()
try:
    data = json.loads(raw)
except json.JSONDecodeError:
    print("vercel-skip-stale: bad JSON — building")
    sys.exit(1)
if data.get("message"):
    print("vercel-skip-stale: API", data.get("message"), "— building")
    sys.exit(1)
status = data.get("status")
ahead = int(data.get("ahead_by") or 0)
behind = int(data.get("behind_by") or 0)
print(f"vercel-skip-stale: {head[:12]} vs main status={status} ahead_by={ahead} behind_by={behind}")
# compare HEAD...main: main is `head` of the compare. If main moved on, this commit is behind.
if status == "identical":
    sys.exit(1)
if ahead > 0 and behind == 0:
    print("Skipping stale Vercel build — a newer main commit already exists.")
    sys.exit(0)
sys.exit(1)
PY
