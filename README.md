# RulKey

<img src="assets/AppIcon.png" width="128" align="right" alt="RulKey icon">

**Vietnamese input method for macOS, written in [Rul](https://rul-lang.org/).**
A from-scratch rewrite of [OpenKey](https://github.com/tuyenvm/OpenKey) whose whole app (the
Telex/VNI engine, the keyboard event tap and the menu bar UI) compiles to one ~80 KB arm64
Mach-O binary. No Objective-C, Swift or C. (Formerly *OpenKey-Rul*.)

[Tiếng Việt bên dưới ↓](#tiếng-việt)

[![CI](https://github.com/StinglessScript/openkey-rul/actions/workflows/ci.yml/badge.svg)](https://github.com/StinglessScript/openkey-rul/actions/workflows/ci.yml)
License: GPL-3.0 · Apple Silicon · macOS 11+ (login item needs macOS 13+)

## Install

1. Download `RulKey-<version>.zip` from [Releases](https://github.com/StinglessScript/openkey-rul/releases),
   unzip it and move **RulKey.app** to `/Applications`.
2. Release builds are **not notarized yet** (that needs a paid Apple Developer ID, see
   [docs/SIGNING.md](docs/SIGNING.md)), so macOS blocks the first launch. Open the app once, then
   click **Open Anyway** in *System Settings → Privacy & Security*, or run:
   ```bash
   xattr -dr com.apple.quarantine "/Applications/RulKey.app"
   ```
3. Grant **Accessibility** when asked (*System Settings → Privacy & Security → Accessibility*).
   The app retries every second, so no restart is needed.

A **V** / **E** icon appears in the menu bar. **⌥Z** toggles Vietnamese/English.

## Features

| | OpenKey | RulKey |
|---|---|---|
| Telex, VNI, Unicode output | ✓ | ✓ |
| Modern / classic tone placement (oà ↔ òa) | ✓ | ✓ |
| Free tone order, automatic tone re-placement | ✓ | ✓ |
| Double key to undo (`ass` → `as`, `ww` → `w`) | ✓ | ✓ |
| Spelling check: leave English words alone (`class`, `google`, `with`) | ✓ | ✓ |
| Restore raw keys when the word is not Vietnamese (`tesst ` → `test `) | ✓ | ✓ |
| `uo` + horn → `ươ` (`nguwoif` → `người`) | ✓ | ✓ |
| Browser address-bar autocomplete fix | ✓ | ✓ |
| Launch at login | ✓ | ✓ (macOS 13+) |
| Menu bar V/E, ⌥Z, saved preferences | ✓ | ✓ |
| Macros, per-app smart switch, TCVN3/VNI-Windows charsets, converter | ✓ | not yet |

## Build from source

Requirements: Apple Silicon Mac, Xcode command line tools, Rust (`rustup`), Python 3.

```bash
./toolchain/setup.sh     # clone pinned Rul, apply the macOS backend patch, cargo build
./test.sh                # engine regression tests (keystrokes via stdin)
./build.sh               # src/*.py -> build/openkey.rls -> build/RulKey.app
open "build/RulKey.app"
```

`./build.sh --from-dist` compiles the checked-in `dist/openkey.rls` instead, without Python.
CI fails if `dist/openkey.rls` does not match what `src/` generates.

### Why a toolchain patch?

Upstream Rul targets Linux. RulKey needs the macOS backend added for this project: a Mach-O
writer, the `aarch64-macos` target, `rul bundle` (Info.plist, ad-hoc signing, `--agent` menu-bar
apps) and C callbacks (`ffi … lib="rulcb"`). Until that lands upstream it lives in
[toolchain/rul-macos.patch](toolchain/rul-macos.patch), applied on top of the commit in
[toolchain/RUL_COMMIT](toolchain/RUL_COMMIT). Rul is MIT/Apache-2.0 licensed.

## Layout

```
tools/rulc.py          small DSL compiler: Python -> Rul .rls (vars, if/while, funcs, regions, FFI, callbacks)
src/engine.py          Telex/VNI engine (word buffer, tone placement, diff into backspaces + new text)
src/engine_test.py     CLI harness: reads keys from stdin, simulates the screen, prints UTF-8
src/app.py             menu-bar app: NSStatusItem, CGEventTap, Unicode key events
dist/openkey.rls       generated Rul assembly of the app (checked in)
tests/cases.txt        engine cases (`input|expected`, leading `!` = VNI, `<` = backspace)
toolchain/             pinned Rul commit + macOS backend patch + setup script
assets/                app icon (assets/make_icon.py draws it with Pillow, no fonts)
scripts/               release packaging, signing and notarization
```

**Engine.** The current word is an array of composed characters (base letter + hat/horn/breve/
stroke + tone + case). For every key it snapshots the rendered text, applies the key, re-places the
tone by spelling rules, renders again and diffs against the snapshot. If only the typed letter was
appended, the original key passes through; otherwise it is swallowed and replaced by `n`
backspaces plus the new tail. On a word break, a word that was transformed but is not valid
Vietnamese is replaced by the raw keys.

**App.** `on_event` is a Rul function exported as a C function pointer and registered with
`CGEventTapCreate`. All keys, original and generated, are re-posted through
`CGEventTapPostEvent` so their order is kept under fast typing. `main` runs its own Cocoa event
loop; menu items target an `NSMutableArray` with action `addObject:`, and the loop reads that array.

## Contributing

Issues and PRs are welcome. Please add a case to `tests/cases.txt` for engine changes and run
`./test.sh`. After editing `src/`, regenerate `dist/openkey.rls` with
`python3 src/app.py dist/openkey.rls`. Debug logging: `OPENKEY_DEBUG=1 ./build.sh` writes key
events to `/tmp/openkey-rul.log`.

## Credits & license

Inspired by [OpenKey](https://github.com/tuyenvm/OpenKey) by Tuyen Mai (GPL-3.0). This is an independent rewrite; no OpenKey source code is included.
RulKey is released under the [GNU GPL v3](LICENSE).

---

## Tiếng Việt

Bộ gõ Tiếng Việt cho macOS (Apple Silicon), viết lại [OpenKey](https://github.com/tuyenvm/OpenKey)
bằng ngôn ngữ [Rul](https://rul-lang.org/). Toàn bộ app biên dịch thành một file Mach-O arm64
khoảng 80 KB.

### Cài đặt

1. Tải `RulKey-<phiên bản>.zip` ở [Releases](https://github.com/StinglessScript/openkey-rul/releases),
   giải nén, chép **RulKey.app** vào `/Applications`.
2. Bản phát hành **chưa được Apple công chứng** (cần tài khoản Apple Developer trả phí, xem
   [docs/SIGNING.md](docs/SIGNING.md)) nên lần đầu macOS sẽ chặn. Mở app một lần, rồi vào
   *Cài đặt hệ thống → Quyền riêng tư & Bảo mật* bấm **Vẫn mở**, hoặc chạy lệnh `xattr` ở trên.
3. Cấp quyền **Trợ năng (Accessibility)** khi được hỏi. App tự thử lại mỗi giây, không cần khởi động lại.

Biểu tượng **V** / **E** hiện trên thanh menu; **⌥Z** để chuyển Việt/Anh. Menu có: Telex/VNI,
đặt dấu kiểu mới, sửa lỗi gợi ý trình duyệt, khởi động cùng macOS.

### Build

```bash
./toolchain/setup.sh && ./test.sh && ./build.sh
```

Đóng góp: thêm ca kiểm thử vào `tests/cases.txt`, chạy `./test.sh`, sinh lại `dist/openkey.rls`.
