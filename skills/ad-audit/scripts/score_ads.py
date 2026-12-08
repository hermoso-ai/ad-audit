#!/usr/bin/env python3
"""Score every ad in an ad audit and summarise the market.

Zero dependencies: Python 3.9+ standard library only.

    python3 score_ads.py audit/ads.csv --date 2026-12-08 --out audit

Reads ads.csv (one row per ad, see templates/ads.csv) and writes, into --out:

    scores.csv      every ad with days running, the six dimension scores, a total out of 100 and a rank
    summary.json    per-brand numbers, angles competitors keep paying for, gaps, launch batches
    summary.md      the same as readable tables, ready to paste into the report
    history/<date>/ a snapshot of ads.csv and scores.csv, so a rerun can show what changed
    rerun-log.csv   one row per brand per run, appended
    changes.md      written when an earlier snapshot exists: new ads, stopped ads, angle shifts

The weights are explained in knowledge/scoring.md. Every base rate comes from Hermoso Research's
public study of 2,073 active US Meta ads (26 Oct 2026), cited there.
"""

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import shutil
import statistics
import sys

COLUMNS = [
    "brand", "own", "library", "ad_id", "url", "advertiser", "status", "start_date", "end_date",
    "format", "video_seconds", "copies", "multiple_versions", "primary_text", "headline", "cta",
    "hook", "hook_mechanic", "angle", "offer", "landing_url", "notes", "last_seen",
]
SCORE_COLUMNS = [
    "days_running", "run_band", "same_copy_ads", "mechanic", "offer_found", "angles",
    "score_run", "score_scale", "score_format", "score_hook", "score_offer", "score_cta",
    "score_total", "rank", "flags",
]
MAX = {"run": 45, "scale": 10, "format": 10, "hook": 15, "offer": 10, "cta": 10}

# ── dates ────────────────────────────────────────────────────────────────────────────────────────
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def parse_date(value):
    """Return a date for 2026-08-14, 2026/08/14, 14 Aug 2026, Aug 14, 2026 or 14 August 2026, else None."""
    s = (value or "").strip().replace(",", " ").replace(".", " ")
    if not s:
        return None
    m = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
    if m:
        try:
            return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    parts = s.split()
    if len(parts) >= 3:
        a, b, c = parts[0], parts[1], parts[2]
        try:
            if a.isdigit() and b[:3].lower() in MONTHS:      # 14 Aug 2026
                return dt.date(int(c), MONTHS[b[:3].lower()], int(a))
            if a[:3].lower() in MONTHS and b.isdigit():      # Aug 14 2026
                return dt.date(int(c), MONTHS[a[:3].lower()], int(b))
        except ValueError:
            return None
    return None


def is_active(row):
    """Running as far as we know: not marked inactive (LinkedIn rows have no status at all)."""
    return (row.get("status") or "").strip().lower() != "inactive"


def not_seen(row, audit_date):
    """An active ad that a rerun did not find again: its last_seen date is older than the audit."""
    seen = parse_date(row.get("last_seen"))
    return bool(seen and seen < audit_date and is_active(row))


def days_running(row, audit_date):
    start = parse_date(row.get("start_date"))
    if not start:
        return None
    end = parse_date(row.get("end_date"))
    stop = end if end and end < audit_date else audit_date
    if not end and not_seen(row, audit_date):
        stop = parse_date(row.get("last_seen"))  # count only the days we saw it running
    return max(0, (stop - start).days)


def run_band(days):
    if days is None:
        return "unknown"
    if days < 30:
        return "under 30 days"
    if days < 90:
        return "30 to 89 days"
    if days < 180:
        return "90 to 179 days"
    return "180+ days"


# ── text features ────────────────────────────────────────────────────────────────────────────────
EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿←-⇿]")
NUMBER_RE = re.compile(r"\d")
CAPS_RE = re.compile(r"\b[A-Z]{3,}\b")
ACRONYMS = {"USA", "FAQ", "CEO", "CRM", "SEO", "API", "AI", "SaaS", "LLC", "INC", "PDF", "USB", "LED", "UGC", "ROI", "B2B"}
SOCIAL_PROOF_RE = re.compile(
    r"\b(reviews?|rated|stars?|customers|loved by|best[- ]?sell(?:er|ing)|sold out|#1|number one|"
    r"million|thousands of|trusted by|bestseller|award)\b", re.I)
TRUNCATE_AT = 125  # Meta shows about 125 characters of primary text before "See more"


def first_line(text):
    for line in (text or "").splitlines():
        line = line.strip()
        if line:
            parts = re.split(r"(?<=[.!?])\s+", line, maxsplit=1)
            return parts[0].strip()
    return ""


def hook_text(row):
    """The ad's own opening words: the first line of its copy, or its headline when it has no copy.
    The `hook` column is the agent's description of the creative, kept for the report and never scored."""
    return first_line(row.get("primary_text")) or (row.get("headline") or "").strip()


def word_count(text):
    return len(re.findall(r"[\w'’$%#@-]+", text or ""))


