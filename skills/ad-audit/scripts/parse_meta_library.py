#!/usr/bin/env python3
"""Turn the text of a Meta Ad Library results page into ads.csv rows.

Zero dependencies: Python 3.9+ standard library only.

How to get the text: open the Meta Ad Library search for a competitor, scroll until the ads you want are
loaded, select all (Cmd+A / Ctrl+A), copy, and paste into a .txt file. An agent with a browser can save
the page's visible text instead. Then:

    python3 parse_meta_library.py audit/raw/meta-poppi.txt --brand Poppi --out audit/ads.csv

Rows are appended to --out (created with the template header if missing) and de-duplicated by Library ID.
By default only ads whose advertiser matches --brand are kept: a keyword search also returns retailers and
delivery apps that mention the brand. "<Creator> with <Brand>" partnership ads are kept and labelled.

The page must be in English (Facebook's language setting); dates in other languages are not recognised.
"""

import argparse
import csv
import io
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import datetime as dt  # noqa: E402
from score_ads import COLUMNS, parse_date, read_text  # noqa: E402

ZW = re.compile("[​‌‍﻿ ]")
LIB_ID = re.compile(r"^Library ID:\s*(\d+)")
STARTED = re.compile(r"^Started running on\s+(.+?)\s*$")
RANGE = re.compile(r"^(.+?\d{4})\s*[-–]\s*(.+?\d{4})(\s*·.*)?$")
COPIES = re.compile(r"^(\d+)\s+ads?\s+use\s+this\s+creative\s+and\s+text", re.I)
VIDEO = re.compile(r"^\d{1,2}:\d{2}\s*/\s*(\d{1,2}):(\d{2})(?::(\d{2}))?$")
EMOJI_END = re.compile("[\U0001F000-\U0001FAFF☀-➿]\\s*$")
DOMAIN = re.compile(r"^(HTTPS?://)?(WWW\.)?[A-Z0-9][A-Z0-9.-]*\.[A-Z]{2,}(/\S*)?$")
NOISE = {
    "platforms", "open drop-down", "see ad details", "see summary details", "eu transparency", "sponsored",
    "this ad has multiple versions", "active", "inactive", "filters", "sort", "sort by", "save search",
    "these results include ads that match your keyword search.", "",
}
CTAS = {
    "shop now", "learn more", "sign up", "download", "install now", "install", "order now", "get offer",
    "book now", "subscribe", "apply now", "contact us", "watch more", "get quote", "send message",
    "play game", "listen now", "see menu", "get started", "buy now", "donate now", "get showtimes",
    "request time", "send whatsapp message", "call now", "use app", "open link", "get directions",
    "save", "see more", "start order", "view event", "watch video", "get access", "inquire now",
}


def clean(line):
    return ZW.sub(" ", line).strip()


def blocks(text):
    """Split the page into one list of lines per ad, starting at its status line."""
    lines = [clean(l) for l in text.splitlines()]
    starts = []
    for i, l in enumerate(lines):
        if LIB_ID.match(l):
            j = i - 1
            while j >= 0 and not lines[j]:
                j -= 1
            starts.append(j if j >= 0 and lines[j].lower() in ("active", "inactive") else i)
    for n, s in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else len(lines)
        block = lines[s:end]
        while block and not block[0]:
            block.pop(0)
        yield block  # blank lines kept: in copied text they are the only cue for a headline


