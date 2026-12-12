#!/usr/bin/env bash
# Usage: failure-windows.sh <k6.log> [after-iso-time]
# Reads the "FAIL" lines the load test prints and reports when failures started and stopped.
# Optional second argument: only count failures after that UTC time (e.g. 2026-12-12T10:15:00Z).
set -euo pipefail
LOG=${1:?k6 log file}
AFTER=${2:-}
mapfile -t T < <(grep -o '[0-9]\{4\}-[0-9-]\{5\}T[0-9:.]*Z FAIL' "$LOG" | awk '{print $1}' | sort)
[ -n "$AFTER" ] && mapfile -t T < <(printf '%s\n' "${T[@]}" | awk -v a="$AFTER" '$1 >= a')
if [ "${#T[@]}" -eq 0 ] || [ -z "${T[0]}" ]; then echo "no failed requests recorded"; exit 0; fi
FIRST=${T[0]}; LAST=${T[-1]}
SECS=$(( $(date -ud "$LAST" +%s) - $(date -ud "$FIRST" +%s) ))
echo "failed requests : ${#T[@]}"
echo "first failure   : $FIRST"
echo "last failure    : $LAST"
echo "error window    : ${SECS}s"