# The 17 hook mechanics in knowledge/hooks.md. Text alone can only reveal some of them; the visual ones
# (object into frame, satisfying macro, whip zoom, ...) come from the agent's hook_mechanic column.
MECHANICS = [
    "direct-callout", "open-mid-problem", "before-after", "object-into-frame", "big-reaction",
    "satisfying-macro", "pattern-interrupt", "provocative-question", "shock-stat", "pov", "whip-zoom",
    "unexpected-place", "countdown", "list-tease", "mishap-deadpan", "street-interview", "surreal-calm",
]
MECHANIC_RULES = [
    ("pov", re.compile(r"^\W*pov\b", re.I)),
    ("list-tease", re.compile(r"^\W*(\d+|three|five|seven|ten)\s+(reasons|ways|things|tips|signs|mistakes|"
                              r"steps|secrets|hacks|habits|rules)\b|\btop\s+\d+\b", re.I)),
    ("countdown", re.compile(r"\b3[,.\s]+2[,.\s]+1\b")),
    ("before-after", re.compile(r"\bbefore\b.*\bafter\b|\bwent from\b|\d+\s*(lbs?|kg|pounds)\s+to\s+\d+", re.I)),
    ("shock-stat", re.compile(r"\d+(\.\d+)?\s*(%|x\b|percent|million|billion|k\b)|\b\d{3,}\b", re.I)),
    ("provocative-question", re.compile(r"\?")),
    ("direct-callout", re.compile(r"^\W*(if you\b|calling all\b|attention\b|hey\s+\w+|"
                                  r"(for\s+)?(anyone|everyone|people|those)\s+who\b|this is for\b|\w+s,\s)", re.I)),
    ("open-mid-problem", re.compile(r"\b(tired of|sick of|struggl\w*|can'?t\s+\w+|stop\s+\w+ing|ugh|"
                                    r"why does|hate when|never again)\b", re.I)),
    ("big-reaction", re.compile(r"\b(omg|wait what|no way|i can'?t believe|obsessed|mind ?blown|shook)\b", re.I)),
]


def detect_mechanic(text):
    for name, rx in MECHANIC_RULES:
        if rx.search(text or ""):
            return name
    return ""


def normalise_mechanic(value):
    v = re.sub(r"[^a-z]+", "-", (value or "").lower()).strip("-")
    aliases = {"question": "provocative-question", "callout": "direct-callout", "stat": "shock-stat",
               "before-after-snap": "before-after", "list": "list-tease", "reaction": "big-reaction",
               "problem": "open-mid-problem", "interview": "street-interview", "macro": "satisfying-macro"}
    v = aliases.get(v, v)
    return v if v in MECHANICS else ("other" if v else "")


SPECIFIC_OFFER_RE = re.compile(
    r"\d+\s*%\s*off|\$\s?\d+(\.\d+)?\s*off|save\s+\$?\d+|\bbogo\b|buy\s+\w+\s*,?\s*get\s+\w+|"
    r"\b\d+\s+for\s+\$\s?\d+|free\s+shipping\s+(on|over)\s+\$?\d+|\$\s?\d+(\.\d+)?\b|"
    r"\b\d+\s*(day|week|month)s?\s+free\b|first\s+\w+\s+free", re.I)
GENERIC_OFFER_RE = re.compile(
    r"\b(free\s+trial|try\s+(it\s+)?free|free\s+shipping|sale|discount|deal|promo|code\b|coupon|"
    r"limited[- ]time|special\s+offer|free\s+gift|bundle|black\s+friday|cyber\s+monday)\b", re.I)
RISK_REVERSAL_RE = re.compile(
    r"\b(guarantee[d]?|money[- ]back|risk[- ]free|free\s+returns?|cancel\s+any\s*time|no\s+credit\s+card|"
    r"no\s+commitment|refund)\b", re.I)


def offer_profile(row):
    text = " ".join([row.get("offer") or "", row.get("primary_text") or "", row.get("headline") or ""])
    found = []
    m = SPECIFIC_OFFER_RE.search(text)
    if m:
        found.append(m.group(0).strip())
    g = GENERIC_OFFER_RE.search(text)
    if g:
        found.append(g.group(0).strip())
    r = RISK_REVERSAL_RE.search(text)
    if r:
        found.append(r.group(0).strip())
    return bool(m), bool(g), bool(r), found


ASK_RE = re.compile(
    r"\b(shop|buy|order|try|get|grab|claim|download|install|book|start|join|sign\s?up|subscribe|learn|"
    r"discover|find|see|watch|save|tap|click|visit|apply|register|call|request|schedule)\b", re.I)


