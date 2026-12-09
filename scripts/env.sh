# Sourced by build.sh / test.sh: locates the rul compiler (with the macOS backend from rulc).
RULC_DIR="${RULC_DIR:-$PWD/.toolchain/rulc}"
RUL="${RUL:-$RULC_DIR/rul/target/release/rul}"
[ -x "$RUL" ] || { echo "rul compiler not found: run make setup (or set RUL)" >&2; exit 1; }
