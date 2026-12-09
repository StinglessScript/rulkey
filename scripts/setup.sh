#!/bin/sh
# Fetches the build tools (github.com/StinglessScript/rulc, version in TOOLCHAIN) into
# .toolchain/rulc and builds the Rul compiler there. Run once before make build.
#   RULC_DIR=../rulc make build     # use a local rulc checkout instead
set -e
cd "$(dirname "$0")/.."
REPO="${RULC_REPO:-https://github.com/StinglessScript/rulc.git}"
TAG="$(cat TOOLCHAIN)"
DIR=.toolchain/rulc
if [ ! -d "$DIR/.git" ]; then
  mkdir -p "$DIR"
  git -C "$DIR" init --quiet
  git -C "$DIR" remote add origin "$REPO"
fi
git -C "$DIR" fetch --quiet --depth 1 origin "refs/tags/$TAG:refs/tags/$TAG"
git -C "$DIR" checkout --quiet --force "$TAG"
"$DIR/setup.sh"