def parse_block(lines):
    ad = {c: "" for c in COLUMNS}
    ad["library"] = "meta"
    i = 0
    if lines and lines[0].lower() in ("active", "inactive"):
        ad["status"] = lines[0].lower()
        i = 1
    m = LIB_ID.match(lines[i]) if i < len(lines) else None
    if not m:
        return None
    ad["ad_id"] = m.group(1)
    ad["url"] = "https://www.facebook.com/ads/library/?id=" + m.group(1)
    i += 1
    # header: dates, versions, copies, then the advertiser name just before "Sponsored"
    sponsored = next((k for k in range(i, len(lines)) if lines[k].lower().startswith("sponsored")), None)
    header = [l for l in lines[i:sponsored if sponsored is not None else len(lines)] if l]
    for l in header:
        s = STARTED.match(l)
        r = RANGE.match(l)
        c = COPIES.match(l)
        if s and parse_date(s.group(1)):
            ad["start_date"] = parse_date(s.group(1)).isoformat()
            ad["status"] = ad["status"] or "active"
        elif r and parse_date(r.group(1)) and parse_date(r.group(2)):
            ad["start_date"] = parse_date(r.group(1)).isoformat()
            ad["end_date"] = parse_date(r.group(2)).isoformat()
            ad["status"] = ad["status"] or "inactive"
        elif c:
            ad["copies"] = c.group(1)
        elif l.lower() == "this ad has multiple versions":
            ad["multiple_versions"] = "yes"
    names = [l for l in header if l.lower() not in NOISE and not STARTED.match(l) and not RANGE.match(l)
             and not COPIES.match(l)]
    if sponsored is None:
        return ad  # no "Sponsored" line: the advertiser cannot be told apart from the copy
    ad["advertiser"] = names[-1] if names else ""

    raw_body = lines[sponsored + 1:]
    while raw_body and not raw_body[-1]:
        raw_body.pop()
    body, blank_before = [], set()
    for l in raw_body:
        if l:
            body.append(l)
        elif body:
            blank_before.add(len(body))  # the next kept line follows a blank line
    primary, video_at = [], None
    for k, l in enumerate(body):
        v = VIDEO.match(l)
        if v:
            mins, secs, extra = int(v.group(1)), int(v.group(2)), v.group(3)
            total = (mins * 3600 + secs * 60 + int(extra)) if extra else (mins * 60 + secs)
            ad["video_seconds"] = str(total) if total else ""  # 0:00 / 0:00 means the player had not loaded
            ad["format"] = "video"
            video_at = k
            break
        if DOMAIN.match(l) or l.lower() in CTAS:
            break
        primary.append(l)
    tail = body[(video_at + 1) if video_at is not None else len(primary):]
    button_next = bool(tail) and tail[0].lower() in CTAS
    if (video_at is None and len(primary) >= 2 and (button_next or (not tail and len(primary) - 1 in blank_before))
            and len(primary[-1]) <= 60 and not EMOJI_END.search(primary[-1])):
        # An image ad with no link line: the short last line, above the button (page text) or after a
        # blank line (copied text, which drops button labels), is the headline.
        tail = [primary.pop()] + tail
    buttons = [l for l in tail if l.lower() in CTAS]
    if buttons:
        ad["cta"] = buttons[-1]
    for k, l in enumerate(tail):
        if DOMAIN.match(l):
            ad["landing_url"] = l.lower()
            following = [x for x in tail[k + 1:] if x.lower() not in CTAS and not DOMAIN.match(x)]
            if following and not ad["advertiser"].lower().startswith(following[0].lower()):
                ad["headline"] = following[0]
            break
    else:
        texts = [x for x in tail if x.lower() not in CTAS]
        if texts and video_at is None:
            ad["headline"] = texts[0]
    ad["primary_text"] = "\n".join(primary)
    notes = []
    if ad["primary_text"].startswith("This content was removed"):
        notes.append("removed by Meta")
    if not ad["format"]:
        ad["format"] = "carousel" if len(buttons) > 1 else "image"
        notes.append("format read from page text: check carousel or catalog by eye")
    ad["notes"] = "; ".join(notes)
    return ad


def is_partnership(advertiser, pattern):
    """"Jane Doe with Poppi" or "Poppi with Jane Doe": the brand on one side of " with " and someone else on the
    other. "Fun with Food" is not a partnership, and neither is "Poppi with Poppi"."""
    parts = advertiser.split(" with ", 1)
    if len(parts) != 2:
        return False
    a, b = (bool(pattern.search(p)) for p in parts)
    return a != b


def parse_text(text, brand, match=None, own=False, seen_on=None):
    pattern = re.compile(match or (r"(?<![\w])" + re.escape(brand) + r"(?![\w])"), re.I)
    seen_on = seen_on or dt.date.today().isoformat()
    kept, dropped, seen = [], {}, set()
    for lines in blocks(text):
        ad = parse_block(lines)
        if not ad or ad["ad_id"] in seen:
            continue
        seen.add(ad["ad_id"])
        adv = ad["advertiser"]
        if not adv:
            dropped["(unreadable card)"] = dropped.get("(unreadable card)", 0) + 1
            continue
        if not pattern.search(adv):
            dropped[adv] = dropped.get(adv, 0) + 1
            continue
        ad["brand"] = brand
        ad["own"] = "yes" if own else ""
        ad["last_seen"] = seen_on
        if is_partnership(adv, pattern):
            ad["notes"] = ("partnership ad from a creator page; " + ad["notes"]).strip("; ")
        kept.append(ad)
    return kept, dropped


