#!/bin/sh
# src/rulkey.rls -> build/RulKey.app
set -e
cd "$(dirname "$0")/.."
. scripts/env.sh
"$RUL" bundle src/rulkey.rls --name RulKey --id io.github.stinglessscript.rulkey \
  --version "$(cat VERSION)" --icon assets/AppIcon.icns --agent -o build
echo "-> build/RulKey.app"
