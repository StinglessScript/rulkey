# Sourced by build.sh / test.sh: locates rulc (the .rul compiler) and rul (the .rls compiler).
RULC_DIR="${RULC_DIR:-$PWD/.toolchain/rulc}"
[ -f "$RULC_DIR/lang.py" ] || { echo "build tools not found: run make setup (or set RULC_DIR)" >&2; exit 1; }
RUL="${RUL:-$RULC_DIR/rul/target/release/rul}"
[ -x "$RUL" ] || { echo "rul compiler not built: run make setup (or set RUL)" >&2; exit 1; }
RULC="$RULC_DIR/rulc"
export RULC_DIR
