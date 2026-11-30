"""Known-good domain layer (reputation allowlist), applied after the models run.

A URL is trusted only if ALL of these hold:
  * its registered domain (eTLD+1, parsed offline with tldextract's bundled Public Suffix
    List snapshot) is in models/allowlist.json (Tranco top N, built by
    scripts/build_allowlist.py) and the allowlist is enabled;
  * the host is not a platform where anyone can publish content or create redirects
    (EXCLUDED_HOSTS: form builders, file sharing, free web hosting, serverless/static
    hosting, link shorteners and QR redirectors). Phishing on these platforms is common
    and their popularity says nothing about the page itself;
  * the URL carries no embedded URL and no redirect / click-tracking path segment
    (open-redirect patterns such as google.com/url?q=..., google.com/amp/s/..., bing.com/ck/a),
    no user-info part (user@host) and is not an IP address.

The exclusion list was built from platform categories (form builders, file sharing,
static/serverless hosting, dynamic DNS, managed web hosting, cloud object storage,
email-marketing redirects, shorteners) and checked against the validation split, where
those categories account for most phishing URLs on Tranco-listed domains.

predict_url keeps every model's raw score and only overrides the prediction, so the
result contract (keys and shape) does not change.
"""
from __future__ import annotations

import ipaddress
import json
import re
import threading
from urllib.parse import unquote, urlsplit

from .features import SHORTENERS
from .paths import model_dir

