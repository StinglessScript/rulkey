"""OpenKey-Rul Vietnamese input engine (Telex + VNI), written in the rulc DSL.

The current word is kept as an array of composed characters (region BUF), one i64 each:

    bits 0..7   base   ASCII lowercase letter (or digit / other literal)
    bits 8..11  mod    0 none, 1 hat (â ê ô), 2 breve (ă), 3 horn (ơ ư), 4 stroke (đ)
    bits 12..15 tone   0 none, 1 sắc, 2 huyền, 3 hỏi, 4 ngã, 5 nặng
    bit  16     upper  1 = capital letter
    bit  17     ư typed as a lone Telex 'w' (so 'ww' gives back 'w')
    bit  18     ơ horned automatically after ư (a following w/7 confirms instead of undoing)

Every key: snapshot the rendered word, apply the key (transform or append), re-place the tone
mark, render again and diff.  The caller then either lets the original key through (pure
append) or sends `backspaces` deletions followed by the changed suffix.
"""
from rulc import Program, select, truth  # noqa: F401

MOD_HAT, MOD_BREVE, MOD_HORN, MOD_STROKE = 1, 2, 3, 4
TELEX, VNI = 0, 1
MAXW = 30

# state slots (region ST)
S_LEN, S_VIET, S_METHOD, S_RAW = 0, 1, 2, 3
S_VS, S_VE, S_VALID, S_OLDLEN, S_NEWLEN, S_BS, S_OUTLEN = 4, 5, 6, 7, 8, 9, 10
S_MODERN = 11
S_RAWLEN, S_CHANGED, S_NORESTORE = 12, 13, 14
MAXRAW = 40
S_USER = 16  # first slot free for the host application

VOWEL_TABLE = [
    "aáàảãạ", "ăắằẳẵặ", "âấầẩẫậ", "eéèẻẽẹ", "êếềểễệ", "iíìỉĩị",
    "oóòỏõọ", "ôốồổỗộ", "ơớờởỡợ", "uúùủũụ", "ưứừửữự", "yýỳỷỹỵ",
]
# (base letter, mod) -> vowel row
VOWEL_ROW = {("a", 0): 0, ("a", 2): 1, ("a", 1): 2, ("e", 0): 3, ("e", 1): 4, ("i", 0): 5,
             ("o", 0): 6, ("o", 1): 7, ("o", 3): 8, ("u", 0): 9, ("u", 3): 10, ("y", 0): 11}

INITIALS = ["", "b", "c", "ch", "d", "g", "gh", "gi", "h", "k", "kh", "l", "m", "n", "ng",
            "ngh", "nh", "p", "ph", "qu", "r", "s", "t", "th", "tr", "v", "x"]
FINALS = ["", "c", "ch", "m", "n", "ng", "nh", "p", "t"]
# vowel clusters by base letters (marks ignored): a, ă, â -> a; ê -> e; ô, ơ -> o; ư -> u
CLUSTERS = ["a", "e", "i", "o", "u", "y", "ai", "ao", "au", "ay", "eo", "eu", "ia", "ie", "iu",
            "oa", "oe", "oi", "oo", "ua", "ue", "ui", "uo", "uu", "uy", "ye", "oai", "oay", "oeo",
            "uay", "uoi", "uou", "uya", "uye", "uyu", "ieu", "yeu", "uau"]


def pack(word: str) -> int:
    v = 0
    for k, ch in enumerate(word):
        v += (ord(ch) - 96) * (27 ** k)
    return v


