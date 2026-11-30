"""Merge, clean, de-bias, balance and hostname-disjointly split the URL sources.

Sources (ml/data/raw): Kaggle malicious_phish (benign/phishing/malware; defacement dropped),
PhiUSIIL (label 1 = legitimate, 0 = phishing; checked against the data), PhishTank
online-valid (all phishing, optional).

Held-out: every URL and host in ml/data/fresh/openphish_*.txt is removed, and PhishTank
reports from the `holdout_gap_days` before the first snapshot onwards are dropped,
so the fresh snapshot stays a clean generalization test.

Shortcut controls (see prepare_stats.json):
  * normalize_for_model: no scheme, no "www.", lower-cased (PhiUSIIL is all lower-case).
  * URL shorteners / QR redirect services dropped: the backend resolves redirects first,
    and the URL text says nothing about the destination.
  * at most `max_per_host` URLs per host and class, so a few hosts (docs.google.com,
    qrco.de, ...) cannot turn into "this host means phishing".
  * the share of bare host-only URLs is equal in both classes (PhiUSIIL benign URLs are
    100% homepages, Kaggle benign URLs almost never are).
  * the malicious class mixes sources under per-source caps.

Output: ml/data/processed/{train,val,test}.csv (url,label,source) and
ml/reports/prepare_stats.json.
"""
import json
import re
from datetime import date, timedelta

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit

from common import DATA_DIR, REPORTS_DIR, load_fresh_urls, load_params
from qrguard_ml.features import SHORTENERS, _split, normalize_for_model, registered_domain

KAGGLE_LABELS = {"benign": 0, "phishing": 1, "malware": 1}  # defacement is dropped
RAW = DATA_DIR / "raw"


def fresh_snapshot_date():
    dates = [date.fromisoformat(m.group(1)) for p in (DATA_DIR / "fresh").glob("openphish_*.txt")
             if (m := re.search(r"(\d{4}-\d{2}-\d{2})", p.name))]
    return min(dates) if dates else None


def load_sources(gap_days, stats):
    frames = []
    kg = pd.read_csv(RAW / "malicious_phish.csv", dtype=str, keep_default_na=False)
    kg = kg[kg["type"].isin(KAGGLE_LABELS)]
    frames.append(pd.DataFrame({"source": "kaggle", "raw": kg["url"], "label": kg["type"].map(KAGGLE_LABELS)}))

    ph = pd.read_csv(RAW / "phiusiil.csv", usecols=["URL", "label"], keep_default_na=False, encoding_errors="replace")
    # Verify the label convention instead of assuming it: well-known sites must be label 1.
    known = ph[ph["URL"].str.lower().str.fullmatch(r"https?://(www\.)?(wikipedia\.org|bbc\.co\.uk|github\.com|"
                                                    r"microsoft\.com|apple\.com|cnn\.com|nasa\.gov|mit\.edu)/?")]
    assert len(known) and known["label"].mean() > 0.9, "PhiUSIIL label convention changed (expected 1 = legitimate)"
    frames.append(pd.DataFrame({"source": "phiusiil", "raw": ph["URL"], "label": 1 - ph["label"].astype(int)}))
    stats["phiusiil_label_check"] = {"well_known_rows": int(len(known)), "share_label_1": float(known["label"].mean())}

    pt_file = RAW / "phishtank_online_valid.csv"
    if pt_file.exists():
        pt = pd.read_csv(pt_file, keep_default_na=False)
        snapshot = fresh_snapshot_date()
        if snapshot is not None:
            cutoff = pd.Timestamp(snapshot - timedelta(days=gap_days), tz="UTC")
            submitted = pd.to_datetime(pt["submission_time"], utc=True, errors="coerce")
            stats["phishtank_dropped_near_holdout"] = int((submitted >= cutoff).sum())
            pt = pt[submitted < cutoff]
        frames.append(pd.DataFrame({"source": "phishtank", "raw": pt["url"], "label": 1}))
    else:
        stats["phishtank_dropped_near_holdout"] = None
    df = pd.concat(frames, ignore_index=True)
    df["label"] = df["label"].astype(int)
    return df


def diagnostics(df):
    """Per class/source signals that would be shortcuts if they differed only by source."""
    d = df.assign(bare=df["url"] == df["host"], length=df["url"].str.len(),
                  tld=df["host"].str.rsplit(".", n=1).str[-1])
    out = {}
    for (label, source), g in d.groupby(["label", "source"]):
        out[f"{'malicious' if label else 'legitimate'}/{source}"] = {
            "n": int(len(g)), "bare_share": round(float(g["bare"].mean()), 3),
            "median_length": float(g["length"].median()), "p90_length": float(g["length"].quantile(0.9)),
            "top_tlds": {k: round(float(v), 3) for k, v in g["tld"].value_counts(normalize=True).head(5).items()},
        }
    for label, g in d.groupby("label"):
        out[f"{'malicious' if label else 'legitimate'}/ALL"] = {
            "n": int(len(g)), "bare_share": round(float(g["bare"].mean()), 3),
            "median_length": float(g["length"].median()), "p90_length": float(g["length"].quantile(0.9)),
            "top_tlds": {k: round(float(v), 3) for k, v in g["tld"].value_counts(normalize=True).head(5).items()},
        }
    return out


def allocate(available: dict, caps: dict, n: int) -> dict:
    """Rows per source: each at most cap*n and what exists; topped up toward n within caps."""
    alloc = {s: min(available[s], int(caps.get(s, 1.0) * n)) for s in available}
    total = sum(alloc.values())
    if total > n:  # shrink proportionally
        alloc = {s: int(a * n / total) for s, a in alloc.items()}
    return alloc


