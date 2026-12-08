#!/bin/sh
# Packages build/OpenKey Rul.app as build/OpenKey-Rul-<version>.zip.
# With Developer ID secrets in the environment it re-signs (hardened runtime), notarizes and
# staples; otherwise it keeps the ad-hoc signature made by `rul bundle`.
#   MACOS_CERT_P12        base64 of the exported "Developer ID Application" .p12
#   MACOS_CERT_PASSWORD   password of that .p12
#   APPLE_ID, APPLE_TEAM_ID, APPLE_APP_PASSWORD   notarytool credentials (app-specific password)
set -e
cd "$(dirname "$0")/.."
APP="build/OpenKey Rul.app"
VERSION="$(cat VERSION)"
ZIP="build/OpenKey-Rul-$VERSION.zip"
NOTES=build/RELEASE_NOTES.md
rm -f "$ZIP"

if [ -n "$MACOS_CERT_P12" ] && [ -n "$APPLE_TEAM_ID" ]; then
  echo "== Developer ID signing"
  KC="$RUNNER_TEMP/signing.keychain-db"
  KCPASS="$(uuidgen)"
  echo "$MACOS_CERT_P12" | base64 --decode > "$RUNNER_TEMP/cert.p12"
  security create-keychain -p "$KCPASS" "$KC"
  security set-keychain-settings -lut 3600 "$KC"
  security unlock-keychain -p "$KCPASS" "$KC"
  security import "$RUNNER_TEMP/cert.p12" -k "$KC" -P "$MACOS_CERT_PASSWORD" -T /usr/bin/codesign
  security set-key-partition-list -S apple-tool:,apple: -s -k "$KCPASS" "$KC" >/dev/null
  security list-keychains -d user -s "$KC" $(security list-keychains -d user | tr -d '"')
  IDENTITY="$(security find-identity -v -p codesigning "$KC" | grep 'Developer ID Application' | head -1 | sed -E 's/.*"(.*)"/\1/')"
  [ -n "$IDENTITY" ] || { echo "no Developer ID Application identity in the .p12"; exit 1; }
  codesign --force --options runtime --timestamp --sign "$IDENTITY" "$APP"
  codesign --verify --deep --strict --verbose=2 "$APP"
  ditto -c -k --keepParent "$APP" "$ZIP"
  xcrun notarytool submit "$ZIP" --apple-id "$APPLE_ID" --team-id "$APPLE_TEAM_ID" \
    --password "$APPLE_APP_PASSWORD" --wait
  xcrun stapler staple "$APP"
  rm -f "$ZIP"
  ditto -c -k --keepParent "$APP" "$ZIP"
  SIGNED=1
else
  echo "== No Developer ID secrets: shipping the ad-hoc signed build"
  ditto -c -k --keepParent "$APP" "$ZIP"
  SIGNED=0
fi

(cd build && shasum -a 256 "$(basename "$ZIP")" > SHA256SUMS)

{
  echo "Vietnamese input method for macOS (Apple Silicon, macOS 13+), written in Rul."
  echo
  if [ "$SIGNED" = 1 ]; then
    echo "Signed with Developer ID and notarized by Apple: unzip, move **OpenKey Rul.app** to /Applications and open it."
  else
    echo "**This build is not notarized** (the project has no paid Apple Developer ID yet), so macOS blocks the first launch:"
    echo
    echo "1. Unzip and move **OpenKey Rul.app** to /Applications."
    echo "2. Open it once, then go to *System Settings → Privacy & Security* and click **Open Anyway**,"
    echo "   or run: \`xattr -dr com.apple.quarantine \"/Applications/OpenKey Rul.app\"\`"
    echo "3. Grant *Accessibility* when asked."
    echo
    echo "Bản này chưa được Apple công chứng: giải nén, chép vào /Applications, mở một lần rồi vào"
    echo "*Cài đặt hệ thống → Quyền riêng tư & Bảo mật* bấm **Vẫn mở**, sau đó cấp quyền *Trợ năng*."
  fi
  echo
  echo "SHA-256: \`$(cut -d' ' -f1 build/SHA256SUMS)\`"
} > "$NOTES"
echo "-> $ZIP"
