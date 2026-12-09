#!/bin/sh
# src/*.py -> build/rulkey.rls (Rul) -> build/RulKey.app
set -e
cd "$(dirname "$0")/.."
. scripts/env.sh
mkdir -p build
python3 src/app.py build/rulkey.rls
"$RUL" bundle build/rulkey.rls --name RulKey --id io.github.stinglessscript.rulkey \
  --version "$(cat VERSION)" --icon assets/AppIcon.icns --agent -o build
echo "-> build/RulKey.app"
