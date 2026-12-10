#!/bin/sh
# Every test, under the venv (install.sh). The page test needs Chrome or
# Chromium: set CHROME= if it is not found. Each test prints ok/FAIL lines.
cd "$(dirname "$0")/.."
PY="${PY:-.venv/bin/python}"
[ -n "${CHROME:-}" ] || for c in "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" "$(command -v chromium || true)" "$(command -v google-chrome || true)"; do
  [ -n "$c" ] && [ -x "$c" ] && CHROME="$c" && break
done
export CHROME
fail=0
"$PY" tools/vendor.py check || fail=1
for t in tests/*_test.py; do
  if "$PY" "$t" >/tmp/mesh-station-test.log 2>&1; then echo "PASS  $t"; else echo "FAIL  $t"; tail -20 /tmp/mesh-station-test.log; fail=1; fi
done
exit $fail
