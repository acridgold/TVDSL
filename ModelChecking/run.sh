#!/usr/bin/env bash
set -euo pipefail
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
SPIN=${SPIN:-spin}
CC=${CC:-cc}
LOGS="$ROOT/logs"
mkdir -p "$LOGS"
cd "$ROOT"

run_correct() {
    local property=$1
    rm -f "$ROOT/pan.c" "$ROOT/pan" "$ROOT/pan.h" "$ROOT/pan.m" "$ROOT/pan.b" "$ROOT/pan.t" "$ROOT/pan.p" "$ROOT/pan.trail" "$ROOT"/*.trail
    "$SPIN" -a "$ROOT/peterson.pml"
    "$CC" -O2 -o "$ROOT/pan" "$ROOT/pan.c"
    "$ROOT/pan" -a -f -N "$property" >"$LOGS/correct_${property}.log" 2>&1
}

run_broken() {
    rm -f "$ROOT/pan.c" "$ROOT/pan" "$ROOT/pan.h" "$ROOT/pan.m" "$ROOT/pan.b" "$ROOT/pan.t" "$ROOT/pan.p" "$ROOT/pan.trail" "$ROOT"/*.trail
    "$SPIN" -a "$ROOT/peterson_broken.pml"
    "$CC" -O2 -o "$ROOT/pan" "$ROOT/pan.c"
    set +e
    "$ROOT/pan" -a -N mutex >"$LOGS/broken_mutex.log" 2>&1
    local status=$?
    set -e
    "$SPIN" -t -p -g -l "$ROOT/peterson_broken.pml" >"$LOGS/broken_mutex_trail.log" 2>&1 || true
    printf '%s\n' "$status" >"$LOGS/broken_mutex.exit"
}

case "${1:-all}" in
    correct) for p in mutex intent0 turn0 starvation0 progress; do run_correct "$p"; done ;;
    broken) run_broken ;;
    all) for p in mutex intent0 turn0 starvation0 progress; do run_correct "$p"; done; run_broken ;;
    *) echo "usage: $0 [all|correct|broken]" >&2; exit 2 ;;
esac
echo "Verification logs are in $LOGS"
