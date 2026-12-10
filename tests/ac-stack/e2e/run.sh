#!/bin/bash
# SPEC E2 (clean-machine chain): one command that proves, on a machine with nothing installed,
# install -> setup -> one review -> disable -> enable -> uninstall leaves the knowledge base and
# the CLAUDE.md pointer working, plus the 11/28 migration path and the "already has CLAUDE.md and hooks" path.
#
#   tests/ac-stack/e2e/run.sh            scripted chain, no sign-in needed
#   tests/ac-stack/e2e/run.sh --live     also drives the real setup conversation with `claude -p`
#                                        (needs CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY exported by you)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
IMAGE="acstack-e2e:${CLAUDE_VERSION:-latest}"
LIVE=0
[ "${1:-}" = "--live" ] && LIVE=1
if [ "$LIVE" = 1 ] && [ -z "${CLAUDE_CODE_OAUTH_TOKEN:-}" ] && [ -z "${ANTHROPIC_API_KEY:-}" ]; then
  echo "BLOCKED: --live needs CLAUDE_CODE_OAUTH_TOKEN (from 'claude setup-token') or ANTHROPIC_API_KEY in your shell." >&2
  exit 2
fi
docker build -q --build-arg CLAUDE_VERSION="${CLAUDE_VERSION:-latest}" -t "$IMAGE" "$HERE" >/dev/null
EXTRA=()
if [ -n "${ACSTACK_PRO_REPO:-}" ]; then EXTRA+=(-v "$ACSTACK_PRO_REPO:/src-pro:ro"); fi
exec docker run --rm \
  -v "$REPO:/src:ro" ${EXTRA[@]+"${EXTRA[@]}"} \
  -e ACSTACK_E2E_LIVE="$LIVE" \
  -e CLAUDE_CODE_OAUTH_TOKEN="${CLAUDE_CODE_OAUTH_TOKEN:-}" -e ANTHROPIC_API_KEY="${ANTHROPIC_API_KEY:-}" \
  "$IMAGE" python3 "${ACSTACK_E2E_ENTRY:-/src/tests/ac-stack/e2e/chain.py}"
