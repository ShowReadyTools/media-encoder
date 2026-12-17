# macOS signing and notarization (optional)

Unsigned builds work, but macOS warns on first launch: users right-click the app
and choose **Open**, or run `xattr -dr com.apple.quarantine "/Applications/App.app"`.
That's fine for a group of colleagues.

To remove the warning you need an Apple Developer account ($99/year) and a
**Developer ID Application** certificate. Then add these as **organization
secrets** (Org settings → Secrets and variables → Actions) so every app can use them:

| Secret | What |
|---|---|
| `MACOS_CERT_P12_BASE64` | The certificate exported from Keychain as .p12, then `base64 -i cert.p12 \| pbcopy` |
| `MACOS_CERT_PASSWORD` | The .p12 export password |
| `MACOS_NOTARY_APPLE_ID` | Apple ID email |
| `MACOS_NOTARY_PASSWORD` | An app-specific password from appleid.apple.com |
| `MACOS_NOTARY_TEAM_ID` | Your 10-character team ID |

The release workflow signs and notarizes any `dist/*.app` automatically when
`MACOS_CERT_P12_BASE64` is set. Secrets are never exposed to PRs from forks.
Script apps (a folder of .py/.command files) aren't signed; wrap them in an
`.app` first if you want that.