def main():
    params = load_params()["prepare"]
    seed = params["seed"]
    stats = {}
    df = load_sources(params["holdout_gap_days"], stats)
    stats["raw_rows_per_source_class"] = {f"{s}/{l}": int(n) for (s, l), n in df.groupby(["source", "label"]).size().items()}

    df["url"] = df["raw"].map(normalize_for_model)
    df["host"] = df["url"].map(lambda u: _split(u)[0])
    df = df[(df["url"] != "") & (df["host"] != "")]

    short = df["host"].isin(SHORTENERS) | df["host"].map(registered_domain).isin(SHORTENERS)
    stats["dropped_shorteners"] = int(short.sum())
    df = df[~short]

    fresh = [normalize_for_model(u) for u in load_fresh_urls()]
    fresh_hosts = {_split(u)[0] for u in fresh}
    in_fresh = df["url"].isin(set(fresh)) | df["host"].isin(fresh_hosts)
    stats["dropped_fresh_overlap"] = int(in_fresh.sum())
    stats["fresh_holdout"] = {"urls": len(fresh), "hosts": len(fresh_hosts)}
    df = df[~in_fresh]

    conflicting = df.groupby("url")["label"].nunique()
    conflicting = set(conflicting[conflicting > 1].index)
    stats["dropped_conflicting_urls"] = len(conflicting)
    df = df[~df["url"].isin(conflicting)].drop_duplicates("url")

    before = len(df)
    df = (df.sample(frac=1.0, random_state=seed)
            .groupby(["host", "label"], group_keys=False).head(params["max_per_host"]))
    stats["dropped_by_host_cap"] = before - len(df)
    df["bare"] = df["url"] == df["host"]
    stats["after_cleaning_per_source_class"] = {f"{s}/{l}": int(n) for (s, l), n in df.groupby(["source", "label"]).size().items()}
    print("After cleaning:", stats["after_cleaning_per_source_class"])

    mal_pool, ben_pool = df[df["label"] == 1], df[df["label"] == 0]
    n = params["max_total"] // 2
    for _ in range(3):  # shrink n if the benign side cannot match the malicious bare share
        alloc = allocate(mal_pool["source"].value_counts().to_dict(), params["malicious_source_caps"], n)
        malicious = pd.concat([mal_pool[mal_pool["source"] == s].sample(k, random_state=seed) for s, k in alloc.items()])
        n = len(malicious)
        share = float(malicious["bare"].mean())
        n_bare = round(share * n)
        bare_pool, path_pool = ben_pool[ben_pool["bare"]], ben_pool[~ben_pool["bare"]]
        if len(path_pool) >= n - n_bare:
            break
        n = int(len(path_pool) / (1 - share))
    benign_path = path_pool.sample(n - n_bare, random_state=seed)
    benign_bare = bare_pool.sample(min(n_bare, len(bare_pool)), random_state=seed)
    roots = pd.DataFrame(columns=df.columns)
    if len(benign_bare) < n_bare:  # top up with homepages of benign hosts
        candidates = sorted(set(ben_pool["host"]) - set(mal_pool["host"]) - set(df["url"]))
        picked = pd.Series(candidates).sample(min(n_bare - len(benign_bare), len(candidates)), random_state=seed)
        roots = pd.DataFrame({"source": "root_of_benign_host", "url": picked.values, "host": picked.values,
                              "label": 0, "bare": True})
    benign = pd.concat([benign_path, benign_bare, roots])
    stats["bare_share"] = {"malicious": round(share, 4), "legitimate": round(float(benign["bare"].mean()), 4),
                           "benign_roots_added": int(len(roots))}
    print("Bare-host share:", stats["bare_share"])

    data = pd.concat([malicious, benign]).sample(frac=1.0, random_state=seed).reset_index(drop=True)
    stats["final_per_source_class"] = {f"{s}/{l}": int(c) for (s, l), c in data.groupby(["source", "label"]).size().items()}
    stats["shortcut_diagnostics"] = diagnostics(data)
    print("Final per source/class:", stats["final_per_source_class"])
    for key, value in stats["shortcut_diagnostics"].items():
        print(f"  {key:32s} {value}")

    holdout = params["val_size"] + params["test_size"]
    train_idx, rest_idx = next(GroupShuffleSplit(n_splits=1, test_size=holdout, random_state=seed)
                               .split(data, groups=data["host"]))
    rest = data.iloc[rest_idx]
    val_idx, test_idx = next(GroupShuffleSplit(n_splits=1, test_size=params["test_size"] / holdout, random_state=seed)
                             .split(rest, groups=rest["host"]))
    splits = {"train": data.iloc[train_idx], "val": rest.iloc[val_idx], "test": rest.iloc[test_idx]}
    hosts = {name: set(part["host"]) for name, part in splits.items()}
    assert not (hosts["train"] & hosts["val"] or hosts["train"] & hosts["test"] or hosts["val"] & hosts["test"])
    assert not (set(data["url"]) & set(fresh)), "fresh OpenPhish URLs leaked into the splits"

    out_dir = DATA_DIR / "processed"
    out_dir.mkdir(parents=True, exist_ok=True)
    stats["splits"] = {}
    for name, part in splits.items():
        part[["url", "label", "source"]].to_csv(out_dir / f"{name}.csv", index=False)
        stats["splits"][name] = {
            "legitimate": int((part["label"] == 0).sum()), "malicious": int((part["label"] == 1).sum()),
            "hosts": len(hosts[name]),
            "per_source_class": {f"{s}/{l}": int(c) for (s, l), c in part.groupby(["source", "label"]).size().items()},
        }
        print(f"{name:5s}: {stats['splits'][name]}")
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "prepare_stats.json").write_text(json.dumps(stats, indent=2))


if __name__ == "__main__":
    np.random.seed(load_params()["prepare"]["seed"])
    main()
