#!/bin/sh
# Builds RulKey: Python (tools/rulc.py) generates Rul assembly, the Rul toolchain compiles
# it to an arm64 Mach-O and bundles + ad-hoc signs the .app.
#   ./build.sh                 # regenerate build/openkey.rls from src/*.py, then compile
#   ./build.sh --from-dist     # compile the checked-in dist/openkey.rls (no Python needed)
#   RUL=/path/to/rul ./build.sh
set -e
cd "$(dirname "$0")"
if [ -z "$RUL" ]; then
  for c in "$(command -v rul)" "$PWD/toolchain/rul/target/release/rul" "$PWD/../rul/target/release/rul"; do
    [ -n "$c" ] && [ -x "$c" ] && RUL="$c" && break
  done
fi
[ -n "$RUL" ] || { echo "rul not found: run ./toolchain/setup.sh or set RUL=" >&2; exit 1; }
VERSION="$(cat VERSION)"
mkdir -p build
if [ "$1" = "--from-dist" ]; then
  cp dist/openkey.rls build/openkey.rls
else
  python3 src/app.py build/openkey.rls
fi
"$RUL" bundle build/openkey.rls --name "RulKey" --id io.github.stinglessscript.openkey-rul \
  --icon assets/AppIcon.icns \
  --version "$VERSION" --agent -o build
echo "-> build/RulKey.app"