# ── angles ───────────────────────────────────────────────────────────────────────────────────────
# The taxonomy in knowledge/angles.md. Keywords are a fallback for rows the agent did not label.
ANGLES = {
    "price-value": r"\b(cheap\w*|afford\w*|price[ds]?|value|less than|half the|for just|budget|starting at|starts at)\b|"
                   r"only \$|from \$\s?\d|\$\s?\d[\d,.]*\s*(?:/|a |an |per )\s*(?:mo\b|month|year|yr\b|user|person|seat|worker|employee|week)",
    "deal-promo": r"%\s*off|\b(sale|discount|deal|promo|code|coupon|bogo|free shipping|black friday|cyber monday)\b",
    "convenience-speed": r"\b(easy|easier|fast|faster|quick\w*|minutes?|seconds?|instantly|simple|effortless|one click|in one place|save time)\b",
    "health-ingredients": r"\b(sugar|protein|prebiotic\w*|probiotic\w*|gut|ingredients?|natural|organic|clean|vitamins?|calories|fiber|keto|vegan|gluten)\b",
    "taste-sensory": r"\b(flavou?rs?|taste\w*|delicious|tasty|juicy|crunchy|refreshing|mouthwatering|yum\w*|creamy|smooth|asmr)\b",
    "social-proof": r"\b(reviews?|rated|stars?|customers|loved by|best[- ]?sell\w*|sold out|#1|million|trusted by|thousands of)\b",
    "authority-press": r"\b(as seen|featured in|doctors?|dermatologists?|experts?|approved|award\w*|recommended by|clinically)\b",
    "problem-pain": r"\b(tired of|sick of|struggl\w*|stop \w+ing|never again|hate|pain|problem|frustrat\w*|stuck|annoying)\b",
    "transformation": r"\b(before|after|results?|lost \d+|went from|transform\w*|glow up|changed my)\b",
    "comparison": r"\b(vs\.?|versus|better than|unlike|switch(ed)? from|alternative|replace[sd]?|compared to|the old way)\b",
    "identity-community": r"\b(moms?|dads?|gen z|founders?|creators?|teams?|community|people like you|for women|for men|parents)\b",
    "new-product": r"\b(new|introducing|launch\w*|just dropped|now available|now at|meet the|limited edition)\b",
    "urgency-scarcity": r"\b(limited|ends|today only|last chance|while supplies last|hurry|don'?t miss|only \d+ left|selling fast)\b",
    "seasonal-gift": r"\b(holiday\w*|christmas|xmas|gifts?|gifting|valentine\w*|mother'?s day|father'?s day|summer|halloween|thanksgiving)\b",
    "creator-ugc": r"(#ad\b|#\w*partner\b|\bmy favou?rite\b|\bi tried\b|\bobsessed\b|\bhonest review\b)",
    "sustainability": r"\b(sustainab\w*|recycl\w*|planet|eco\w*|carbon|plastic[- ]free|compostable)\b",
    "productivity-roi": r"\b(productiv\w*|workflow\w*|roi|revenue|scale|automat\w*|save hours|hours a week|pipeline|efficien\w*)\b",
    "risk-reversal": r"\b(guarantee\w*|free trial|try (it )?free|cancel any\s*time|no credit card|risk[- ]free|money[- ]back|free returns?)\b",
    "founder-story": r"\b(founder|we started|our story|family[- ]owned|i started|i built|why we made)\b",
    "free-resource": r"\b(guide|template|e-?book|webinar|checklist|playbook|whitepaper|free report|download (the|our|your))\b",
}
ANGLE_RES = {k: re.compile(v, re.I) for k, v in ANGLES.items()}


def row_angles(row):
    labelled = [a.strip().lower() for a in re.split(r"[;,|]", row.get("angle") or "") if a.strip()]
    if labelled:
        return labelled
    text = " ".join([row.get("primary_text") or "", row.get("headline") or "", row.get("hook") or ""])
    hits = []
    for name, rx in ANGLE_RES.items():
        n = len(rx.findall(text))
        if n:
            hits.append((n, name))
    if (row.get("advertiser") or "").lower().find(" with ") > 0 and "creator-ugc" not in [h[1] for h in hits]:
        hits.append((1, "creator-ugc"))
    hits.sort(key=lambda h: (-h[0], list(ANGLES).index(h[1])))
    return [h[1] for h in hits[:3]]


# ── scoring ──────────────────────────────────────────────────────────────────────────────────────
# Median days live by format in the 2,073-ad study (knowledge/formats.md). Video splits by length.
FORMAT_MEDIAN_DAYS = {"image": 150, "carousel": 148, "video": 108, "flexible": 94, "catalog": 73}
VIDEO_LENGTH_MEDIAN_DAYS = [(10, 166), (20, 120), (30, 130), (60, 112), (10 ** 9, 78)]
BEST_MEDIAN = 166
FORMAT_ALIASES = {
    "single image": "image", "static": "image", "photo": "image", "single image ad": "image",
    "reel": "video", "reels": "video", "video ad": "video", "gif": "video",
    "dynamic": "flexible", "flexible format": "flexible", "multiple creatives": "flexible", "dco": "flexible",
    "dpa": "catalog", "product feed": "catalog", "collection": "catalog", "carousel ad": "carousel",
}


def normalise_format(value):
    v = (value or "").strip().lower()
    return FORMAT_ALIASES.get(v, v)


def to_int(value, default=None):
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return default