# Hosts (and every subdomain of them) where content is user-controlled. Matching is on
# the full host, so docs.google.com is excluded while www.google.com is not.
EXCLUDED_HOSTS = frozenset({
    # Google user content
    "docs.google.com", "forms.gle", "forms.google.com", "sites.google.com", "drive.google.com",
    "script.google.com", "storage.googleapis.com", "googleusercontent.com", "appspot.com",
    "firebaseapp.com", "firebasestorage.googleapis.com", "web.app", "blogspot.com", "blogger.com",
    "translate.goog", "g.page", "goo.gl", "page.link",
    # Microsoft user content
    "onedrive.live.com", "1drv.ms", "sharepoint.com", "forms.office.com", "forms.microsoft.com",
    "sway.office.com", "sway.cloud.microsoft", "azurewebsites.net", "azureedge.net", "blob.core.windows.net",
    "web.core.windows.net", "windows.net", "officeapps.live.com", "sway.com",
    # Static / serverless / app hosting
    "pages.dev", "workers.dev", "r2.dev", "github.io", "githubusercontent.com", "gist.github.com",
    "gitlab.io", "vercel.app", "now.sh", "netlify.app", "netlify.com", "herokuapp.com", "glitch.me",
    "repl.co", "replit.app", "replit.dev", "onrender.com", "fly.dev", "railway.app", "surge.sh",
    "ngrok-free.app", "ngrok.io", "ngrok.app", "trycloudflare.com", "loca.lt", "s3.amazonaws.com",
    "amazonaws.com", "cloudfront.net", "awsapps.com", "digitaloceanspaces.com", "ondigitalocean.app",
    "firebaseio.com", "supabase.co", "bubbleapps.io", "codesandbox.io", "csb.app", "stackblitz.io",
    "webcontainer.io", "ipfs.io", "dweb.link", "cloudflare-ipfs.com", "fleek.co", "4everland.app",
    # Website builders and free hosting
    "wixsite.com", "wix.com", "weebly.com", "weeblysite.com", "000webhostapp.com", "wordpress.com",
    "squarespace.com", "square.site", "godaddysites.com", "webflow.io", "framer.app", "framer.website",
    "carrd.co", "strikingly.com", "mystrikingly.com", "jimdosite.com", "jimdofree.com", "site123.me",
    "tilda.ws", "notion.site", "notion.so", "gitbook.io", "medium.com", "substack.com", "tumblr.com",
    "yolasite.com", "webnode.page", "mailchi.mp", "myshopify.com", "canva.site", "my.canva.site",
    "linktr.ee", "beacons.ai", "bio.link", "sites.zoho.com",
    # File sharing and transfer
    "dropbox.com", "dropboxusercontent.com", "box.com", "mediafire.com", "mega.nz", "wetransfer.com",
    "we.tl", "sendspace.com", "4shared.com", "scribd.com", "issuu.com", "pdfhost.io", "filetransfer.io",
    # Forms and surveys
    "typeform.com", "jotform.com", "surveymonkey.com", "formstack.com", "wufoo.com", "123formbuilder.com",
    "zohopublic.com", "formsite.com", "paperform.co", "tally.so", "airtable.com",
    # Design / document sharing often abused for credential-phishing lures
    "canva.com", "figma.com", "express.adobe.com", "acrobat.adobe.com", "spark.adobe.com", "docsend.com",
    "padlet.com", "miro.com", "evernote.com", "quip.com", "smartsheet.com",
    "docs.zoom.us", "gravatar.com", "teachable.com", "lovable.app", "bolt.host", "myportfolio.com",
    # Dynamic DNS: anyone can point a free subdomain at their own server
    "duckdns.org", "no-ip.com", "no-ip.org", "noip.me", "ddns.net", "hopto.org", "zapto.org", "sytes.net",
    "serveftp.com", "servehttp.com", "myftp.org", "redirectme.net", "dynu.net", "dynu.com", "afraid.org",
    "changeip.com", "dyndns.org", "dynv6.net", "ddnsfree.com", "freeddns.org", "mooo.com",
    # Managed / shared web hosting: customer sites live on the host's own domain
    "pantheonsite.io", "wpengine.com", "wpenginepowered.com", "cloudwaysapps.com", "plesk.page",
    "beget.tech", "tw1.ru", "tmweb.ru", "altervista.org", "dynadot.com", "hostingersite.com",
    "rf.gd", "epizy.com", "infinityfreeapp.com", "byethost.com", "atwebpages.com", "freehostia.com",
    "ucoz.ru", "ucoz.net", "narod.ru", "tripod.com", "angelfire.com", "homestead.com", "free.fr",
    "sourceforge.net", "sourceforge.io", "wixstudio.io", "hs-sites.com", "home.comcast.net",
    "webpages.charter.net", "mysite.verizon.net", "users.skynet.be", "web.tiscali.it",
    "mybluehost.me", "myftpupload.com", "secureserver.net", "temporary.site", "home.pl", "home.blog",
    "wikidot.com", "filesusr.com", "usrfiles.com", "amplifyapp.com", "fastly.net", "scw.cloud",
    "yandexcloud.net", "synology.me", "ddnss.de", "airbridge.io",
    # Free / cheap subdomain registries (not on the Public Suffix List, so they look like one domain)
    "eu.cc", "eu.org", "eu.com", "us.org", "us.com", "sa.com", "uk.com", "pp.ru", "co.com", "za.com",
    # SaaS products that publish customer-made pages, forms or reports
    "zendesk.com", "odoo.com", "site.com", "force.com", "qualtrics.com", "powerbi.com", "activehosted.com",
    "transfer.sapo.pt", "telegra.ph", "api.telegram.org",
    # Paste sites (raw pastes serve payloads and phishing kits)
    "pastebin.com", "paste.ee", "rentry.co", "hastebin.com", "ghostbin.com", "controlc.com", "justpaste.it",
    # Cloud object storage and serverless endpoints
    "aliyuncs.com", "myqcloud.com", "myhuaweicloud.com", "oraclecloud.com", "backblazeb2.com",
    "wasabisys.com", "linodeobjects.com", "vultrobjects.com", "appdomain.cloud", "run.app",
    "cloudfunctions.net", "deno.dev", "koyeb.app", "cyclic.app",
    # Email-marketing pages and click-tracking redirects
    "campaign-archive.com", "list-manage.com", "sendgrid.net", "rs6.net", "hsforms.com",
    "hubspotlinks.com", "mandrillapp.com", "mailgun.org", "sparkpostmail.com", "exacttarget.com",
    "app.link", "l.facebook.com", "lm.facebook.com", "l.instagram.com",
    # URL shorteners and QR redirectors are added from features.SHORTENERS below
})
EXCLUDED_HOSTS = EXCLUDED_HOSTS | SHORTENERS

