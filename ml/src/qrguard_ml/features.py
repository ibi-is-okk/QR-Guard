"""Hand-crafted URL features for the classical models.

Everything here is pure string processing: no DNS, no HTTP, no WHOIS.

Every URL is normalised with `normalize_for_model` before features are computed
(scheme and a leading "www." removed, whole URL lower-cased). Training data and
live scans go through the same function, so a model cannot learn "has https://",
"starts with www." or "contains uppercase" (one training source is fully
lower-cased) as a shortcut for the class label.
"""
from __future__ import annotations

import ipaddress
import math
import re
from collections import Counter
from urllib.parse import urlsplit

_SCHEME_RE = re.compile(r"^[a-z][a-z0-9+.-]*://", re.I)

SUSPICIOUS_WORDS = (
    "login", "signin", "logon", "verify", "verification", "account", "update", "secure",
    "security", "bank", "banking", "confirm", "password", "passwd", "webscr", "wallet",
    "billing", "invoice", "suspend", "suspended", "unlock", "auth", "authenticate", "kyc",
    "reward", "prize", "bonus", "lucky", "otp", "pin", "support", "recover", "validate",
    "payment", "refund", "claim", "gift",
)

# TLDs that are cheap or free and show up disproportionately in phishing reports.
RISKY_TLDS = frozenset({
    "tk", "ml", "ga", "cf", "gq", "xyz", "top", "club", "online", "site", "website", "live",
    "icu", "buzz", "rest", "fit", "work", "click", "link", "support", "info", "monster",
    "shop", "store", "cam", "cyou", "sbs", "bond", "zip", "mov", "ru", "cn", "su", "pw",
    "ws", "cc", "vip", "loan", "win", "date", "download", "review", "country", "kim",
    "men", "party", "racing", "stream", "trade", "science", "gdn", "app", "page",
})

SHORTENERS = frozenset({
    "bit.ly", "goo.gl", "tinyurl.com", "t.co", "ow.ly", "is.gd", "buff.ly", "rebrand.ly",
    "cutt.ly", "shorturl.at", "rb.gy", "tiny.cc", "s.id", "t.ly", "bl.ink", "lnkd.in",
    "qrco.de", "qr.net", "shorte.st", "adf.ly", "v.gd", "x.co", "soo.gd", "clck.ru",
    "u.to", "trib.al", "snip.ly", "short.io", "bitly.com", "tr.im", "mcaf.ee", "su.pr",
    "2.gy", "urlz.fr", "linktr.ee", "qr.io", "me-qr.com",
    # QR-code redirect services (common in PhishTank's QR phishing reports)
    "q-r.to", "l.ead.me", "l.wl.co", "qr-codes.io", "scanned.page", "did.li", "flowcode.com",
    "zpr.io", "surl.li", "flow.page", "reurl.cc", "qrfy.io", "qr.link", "qrs.ly", "uqr.me",
    "qr1.be", "beaconstac.com", "qr-code-generator.com", "qrstud.io", "tiny.one", "shorturl.gg",
})

# Second-level public suffixes, so "meezanbank.com.pk" is one registered domain.
_SECOND_LEVEL = frozenset({
    "com.pk", "net.pk", "org.pk", "gov.pk", "edu.pk", "gob.pk", "web.pk", "biz.pk",
    "co.uk", "org.uk", "ac.uk", "gov.uk", "com.au", "net.au", "org.au", "co.in", "net.in",
    "org.in", "gov.in", "co.za", "com.br", "com.cn", "com.tr", "co.jp", "com.sa", "com.ae",
    "com.my", "com.sg", "co.nz", "com.mx", "com.ar", "com.ng", "co.id", "com.bd",
})

# Brand -> official registered domains. A URL that mentions the brand outside of
# these domains is a lookalike candidate.
BRANDS: dict[str, tuple[str, ...]] = {
    "paypal": ("paypal.com", "paypal.me", "paypalobjects.com"),
    "apple": ("apple.com", "icloud.com", "apple.co"),
    "microsoft": ("microsoft.com", "live.com", "office.com", "microsoftonline.com",
                  "outlook.com", "office365.com", "windows.net", "msn.com", "bing.com"),
    "google": ("google.com", "google.com.pk", "youtube.com", "gmail.com", "goo.gl",
               "googleusercontent.com", "gstatic.com", "googleapis.com", "blogger.com"),
    "facebook": ("facebook.com", "fb.com", "fb.me", "messenger.com", "meta.com"),
    "hbl": ("hbl.com", "hblibank.com.pk", "habibbank.com"),
    "meezan": ("meezanbank.com",),
    "jazzcash": ("jazzcash.com.pk",),
    "easypaisa": ("easypaisa.com.pk", "telenorbank.pk"),
    "ubl": ("ubldigital.com", "ubl.com.pk"),
    "mcb": ("mcb.com.pk",),
    "allied": ("abl.com",),
    "nadra": ("nadra.gov.pk",),
    "bisp": ("bisp.gov.pk",),
}
# Short brand names collide with ordinary words ("public" contains "ubl"), so
# they only count when they stand alone between non-letters.
_SHORT_BRANDS = frozenset({"apple", "hbl", "ubl", "mcb", "nadra", "bisp"})
_BRAND_PATTERNS = {
    brand: re.compile(rf"(?<![a-z]){brand}(?![a-z])" if brand in _SHORT_BRANDS else re.escape(brand))
    for brand in BRANDS
}
_LEET = str.maketrans({"0": "o", "1": "l", "3": "e", "4": "a", "5": "s", "7": "t", "$": "s", "@": "a"})