def build_engine(p: Program):
    E = {}
    BUF = p.region("buf", "i64", 32)
    RAWK = p.region("rawkeys", "i64", MAXRAW)
    ST = p.region("state", "i64", 32)
    OLD = p.region("old", "i64", 48)
    NEW = p.region("new", "i64", 48)
    E.update(BUF=BUF, ST=ST, OLD=OLD, NEW=NEW)

    # ---- constant tables
    cps = []
    for upper in (0, 1):
        for row in VOWEL_TABLE:
            for ch in row:
                cps.append(ord(ch.upper() if upper else ch))
    T_CP = p.i64_table(cps)
    rows = []
    for b in range(26):
        for m in range(5):
            rows.append(VOWEL_ROW.get((chr(97 + b), m), -1))
    T_ROW = p.i64_table(rows)
    T_INIT = p.i64_table([pack(w) for w in INITIALS])
    T_FIN = p.i64_table([pack(w) for w in FINALS])
    T_CLU = p.i64_table([pack(w) for w in CLUSTERS])
    from rulc import DataLoad

    def base(ch): return ch & 255
    def mod(ch): return (ch >> 8) & 15
    def tone(ch): return (ch >> 12) & 15
    def upper(ch): return (ch >> 16) & 1
    def with_mod(ch, m): return (ch & ~0xF00) | (m << 8) if isinstance(m, int) else (ch & ~0xF00) | (m << 8)
    def with_tone(ch, t): return (ch & ~0xF000) | (t << 12)

    D = {}
    for name, params, ret in [
        ("is_vowel", ["b"], "i64"), ("render", ["ch"], "i64"), ("append", ["c", "caps"], None),
        ("reset", [], None), ("bounds", [], None), ("in_table", ["seg", "count", "key"], "i64"),
        ("pack_range", ["a", "b"], "i64"), ("tone_pos", [], "i64"), ("word_tone", [], "i64"),
        ("clear_tones", [], None), ("retone", [], None), ("render_word", ["dst"], "i64"),
        ("find_back", ["b"], "i64"), ("apply_tone", ["t", "c", "caps"], "i64"),
        ("apply_hat", ["b", "c", "caps"], "i64"), ("apply_horn", ["c", "caps", "a_ok"], "i64"),
        ("apply_breve", ["c", "caps"], "i64"), ("apply_stroke", ["c", "caps"], "i64"),
        ("telex", ["c", "caps"], "i64"), ("vni", ["c", "caps"], "i64"),
        ("process_key", ["c", "caps"], "i64"), ("backspace", [], None),
        ("restore", [], "i64"),
    ]:
        D[name] = p.declare(name, params, ret)
    E.update(D)

    with p.func("is_vowel", ["b"]) as f:
        b = f.arg(0)
        f.ret((b == 97) | (b == 101) | (b == 105) | (b == 111) | (b == 117) | (b == 121))

    with p.func("render", ["ch"]) as f:
        ch = f.arg(0)
        b = f.var("b", base(ch))
        m = f.var("m", mod(ch))
        u = f.var("u", upper(ch))
        with f.if_((b == 100) & (m == MOD_STROKE)):
            f.ret(select(u == 1, 0x110, 0x111))
        with f.if_((b >= 97) & (b <= 122) & (m < 4)):
            row = f.var("row", DataLoad(T_ROW, ((b - 97) * 5 + m) * 8, 8))
            with f.if_(row >= 0):
                f.ret(DataLoad(T_CP, ((u * 12 + row) * 6 + tone(ch)) * 8, 8))
            f.ret(select(u == 1, b - 32, b))
        f.ret(b)

    with p.func("reset", [], ret=None) as f:
        f.store(ST, S_LEN, 0)
        f.store(ST, S_RAW, 0)
        f.store(ST, S_RAWLEN, 0)
        f.store(ST, S_CHANGED, 0)
        f.store(ST, S_NORESTORE, 0)

    with p.func("append", ["c", "caps"], ret=None) as f:
        c, caps = f.args
        n = f.var("n", ST[S_LEN])
        with f.if_(n >= MAXW):
            f.do(D["reset"]())
            f.set(n, 0)
        f.store(BUF, n, c | (caps << 16))
        f.store(ST, S_LEN, n + 1)
        # non-letters make the word raw (no more transformations)
        with f.if_((c < 97) | (c > 122)):
            f.store(ST, S_RAW, 1)

    with p.func("backspace", [], ret=None) as f:
        n = f.var("n", ST[S_LEN])
        f.store(ST, S_NORESTORE, 1)          # keystrokes no longer map to the text
        with f.if_(n > 0):
            f.store(ST, S_LEN, n - 1)
        with f.if_(n <= 1):
            f.do(D["reset"]())

    # pack BUF[a..b) bases into a base-27 integer (đ counts as d)
    with p.func("pack_range", ["a", "b"]) as f:
        a, b = f.args
        v = f.var("v", 0)
        mul = f.var("mul", 1)
        i = f.var("i", a)
        with f.while_(i < b):
            f.set(v, v + (base(BUF[i]) - 96) * mul)
            f.set(mul, mul * 27)
            f.set(i, i + 1)
        f.ret(v)

    with p.func("in_table", ["seg", "count", "key"]) as f:
        seg, count, key = f.args
        i = f.var("i", 0)
        hit = f.var("hit", 0)
        # seg is a compile-time choice: 0 = initials, 1 = finals
        with f.while_(i < count):
            with f.if_(seg == 0):
                with f.if_(DataLoad(T_INIT, i * 8, 8) == key):
                    f.set(hit, 1)
            with f.if_(seg == 1):
                with f.if_(DataLoad(T_FIN, i * 8, 8) == key):
                    f.set(hit, 1)
            with f.if_(seg == 2):
                with f.if_(DataLoad(T_CLU, i * 8, 8) == key):
                    f.set(hit, 1)
            f.set(i, i + 1)
        f.ret(hit)

    # compute vowel cluster [vs, ve) and validity of the current word
    with p.func("bounds", [], ret=None) as f:
        n = f.var("n", ST[S_LEN])
        i = f.var("i", 0)
        with f.while_((i < n)):
            f.brk_if(D["is_vowel"](base(BUF[i])))
            f.set(i, i + 1)
        b0 = f.var("b0", select(n > 0, base(BUF[0]), 0))
        with f.if_((i == 1) & (b0 == 113) & (n > 1)):          # qu
            with f.if_(base(BUF[1]) == 117):
                f.set(i, 2)
        with f.if_((i == 1) & (b0 == 103) & (n > 2)):          # gi + vowel
            with f.if_(base(BUF[1]) == 105):
                with f.if_(D["is_vowel"](base(BUF[2]))):
                    f.set(i, 2)
        vs = f.var("vs", i)
        with f.while_(i < n):
            f.brk_if(D["is_vowel"](base(BUF[i])) == 0)
            f.set(i, i + 1)
        ve = f.var("ve", i)
        ok = f.var("ok", 1)
        with f.if_((ve - vs) > 3):
            f.set(ok, 0)
        # no second vowel cluster, finals only letters
        j = f.var("j", ve)
        with f.while_(j < n):
            with f.if_(D["is_vowel"](base(BUF[j]))):
                f.set(ok, 0)
            f.set(j, j + 1)
        # initial consonant: chars before the first vowel ('qu'/'gi' included)
        ini = f.var("ini", select(vs == ve, n, vs))
        with f.if_(ok):
            with f.if_((ini - 0) <= 3):
                f.set(ok, D["in_table"](0, len(INITIALS), D["pack_range"](0, ini)))
            with f.if_((ini - 0) > 3):
                f.set(ok, 0)
        with f.if_(ok & (vs < ve)):
            f.set(ok, D["in_table"](2, len(CLUSTERS), D["pack_range"](vs, ve)))
        with f.if_(ok & (vs < ve)):
            with f.if_((n - ve) <= 2):
                f.set(ok, D["in_table"](1, len(FINALS), D["pack_range"](ve, n)))
            with f.if_((n - ve) > 2):
                f.set(ok, 0)
        f.store(ST, S_VS, vs)
        f.store(ST, S_VE, ve)
        f.store(ST, S_VALID, ok)

    # where the tone mark goes (call bounds() first); -1 if no vowel
    with p.func("tone_pos", []) as f:
        vs = f.var("vs", ST[S_VS])
        ve = f.var("ve", ST[S_VE])
        k = f.var("k", ve - vs)
        with f.if_(k <= 0):
            f.ret(-1)
        # last vowel carrying a hat/breve/horn wins
        i = f.var("i", ve - 1)
        with f.while_(i >= vs):
            m = mod(BUF[i])
            with f.if_((m >= 1) & (m <= 3)):
                f.ret(i)
            f.set(i, i - 1)
        with f.if_(k == 1):
            f.ret(vs)
        with f.if_(k == 3):
            f.ret(vs + 1)
        # two vowels
        with f.if_(ve < ST[S_LEN]):
            f.ret(vs + 1)
        b1 = f.var("b1", base(BUF[vs]))
        b2 = f.var("b2", base(BUF[vs + 1]))
        with f.if_(ST[S_MODERN] == 1):
            with f.if_(((b1 == 111) & ((b2 == 97) | (b2 == 101))) | ((b1 == 117) & (b2 == 121))):
                f.ret(vs + 1)
        f.ret(vs)

    with p.func("word_tone", []) as f:
        i = f.var("i", 0)
        n = f.var("n", ST[S_LEN])
        with f.while_(i < n):
            with f.if_(tone(BUF[i]) != 0):
                f.ret(tone(BUF[i]))
            f.set(i, i + 1)
        f.ret(0)

    with p.func("clear_tones", [], ret=None) as f:
        i = f.var("i", 0)
        n = f.var("n", ST[S_LEN])
        with f.while_(i < n):
            f.store(BUF, i, with_tone(BUF[i], 0))
            f.set(i, i + 1)

    with p.func("retone", [], ret=None) as f:
        with f.if_(ST[S_RAW] == 0):
            f.do(D["bounds"]())
            with f.if_(ST[S_VALID]):
                t = f.var("t", D["word_tone"]())
                with f.if_(t != 0):
                    pos = f.var("pos", D["tone_pos"]())
                    with f.if_(pos >= 0):
                        f.do(D["clear_tones"]())
                        f.store(BUF, pos, with_tone(BUF[pos], t))

    # render the word's code points into region OLD (dst=0) or NEW (dst=1); returns length
    with p.func("render_word", ["dst"]) as f:
        dst = f.arg(0)
        i = f.var("i", 0)
        n = f.var("n", ST[S_LEN])
        with f.while_(i < n):
            cp = f.var("cp", D["render"](BUF[i]))
            with f.if_else(dst == 0) as orelse:
                f.store(OLD, i, cp)
                with orelse():
                    f.store(NEW, i, cp)
            f.set(i, i + 1)
        f.ret(n)

    # index of the last vowel in the cluster with base b, or -1
    with p.func("find_back", ["b"]) as f:
        b = f.arg(0)
        vs = f.var("vs", ST[S_VS])
        i = f.var("i", ST[S_VE] - 1)
        with f.while_(i >= vs):
            with f.if_(base(BUF[i]) == b):
                f.ret(i)
            f.set(i, i - 1)
        f.ret(-1)

    def undo_literal(f, c, caps):
        f.do(D["append"](c, caps))
        f.store(ST, S_RAW, 1)
        f.store(ST, S_NORESTORE, 1)         # the user chose the literal form explicitly
        f.ret(1)

    with p.func("apply_tone", ["t", "c", "caps"]) as f:
        t, c, caps = f.args
        with f.if_(ST[S_VALID] & (ST[S_VE] > ST[S_VS])):
            cur = f.var("cur", D["word_tone"]())
            f.do(D["clear_tones"]())
            with f.if_((cur == t) | (t == 0)):
                with f.if_(t == 0):
                    f.ret(select(cur != 0, 1, 0))
                undo_literal(f, c, caps)
            pos = f.var("pos", D["tone_pos"]())
            f.store(BUF, pos, with_tone(BUF[pos], t))
            f.ret(1)
        f.ret(0)

    with p.func("apply_hat", ["b", "c", "caps"]) as f:
        b, c, caps = f.args
        with f.if_(ST[S_VALID]):
            i = f.var("i", D["find_back"](b))
            with f.if_(i >= 0):
                ch = f.var("ch", BUF[i])
                with f.if_(mod(ch) == MOD_HAT):
                    f.store(BUF, i, with_mod(ch, 0))
                    undo_literal(f, c, caps)
                f.store(BUF, i, with_mod(ch, MOD_HAT))
                f.ret(1)
        f.ret(0)

    with p.func("apply_breve", ["c", "caps"]) as f:
        c, caps = f.args
        with f.if_(ST[S_VALID]):
            i = f.var("i", D["find_back"](97))
            with f.if_(i >= 0):
                ch = f.var("ch", BUF[i])
                with f.if_(mod(ch) == MOD_BREVE):
                    f.store(BUF, i, with_mod(ch, 0))
                    undo_literal(f, c, caps)
                f.store(BUF, i, with_mod(ch, MOD_BREVE))
                f.ret(1)
        f.ret(0)

    # horn: 'uo' pair -> ươ, else last o/u; Telex 'w' alone -> ư
    with p.func("apply_horn", ["c", "caps", "a_ok"]) as f:
        c, caps, a_ok = f.args
        with f.if_(ST[S_VALID]):
            vs = f.var("vs", ST[S_VS])
            ve = f.var("ve", ST[S_VE])
            k = f.var("k", vs)
            with f.while_(k < ve - 1):
                with f.if_((base(BUF[k]) == 117) & (base(BUF[k + 1]) == 111)):
                    with f.if_((mod(BUF[k + 1]) == MOD_HORN) & (((BUF[k + 1] >> 18) & 1) == 1)):
                        # ơ was horned automatically after ư: this key just confirms it
                        f.store(BUF, k + 1, BUF[k + 1] & ~(1 << 18))
                        f.ret(1)
                    with f.if_((mod(BUF[k]) == MOD_HORN) & (mod(BUF[k + 1]) == MOD_HORN)):
                        f.store(BUF, k, with_mod(BUF[k], 0))
                        f.store(BUF, k + 1, with_mod(BUF[k + 1], 0))
                        undo_literal(f, c, caps)
                    f.store(BUF, k, with_mod(BUF[k], MOD_HORN))
                    f.store(BUF, k + 1, with_mod(BUF[k + 1], MOD_HORN))
                    f.ret(1)
                f.set(k, k + 1)
            i = f.var("i", ve - 1)
            with f.while_(i >= vs):
                bb = base(BUF[i])
                with f.if_((bb == 97) & (a_ok == 1)):
                    f.ret(D["apply_breve"](c, caps))
                with f.if_((bb == 111) | (bb == 117)):
                    ch = f.var("ch", BUF[i])
                    with f.if_((mod(ch) == MOD_HORN) & (((ch >> 17) & 1) == 1)):
                        # 'ww': the ư came from a lone w -> back to a literal w
                        f.store(BUF, i, 119 | (upper(ch) << 16))
                        f.store(ST, S_RAW, 1)
                        f.ret(1)
                    with f.if_(mod(ch) == MOD_HORN):
                        f.store(BUF, i, with_mod(ch, 0))
                        undo_literal(f, c, caps)
                    f.store(BUF, i, with_mod(ch, MOD_HORN))
                    f.ret(1)
                f.set(i, i - 1)
            with f.if_((c == 119) & (vs == ve) & (ve == ST[S_LEN])):   # Telex w -> ư
                f.do(D["append"](117, caps))
                n = f.var("n", ST[S_LEN] - 1)
                f.store(BUF, n, with_mod(BUF[n], MOD_HORN) | (1 << 17))
                f.ret(1)
        f.ret(0)

    with p.func("apply_stroke", ["c", "caps"]) as f:
        c, caps = f.args
        with f.if_(ST[S_VALID] & (ST[S_LEN] > 0)):
            ch = f.var("ch", BUF[0])
            with f.if_(base(ch) == 100):
                with f.if_(mod(ch) == MOD_STROKE):
                    f.store(BUF, 0, with_mod(ch, 0))
                    undo_literal(f, c, caps)
                f.store(BUF, 0, with_mod(ch, MOD_STROKE))
                f.ret(1)
        f.ret(0)

    with p.func("telex", ["c", "caps"]) as f:
        c, caps = f.args
        for key, t in (("s", 1), ("f", 2), ("r", 3), ("x", 4), ("j", 5), ("z", 0)):
            with f.if_(c == ord(key)):
                f.ret(D["apply_tone"](t, c, caps))
        for key in "aeo":
            with f.if_(c == ord(key)):
                f.ret(D["apply_hat"](ord(key), c, caps))
        with f.if_(c == ord("w")):
            f.ret(D["apply_horn"](c, caps, 1))
        with f.if_(c == ord("d")):
            f.ret(D["apply_stroke"](c, caps))
        f.ret(0)

    with p.func("vni", ["c", "caps"]) as f:
        c, caps = f.args
        for key, t in (("1", 1), ("2", 2), ("3", 3), ("4", 4), ("5", 5), ("0", 0)):
            with f.if_(c == ord(key)):
                f.ret(D["apply_tone"](t, c, caps))
        with f.if_(c == ord("6")):
            r = f.var("r", D["apply_hat"](97, c, caps))
            with f.if_(r == 0):
                f.set(r, D["apply_hat"](101, c, caps))
            with f.if_(r == 0):
                f.set(r, D["apply_hat"](111, c, caps))
            f.ret(r)
        with f.if_(c == ord("7")):
            f.ret(D["apply_horn"](c, caps, 0))
        with f.if_(c == ord("8")):
            f.ret(D["apply_breve"](c, caps))
        with f.if_(c == ord("9")):
            f.ret(D["apply_stroke"](c, caps))
        f.ret(0)

    # main entry: returns 0 = let the key through, 1 = send S_BS backspaces + NEW[S_OUTLEN..S_NEWLEN)
    with p.func("process_key", ["c", "caps"]) as f:
        c, caps = f.args
        with f.if_(ST[S_LEN] >= MAXW):
            f.do(D["reset"]())
        rl = f.var("rl", ST[S_RAWLEN])
        with f.if_else(rl < MAXRAW) as orelse:
            f.store(RAWK, rl, c | (caps << 16))
            f.store(ST, S_RAWLEN, rl + 1)
            with orelse():
                f.store(ST, S_NORESTORE, 1)
        oldn = f.var("oldn", D["render_word"](0))
        handled = f.var("handled", 0)
        with f.if_(ST[S_RAW] == 0):
            f.do(D["bounds"]())
            with f.if_else(ST[S_METHOD] == TELEX) as orelse:
                f.set(handled, D["telex"](c, caps))
                with orelse():
                    f.set(handled, D["vni"](c, caps))
        with f.if_(handled == 0):
            f.do(D["append"](c, caps))
            # ư followed by o -> ươ (as in người, được)
            n2 = f.var("n2", ST[S_LEN])
            with f.if_((c == 111) & (n2 >= 2)):
                prev = f.var("prev", BUF[n2 - 2])
                with f.if_((base(prev) == 117) & (mod(prev) == MOD_HORN) & (ST[S_RAW] == 0)):
                    f.store(BUF, n2 - 1, with_mod(BUF[n2 - 1], MOD_HORN) | (1 << 18))
        with f.if_(handled == 1):
            f.store(ST, S_CHANGED, 1)
        f.do(D["retone"]())
        newn = f.var("newn", D["render_word"](1))
        pfx = f.var("pfx", 0)
        with f.while_((pfx < oldn) & (pfx < newn)):
            f.brk_if(OLD[pfx] != NEW[pfx])
            f.set(pfx, pfx + 1)
        f.store(ST, S_OLDLEN, oldn)
        f.store(ST, S_NEWLEN, newn)
        f.store(ST, S_BS, oldn - pfx)
        f.store(ST, S_OUTLEN, pfx)
        lit = f.var("lit", select((caps == 1) & (c >= 97) & (c <= 122), c - 32, c))
        with f.if_(((oldn - pfx) == 0) & ((newn - pfx) == 1)):
            with f.if_(NEW[pfx] == lit):
                f.ret(0)
        f.ret(1)

    # At a word boundary: if the word was transformed but is not Vietnamese, prepare to replace
    # it with the raw keystrokes (S_BS backspaces + NEW[0..S_NEWLEN)), reset, and return 1.
    with p.func("restore", []) as f:
        with f.if_((ST[S_CHANGED] == 0) | (ST[S_NORESTORE] == 1) | (ST[S_LEN] == 0)):
            f.ret(0)
        f.do(D["bounds"]())
        with f.if_(ST[S_VALID]):
            f.ret(0)
        n = f.var("n", ST[S_RAWLEN])
        i = f.var("i", 0)
        k = f.var("k")
        with f.while_(i < n):
            f.set(k, RAWK[i])
            f.store(NEW, i, select(((k >> 16) & 1) == 1, (k & 255) - 32, k & 255))
            f.set(i, i + 1)
        f.store(ST, S_BS, ST[S_LEN])
        f.store(ST, S_OUTLEN, 0)
        f.store(ST, S_NEWLEN, n)
        f.do(D["reset"]())
        f.ret(1)

    return E
