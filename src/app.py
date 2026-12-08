"""Builds build/openkey.rls: the OpenKey-Rul menu-bar input method for macOS.

    python3 src/app.py build/openkey.rls
    rul bundle build/openkey.rls --name "OpenKey Rul" --id io.github.stinglessscript.openkey-rul --agent

Architecture (all of it compiled from Rul):
  * a CGEventTap on the session event stream calls `on_event`, a Rul function exported as a
    C-ABI callback (`ffi ... lib="rulcb"`);
  * `on_event` runs the Telex/VNI engine (src/engine.py) on every key-down and, when the word
    changes, swallows the key and posts Backspaces + the new Unicode text after the tap with
    CGEventTapPostEvent;
  * the main function owns the Cocoa event loop and an NSStatusItem menu (V/E indicator,
    Telex/VNI, tone placement, quit); menu items target an NSMutableArray (`addObject:`) which
    the loop polls — no Objective-C classes or blocks needed;
  * settings persist in NSUserDefaults.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
from rulc import Program, select  # noqa: E402
from engine import (build_engine, S_METHOD, S_MODERN, S_VIET, S_BS, S_OUTLEN,  # noqa: E402
                    S_NEWLEN, S_USER, TELEX, VNI)

# app state slots in region ST
S_TAP, S_SRC, S_BUTTON, S_STR_V, S_STR_E = S_USER, S_USER + 1, S_USER + 2, S_USER + 3, S_USER + 4
S_LOGFD = S_USER + 5
S_BFIX = S_USER + 6   # browser autocomplete fix
DEBUG_LOG = os.environ.get("OPENKEY_DEBUG") == "1"
VERSION = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "VERSION")).read().strip()

# CGEventFlags
F_ALPHA, F_SHIFT, F_CTRL, F_ALT, F_CMD = 0x10000, 0x20000, 0x40000, 0x80000, 0x100000
KC_BACKSPACE, KC_Z = 51, 6
EV_KEYDOWN = 10
TAP_MASK = (1 << EV_KEYDOWN) | (1 << 1) | (1 << 3) | (1 << 25)  # keyDown, L/R mouseDown, otherMouseDown

# US-ANSI virtual key codes -> ASCII (layout-independent like OpenKey)
KEYS = {0: "a", 1: "s", 2: "d", 3: "f", 4: "h", 5: "g", 6: "z", 7: "x", 8: "c", 9: "v", 11: "b",
        12: "q", 13: "w", 14: "e", 15: "r", 16: "y", 17: "t", 18: "1", 19: "2", 20: "3", 21: "4",
        22: "6", 23: "5", 25: "9", 26: "7", 28: "8", 29: "0", 31: "o", 32: "u", 34: "i", 35: "p",
        37: "l", 38: "j", 40: "k", 45: "n", 46: "m"}

CLASSES = ["NSApplication", "NSString", "NSStatusBar", "NSMenu", "NSMenuItem", "NSMutableArray",
           "NSDate", "NSUserDefaults", "NSDictionary", "NSNumber", "NSWorkspace", "NSURL",
           "SMAppService"]
SELECTORS = ["sharedApplication", "setActivationPolicy:", "alloc", "init", "initWithUTF8String:",
             "systemStatusBar", "statusItemWithLength:", "retain", "button", "setTitle:",
             "setMenu:", "addItem:", "separatorItem", "initWithTitle:action:keyEquivalent:",
             "setTarget:", "setState:", "addObject:", "count", "objectAtIndex:",
             "removeAllObjects", "standardUserDefaults", "integerForKey:", "setInteger:forKey:",
             "dictionaryWithObject:forKey:", "numberWithBool:", "finishLaunching",
             "dateWithTimeIntervalSinceNow:", "nextEventMatchingMask:untilDate:inMode:dequeue:",
             "sendEvent:", "updateWindows", "setToolTip:", "setEnabled:", "sharedWorkspace",
             "openURL:", "URLWithString:", "mainAppService", "status",
             "registerAndReturnError:", "unregisterAndReturnError:"]
TEXTS = {
    "V": "V", "E": "E", "empty": "", "q": "q",
    "viet": "Gõ Tiếng Việt   (⌥Z)", "telex": "Kiểu gõ Telex", "vni": "Kiểu gõ VNI",
    "modern": "Đặt dấu kiểu mới (oà, uý)", "bfix": "Sửa lỗi gợi ý trình duyệt",
    "login": "Khởi động cùng macOS", "about": f"OpenKey-Rul {VERSION} — viết bằng Rul",
    "perm": "Cần quyền Trợ năng (Accessibility)…", "quit": "Thoát OpenKey-Rul",
    "tip": "OpenKey-Rul: bộ gõ Tiếng Việt", "defmode": "kCFRunLoopDefaultMode",
    "trackmode": "NSEventTrackingRunLoopMode", "modalmode": "NSModalPanelRunLoopMode", "axprompt": "AXTrustedCheckOptionPrompt",
    "axurl": "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
    "k_method": "OpenKeyRulInputMethod", "k_off": "OpenKeyRulVietOff", "k_old": "OpenKeyRulOldTone",
    "k_nobfix": "OpenKeyRulNoBrowserFix",
}
ITEMS = ["viet", "telex", "vni", "modern", "bfix", "login", "perm", "quit"]


def build():
    p = Program(caps="STDIO|FFI|DIVERGE", header="# OpenKey-Rul — Vietnamese input method for macOS, written in Rul")
    p.use_string_table()
    E = build_engine(p)
    ST, NEW = E["ST"], E["NEW"]
    OBJ = p.region("objc", "i64", 128)
    U16 = p.region("utf16", "u8", 64)
    LOG = p.region("logbuf", "u8", 96)
    T_KEYS = p.data(bytes(ord(KEYS.get(k, "\0")) for k in range(128)))
    from rulc import DataLoad

    # ---- FFI
    objc = "libobjc.A.dylib"
    getClass = p.ffi(objc, "objc_getClass", ["ptr_nul"])
    selReg = p.ffi(objc, "sel_registerName", ["ptr_nul"])
    msgs = {n: p.ffi(objc, "objc_msgSend", ["i64"] * n) for n in range(2, 7)}
    msg_f = p.ffi(objc, "objc_msgSend", ["i64", "i64", "f64"])
    msg_s = p.ffi(objc, "objc_msgSend", ["i64", "i64", "ptr_nul"])
    pool_push = p.ffi(objc, "objc_autoreleasePoolPush", [])
    pool_pop = p.ffi(objc, "objc_autoreleasePoolPop", ["i64"], "void")
    appkit = p.ffi("AppKit", "NSApplicationLoad", [])
    cg = "CoreGraphics"
    tapCreate = p.ffi(cg, "CGEventTapCreate", ["i64"] * 6)
    tapEnable = p.ffi(cg, "CGEventTapEnable", ["i64", "i64"], "void")
    getField = p.ffi(cg, "CGEventGetIntegerValueField", ["i64", "i64"])
    getFlags = p.ffi(cg, "CGEventGetFlags", ["i64"])
    srcCreate = p.ffi(cg, "CGEventSourceCreate", ["i64"])
    keyEvent = p.ffi(cg, "CGEventCreateKeyboardEvent", ["i64", "i64", "i64"])
    setUni = p.ffi(cg, "CGEventKeyboardSetUnicodeString", ["i64", "i64", "ptr_ro"], "void")
    tapPost = p.ffi(cg, "CGEventTapPostEvent", ["i64", "i64"], "void")
    evCopy = p.ffi(cg, "CGEventCreateCopy", ["i64"])
    cf = "CoreFoundation"
    cfRelease = p.ffi(cf, "CFRelease", ["i64"], "void")
    portSource = p.ffi(cf, "CFMachPortCreateRunLoopSource", ["i64", "i64", "i64"])
    mainLoop = p.ffi(cf, "CFRunLoopGetMain", [])
    addSource = p.ffi(cf, "CFRunLoopAddSource", ["i64", "i64", "i64"], "void")
    creat = p.ffi("libc", "creat", ["ptr_nul", "i64"])
    cwrite = p.ffi("libc", "write", ["i64", "ptr_ro", "i64"])
    axTrusted = p.ffi("ApplicationServices.framework", "AXIsProcessTrustedWithOptions", ["i64"])
    dlopen = p.ffi("libc", "dlopen", ["ptr_nul", "i64"])

    # ---- objc object registry in region OBJ
    reg = {}
    for name in CLASSES:
        reg["C:" + name] = len(reg)
    for name in SELECTORS:
        reg["S:" + name] = len(reg)
    for key in TEXTS:
        reg["T:" + key] = len(reg)
    for key in ["app", "item", "menu", "arr", "defaults"] + ["I:" + i for i in ITEMS]:
        reg["O:" + key] = len(reg)
    assert len(reg) <= OBJ.size

    def C(n): return OBJ[reg["C:" + n]]
    def SEL(n): return OBJ[reg["S:" + n]]
    def T(k): return OBJ[reg["T:" + k]]
    def O(k): return OBJ[reg["O:" + k]]

    def msg(recv, sel, *args):
        if any(isinstance(a, float) for a in args):
            return msg_f(recv, SEL(sel), *args)
        return msgs[2 + len(args)](recv, SEL(sel), *args)

    # ---- functions
    for name, params, ret in [("post_key", ["proxy", "kc", "down"], None),
                              ("send_output", ["proxy"], None), ("update_ui", [], None),
                              ("post_text", ["proxy", "k0", "end"], None), ("post_char", ["proxy", "cp"], None),
                              ("save_prefs", [], None), ("try_tap", [], None),
                              ("forward", ["proxy", "event"], "i64"),
                              ("handle", ["proxy", "type", "event", "refcon"], "i64"),
                              ("log4", ["a", "b", "c", "d"], None),
                              ("on_event", ["proxy", "type", "event", "refcon"], "i64")]:
        p.declare(name, params, ret)
    F = p.funcs

    with p.func("post_key", ["proxy", "kc", "down"], ret=None) as f:
        proxy, kc, down = f.args
        ev = f.var("ev", keyEvent(ST[S_SRC], kc, down))
        f.do(tapPost(proxy, ev))
        f.do(cfRelease(ev))

    # Post NEW[k..end) as UTF-16 in chunks of up to 20 code units
    with p.func("post_text", ["proxy", "k0", "end"], ret=None) as f:
        proxy, k0, end = f.args
        k = f.var("k", k0)
        n = f.var("n")
        cp = f.var("cp")
        ev = f.var("ev")
        with f.while_(k < end):
            f.set(n, 0)
            with f.while_((k < end) & (n < 20)):
                f.set(cp, NEW[k])
                f.store(U16, n * 2, cp & 255)
                f.store(U16, n * 2 + 1, cp >> 8)
                f.set(n, n + 1)
                f.set(k, k + 1)
            f.lease(U16)
            for down in (1, 0):
                f.set(ev, keyEvent(ST[S_SRC], 0, down))
                f.do(setUni(ev, n, U16.ptr("ptr_ro", 0, n * 2)))
                f.do(tapPost(proxy, ev))
                f.do(cfRelease(ev))
            f.end_lease(U16)

    with p.func("post_char", ["proxy", "cp"], ret=None) as f:
        proxy, cp = f.args
        ev = f.var("ev")
        f.store(U16, 0, cp & 255)
        f.store(U16, 1, cp >> 8)
        f.lease(U16)
        for down in (1, 0):
            f.set(ev, keyEvent(ST[S_SRC], 0, down))
            f.do(setUni(ev, 1, U16.ptr("ptr_ro", 0, 2)))
            f.do(tapPost(proxy, ev))
            f.do(cfRelease(ev))
        f.end_lease(U16)

    # Backspaces, then the replacement text. Browser address bars select an autocomplete
    # suggestion after the caret, which would eat the first backspace: typing a narrow
    # no-break space first collapses the suggestion, and one extra backspace removes it.
    with p.func("send_output", ["proxy"], ret=None) as f:
        proxy = f.arg(0)
        bs = f.var("bs", ST[S_BS])
        with f.if_((bs > 0) & (ST[S_BFIX] == 1)):
            f.do(F["post_char"](proxy, 0x202F))
            f.set(bs, bs + 1)
        i = f.var("i", 0)
        with f.while_(i < bs):
            f.do(F["post_key"](proxy, KC_BACKSPACE, 1))
            f.do(F["post_key"](proxy, KC_BACKSPACE, 0))
            f.set(i, i + 1)
        f.do(F["post_text"](proxy, ST[S_OUTLEN], ST[S_NEWLEN]))

    with p.func("update_ui", [], ret=None) as f:
        viet = f.var("viet", ST[S_VIET])
        f.do(msg(ST[S_BUTTON], "setTitle:", select(viet == 1, ST[S_STR_V], ST[S_STR_E])))
        f.do(msg(O("I:viet"), "setState:", viet))
        f.do(msg(O("I:telex"), "setState:", select(ST[S_METHOD] == TELEX, 1, 0)))
        f.do(msg(O("I:vni"), "setState:", select(ST[S_METHOD] == VNI, 1, 0)))
        f.do(msg(O("I:modern"), "setState:", ST[S_MODERN]))
        f.do(msg(O("I:bfix"), "setState:", ST[S_BFIX]))
        f.do(msg(O("I:login"), "setState:",
                 select(msg(msg(C("SMAppService"), "mainAppService"), "status") == 1, 1, 0)))

    with p.func("save_prefs", [], ret=None) as f:
        d = O("defaults")
        f.do(msg(d, "setInteger:forKey:", ST[S_METHOD], T("k_method")))
        f.do(msg(d, "setInteger:forKey:", 1 - ST[S_VIET], T("k_off")))
        f.do(msg(d, "setInteger:forKey:", 1 - ST[S_MODERN], T("k_old")))
        f.do(msg(d, "setInteger:forKey:", 1 - ST[S_BFIX], T("k_nobfix")))

    with p.func("try_tap", [], ret=None) as f:
        cb = p.callback("on_event")
        tap = f.var("tap", tapCreate(1, 0, 0, TAP_MASK, cb(), 0))
        with f.if_(tap != 0):
            src = f.var("src", portSource(0, tap, 0))
            # kCFRunLoopCommonModes is matched by pointer, so name each real mode instead
            for mode in ("defmode", "trackmode", "modalmode"):
                f.do(addSource(mainLoop(), src, T(mode)))
            f.do(tapEnable(tap, 1))
            f.store(ST, S_TAP, tap)
            f.do(msg(O("I:perm"), "setTitle:", T("about")))

    # debug: one line of four 16-digit hex numbers per event to /tmp/openkey-rul.log
    with p.func("log4", ["a", "b", "c", "d"], ret=None) as f:
        vals = f.args
        pos = f.var("pos")
        v = f.var("v")
        dg = f.var("dg")
        k = f.var("k")
        for n, val in enumerate(vals):
            f.set(v, val)
            f.set(k, 0)
            with f.while_(k < 16):
                f.set(dg, (v >> ((15 - k) * 4)) & 15)
                f.store(LOG, n * 17 + k, select(dg < 10, dg + 48, dg + 87))
                f.set(k, k + 1)
            f.store(LOG, n * 17 + 16, 10 if n == 3 else 32)
        f.lease(LOG)
        f.do(cwrite(ST[S_LOGFD], LOG.ptr("ptr_ro", 0, 68), 68))
        f.end_lease(LOG)

    with p.func("on_event", ["proxy", "type", "event", "refcon"]) as f:
        proxy, typ, event, refcon = f.args
        r = f.var("r", F["handle"](proxy, typ, event, refcon))
        with f.if_(ST[S_LOGFD] > 0):
            f.do(F["log4"](typ & 0xFFFFFFFF, getField(event, 9), getFlags(event), select(r == 0, 1, 0)))
        f.ret(r)

    # Re-post a key through the same channel as generated text so ordering is preserved even
    # when keys arrive faster than the tap posts (returning the event would let it overtake).
    with p.func("forward", ["proxy", "event"]) as f:
        proxy, event = f.args
        cp = f.var("cp", evCopy(event))
        f.do(tapPost(proxy, cp))
        f.do(cfRelease(cp))
        f.ret(0)

    with p.func("handle", ["proxy", "type", "event", "refcon"]) as f:
        proxy, typ, event, _ = f.args
        t = f.var("t", typ & 0xFFFFFFFF)
        with f.if_(t >= 0xFFFFFFFE):                       # tap disabled by timeout/user input
            f.do(tapEnable(ST[S_TAP], 1))
            f.ret(event)
        with f.if_(t != EV_KEYDOWN):                       # mouse click: new word
            f.do(E["reset"]())
            f.ret(event)
        kc = f.var("kc", getField(event, 9))
        fl = f.var("fl", getFlags(event))
        with f.if_((kc == KC_Z) & ((fl & F_ALT) != 0) & ((fl & (F_CMD | F_CTRL)) == 0)):
            f.store(ST, S_VIET, 1 - ST[S_VIET])
            f.do(E["reset"]())
            f.do(F["update_ui"]())
            f.do(F["save_prefs"]())
            f.ret(0)
        with f.if_(ST[S_VIET] == 0):
            f.ret(event)
        with f.if_((fl & (F_CMD | F_CTRL | F_ALT)) != 0):
            f.do(E["reset"]())
            f.ret(event)
        with f.if_(kc == KC_BACKSPACE):
            f.do(E["backspace"]())
            f.ret(F["forward"](proxy, event))
        c = f.var("c", select(kc < 128, DataLoad(T_KEYS, kc & 127, 1), 0))
        shift = f.var("shift", select((fl & F_SHIFT) != 0, 1, 0))
        caps = f.var("caps", 0)
        ok = f.var("ok", 0)
        with f.if_((c >= 97) & (c <= 122)):
            f.set(caps, shift ^ select((fl & F_ALPHA) != 0, 1, 0))
            f.set(ok, 1)
        with f.if_((c >= 48) & (c <= 57) & (ST[S_METHOD] == VNI) & (shift == 0)):
            f.set(ok, 1)
        with f.if_(ok == 0):
            with f.if_(E["restore"]() == 1):              # invalid Vietnamese: give back raw keys
                f.do(F["send_output"](proxy))
            f.do(E["reset"]())
            f.ret(F["forward"](proxy, event))
        with f.if_(E["process_key"](c, caps) == 0):
            f.ret(F["forward"](proxy, event))
        f.do(F["send_output"](proxy))
        f.ret(0)

    with p.func("main", []) as f:
        f.do(appkit())
        f.do(dlopen(p.cstr("/System/Library/Frameworks/ServiceManagement.framework/ServiceManagement"), 2))
        for name in CLASSES:
            f.store(OBJ, reg["C:" + name], getClass(p.cstr(name)))
        for name in SELECTORS:
            f.store(OBJ, reg["S:" + name], selReg(p.cstr(name)))
        pool = f.var("pool", pool_push())
        for key, text in TEXTS.items():
            f.store(OBJ, reg["T:" + key], msg_s(msg(C("NSString"), "alloc"), SEL("initWithUTF8String:"), p.cstr(text)))
        f.store(ST, S_STR_V, T("V"))
        f.store(ST, S_STR_E, T("E"))
        app = f.var("app", msg(C("NSApplication"), "sharedApplication"))
        f.store(OBJ, reg["O:app"], app)
        f.do(msg(app, "setActivationPolicy:", 1))          # accessory: menu bar only
        # preferences
        d = f.var("d", msg(C("NSUserDefaults"), "standardUserDefaults"))
        f.store(OBJ, reg["O:defaults"], d)
        f.store(ST, S_METHOD, select(msg(d, "integerForKey:", T("k_method")) == VNI, VNI, TELEX))
        f.store(ST, S_VIET, select(msg(d, "integerForKey:", T("k_off")) == 1, 0, 1))
        f.store(ST, S_MODERN, select(msg(d, "integerForKey:", T("k_old")) == 1, 0, 1))
        f.store(ST, S_BFIX, select(msg(d, "integerForKey:", T("k_nobfix")) == 1, 0, 1))
        # status item + menu
        arr = f.var("arr", msg(msg(C("NSMutableArray"), "alloc"), "init"))
        f.store(OBJ, reg["O:arr"], arr)
        bar = f.var("bar", msg(C("NSStatusBar"), "systemStatusBar"))
        item = f.var("item", msg(msg(bar, "statusItemWithLength:", -1.0), "retain"))
        f.store(OBJ, reg["O:item"], item)
        f.store(ST, S_BUTTON, msg(item, "button"))
        f.do(msg(ST[S_BUTTON], "setToolTip:", T("tip")))
        menu = f.var("menu", msg(msg(C("NSMenu"), "alloc"), "init"))
        mi = f.var("mi")
        for key in ["viet", None, "telex", "vni", None, "modern", "bfix", "login", None, "perm", "quit"]:
            if key is None:
                f.do(msg(menu, "addItem:", msg(C("NSMenuItem"), "separatorItem")))
                continue
            keq = T("q") if key == "quit" else T("empty")
            f.set(mi, msg(msg(C("NSMenuItem"), "alloc"), "initWithTitle:action:keyEquivalent:",
                          T(key), SEL("addObject:"), keq))
            f.do(msg(mi, "setTarget:", arr))
            f.store(OBJ, reg["O:I:" + key], mi)
            f.do(msg(menu, "addItem:", mi))
        f.do(msg(item, "setMenu:", menu))
        f.do(msg(app, "finishLaunching"))
        f.do(F["update_ui"]())
        # Accessibility permission (shows the system prompt once) + event tap
        yes = f.var("yes", msg(C("NSNumber"), "numberWithBool:", 1))
        opts = f.var("opts", msg(C("NSDictionary"), "dictionaryWithObject:forKey:", yes, T("axprompt")))
        f.do(axTrusted(opts))
        f.store(ST, S_SRC, srcCreate(-1))                    # kCGEventSourceStatePrivate
        if DEBUG_LOG:
            f.store(ST, S_LOGFD, creat(p.cstr("/tmp/openkey-rul.log"), 0o644))
        f.do(F["try_tap"]())
        f.do(pool_pop(pool))
        # event loop
        quit_ = f.var("quit", 0)
        lp = f.var("lp")
        ev = f.var("ev")
        cnt = f.var("cnt")
        j = f.var("j")
        obj = f.var("obj")
        svc = f.var("svc")
        with f.while_(quit_ == 0):
            f.set(lp, pool_push())
            with f.if_(ST[S_TAP] == 0):
                f.do(F["try_tap"]())
            f.set(ev, msg(app, "nextEventMatchingMask:untilDate:inMode:dequeue:", -1,
                          msg(C("NSDate"), "dateWithTimeIntervalSinceNow:", 1.0), T("defmode"), 1))
            with f.if_(ev != 0):
                f.do(msg(app, "sendEvent:", ev))
            f.do(msg(app, "updateWindows"))
            f.set(cnt, msg(arr, "count"))
            f.set(j, 0)
            with f.while_(j < cnt):
                f.set(obj, msg(arr, "objectAtIndex:", j))
                with f.if_(obj == O("I:viet")):
                    f.store(ST, S_VIET, 1 - ST[S_VIET])
                with f.if_(obj == O("I:telex")):
                    f.store(ST, S_METHOD, TELEX)
                with f.if_(obj == O("I:vni")):
                    f.store(ST, S_METHOD, VNI)
                with f.if_(obj == O("I:modern")):
                    f.store(ST, S_MODERN, 1 - ST[S_MODERN])
                with f.if_(obj == O("I:bfix")):
                    f.store(ST, S_BFIX, 1 - ST[S_BFIX])
                with f.if_(obj == O("I:login")):
                    f.set(svc, msg(C("SMAppService"), "mainAppService"))
                    with f.if_else(msg(svc, "status") == 1) as orelse:
                        f.do(msg(svc, "unregisterAndReturnError:", 0))
                        with orelse():
                            f.do(msg(svc, "registerAndReturnError:", 0))
                with f.if_((obj == O("I:perm")) & (ST[S_TAP] == 0)):
                    f.do(msg(msg(C("NSWorkspace"), "sharedWorkspace"), "openURL:",
                             msg(C("NSURL"), "URLWithString:", T("axurl"))))
                with f.if_(obj == O("I:quit")):
                    f.set(quit_, 1)
                f.set(j, j + 1)
            with f.if_(cnt > 0):
                f.do(msg(arr, "removeAllObjects"))
                f.do(E["reset"]())
                f.do(F["update_ui"]())
                f.do(F["save_prefs"]())
            f.do(pool_pop(lp))
        f.ret(0)
    return p.render("main")


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "build/openkey.rls"
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w") as fh:
        fh.write(build())
    print("wrote", out)