def normalize_for_model(url: str) -> str:
    """Canonical form used for training and inference.

    Removes the scheme and a leading "www.", lower-cases the host, drops the
    fragment and a lone trailing "/". Everything is lower-cased: PhiUSIIL ships
    lower-cased URLs while other sources do not, so case would leak the source.
    """
    text = (url or "").strip().lower()
    text = _SCHEME_RE.sub("", text)
    text = text.split("#", 1)[0]
    cut = len(text)
    for sep in "/?":
        pos = text.find(sep)
        if pos != -1:
            cut = min(cut, pos)
    host, rest = text[:cut], text[cut:]
    if host.startswith("www."):
        host = host[4:]
    if rest == "/":
        rest = ""
    return host + rest


def _split(normalized: str):
    try:
        parts = urlsplit("//" + normalized)
        host = (parts.hostname or "").rstrip(".")
        port = parts.port
    except ValueError:
        parts = urlsplit("//" + normalized.replace("[", "").replace("]", ""))
        host, port = "", None
    return host, port, parts.path or "", parts.query or ""


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        # Integer / hex encoded IPv4 such as 3232235777 or 0xc0a80001.
        return bool(re.fullmatch(r"(0x[0-9a-f]+|\d{8,10})", host))


def _entropy(text: str) -> float:
    if not text:
        return 0.0
    counts = Counter(text)
    n = len(text)
    return -sum(c / n * math.log2(c / n) for c in counts.values())


def registered_domain(host: str) -> str:
    labels = [x for x in host.split(".") if x]
    if len(labels) >= 3 and ".".join(labels[-2:]) in _SECOND_LEVEL:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def _subdomain_count(host: str, is_ip: bool) -> int:
    if is_ip or not host:
        return 0
    labels = [x for x in host.split(".") if x]
    return max(0, len(labels) - len(registered_domain(host).split(".")))


def brand_flags(host: str, path: str) -> dict[str, float]:
    """1.0 when a brand appears in host or path but the host is not an official domain."""
    reg = registered_domain(host)
    haystack = (host + " " + path).lower()
    leet = haystack.translate(_LEET)
    flags = {}
    for brand, official in BRANDS.items():
        mentioned = bool(_BRAND_PATTERNS[brand].search(haystack) or _BRAND_PATTERNS[brand].search(leet))
        legit = reg in official or any(host == d or host.endswith("." + d) for d in official)
        flags[f"brand_{brand}"] = float(mentioned and not legit)
    return flags


def extract_features(url: str) -> dict[str, float]:
    raw = (url or "").strip()
    has_https = float(raw.lower().startswith("https://"))
    normalized = normalize_for_model(raw)
    host, port, path, query = _split(normalized)
    is_ip = _is_ip(host)
    lower = normalized.lower()
    letters = sum(ch.isalpha() for ch in normalized)
    digits = sum(ch.isdigit() for ch in normalized)
    n = max(len(normalized), 1)
    tld = host.rsplit(".", 1)[-1] if "." in host and not is_ip else ""
    tokens = [t for t in re.split(r"[^a-z0-9]+", lower) if t]

    features = {
        "has_https": has_https,
        "url_length": float(len(normalized)),
        "host_length": float(len(host)),
        "path_length": float(len(path)),
        "query_length": float(len(query)),
        "path_depth": float(len([p for p in path.split("/") if p])),
        "query_param_count": float(len([q for q in query.split("&") if q])),
        "count_dots": float(normalized.count(".")),
        "count_hyphens": float(normalized.count("-")),
        "count_host_hyphens": float(host.count("-")),
        "count_underscores": float(normalized.count("_")),
        "count_slashes": float(normalized.count("/")),
        "count_digits": float(digits),
        "count_host_digits": float(sum(ch.isdigit() for ch in host)),
        "count_at": float(normalized.count("@")),
        "count_percent": float(normalized.count("%")),
        "count_equals": float(normalized.count("=")),
        "count_ampersand": float(normalized.count("&")),
        "count_question": float(normalized.count("?")),
        "count_tilde": float(normalized.count("~")),
        "subdomain_count": float(_subdomain_count(host, is_ip)),
        "is_ip_host": float(is_ip),
        "has_port": float(port is not None),
        "url_entropy": _entropy(normalized),
        "host_entropy": _entropy(host),
        "digit_ratio": digits / n,
        "letter_ratio": letters / n,
        "tld_length": float(len(tld)),
        "risky_tld": float(tld in RISKY_TLDS),
        "is_shortener": float(host in SHORTENERS or registered_domain(host) in SHORTENERS),
        "has_punycode": float("xn--" in host),
        "suspicious_word_count": float(sum(1 for w in SUSPICIOUS_WORDS if w in lower)),
        "longest_token": float(max((len(t) for t in tokens), default=0)),
        "has_double_slash_in_path": float("//" in path),
        "has_exe_or_script_ext": float(bool(re.search(r"\.(exe|apk|scr|bat|js|php|zip|rar)(\b|$)", path.lower()))),
    }
    flags = brand_flags(host, path)
    features.update(flags)
    features["brand_lookalike_count"] = float(sum(flags.values()))
    return features


FEATURE_NAMES: tuple[str, ...] = tuple(extract_features("example.com/a?b=c").keys())
