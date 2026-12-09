#!/bin/sh
# Engine tests: builds the stdin harness and checks keystroke -> text cases.
set -e
cd "$(dirname "$0")/.."
. scripts/env.sh
mkdir -p build/test
cp tests/engine_test.rls build/test/
(cd build/test && "$RUL" build engine_test.rls >/dev/null)
fail=0
while IFS='|' read -r input expect; do
  [ -z "$input" ] && continue
  got=$(printf '%s' "$input" | build/test/build/engine_test)
  if [ "$got" = "$expect" ]; then echo "ok   $input -> $got"; else echo "FAIL $input -> $got (want $expect)"; fail=1; fi
done < tests/cases.txt
exit $fail