# Fields the library owns. On a rerun they are refreshed from the new read; everything else (labels, notes,
# a format fixed by eye) is the agent's and is kept.
LIBRARY_FIELDS = ("status", "start_date", "end_date", "copies", "multiple_versions", "video_seconds", "last_seen")


def append_rows(path, new_rows):
    """Add new ads to ads.csv and refresh the library fields of ads already in it. Returns (added, updated)."""
    existing, header = [], list(COLUMNS)
    if os.path.exists(path) and os.path.getsize(path) > 0:
        reader = csv.DictReader(io.StringIO(read_text(path), newline=""))
        header = reader.fieldnames or header
        existing = list(reader)
    for c in COLUMNS:
        if c not in header:
            header.append(c)
    index = {(r.get("library"), r.get("ad_id")): r for r in existing if r.get("ad_id")}
    added = updated = 0
    for r in new_rows:
        key = (r["library"], r["ad_id"])
        old = index.get(key)
        if old is None:
            index[key] = r
            existing.append(r)
            added += 1
            continue
        changed = False
        for f in LIBRARY_FIELDS:
            if r.get(f) and r[f] != old.get(f):
                old[f] = r[f]
                changed = True
        if r.get("status") == "active" and old.get("end_date") and not r.get("end_date"):
            old["end_date"] = ""  # relaunched: it is running again, so the old end no longer applies
            changed = True
        updated += changed
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=header, extrasaction="ignore")
        w.writeheader()
        for r in existing:
            w.writerow(r)
    return added, updated


def main(argv=None):
    p = argparse.ArgumentParser(description="Parse Meta Ad Library page text into ads.csv rows.")
    p.add_argument("text", help="a .txt file holding the copied page text ('-' for stdin)")
    p.add_argument("--brand", required=True, help="the brand these ads belong to, as you name it in the audit")
    p.add_argument("--match", help="regex the advertiser name must match (default: the brand name)")
    p.add_argument("--own", action="store_true", help="these are the audited brand's own ads")
    p.add_argument("--all-advertisers", action="store_true", help="keep every advertiser, not only the brand")
    p.add_argument("--out", required=True, help="ads.csv to add to (ads already in it are refreshed, not duplicated)")
    p.add_argument("--date", help="the day the page was read, YYYY-MM-DD (default: today); stored as last_seen")
    a = p.parse_args(argv)
    seen_on = parse_date(a.date).isoformat() if a.date and parse_date(a.date) else dt.date.today().isoformat()
    text = sys.stdin.read() if a.text == "-" else read_text(a.text)
    rows, dropped = parse_text(text, a.brand, ".*" if a.all_advertisers else a.match, a.own, seen_on)
    if not rows and not dropped:
        print("No ads found. Is this the text of a Meta Ad Library results page, in English?", file=sys.stderr)
        return 2
    added, updated = append_rows(a.out, rows)
    print("%s: %d ads parsed, %d new rows added to %s, %d existing rows refreshed" % (a.brand, len(rows), added, a.out, updated))
    kept = {}
    for r in rows:
        kept[r["advertiser"]] = kept.get(r["advertiser"], 0) + 1
    if kept:
        print("Kept advertisers (check each is really %s): %s" % (a.brand, ", ".join(
            "%s (%d)" % kv for kv in sorted(kept.items(), key=lambda kv: -kv[1])[:10])))
    if dropped:
        print("Skipped %d ads from other advertisers: %s" % (sum(dropped.values()),
              ", ".join("%s (%d)" % kv for kv in sorted(dropped.items(), key=lambda kv: -kv[1])[:8])))
    missing = sum(1 for r in rows if not r["start_date"])
    if missing:
        print("%d ads have no readable start date; fill start_date by hand or re-copy the page in English." % missing)
    return 0


if __name__ == "__main__":
    sys.exit(main())
