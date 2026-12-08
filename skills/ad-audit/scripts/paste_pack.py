#!/usr/bin/env python3
"""Write a paste pack: one prefilled ad-library link per competitor and library, plus where to save each paste.

Zero dependencies: Python 3.9+ standard library only. Use it when the agent has no browser.

    python3 paste_pack.py audit/competitors.csv --country US --out audit

competitors.csv columns: name, domain, own (yes for the audited brand), linkedin (optional company name as
LinkedIn shows it), tiktok_entity (optional registered legal name, for TikTok's EU library).

Writes audit/paste-pack.md and creates audit/raw/ (where the pasted page text goes) and audit/ads.csv
(the template header) if they do not exist yet.
"""

import argparse
import csv
import os
import re
import sys
from urllib.parse import quote, urlencode

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from score_ads import COLUMNS  # noqa: E402


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "brand"


def bare_domain(domain):
    d = re.sub(r"^https?://", "", (domain or "").strip().lower())
    return d.split("/")[0].replace("www.", "", 1)


def links(row, country):
    name = row["name"].strip()
    meta = "https://www.facebook.com/ads/library/?" + urlencode({
        "active_status": "all", "ad_type": "all", "country": country, "q": name,
        "search_type": "keyword_unordered", "media_type": "all"})
    out = [("Meta Ad Library", meta, "meta-%s.txt" % slug(name))]
    d = bare_domain(row.get("domain"))
    if d:
        out.append(("Google Ads Transparency Center",
                    "https://adstransparency.google.com/?" + urlencode({"region": country, "domain": d}),
                    "google-%s.txt" % slug(name)))
    li = (row.get("linkedin") or name).strip()
    out.append(("LinkedIn Ad Library (save the page as HTML: File > Save Page As > Web Page, HTML Only)",
                "https://www.linkedin.com/ad-library/search?accountOwner=" + quote(li), "linkedin-%s.html" % slug(name)))
    ent = (row.get("tiktok_entity") or "").strip()
    if ent:
        out.append(("TikTok Ad Library (EU ads only)",
                    "https://library.tiktok.com/ads?" + urlencode({"region": "all", "adv_name": ent}),
                    "tiktok-%s.txt" % slug(name)))
    return out


def read_competitors(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = [{k.strip(): (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(f)]
    rows = [r for r in rows if r.get("name")]
    if not rows:
        raise SystemExit("%s has no rows with a name. Columns: name, domain, own, linkedin, tiktok_entity" % path)
    return rows


def render(rows, country, raw_dir="audit/raw"):
    out = ["# Paste pack", "",
           "Your agent cannot open the ad libraries itself, so this pack does the reading through you. It takes "
           "about two minutes per brand.", "",
           "For each link below:", "",
           "1. Open it in your browser. You do not need to log in for Meta or Google.",
           "2. Scroll down two or three times so 20 to 40 ads load.",
           "3. Select all (Cmd+A on a Mac, Ctrl+A on Windows) and copy.",
           "4. Paste into a plain text file saved under `%s/` with the name shown, or paste it straight " % raw_dir +
           "into the chat and say which brand and library it is.", "",
           "Meta is the one that matters most: it shows when every ad started, which is the signal this audit "
           "runs on. Google and LinkedIn are worth adding for search-heavy and B2B brands. LinkedIn is the one "
           "exception to copy and paste: save that page as HTML instead. For Google and TikTok, a paste of the "
           "page is enough for your agent to read; it will type those ads in by hand.", ""]
    for r in rows:
        who = r["name"] + (" (your brand)" if r.get("own", "").lower() in ("yes", "y", "true", "1") else "")
        out += ["## " + who, ""]
        for label, url, file in links(r, country):
            out.append("- [%s](%s) -> save as `%s/%s`" % (label, url, raw_dir, file))
        out.append("")
    out += ["When the files are saved, tell your agent \"the paste pack is done\" and it will parse and score them.", ""]
    return "\n".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description="Write a paste pack of prefilled ad-library links.")
    p.add_argument("competitors", help="competitors.csv")
    p.add_argument("--country", default="US", help="two-letter country code (default US)")
    p.add_argument("--out", default="audit", help="audit folder (default: audit)")
    a = p.parse_args(argv)
    country = a.country.strip().upper()
    if not re.match(r"^[A-Z]{2}$", country):
        raise SystemExit("--country must be a two-letter code such as US, GB or DE")
    rows = read_competitors(a.competitors)
    os.makedirs(os.path.join(a.out, "raw"), exist_ok=True)
    ads = os.path.join(a.out, "ads.csv")
    if not os.path.exists(ads):
        with open(ads, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(COLUMNS)
    path = os.path.join(a.out, "paste-pack.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(render(rows, country, os.path.join(a.out, "raw").replace(os.sep, "/")))
    print("Wrote %s with %d brands" % (path, len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