def score_format(fmt, seconds):
    if fmt == "video" and seconds:
        for limit, median in VIDEO_LENGTH_MEDIAN_DAYS:
            if seconds <= limit:
                return round(MAX["format"] * median / BEST_MEDIAN, 1)
    if fmt in FORMAT_MEDIAN_DAYS:
        return round(MAX["format"] * FORMAT_MEDIAN_DAYS[fmt] / BEST_MEDIAN, 1)
    return MAX["format"] / 2  # no base rate for this format (text, document, ...): neutral


def norm_copy(text):
    return re.sub(r"\W+", " ", (text or "").lower()).strip()


def ad_key(row):
    if (row.get("ad_id") or "").strip():
        return "%s:%s" % ((row.get("library") or "").strip().lower(), row["ad_id"].strip())
    raw = "|".join([row.get("brand") or "", norm_copy(row.get("primary_text")), norm_copy(row.get("headline")),
                    normalise_format(row.get("format"))])
    return "h:" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def is_yes(value):
    return (value or "").strip().lower() in ("yes", "y", "true", "1", "own", "x")


def run_points(days):
    """40 points rising evenly to 180 days (a long runner), then 5 more to a full year."""
    if days <= 180:
        return round(40.0 * days / 180, 1)
    return round(40 + 5.0 * (min(days, 365) - 180) / 185, 1)


def score_row(row, audit_date, same_copy):
    flags = []
    days = days_running(row, audit_date)
    if days is None:
        flags.append("no start date")
    s_run = 0.0 if days is None else run_points(days)
    if days is not None and (row.get("status") or "").lower() == "inactive" and days < 14:
        flags.append("short test")

    copies = max(to_int(row.get("copies"), 1) or 1, 1 + same_copy)
    s_scale = 0 if copies <= 1 else (5 if copies == 2 else (8 if copies < 5 else 10))
    if is_yes(row.get("multiple_versions")):
        s_scale = min(MAX["scale"], s_scale + 2)

    fmt = normalise_format(row.get("format"))
    seconds = to_int(row.get("video_seconds"))
    s_format = score_format(fmt, seconds)
    if fmt == "carousel":
        flags.append("carousel base rate is a small sample")

    hook = hook_text(row)
    mechanic = normalise_mechanic(row.get("hook_mechanic")) or detect_mechanic(hook)
    s_hook = 0
    if mechanic:
        s_hook += 5
    if NUMBER_RE.search(hook):
        s_hook += 4
    if SOCIAL_PROOF_RE.search(hook):
        s_hook += 2
    if any(w not in ACRONYMS for w in CAPS_RE.findall(hook)):
        s_hook += 1
    if hook and len(hook) <= TRUNCATE_AT:
        s_hook += 3
    if hook and EMOJI_RE.match(hook.lstrip()):
        s_hook -= 2
        flags.append("opens with an emoji")
    s_hook = max(0, min(MAX["hook"], s_hook))
    if not hook:
        flags.append("no hook text")
    if re.match(r"this content was removed", (row.get("primary_text") or "").strip(), re.I):
        flags.append("removed by the library")
    if not_seen(row, audit_date):
        flags.append("not seen on %s" % audit_date.isoformat())

    specific, generic, risk, found = offer_profile(row)
    s_offer = 7 if specific else (5 if generic or (row.get("offer") or "").strip() else 0)
    if risk:
        s_offer += 3
    s_offer = min(MAX["offer"], s_offer)

    words = word_count(row.get("primary_text"))
    s_cta = 0
    if (row.get("cta") or "").strip():
        s_cta += 4
    if ASK_RE.search(" ".join([row.get("primary_text") or "", row.get("headline") or ""])):
        s_cta += 3
    s_cta += 3 if words >= 25 else (1 if words >= 15 else 0)
    s_cta = min(MAX["cta"], s_cta)

    total = round(s_run + s_scale + s_format + s_hook + s_offer + s_cta, 1)
    out = dict(row)
    out.update({
        "format": fmt or row.get("format", ""),
        "days_running": "" if days is None else days,
        "run_band": run_band(days),
        "same_copy_ads": same_copy,
        "mechanic": mechanic,
        "offer_found": "; ".join(found),
        "angles": "; ".join(row_angles(row)),
        "score_run": s_run, "score_scale": s_scale, "score_format": s_format, "score_hook": s_hook,
        "score_offer": s_offer, "score_cta": s_cta, "score_total": total, "flags": "; ".join(flags),
    })
    return out


def score_all(rows, audit_date):
    groups = {}
    for r in rows:
        k = (r.get("brand", "").lower(), norm_copy(r.get("primary_text")), norm_copy(r.get("headline")))
        if k[1] or k[2]:
            groups[k] = groups.get(k, 0) + 1
    scored = []
    for r in rows:
        k = (r.get("brand", "").lower(), norm_copy(r.get("primary_text")), norm_copy(r.get("headline")))
        same = groups.get(k, 1) - 1 if (k[1] or k[2]) else 0
        scored.append(score_row(r, audit_date, same))
    scored.sort(key=lambda r: (-r["score_total"], -(to_int(r["days_running"], -1)), r.get("brand", "")))
    for i, r in enumerate(scored, 1):
        r["rank"] = i
    return scored


