#!/bin/sh
# Engine regression tests: compiles the stdin harness and checks keystroke -> text cases.
set -e
cd "$(dirname "$0")"
if [ -z "$RUL" ]; then
  for c in "$(command -v rul)" "$PWD/toolchain/rul/target/release/rul" "$PWD/../rul/target/release/rul"; do
    [ -n "$c" ] && [ -x "$c" ] && RUL="$c" && break
  done
fi
[ -n "$RUL" ] || { echo "rul not found: run ./toolchain/setup.sh or set RUL=" >&2; exit 1; }
mkdir -p build
python3 src/engine_test.py build/engine_test.rls >/dev/null
(cd build && "$RUL" build engine_test.rls >/dev/null)
fail=0
while IFS='|' read -r input expect; do
  [ -z "$input" ] && continue
  got=$(printf '%s' "$input" | build/build/engine_test)
  if [ "$got" = "$expect" ]; then echo "ok   $input -> $got"; else echo "FAIL $input -> $got (want $expect)"; fail=1; fi
done < tests/cases.txt
exit $fail
