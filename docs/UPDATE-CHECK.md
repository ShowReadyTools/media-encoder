# Telling users about new versions

Every release lives at `https://api.github.com/repos/ShowReadyTools/APP/releases/latest`.
On launch, the app fetches it, compares `tag_name` with its own version, and
shows a "New version available" link to `html_url` if it's newer. No server,
no accounts: GitHub allows 60 unauthenticated API calls per hour per IP, which
is plenty for a check at launch.

Don't auto-download and replace the app. Show the link and let the user decide.

## Python (stdlib only)

```python
import json, urllib.request
from pathlib import Path

REPO = "ShowReadyTools/APP"  # e.g. "my-tools/media-encoder"

def current_version() -> str:
    f = Path(__file__).resolve().parent / "VERSION"   # written by scripts/build.sh
    return f.read_text().strip() if f.exists() else "dev"

def _parse(v: str):
    v = v.lstrip("v").split("-")[0]
    return tuple(int(x) for x in v.split(".") if x.isdigit())

def check_for_update(timeout=3):
    """Returns (latest_tag, url) if a newer release exists, else None. Never raises."""
    mine = current_version()
    if mine == "dev":
        return None
    try:
        req = urllib.request.Request(
            f"https://api.github.com/repos/{REPO}/releases/latest",
            headers={"Accept": "application/vnd.github+json", "User-Agent": REPO})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            rel = json.load(r)
        if _parse(rel["tag_name"]) > _parse(mine):
            return rel["tag_name"], rel["html_url"]
    except Exception:
        pass   # offline, rate-limited, etc.: stay quiet
    return None
```

## Swift

```swift
struct Release: Decodable { let tag_name: String; let html_url: URL }

func checkForUpdate(repo: String) async -> Release? {
    let mine = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "0"
    var req = URLRequest(url: URL(string: "https://api.github.com/repos/\(repo)/releases/latest")!)
    req.setValue("application/vnd.github+json", forHTTPHeaderField: "Accept")
    req.timeoutInterval = 3
    guard let (data, _) = try? await URLSession.shared.data(for: req),
          let rel = try? JSONDecoder().decode(Release.self, from: data) else { return nil }
    let latest = rel.tag_name.trimmingCharacters(in: CharacterSet(charactersIn: "v"))
    return latest.compare(mine, options: .numeric) == .orderedDescending ? rel : nil
}
```

For a full in-app updater on a native Mac app, look at [Sparkle](https://sparkle-project.org);
it needs signed builds (see SIGNING.md).
