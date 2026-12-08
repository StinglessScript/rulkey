#!/bin/sh
# Fetches the pinned upstream Rul compiler, applies the macOS backend patch used by OpenKey-Rul
# (Mach-O writer, aarch64-macos target, `rul bundle`, C callbacks), and builds it.
#   ./toolchain/setup.sh   ->  toolchain/rul/target/release/rul
set -e
cd "$(dirname "$0")"
RUL_REPO="${RUL_REPO:-https://github.com/rul-lang/rul.git}"
RUL_COMMIT="$(cat RUL_COMMIT)"
# rul/ may already hold a cached cargo target dir (CI), so init in place instead of cloning
if [ ! -d rul/.git ]; then
  mkdir -p rul
  git -C rul init --quiet
  git -C rul remote add origin "$RUL_REPO"
fi
cd rul
git fetch --quiet --depth 1 origin "$RUL_COMMIT" 2>/dev/null || git fetch --quiet origin
git checkout --quiet --force "$RUL_COMMIT"
git clean --quiet -fd
git apply ../rul-macos.patch
cargo build --release --bin rul
echo "-> toolchain/rul/target/release/rul"