# ── summary ──────────────────────────────────────────────────────────────────────────────────────
def median_or_none(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def launch_batches(dates, window=3, minimum=3):
    """Groups of at least `minimum` ads whose start dates fall within `window` days of each other."""
    dates = sorted(d for d in dates if d)
    batches, current = [], []
    for d in dates:
        if current and (d - current[0]).days > window:
            if len(current) >= minimum:
                batches.append(current)
            current = []
        current.append(d)
    if len(current) >= minimum:
        batches.append(current)
    return [{"from": b[0].isoformat(), "to": b[-1].isoformat(), "ads": len(b)} for b in batches]


def top_spread(scored, n=15, per_brand=3):
    """The top n ads with at most per_brand from any one brand, so one brand's variants cannot fill the list."""
    out, count = [], {}
    for r in scored:
        if "removed by the library" in r.get("flags", ""):
            continue  # its run length is real, but nobody can see what it was
        if count.get(r["brand"], 0) < per_brand:
            out.append(r)
            count[r["brand"]] = count.get(r["brand"], 0) + 1
        if len(out) == n:
            break
    return out


def summarise(scored, audit_date, brand_angles=None):
    brands = {}
    for r in scored:
        b = brands.setdefault(r["brand"], {"own": False, "rows": []})
        b["own"] = b["own"] or is_yes(r.get("own"))
        b["rows"].append(r)

    brand_out = []
    for name, b in brands.items():
        rows = b["rows"]
        days = [to_int(r["days_running"]) for r in rows]
        dated = [d for d in days if d is not None]
        formats = {}
        for r in rows:
            formats[r["format"] or "unknown"] = formats.get(r["format"] or "unknown", 0) + 1
        angle_counts = {}
        for r in rows:
            for a in [x.strip() for x in r["angles"].split(";") if x.strip()]:
                angle_counts[a] = angle_counts.get(a, 0) + 1
        captions = {}
        for r in rows:
            c = norm_copy(r.get("primary_text"))
            if c:
                captions[c] = captions.get(c, 0) + 1
        top_caption_uses = max(captions.values()) if captions else 0
        top_caption = ""
        if top_caption_uses > 1:
            for r in rows:
                if norm_copy(r.get("primary_text")) and captions[norm_copy(r.get("primary_text"))] == top_caption_uses:
                    top_caption = first_line(r.get("primary_text"))
                    break
        secs = [to_int(r.get("video_seconds")) for r in rows if r["format"] == "video"]
        brand_out.append({
            "brand": name,
            "own": b["own"],
            "ads": len(rows),
            "active": sum(1 for r in rows if (r.get("status") or "").lower() == "active" and not not_seen(r, audit_date)),
            "with_dates": len(dated),
            "median_days": median_or_none(dated),
            "proven_60_plus": sum(1 for d in dated if d >= 60),
            "long_runners_180_plus": sum(1 for d in dated if d >= 180),
            "formats": dict(sorted(formats.items(), key=lambda kv: -kv[1])),
            "median_video_seconds": median_or_none([s for s in secs if s]),
            "top_angles": [a for a, _ in sorted(angle_counts.items(), key=lambda kv: -kv[1])[:3]],
            "most_reused_caption": top_caption,
            "most_reused_caption_ads": top_caption_uses if top_caption_uses > 1 else 0,
            "launch_batches": launch_batches([parse_date(r.get("start_date")) for r in rows]),
            "best_ad_rank": min(r["rank"] for r in rows),
        })
    brand_out.sort(key=lambda b: (not b["own"], -(b["median_days"] or 0)))

    angles = {}
    for r in scored:
        own = is_yes(r.get("own"))
        d = to_int(r["days_running"])
        for a in [x.strip() for x in r["angles"].split(";") if x.strip()]:
            s = angles.setdefault(a, {"angle": a, "competitor_ads": 0, "competitor_brands": set(),
                                      "proven_competitor_ads": 0, "proven_brands": set(), "proven_ad_days": 0,
                                      "own_ads": 0})
            if own:
                s["own_ads"] += 1
            else:
                s["competitor_ads"] += 1
                s["competitor_brands"].add(r["brand"])
                if d is not None and d >= 60:
                    s["proven_competitor_ads"] += 1
                    s["proven_brands"].add(r["brand"])
                    s["proven_ad_days"] += d
    angle_out = []
    for s in angles.values():
        s = dict(s)
        s["competitor_brands"] = sorted(s["competitor_brands"])
        s["proven_brands"] = sorted(s["proven_brands"])
        # Paid for: two competitors each kept an ad on it for 60+ days, or one kept three.
        s["paid_for"] = len(s["proven_brands"]) >= 2 or s["proven_competitor_ads"] >= 3
        angle_out.append(s)
    angle_out.sort(key=lambda s: (-s["proven_ad_days"], -s["competitor_ads"], s["angle"]))

    paid_for = [s["angle"] for s in angle_out if s["paid_for"]]
    brand_missing = [s["angle"] for s in angle_out if s["paid_for"] and s["own_ads"] == 0]
    covered = {s["angle"] for s in angle_out if s["competitor_ads"]}
    nobody = [a for a in ANGLES if a not in covered]
    claims = [a.strip().lower() for a in (brand_angles or []) if a.strip()]
    white_space = [a for a in claims if a not in covered]

    return {
        "audit_date": audit_date.isoformat(),
        "ads": len(scored),
        "brands": brand_out,
        "angles": angle_out,
        "paid_for_angles": paid_for,
        "competitors_pay_for_brand_does_not": brand_missing,
        "angles_nobody_runs": nobody,
        "brand_claims_nobody_runs": white_space,
        "top_ads": [{k: r.get(k, "") for k in ("rank", "brand", "library", "format", "days_running", "score_total",
                                                "mechanic", "angles", "url")} for r in top_spread(scored)],
    }


def fmt_num(v):
    if v is None or v == "":
        return "n/a"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def summary_markdown(summary, scored):
    out = ["# Ad audit summary, %s" % summary["audit_date"], "",
           "%d ads scored. Scores are out of 100: run 45, scale 10, format 10, hook 15, offer 10, CTA 10 "
           "(see knowledge/scoring.md)." % summary["ads"], "", "## Brands", "",
           "| Brand | Ads | Active | Median days | 60+ days | 180+ days | Formats | Top angles | Reused caption |",
           "|---|---:|---:|---:|---:|---:|---|---|---|"]
    for b in summary["brands"]:
        formats = ", ".join("%s %d" % (k, v) for k, v in b["formats"].items())
        cap = ("%d ads: \"%s\"" % (b["most_reused_caption_ads"], b["most_reused_caption"][:60])) if b["most_reused_caption_ads"] else ""
        out.append("| %s%s | %d | %d | %s | %d | %d | %s | %s | %s |" % (
            b["brand"], " (you)" if b["own"] else "", b["ads"], b["active"], fmt_num(b["median_days"]),
            b["proven_60_plus"], b["long_runners_180_plus"], formats, ", ".join(b["top_angles"]), cap.replace("|", "/")))
    out += ["", "## Angles", "",
            "| Angle | Competitor ads | Brands running it | Proven ads (60+ days) | Brands with proven ads | Proven ad-days | Your ads | Paid for |",
            "|---|---:|---|---:|---|---:|---:|---|"]
    for s in summary["angles"]:
        out.append("| %s | %d | %s | %d | %s | %d | %d | %s |" % (
            s["angle"], s["competitor_ads"], ", ".join(s["competitor_brands"]), s["proven_competitor_ads"],
            ", ".join(s["proven_brands"]), s["proven_ad_days"], s["own_ads"], "yes" if s["paid_for"] else ""))
    out += ["", "**Competitors keep paying for, you do not run:** %s" % (", ".join(summary["competitors_pay_for_brand_does_not"]) or "none"),
            "", "**Nobody in this set runs:** %s" % (", ".join(summary["angles_nobody_runs"]) or "none")]
    if summary["brand_claims_nobody_runs"]:
        out += ["", "**Your claims no competitor runs:** %s" % ", ".join(summary["brand_claims_nobody_runs"])]
    batches = [(b["brand"], x) for b in summary["brands"] for x in b["launch_batches"]]
    if batches:
        out += ["", "## Launch batches (3+ ads started within 3 days)", ""]
        for brand, x in batches:
            out.append("- %s: %d ads, %s to %s" % (brand, x["ads"], x["from"], x["to"]))
    out += ["", "## Top 15 ads (at most 3 per brand; the full ranking is in scores.csv)", "",
            "| Rank | Brand | Format | Days | Score | Mechanic | Angles | Link |",
            "|---:|---|---|---:|---:|---|---|---|"]
    for r in top_spread(scored):
        out.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            r["rank"], r["brand"], r["format"], fmt_num(r["days_running"]), fmt_num(r["score_total"]),
            r["mechanic"], r["angles"], ("[ad](%s)" % r["url"]) if r.get("url") else ""))
    return "\n".join(out) + "\n"


