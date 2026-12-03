#!/usr/bin/env bash
# MVP2-B-R1/R2: one bounded real planning run against a FREE OpenRouter model.
#
# The API key is read ONLY from the environment (OPENROUTER_API_KEY); it is never written
# to a file, log or artifact. The run stops at VALIDATED_NOT_APPROVED: it never approves,
# never creates a receipt and never renders. Evidence is copied to $VF_R1_EVIDENCE_DIR.
#
# Example (key stays out of the command text):
#   set -a; . ~/.config/video-factory/openrouter.env; set +a; scripts/mvp2b-real-demo.sh
set -uo pipefail
cd "$(dirname "$0")/.."

: "${OPENROUTER_API_KEY:?set OPENROUTER_API_KEY in the environment (never in a file inside the repo)}"
MODEL="${VF_R1_MODEL:-google/gemma-4-31b-it:free}"
BRIEFING="${VF_R1_BRIEFING:-docs/mvp2b/demo/briefing.md}"
EVIDENCE_DIR="${VF_R1_EVIDENCE_DIR:-docs/mvp2b/r2/real-run}"
case "$EVIDENCE_DIR$MODEL$BRIEFING" in
  *[!A-Za-z0-9_./:@-]*) echo "unsafe characters in VF_R1_* settings" >&2; exit 2 ;;
esac
VF=.venv/bin/video-factory
COMMON=(--base-url https://openrouter.ai/api/v1 --allow-remote --api-key-env OPENROUTER_API_KEY --model "$MODEL")

# Captured evidence is never touched: the target must be new or empty and outside preserved trees.
resolved="$(realpath -m -- "$EVIDENCE_DIR")"
for preserved in docs/mvp2b/r1 docs/mvp2b/r2/evidence; do
  case "$resolved/" in
    "$(realpath -m -- "$preserved")/"*) echo "refusing to write inside preserved evidence: $preserved" >&2; exit 2 ;;
  esac
done
if [ -e "$resolved" ] && { [ ! -d "$resolved" ] || [ -n "$(ls -A -- "$resolved")" ]; }; then
  echo "evidence already exists in $EVIDENCE_DIR; refusing to overwrite it" >&2
  exit 2
fi
mkdir -p "$EVIDENCE_DIR"
started="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

$VF check-planner "${COMMON[@]}" > "$EVIDENCE_DIR/preflight.json" 2> "$EVIDENCE_DIR/preflight.err" \
  || { cat "$EVIDENCE_DIR/preflight.json" "$EVIDENCE_DIR/preflight.err"; exit 1; }

$VF plan-mvp2b --briefing "$BRIEFING" --provider openai-compatible "${COMMON[@]}" \
  --max-output-tokens 32768 --temperature 0.4 --timeout 300 --max-corrections 2 --response-format auto --force \
  > "$EVIDENCE_DIR/result.json" 2> "$EVIDENCE_DIR/error.txt"
status=$?

# Success prints "manifest": "<abs path>"; failure prints "diagnostics: build/mvp2b/<16 hex>/manifest.json".
manifest="$(grep -ohE 'diagnostics: build/mvp2b/[0-9a-f]{16}/manifest\.json' "$EVIDENCE_DIR/error.txt" | head -n 1 | sed 's/^diagnostics: //')"
if [ -z "$manifest" ]; then
  manifest="$(grep -oE '"manifest": "[^"]*/build/mvp2b/[0-9a-f]{16}/manifest\.json"' "$EVIDENCE_DIR/result.json" | head -n 1 | sed -E 's#.*/(build/mvp2b/[0-9a-f]{16}/manifest\.json)"#\1#')"
fi
if [ -n "$manifest" ] && [ -f "$manifest" ]; then
  cp -r "$(dirname "$manifest")" "$EVIDENCE_DIR/run"
fi

if [ "$status" -eq 0 ] && [ -f "$EVIDENCE_DIR/run/plan.validated.json" ]; then
  $VF validate-mvp2b --plan "$EVIDENCE_DIR/run/plan.validated.json" > "$EVIDENCE_DIR/validate.json"
  $VF prepare-mvp2a --plan "$EVIDENCE_DIR/run/plan.validated.json" > "$EVIDENCE_DIR/prepare.json"
fi

( cd "$EVIDENCE_DIR" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS )
printf '{"started_utc": "%s", "exit_status": %s}\n' "$started" "$status"
exit "$status"