# An embedded absolute URL in the path or query is the open-redirect pattern.
_EMBEDDED_URL = re.compile(r"(https?:|https?%3a|%2f%2f|//)", re.IGNORECASE)
# Redirect / click-tracking endpoints on big sites (google.com/amp/s/..., bing.com/ck/a?...,
# google.com/url?...): the destination is elsewhere, so the domain's reputation does not apply.
_REDIRECT_SEGMENTS = frozenset({"url", "redirect", "redir", "out", "aclk", "amp", "away", "ck", "click",
                                "clicks", "track", "tracking", "l.php", "link", "goto", "go", "exit"})

_lock = threading.Lock()
_state: dict = {}


def _extractor():
    """tldextract with the bundled PSL snapshot only (no network, no cache directory)."""
    if "extract" not in _state:
        import tldextract

        _state["extract"] = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None,
                                                  include_psl_private_domains=False)
    return _state["extract"]


def registered_domain(host: str) -> str | None:
    """eTLD+1 of a host name, e.g. login.example.co.uk -> example.co.uk; None for IPs."""
    host = (host or "").strip().strip(".").lower()
    if not host or _is_ip(host):
        return None
    parts = _extractor()(host)
    return f"{parts.domain}.{parts.suffix}" if parts.domain and parts.suffix else None


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


def excluded_host(host: str) -> bool:
    host = host.lower().strip(".")
    labels = host.split(".")
    if "blogspot" in labels:  # blogspot.com and its country variants (blogspot.co.uk, ...)
        return True
    return any(".".join(labels[i:]) in EXCLUDED_HOSTS for i in range(len(labels)))


def load_allowlist() -> dict:
    """models/allowlist.json, cached; {} if missing, disabled or unreadable."""
    with _lock:
        if "allowlist" not in _state:
            try:
                data = json.loads((model_dir() / "allowlist.json").read_text(encoding="utf-8"))
                _state["allowlist"] = data if data.get("enabled") and data.get("domains") else {}
            except (OSError, ValueError):
                _state["allowlist"] = {}
        return _state["allowlist"]


def trusted_domain(url: str) -> dict | None:
    """{"domain", "rank", "source"} if the URL is on a trusted, non-user-content domain, else None."""
    allowlist = load_allowlist()
    if not allowlist:
        return None
    try:
        text = url.strip()
        parts = urlsplit(text if "://" in text[:12] else f"http://{text}")
        host = parts.hostname
        if not host or "@" in parts.netloc or _is_ip(host) or excluded_host(host):
            return None
        rest = unquote(parts.path + "?" + parts.query)
        if _EMBEDDED_URL.search(rest):
            return None
        if any(seg.lower() in _REDIRECT_SEGMENTS for seg in parts.path.split("/")):
            return None
        domain = registered_domain(host)
    except Exception:  # unparsable URL or tldextract missing: never trust
        return None
    if not domain or domain in EXCLUDED_HOSTS or domain not in allowlist["domains"]:
        return None
    return {"domain": domain, "rank": int(allowlist["domains"][domain]), "source": allowlist.get("source", "allowlist")}


def apply_allowlist(result: dict, match: dict) -> dict:
    """Mark one completed model result as legitimate; the raw score stays in `score`."""
    if result.get("status") != "available":
        return result
    raw = result.get("score")
    raw_text = f"{raw:.2f}" if isinstance(raw, (int, float)) else "n/a"
    was = " (the model alone would have flagged it)" if result.get("prediction") == "malicious" else ""
    return {**result, "prediction": "legitimate",
            "detail": f"Trusted domain {match['domain']} ({match['source']}, rank {match['rank']:,}); "
                      f"raw {result.get('model')} score {raw_text}{was}."}
