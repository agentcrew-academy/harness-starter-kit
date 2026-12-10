#!/bin/bash
# Runs the ac-stack test layers and prints one summary line per layer.
#   tests/ac-stack/run_all.sh              # layers 1-2 (seconds, no model calls)
#   tests/ac-stack/run_all.sh all          # all four layers (layer 3 calls the model, layer 4 needs Docker)
#   tests/ac-stack/run_all.sh unit|validate|eval|e2e
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
WHAT="${1:-fast}"
FAILED=0
layer() { # name, command...
  local name="$1"; shift
  echo "===== $name"
  if "$@"; then echo "LAYER $name: PASS"; else echo "LAYER $name: FAIL"; FAILED=1; fi
}
case "$WHAT" in fast|all|unit)
  layer "1 unit" python3 -m unittest discover -s "$HERE/unit" -t "$HERE" -p 'test_*.py' ;; esac
case "$WHAT" in fast|all|validate)
  layer "2 validate" python3 -m unittest discover -s "$HERE" -t "$HERE" -p 'test_plugin_*.py' ;; esac
case "$WHAT" in all|eval)
  layer "3 eval" python3 "$HERE/evals/run_evals.py" ;; esac
case "$WHAT" in all|e2e)
  layer "4 e2e" "$HERE/e2e/run.sh" ;; esac
exit $FAILED
