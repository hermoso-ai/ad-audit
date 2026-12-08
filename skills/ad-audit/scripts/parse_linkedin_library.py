#!/usr/bin/env python3
"""Turn a saved LinkedIn Ad Library search page into ads.csv rows.

Zero dependencies: Python 3.9+ standard library only. This reads a page you already opened; it fetches nothing.

How to get the page: open https://www.linkedin.com/ad-library/search?accountOwner=<Company> and save it
(an agent's web fetch of that one URL, or File > Save Page As > "Web Page, HTML Only"). Then:

    python3 parse_linkedin_library.py audit/raw/linkedin-rippling.html --brand Rippling --out audit/ads.csv

LinkedIn shows run dates only for ads served in the EU, so these rows have no start_date and score 0 run
points: compare them with each other, not with dated Meta ads.
"""

import argparse
import html
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import datetime as dt  # noqa: E402
from score_ads import COLUMNS, parse_date, read_text  # noqa: E402
from parse_meta_library import append_rows  # noqa: E402

FORMATS = {
    "single image ad": "image", "video ad": "video", "carousel ad": "carousel", "document ad": "document",
    "text ad": "text", "message ad": "conversation", "conversation ad": "conversation", "event ad": "event",
    "spotlight ad": "text", "follower ad": "text", "thought leader ad": "image",
}


def text_of(fragment):
    t = re.sub(r"<br\s*/?>", "\n", fragment or "")
    t = re.sub(r"<[^>]+>", "", t)
    t = html.unescape(html.unescape(t))  # LinkedIn escapes some text twice ("&amp;amp;")
    t = re.sub(r"(?<![&\w])amp;", "&", t)  # and sometimes serves "amp;" with the ampersand already gone
    return re.sub(r"[ \t]+", " ", t).strip()


def parse_html(page, brand, match=None, own=False, seen_on=None):
    pattern = re.compile(match or (r"(?<![\w])" + re.escape(brand) + r"(?![\w])"), re.I)
    kept, dropped, seen = [], {}, set()
    for card in page.split('<li class="search-result-item')[1:]:
        m = re.search(r'href="/ad-library/detail/(\d+)"', card)
        if not m or m.group(1) in seen:
            continue
        seen.add(m.group(1))
        label = re.search(r'aria-label="([^"]*?), ([^",]*?), View details"', card)
        adv = text_of(label.group(1)) if label else ""
        if not adv:
            a = re.search(r'font-bold[^>]*>\s*([^<]+?)\s*</div>', card)
            adv = text_of(a.group(1)) if a else ""
        if not adv or not pattern.search(adv):
            dropped[adv or "(unreadable card)"] = dropped.get(adv or "(unreadable card)", 0) + 1
            continue
        ad = {c: "" for c in COLUMNS}
        fmt = (label.group(2).strip().lower() if label else "")
        body = re.search(r'class="(?:commentary__content|sponsored-message__content)[^"]*"[^>]*>(.*?)</p>', card, re.S)
        head = re.search(r"<h2[^>]*>(.*?)</h2>", card, re.S)
        ad.update({
            "brand": brand, "own": "yes" if own else "", "library": "linkedin", "ad_id": m.group(1),
            "url": "https://www.linkedin.com/ad-library/detail/" + m.group(1), "advertiser": adv,
            "status": "", "format": FORMATS.get(fmt, fmt), "primary_text": text_of(body.group(1)) if body else "",
            "headline": text_of(head.group(1)) if head else "",
            "notes": "LinkedIn: no run dates outside the EU",
            "last_seen": seen_on or dt.date.today().isoformat(),
        })
        kept.append(ad)
    return kept, dropped


def main(argv=None):
    p = argparse.ArgumentParser(description="Parse a saved LinkedIn Ad Library search page into ads.csv rows.")
    p.add_argument("page", help="the saved .html page")
    p.add_argument("--brand", required=True)
    p.add_argument("--match", help="regex the advertiser name must match (default: the brand name)")
    p.add_argument("--own", action="store_true", help="these are the audited brand's own ads")
    p.add_argument("--out", required=True, help="ads.csv to add to (ads already in it are refreshed, not duplicated)")
    p.add_argument("--date", help="the day the page was read, YYYY-MM-DD (default: today); stored as last_seen")
    a = p.parse_args(argv)
    seen_on = parse_date(a.date).isoformat() if a.date and parse_date(a.date) else dt.date.today().isoformat()
    page = read_text(a.page)
    if "search-result-item" not in page and "ad-library" in page.lower():
        print("This file has no result cards. Save the page as HTML (not as text or markdown): the parser reads the "
              "page's markup.", file=sys.stderr)
        return 2
    rows, dropped = parse_html(page, a.brand, a.match, a.own, seen_on)
    if not rows and not dropped:
        print("No ads found. Is this a saved LinkedIn Ad Library search page? If it says 'Failed to load', "
              "save it again or try ?keyword=<company>.", file=sys.stderr)
        return 2
    added, updated = append_rows(a.out, rows)
    print("%s: %d LinkedIn ads parsed, %d new rows added to %s, %d existing rows refreshed" % (a.brand, len(rows), added, a.out, updated))
    kept = {}
    for r in rows:
        kept[r["advertiser"]] = kept.get(r["advertiser"], 0) + 1
    if kept:
        print("Kept advertisers (check each is really %s): %s" % (a.brand, ", ".join(
            "%s (%d)" % kv for kv in sorted(kept.items(), key=lambda kv: -kv[1])[:10])))
    if dropped:
        print("Skipped %d ads from other advertisers: %s" % (sum(dropped.values()),
              ", ".join("%s (%d)" % kv for kv in sorted(dropped.items(), key=lambda kv: -kv[1])[:8])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
