"""Save today's OpenPhish community feed to ml/data/fresh/openphish_<date>.txt.

These URLs are used for the generalization test: models never saw them in training.
"""
import sys
import urllib.request
from datetime import date

from common import DATA_DIR

FEED_URL = "https://openphish.com/feed.txt"


def main() -> int:
    out_dir = DATA_DIR / "fresh"
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"openphish_{date.today().isoformat()}.txt"
    request = urllib.request.Request(FEED_URL, headers={"User-Agent": "QRGuard-coursework/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            text = response.read(20_000_000).decode("utf-8", errors="replace")
    except Exception as exc:
        print(f"OpenPhish download failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    urls = sorted({line.strip() for line in text.splitlines() if line.strip().lower().startswith(("http://", "https://"))})
    if not urls:
        print("OpenPhish feed was empty.", file=sys.stderr)
        return 1
    target.write_text("\n".join(urls) + "\n", encoding="utf-8")
    print(f"Saved {len(urls)} URLs to {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
