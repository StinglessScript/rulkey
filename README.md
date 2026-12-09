# RulKey

<img src="assets/AppIcon.png" width="128" align="right" alt="RulKey icon">

**Vietnamese input method for macOS, written in [Rul](https://rul-lang.org/).**
The whole app (Telex/VNI engine, keyboard event tap, menu bar) compiles to one ~80 KB arm64
binary. No Objective-C, Swift or C.

[Tiếng Việt bên dưới ↓](#tiếng-việt)

[![CI](https://github.com/StinglessScript/rulkey/actions/workflows/ci.yml/badge.svg)](https://github.com/StinglessScript/rulkey/actions/workflows/ci.yml)
GPL-3.0 · Apple Silicon · macOS 11+

## Install

1. Download `RulKey-<version>.zip` from [Releases](https://github.com/StinglessScript/rulkey/releases),
   unzip, move **RulKey.app** to `/Applications`.
2. Builds are not notarized yet ([why](docs/SIGNING.md)): open the app once, then click
   **Open Anyway** in *System Settings → Privacy & Security*, or run
   `xattr -dr com.apple.quarantine /Applications/RulKey.app`.
3. Allow **Accessibility** when asked.

**V** / **E** in the menu bar shows the mode; **⌥Z** toggles Vietnamese/English.

## Features

Telex and VNI · Unicode · modern/classic tone placement (oà ↔ òa) · free tone order ·
double key to undo (`ass` → `as`) · English words left alone and restored (`tesst ` → `test `) ·
`nguwoif` → `người` · browser address-bar fix · launch at login.

## Source

```
src/engine.py        Telex/VNI engine
src/app.py           menu-bar app: status item, event tap, Unicode key output
src/engine_test.py   test harness (keys on stdin -> text)
tests/cases.txt      test cases
```

The code is written with [rulc](https://github.com/StinglessScript/rulc), a small Python DSL
that compiles to Rul assembly; rulc also carries the macOS backend for the Rul compiler.
Python is only used at build time.

## Build

Apple Silicon Mac, Rust (`rustup`), Python 3.

```bash
make setup    # fetch + build the tools (rulc, rul) into .toolchain/, once
make test     # engine tests
make build    # -> build/RulKey.app
```

Debug log: `RULKEY_DEBUG=1 make build` writes key events to `/tmp/rulkey.log`.

## License

[GPL-3.0](LICENSE)

---

## Tiếng Việt

Bộ gõ Tiếng Việt cho macOS (Apple Silicon), viết bằng ngôn ngữ [Rul](https://rul-lang.org/).

**Cài đặt:** tải `RulKey-<phiên bản>.zip` ở [Releases](https://github.com/StinglessScript/rulkey/releases),
chép **RulKey.app** vào `/Applications`. Bản chưa được Apple công chứng: mở một lần rồi vào
*Cài đặt hệ thống → Quyền riêng tư & Bảo mật* bấm **Vẫn mở**, sau đó cấp quyền **Trợ năng**.

**V** / **E** trên thanh menu cho biết đang gõ Việt hay Anh; **⌥Z** để chuyển.

**Build:** `make setup test build`