# ── rerun ────────────────────────────────────────────────────────────────────────────────────────
def latest_snapshot(history_dir, before):
    if not os.path.isdir(history_dir):
        return None
    dates = sorted(d for d in os.listdir(history_dir)
                   if parse_date(d) and parse_date(d) < before and os.path.exists(os.path.join(history_dir, d, "ads.csv")))
    return os.path.join(history_dir, dates[-1]) if dates else None


def compare(prev_rows, cur_rows, prev_date, cur_date):
    prev = {ad_key(r): r for r in prev_rows}
    cur = {ad_key(r): r for r in cur_rows}
    active = is_active
    new = [cur[k] for k in cur if k not in prev]
    # Stopped: the library now shows an end date. Not seen: it was running and this read did not find it,
    # which is either a stop or an ad that simply did not load on the page. They are reported apart.
    stopped = [cur[k] for k in cur if k in prev and active(prev[k]) and not active(cur[k])]
    unseen = [prev[k] for k in prev if active(prev[k]) and (k not in cur or not_seen(cur[k], cur_date))]
    crossed = []
    for k in cur:
        if k in prev and active(cur[k]) and not not_seen(cur[k], cur_date):
            before, after = days_running(prev[k], prev_date), days_running(cur[k], cur_date)
            if before is not None and after is not None:
                for t in (90, 180):
                    if before < t <= after:
                        crossed.append((cur[k], t, after))
    brands = sorted({r.get("brand", "") for r in prev_rows} | {r.get("brand", "") for r in cur_rows})
    per_brand = []
    for b in brands:
        p = [r for r in prev_rows if r.get("brand") == b]
        c = [r for r in cur_rows if r.get("brand") == b]
        per_brand.append({
            "brand": b, "ads_before": len(p), "ads_now": len(c),
            "new_ads": sum(1 for r in new if r.get("brand") == b),
            "stopped_ads": sum(1 for r in stopped if r.get("brand") == b),
            "not_seen_ads": sum(1 for r in unseen if r.get("brand") == b),
            "median_days_before": median_or_none([days_running(r, prev_date) for r in p]),
            "median_days_now": median_or_none([days_running(r, cur_date) for r in c]),
        })

    def angle_counts(rows):
        out = {}
        for r in rows:
            if is_yes(r.get("own")):
                continue
            for a in row_angles(r):
                out[a] = out.get(a, 0) + 1
        return out
    a_prev, a_cur = angle_counts(prev_rows), angle_counts(cur_rows)
    shifts = sorted(((a, a_prev.get(a, 0), a_cur.get(a, 0)) for a in set(a_prev) | set(a_cur)
                     if a_prev.get(a, 0) != a_cur.get(a, 0)), key=lambda t: -abs(t[2] - t[1]))
    return {"new": new, "stopped": stopped, "not_seen": unseen, "crossed": crossed, "per_brand": per_brand, "angle_shifts": shifts,
            "new_brands": [b for b in brands if not any(r.get("brand") == b for r in prev_rows)]}


