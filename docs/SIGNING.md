# Code signing & notarization

## Current state

Release builds are **ad-hoc signed** by `rul bundle` (designated requirement = bundle id, so the
Accessibility permission survives updates). They are not notarized, so Gatekeeper blocks the first
launch of a downloaded copy; users click *Open Anyway* or remove the quarantine attribute.

## Is there free signing for open source?

Not for macOS, as of December 2026:

- Notarization requires an **Apple Developer Program** membership (US$99/year). Apple waives the fee
  only for nonprofit organizations, accredited educational institutions and government entities —
  not for individual open-source developers.
- Free OSS signing programs such as SignPath Foundation are built around Windows code signing;
  an Apple Developer ID certificate can only be issued by Apple to a program member.
- Homebrew stops accepting casks that fail Gatekeeper checks, so a Homebrew cask also needs a
  signed, notarized build.

Options: pay for a Developer ID personally, have a nonprofit (fiscal host) apply for a fee waiver
and enroll as an organization, or keep shipping ad-hoc builds with instructions.

## Enabling signing in CI

The release workflow signs and notarizes automatically once these repository secrets exist
(*Settings → Secrets and variables → Actions*):

| Secret | Value |
|---|---|
| `MACOS_CERT_P12` | `base64 -i DeveloperID.p12` of the exported **Developer ID Application** certificate + private key |
| `MACOS_CERT_PASSWORD` | password chosen when exporting the .p12 |
| `APPLE_ID` | Apple ID email of the developer account |
| `APPLE_TEAM_ID` | 10-character Team ID (developer.apple.com → Membership) |
| `APPLE_APP_PASSWORD` | app-specific password from appleid.apple.com |

Steps:

1. Enroll in the Apple Developer Program.
2. In Xcode → Settings → Accounts → Manage Certificates, create a **Developer ID Application**
   certificate. Export it from Keychain Access as `.p12` with a password.
3. Add the secrets above, then push a tag: `git tag v1.0.1 && git push origin v1.0.1`.

`scripts/sign-and-package.sh` then re-signs with hardened runtime and a secure timestamp, submits
the zip to `notarytool`, staples the ticket and publishes the zip. No entitlements are needed:
the event tap relies on the user's Accessibility grant.

Note: switching from ad-hoc to Developer ID changes the app's designated requirement, so users
must re-enable OpenKey Rul in *Accessibility* once after updating.
