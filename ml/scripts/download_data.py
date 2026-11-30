"""Download the raw URL datasets into ml/data/raw/.

Sources (all free):
  kaggle     sid321axn/malicious-urls-dataset -> malicious_phish.csv  (required)
             Kaggle API (needs credentials), then kagglehub (public, no account).
  phiusiil   PhiUSIIL Phishing URL dataset (UCI id 967) -> phiusiil.csv  (required)
             Fetched from the authors' Mendeley Data copy (DOI 10.17632/shwpxscxy2.2,
             SHA-256 checked) because the UCI server served ~4 KB/s in testing;
             UCI's CSV and zip endpoints are the fallback.
  phishtank  PhishTank verified online feed -> phishtank_online_valid.csv  (optional;
             skipped with a note if it fails or needs a key)

URLhaus bulk exports are not used: since 21 Oct 2026 abuse.ch requires an Auth-Key
for file exports (the endpoint returns 410 Gone without one).

Existing files are kept, so re-running never silently changes a snapshot.
Delete a file to re-download it.
"""
import io
import shutil
import sys
import zipfile
from pathlib import Path

import httpx

from common import DATA_DIR

RAW = DATA_DIR / "raw"
HEADERS = {"User-Agent": "QRGuard-coursework/1.0"}

KAGGLE_DATASET = "sid321axn/malicious-urls-dataset"
KAGGLE_FILE = RAW / "malicious_phish.csv"
PHIUSIIL_MENDELEY = ("https://data.mendeley.com/public-files/datasets/shwpxscxy2/files/"
                     "efc8e181-6ed0-41c5-960c-ed1377367b24/file_downloaded")
PHIUSIIL_SHA256 = "a236549cd369cd80bd478ff8e1779cbf44c58d5c3f79f7a51a1adbed7d06d1c6"
PHIUSIIL_CSV ="https://archive.ics.uci.edu/static/public/967/data.csv"
PHIUSIIL_ZIP = "https://archive.ics.uci.edu/static/public/967/phiusiil+phishing+url+dataset.zip"
PHIUSIIL_FILE = RAW / "phiusiil.csv"
PHISHTANK_URL = "http://data.phishtank.com/data/online-valid.csv"
PHISHTANK_FILE = RAW / "phishtank_online_valid.csv"


def fetch(url: str, label: str) -> bytes:
    """Stream a download with progress, so a slow server is visible rather than silent."""
    buf, step = io.BytesIO(), 10_000_000
    with httpx.stream("GET", url, headers=HEADERS, follow_redirects=True,
                      timeout=httpx.Timeout(30, read=120)) as response:
        response.raise_for_status()
        for chunk in response.iter_bytes():
            before = buf.tell()
            buf.write(chunk)
            if buf.tell() // step > before // step:
                print(f"  {label}: {buf.tell() / 1e6:.0f} MB", flush=True)
    return buf.getvalue()


def kaggle() -> None:
    errors = []
    try:
        from kaggle.api.kaggle_api_extended import KaggleApi

        api = KaggleApi()
        api.authenticate()
        api.dataset_download_files(KAGGLE_DATASET, path=str(RAW), unzip=True, quiet=False)
    except (Exception, SystemExit) as exc:  # kaggle exits on missing credentials
        errors.append(f"Kaggle API: {type(exc).__name__}: {exc}")
    if not KAGGLE_FILE.exists():
        try:
            import kagglehub

            folder = Path(kagglehub.dataset_download(KAGGLE_DATASET))
            shutil.copyfile(next(folder.rglob(KAGGLE_FILE.name)), KAGGLE_FILE)
        except Exception as exc:
            errors.append(f"kagglehub: {type(exc).__name__}: {exc}")
    if not KAGGLE_FILE.exists():
        raise RuntimeError(
            "; ".join(errors) + f"\nManual: download https://www.kaggle.com/datasets/{KAGGLE_DATASET}, "
            f"unzip, and put {KAGGLE_FILE.name} at {KAGGLE_FILE}")


def phiusiil() -> None:
    import hashlib

    for label, url in (("PhiUSIIL (Mendeley)", PHIUSIIL_MENDELEY), ("PhiUSIIL (UCI CSV)", PHIUSIIL_CSV)):
        try:
            data = fetch(url, label)
            if not data[:200].lstrip(b"\xef\xbb\xbf").startswith(b"FILENAME,URL"):
                raise RuntimeError("unexpected CSV header")
            if url == PHIUSIIL_MENDELEY and hashlib.sha256(data).hexdigest() != PHIUSIIL_SHA256:
                raise RuntimeError("SHA-256 mismatch with the published Mendeley hash")
            PHIUSIIL_FILE.write_bytes(data)
            return
        except Exception as exc:
            print(f"  {label} failed ({type(exc).__name__}: {exc})", flush=True)
    data = fetch(PHIUSIIL_ZIP, "PhiUSIIL zip")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        member = next(n for n in archive.namelist() if n.lower().endswith(".csv"))
        with archive.open(member) as src, open(PHIUSIIL_FILE, "wb") as dst:
            shutil.copyfileobj(src, dst)


def phishtank() -> None:
    data = fetch(PHISHTANK_URL, "PhishTank")
    if not data.startswith(b"phish_id,url"):
        raise RuntimeError("unexpected response (feed may now require an application key)")
    PHISHTANK_FILE.write_bytes(data)


SOURCES = [  # (name, target, function, required)
    ("Kaggle malicious_phish", KAGGLE_FILE, kaggle, True),
    ("UCI PhiUSIIL", PHIUSIIL_FILE, phiusiil, True),
    ("PhishTank online-valid", PHISHTANK_FILE, phishtank, False),
]


def main() -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    failed = False
    for name, target, fn, required in SOURCES:
        if target.exists():
            print(f"{name}: {target.name} already present; keeping it.")
            continue
        try:
            fn()
            print(flush=True); print(f"{name}: saved {target.name} ({target.stat().st_size / 1e6:.1f} MB)")
        except Exception as exc:
            if required:
                print(f"{name}: FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
                failed = True
            else:
                print(f"{name}: skipped ({type(exc).__name__}: {exc})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