def label(row):
    return row.get("url") or first_line(row.get("primary_text"))[:70] or ad_key(row)


def changes_markdown(diff, prev_date, cur_date):
    out = ["# What changed, %s to %s" % (prev_date.isoformat(), cur_date.isoformat()), "",
           "| Brand | Ads then | Ads now | New | Stopped | Not seen | Median days then | Median days now |",
           "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for b in diff["per_brand"]:
        out.append("| %s | %d | %d | %d | %d | %d | %s | %s |" % (
            b["brand"], b["ads_before"], b["ads_now"], b["new_ads"], b["stopped_ads"], b["not_seen_ads"],
            fmt_num(b["median_days_before"]), fmt_num(b["median_days_now"])))
    if diff["new_brands"]:
        out += ["", "**New in the audit:** " + ", ".join(diff["new_brands"])]
    out += ["", "## Still running and now proven", ""]
    out += ["- %s: crossed %d days (now %d) %s" % (r.get("brand"), t, d, label(r))
            for r, t, d in diff["crossed"]] or ["- none"]
    out += ["", "## New ads (%d)" % len(diff["new"]), ""]
    out += ["- %s: %s %s" % (r.get("brand"), normalise_format(r.get("format")) or "ad",
                              label(r)) for r in diff["new"][:40]] or ["- none"]
    out += ["", "## Stopped ads (%d)" % len(diff["stopped"]), "",
            "An ad that stopped after a long run was probably replaced; one that stopped within two weeks was "
            "probably a test that lost.", ""]
    out += ["- %s: %s %s" % (r.get("brand"), normalise_format(r.get("format")) or "ad",
                              label(r)) for r in diff["stopped"][:40]] or ["- none"]
    out += ["", "## Not seen this time (%d)" % len(diff["not_seen"]), "",
            "Running last time and not found in this read. Either it stopped, or it did not load on the page: open "
            "its link before reading anything into it.", ""]
    out += ["- %s: %s %s" % (r.get("brand"), normalise_format(r.get("format")) or "ad",
                              label(r)) for r in diff["not_seen"][:40]] or ["- none"]
    out += ["", "## Angle shifts among competitors", ""]
    out += ["- %s: %d -> %d ads" % s for s in diff["angle_shifts"][:15]] or ["- none"]
    return "\n".join(out) + "\n"


# ── io ───────────────────────────────────────────────────────────────────────────────────────────
def read_text(path):
    """UTF-8 (with or without a byte-order mark), falling back to Windows-1252, which is what Excel on Windows saves."""
    with open(path, "rb") as f:
        raw = f.read()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def read_rows(path):
    reader = csv.DictReader(io.StringIO(read_text(path), newline=""))
    missing = [c for c in ("brand",) if c not in (reader.fieldnames or [])]
    if missing:
        raise SystemExit("%s: missing column(s) %s. Start from templates/ads.csv." % (path, ", ".join(missing)))
    rows = []
    for r in reader:
        r = {k.strip(): (v or "").strip() for k, v in r.items() if k}
        if any(r.values()) and r.get("brand"):
            for c in COLUMNS:
                r.setdefault(c, "")
            rows.append(r)
    return rows


def write_csv(path, rows, columns):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def main(argv=None):
    p = argparse.ArgumentParser(description="Score the ads in an ad audit and summarise the market.")
    p.add_argument("ads", help="path to ads.csv")
    p.add_argument("--date", help="audit date, YYYY-MM-DD (default: today)")
    p.add_argument("--out", help="output folder (default: the folder holding ads.csv)")
    p.add_argument("--brand-angles", default="", help="comma-separated angles the brand claims, from brand.md")
    p.add_argument("--previous", help="an earlier snapshot folder to compare against (default: the latest in history/)")
    p.add_argument("--no-snapshot", action="store_true", help="do not write history/ or rerun-log.csv")
    a = p.parse_args(argv)

    audit_date = parse_date(a.date) if a.date else dt.date.today()
    if not audit_date:
        raise SystemExit("--date must look like 2026-12-08")
    out = a.out or os.path.dirname(os.path.abspath(a.ads))
    os.makedirs(out, exist_ok=True)
    rows = read_rows(a.ads)
    if not rows:
        raise SystemExit("%s has no ads yet. Fill it from the libraries first (see SKILL.md, step 3)." % a.ads)

    bad = [r for r in rows if r.get("start_date") and not parse_date(r["start_date"])]
    if bad:
        print("WARNING: %d ads have a start_date the scorer cannot read (for example %r); they get 0 run points. "
              "Write dates as YYYY-MM-DD (a spreadsheet may have rewritten them as 8/14/2026)."
              % (len(bad), bad[0]["start_date"]), file=sys.stderr)
    scored = score_all(rows, audit_date)
    columns = COLUMNS + [c for c in SCORE_COLUMNS if c not in COLUMNS]
    extra = [k for k in rows[0] if k not in columns]
    write_csv(os.path.join(out, "scores.csv"), scored, columns + extra)
    summary = summarise(scored, audit_date, [x for x in a.brand_angles.split(",")])
    with open(os.path.join(out, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    with open(os.path.join(out, "summary.md"), "w", encoding="utf-8") as f:
        f.write(summary_markdown(summary, scored))

    history = os.path.join(out, "history")
    prev_dir = a.previous or latest_snapshot(history, audit_date)
    if prev_dir:
        prev_date = parse_date(os.path.basename(os.path.normpath(prev_dir))) or audit_date
        diff = compare(read_rows(os.path.join(prev_dir, "ads.csv")), rows, prev_date, audit_date)
        with open(os.path.join(out, "changes.md"), "w", encoding="utf-8") as f:
            f.write(changes_markdown(diff, prev_date, audit_date))
    else:
        diff = None

    if not a.no_snapshot:
        snap = os.path.join(history, audit_date.isoformat())
        os.makedirs(snap, exist_ok=True)
        shutil.copyfile(a.ads, os.path.join(snap, "ads.csv"))
        shutil.copyfile(os.path.join(out, "scores.csv"), os.path.join(snap, "scores.csv"))
        log = os.path.join(out, "rerun-log.csv")
        fields = ["date", "brand", "own", "ads", "active", "median_days", "proven_60_plus", "long_runners_180_plus",
                  "new_ads", "stopped_ads", "not_seen_ads", "top_angle"]
        existing = []
        if os.path.exists(log):
            with open(log, newline="", encoding="utf-8") as f:
                existing = [r for r in csv.DictReader(f) if r.get("date") != audit_date.isoformat()]
        per = {b["brand"]: b for b in (diff["per_brand"] if diff else [])}
        for b in summary["brands"]:
            existing.append({"date": audit_date.isoformat(), "brand": b["brand"], "own": "yes" if b["own"] else "",
                             "ads": b["ads"], "active": b["active"], "median_days": fmt_num(b["median_days"]),
                             "proven_60_plus": b["proven_60_plus"], "long_runners_180_plus": b["long_runners_180_plus"],
                             "new_ads": per.get(b["brand"], {}).get("new_ads", ""),
                             "stopped_ads": per.get(b["brand"], {}).get("stopped_ads", ""),
                             "not_seen_ads": per.get(b["brand"], {}).get("not_seen_ads", ""),
                             "top_angle": (b["top_angles"] or [""])[0]})
        write_csv(log, existing, fields)

    print("Scored %d ads from %d brands -> %s" % (len(scored), len(summary["brands"]), os.path.join(out, "scores.csv")))
    print("Paid-for angles: %s" % (", ".join(summary["paid_for_angles"]) or "none yet"))
    print("Competitors pay for, you do not run: %s" % (", ".join(summary["competitors_pay_for_brand_does_not"]) or "none"))
    if diff:
        print("Compared with %s: %d new ads, %d stopped (changes.md)" % (os.path.basename(prev_dir), len(diff["new"]), len(diff["stopped"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
