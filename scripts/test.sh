#!/bin/sh
# Engine tests: compiles the stdin harness and checks keystroke -> text cases.
set -e
cd "$(dirname "$0")/.."
. scripts/env.sh
mkdir -p build
"$RULC" src/engine_test.rul -o build/engine_test.rls
(cd build && "$RUL" build engine_test.rls >/dev/null)
fail=0
while IFS='|' read -r input expect; do
  [ -z "$input" ] && continue
  got=$(printf '%s' "$input" | build/build/engine_test)
  if [ "$got" = "$expect" ]; then echo "ok   $input -> $got"; else echo "FAIL $input -> $got (want $expect)"; fail=1; fi
done < tests/cases.txt
exit $fail
