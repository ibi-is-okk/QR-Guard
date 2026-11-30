"""Download the pinned Tranco list and build the known-good domain allowlist.

    python scripts/build_allowlist.py

Tranco (https://tranco-list.eu, Le Pochat et al., NDSS 2019) ranks sites by combining
several popularity providers over 30 days, which makes it far harder to manipulate than
any single top-sites list. The list ID is pinned in params.yaml (allowlist.tranco_list_id).

Outputs:
  data/allowlist/tranco_top10k.txt   top `top_n` registered domains, one per line, rank order
  data/allowlist/tranco_meta.json    list ID, creation date, source URL, counts
  models/allowlist.json              what qrguard_ml loads at inference (config + domains)
The download is skipped when data/allowlist already holds the pinned list.
"""
import csv
import io
import json
import urllib.request
from datetime import datetime, timezone

from common import DATA_DIR, MODELS_DIR, load_params
from qrguard_ml.allowlist import EXCLUDED_HOSTS, registered_domain

API = "https://tranco-list.eu/api/lists/id/{list_id}"
DOWNLOAD = "https://tranco-list.eu/download/{list_id}/{n}"
OUT_DIR = DATA_DIR / "allowlist"
LIST_FILE = OUT_DIR / "tranco_top10k.txt"
META_FILE = OUT_DIR / "tranco_meta.json"


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "qrguard-ml-pipeline"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def download(list_id: str, top_n: int) -> dict:
    info = json.loads(fetch(API.format(list_id=list_id)))
    # Fetch a margin above top_n: a few entries collapse onto the same registered domain.
    n = int(top_n * 1.2)
    rows = csv.reader(io.StringIO(fetch(DOWNLOAD.format(list_id=list_id, n=n)).decode("utf-8")))
    domains, seen = [], set()
    for rank, name in rows:
        reg = registered_domain(name.strip().lower())
        if reg and reg not in seen:
            seen.add(reg)
            domains.append((int(rank), reg))
        if len(domains) == top_n:
            break
    assert len(domains) == top_n, f"only {len(domains)} registered domains in the first {n} Tranco entries"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    LIST_FILE.write_text("".join(f"{reg}\n" for _, reg in domains), encoding="utf-8")
    meta = {"source": "Tranco", "list_id": list_id, "created_on": info.get("created_on"),
            "configuration": info.get("configuration"), "download_url": DOWNLOAD.format(list_id=list_id, n=n),
            "top_n": top_n, "ranks": [r for r, _ in domains],
            "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    META_FILE.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return meta


def main():
    cfg = load_params()["allowlist"]
    list_id, top_n = str(cfg["tranco_list_id"]), int(cfg["top_n"])
    meta = json.loads(META_FILE.read_text()) if META_FILE.exists() else {}
    if meta.get("list_id") == list_id and meta.get("top_n") == top_n and LIST_FILE.exists():
        print(f"Tranco list {list_id} (top {top_n}) already downloaded")
    else:
        meta = download(list_id, top_n)
        print(f"Downloaded Tranco list {list_id} created {meta['created_on']}: top {top_n} registered domains")

    domains = LIST_FILE.read_text(encoding="utf-8").split()
    excluded = sorted(d for d in domains if d in EXCLUDED_HOSTS)
    allowlist = {
        "enabled": bool(cfg["enabled"]),
        "source": f"Tranco top {top_n:,}",
        "list_id": list_id,
        "created_on": meta.get("created_on"),
        "top_n": top_n,
        # rank = position among registered domains (1-based), shown in the explanation
        "domains": {d: i + 1 for i, d in enumerate(domains)} if cfg["enabled"] else {},
    }
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    (MODELS_DIR / "allowlist.json").write_text(json.dumps(allowlist), encoding="utf-8")
    print(f"models/allowlist.json: enabled={allowlist['enabled']}, {len(allowlist['domains'])} domains; "
          f"{len(excluded)} of them are user-content platforms that are never trusted: {', '.join(excluded[:15])}"
          + (" ..." if len(excluded) > 15 else ""))


if __name__ == "__main__":
    main()
