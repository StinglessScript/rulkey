"""Builds build/engine_test.rls: a CLI that feeds stdin keystrokes through the engine.

Input bytes: letters (upper case = Shift), '<' = Backspace, anything else ends the word.
A leading '!' selects VNI (digits become marks); otherwise Telex.  The program simulates the
screen exactly as the macOS app would edit it (pass-through vs. backspaces + new text) and
prints the final screen as UTF-8.
"""
import os
import sys

sys.path.insert(0, os.environ.get("RULC_DIR", os.path.join(os.path.dirname(__file__), "..", ".toolchain", "rulc")))
from rulc import Program  # noqa: E402
from engine import build_engine, S_METHOD, S_MODERN, S_BS, S_OUTLEN, S_NEWLEN, VNI  # noqa: E402


def build():
    p = Program(caps="STDIO|DIVERGE", header="# RulKey engine test harness")
    E = build_engine(p)
    ST, NEW = E["ST"], E["NEW"]
    IN = p.region("stdin", "u8", 4096, io="input")
    OUT = p.region("stdout", "u8", 16384, io="output")
    SCR = p.region("screen", "i64", 4096)

    with p.func("main", []) as f:
        n = f.var("n", IN.len())
        i = f.var("i", 0)
        sl = f.var("sl", 0)
        f.store(ST, S_MODERN, 1)
        with f.if_((n > 0) & (IN[0] == ord("!"))):
            f.store(ST, S_METHOD, VNI)
            f.set(i, 1)
        ch = f.var("ch")
        c = f.var("c")
        caps = f.var("caps")
        r = f.var("r")
        k = f.var("k")
        with f.while_(i < n):
            f.set(ch, IN[i])
            f.set(i, i + 1)
            f.set(c, 0)
            f.set(caps, 0)
            with f.if_((ch >= 65) & (ch <= 90)):
                f.set(c, ch + 32)
                f.set(caps, 1)
            with f.if_((ch >= 97) & (ch <= 122)):
                f.set(c, ch)
            with f.if_((ST[S_METHOD] == VNI) & (ch >= 48) & (ch <= 57)):
                f.set(c, ch)
            with f.if_(ch == ord("<")):
                f.do(E["backspace"]())
                with f.if_(sl > 0):
                    f.set(sl, sl - 1)
                f.cont()
            with f.if_(c == 0):
                with f.if_(E["restore"]() == 1):
                    f.set(sl, sl - ST[S_BS])
                    f.set(k, 0)
                    with f.while_(k < ST[S_NEWLEN]):
                        f.store(SCR, sl, NEW[k])
                        f.set(sl, sl + 1)
                        f.set(k, k + 1)
                f.do(E["reset"]())
                f.store(SCR, sl, ch)
                f.set(sl, sl + 1)
                f.cont()
            f.set(r, E["process_key"](c, caps))
            with f.if_else(r == 0) as orelse:
                f.store(SCR, sl, ch)
                f.set(sl, sl + 1)
                with orelse():
                    f.set(sl, sl - ST[S_BS])
                    f.set(k, ST[S_OUTLEN])
                    with f.while_(k < ST[S_NEWLEN]):
                        f.store(SCR, sl, NEW[k])
                        f.set(sl, sl + 1)
                        f.set(k, k + 1)
        # UTF-8 encode the screen
        j = f.var("j", 0)
        cp = f.var("cp")
        o = f.var("o", 0)
        with f.while_(j < sl):
            f.set(cp, SCR[j])
            with f.if_(cp < 0x80):
                f.grow(OUT, 1)
                f.store(OUT, o, cp)
                f.set(o, o + 1)
            with f.if_((cp >= 0x80) & (cp < 0x800)):
                f.grow(OUT, 2)
                f.store(OUT, o, 0xC0 | (cp >> 6))
                f.store(OUT, o + 1, 0x80 | (cp & 63))
                f.set(o, o + 2)
            with f.if_(cp >= 0x800):
                f.grow(OUT, 3)
                f.store(OUT, o, 0xE0 | (cp >> 12))
                f.store(OUT, o + 1, 0x80 | ((cp >> 6) & 63))
                f.store(OUT, o + 2, 0x80 | (cp & 63))
                f.set(o, o + 3)
            f.set(j, j + 1)
        f.ret(0)
    return p.render("main")


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "build/engine_test.rls"
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w") as fh:
        fh.write(build())
    print("wrote", out)
