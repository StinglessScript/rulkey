#!/bin/sh
# src/app.rul -> build/rulkey.rls (rulc) -> build/RulKey.app (rul)
set -e
cd "$(dirname "$0")/.."
. scripts/env.sh
mkdir -p build
"$RULC" src/app.rul -o build/rulkey.rls -D VERSION="$(cat VERSION)"
"$RUL" bundle build/rulkey.rls --name RulKey --id io.github.stinglessscript.rulkey \
  --version "$(cat VERSION)" --icon assets/AppIcon.icns --agent -o build
echo "-> build/RulKey.app"
