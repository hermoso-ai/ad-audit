---
name: ad-audit
description: Run a competitor ad audit for any brand from its website. Finds 5 to 8 competitors, reads their ads in the free public ad libraries (Meta, Google, LinkedIn, TikTok), scores every ad on days running, format, hook, offer and CTA with a tested script, finds the angles competitors keep paying for and the gaps nobody covers, and writes 5 ranked ad briefs. Saves everything so a rerun in 30 days shows what changed. Use when asked to audit ads, research competitor ads, find ad angles or decide what ads to make next. No API key needed.
license: MIT
---

# Ad audit

"Run an ad audit for example.com" ends in a ranked report and five ad briefs, saved in files, built from
what competitors have **kept paying for**. The libraries do not show spend, but they show how long every
ad has run, and an advertiser stops paying for an ad that does not work. That is the signal this audit
runs on (`knowledge/run-length.md`).

Everything here is free and keyless: the brand's own site, a web search, the public ad libraries, and
four Python scripts with no dependencies (Python 3.9+). In the commands below, `scripts/` means this skill's
own `scripts/` folder: call it by its full path. `<audit>` means the audit folder, `audits/<domain>/`.

## Before you start

- **The brand:** a domain. If the user gave a name only, find the domain first.
- **The country:** default `US`; use the market the brand sells in.
- **The folder:** `audits/<domain>/` in the current directory. If it already holds an audit, this is a
  **rerun**: keep `competitors.csv` (ask whether to add or drop anyone) and **keep `ads.csv`**. Read the
  libraries again and parse into the same `ads.csv` with today's `--date`: ads seen again get their status,
  end date and `last_seen` refreshed and keep your labels; new ads are added; ads no longer found keep their
  old `last_seen`. The scorer then compares with the last snapshot by itself.
- **Browser or not:** if you can open web pages in a real browser (a browser tool, computer use), read the
  libraries yourself (step 3a). If you cannot, make a paste pack (step 3b). Plain web fetch is enough for
  the brand's site and the web search, and for the LinkedIn Ad Library if the fetch returns the page's raw
  HTML (a fetch that turns pages into markdown or text loses the markup the LinkedIn parser reads). Meta and
  Google render their results with JavaScript and need a browser.

## 1. Read the brand

Fetch the homepage and one or two pages that carry the offer (pricing, a bestseller, the product page,
"about"). Many sites answer a plain fetch with a bot challenge ("Just a moment...", "Enable JavaScript"); read
those in the browser, or ask the user to paste the pricing page. Fill `templates/brand.md` into `<audit>/brand.md`. Write down **claims as angle slugs**
from `knowledge/angles.md` (for example `health-ingredients, taste-sensory, price-value`), and the claims
only this brand can make. Quote the site; do not invent prices, numbers or reviews.

## 2. Pick 5 to 8 competitors

Search the web for "<brand> competitors", "<brand> alternatives", "best <category> brands" and, for
software, its category on review sites. Pick:

- 4 to 6 **direct** competitors (same product, same buyer, similar price);
- 1 or 2 **adjacent** brands (same buyer, a different way to solve the problem);
- optionally 1 **inspiration** brand outside the category that is known for strong ads.

Write `competitors.md` from the template (why each one is there) and `competitors.csv` (columns
`name, domain, own, linkedin, tiktok_entity`, with the audited brand as the first row and `own` = `yes`).
**Show the list to the user and let them change it before you read any ads.** If you are running without
a person to ask, go ahead and say in the report that the list was not confirmed.

## 3. Read the ads

One search per brand per library, at a person's pace (a second search with the full company name, or the
brand's page view, only when the first finds little). These are transparency tools the platforms publish
for exactly this kind of research; their terms forbid scripted bulk collection, so never loop requests,
reload to get more, or work around a login wall or a rate limit. 20 to 40 ads per brand is plenty.

Libraries by brand type:

| Brand | Read | Playbook |
|---|---|---|
| Any brand that advertises on Facebook or Instagram | Meta Ad Library, always | `playbooks/meta-ad-library.md` |
| Software, services, B2B | LinkedIn Ad Library | `playbooks/linkedin-ad-library.md` |
| Search-heavy (local, finance, software) | Google Ads Transparency Center | `playbooks/google-ads-transparency.md` |
| Sells in the EU, or grows through creators | TikTok Ad Library, TikTok search | `playbooks/tiktok-ad-library.md` |

### 3a. With a browser

For each brand, the audited one first:

1. Open the Meta link from the playbook, scroll two or three times, and save the page's visible text to
   `<audit>/raw/meta-<brand>.txt`.
2. Parse it: `python3 scripts/parse_meta_library.py <audit>/raw/meta-<brand>.txt --brand "<Name>" --date <YYYY-MM-DD> --out <audit>/ads.csv`
   (add `--own` for the audited brand).
3. **Check both lines it prints.** "Kept advertisers" must all be the brand or "<Creator> with <Brand>"; a
   keyword search for a common word finds hotels, clinics and other companies with the same name. "Skipped"
   must not hold the brand's own page under another name. Fix either with `--match "<regex>"` (for example
   `--match "spindrift sparkling|with spindrift"`). In a first audit, delete that brand's rows from `ads.csv`
   and parse again; on a rerun, delete only the wrong advertiser's rows, since parsing again refreshes the
   brand's own rows and keeps their labels.
   If a brand returns only a handful of its own ads, try its full company name as the keyword; a brand's
   ads can run from several pages, so the keyword search usually finds more than one page's own view.
4. For B2B brands, save the LinkedIn search page (`https://www.linkedin.com/ad-library/search?accountOwner=<Company>`)
   as HTML to `<audit>/raw/linkedin-<brand>.html` and run
   `python3 scripts/parse_linkedin_library.py <audit>/raw/linkedin-<brand>.html --brand "<Name>" --date <YYYY-MM-DD> --out <audit>/ads.csv`.
   Check its "Kept advertisers" line the same way (a restaurant called "gusto!" is not Gusto).
5. Google and TikTok have no parser: type the 5 to 10 rows you read into `ads.csv` (see their playbooks).

### 3b. Without a browser: the paste pack

`python3 scripts/paste_pack.py <audit>/competitors.csv --country <CC> --out <audit>`
writes `paste-pack.md`: one prefilled link per brand and library, and the file name to save each paste
under. Give it to the user, wait for "done" (or for the pastes in chat), then parse the Meta and LinkedIn files as in
3a, including the checks in 3a step 3, and type the Google and TikTok rows by hand. Text copied this way keeps dates, copy and video lengths but drops the
button labels, so CTA scores will be low for every brand alike.

### 3c. Look at the ads that matter

Sort `ads.csv` by start date. For the 10 longest-running ads of each competitor, open the ad (its `url`)
and fill in:

- `hook`: a note, for you and the report, on what happens in the first two seconds (video) or what the image
  shows (the scorer does not score this note; it scores the ad's own first line of copy);
- `hook_mechanic`: one slug from `knowledge/hooks.md`;
- `angle`: one or two slugs from `knowledge/angles.md`;
- `format`: fix `image` to `carousel` or `catalog` where the page text guessed wrong.

If you cannot see the creative, leave `hook` empty and label `hook_mechanic` from the first line of copy.

## 4. Score

```
python3 scripts/score_ads.py <audit>/ads.csv --date <YYYY-MM-DD> --brand-angles "<claims from brand.md>"
```

It writes `scores.csv` (every ad with days running, six scores and a rank), `summary.md` and
`summary.json` (brands, angles, gaps, launch batches, reused captions, top 15), a snapshot in `history/`
and a row per brand in `rerun-log.csv`. On a rerun it also writes `changes.md`: new ads, ads the
library now shows as ended, ads that crossed 90 or 180 days, and ads "not seen this time" (stopped, or just
not loaded: check their links). How the score works and
what it cannot see: `knowledge/scoring.md`.

## 5. Find the angles and the gaps

Read `summary.md` with `knowledge/angles.md` and `knowledge/patterns.md` open:

- **Paid for:** angles with proven (60+ day) ads from two or more competitors. Name the ads.
- **Competitors pay for it, the brand does not run it:** the usual source of the first brief.
- **Nobody runs it:** white space. Keep the ones that match a claim in `brand.md`; drop the irrelevant.
- **Formats and lengths that last in this set**, against the library-wide base rates in `knowledge/formats.md`.
- **Launch batches and reused captions:** what each competitor believes in now, and its control copy.
- **The brand's own ads:** how long they run, and which paid-for angles are missing.

Every claim in the report points to the ads behind it (library links) or to a number in `summary.md`.

## 6. Write five briefs

Fill `templates/brief.md` five times into `<audit>/briefs/01-<slug>.md` to `05-<slug>.md`, ranked:

1. the strongest paid-for angle the brand does not run yet, in the format that lasts longest in this set;
2. the brand's own claim that nobody else runs;
3. a format change (the static or the short cut of what already works, `knowledge/formats.md`), or the next
   strongest angle when the format already matches the market;
4. a hook test: the brand's best angle with a mechanic the market rewards;
5. one bolder idea from the inspiration brand or the patterns file.

Each brief carries its evidence, the first two seconds as something a camera can film, a short and a long
primary text, a headline, the proof and real offer from `brand.md`, the button and the specs. Never copy a
competitor's ad, words or footage: take the angle and the mechanic, and make it the brand's own.

## 7. Write the report

Fill `templates/report.md` into `<audit>/report.md`. Before you finish, recompute every number in the report
and briefs from `summary.md` or `scores.csv`; say "brands with proven ads" where you mean proof, not
"brands running it". Lead with the short version a busy founder
reads in 30 seconds. Keep the closing note from the template exactly as it is, labelled as an ad, and add
nothing else that sells.

Then tell the user where the files are, the five brief names in one line each, and: "Run the audit again in
30 days to see what changed."

## Rules

- Evidence over opinion: every finding names its ads or its number. If the libraries showed too little
  (under 10 ads for a competitor, no dates), say so instead of guessing.
- A long run is a signal, not proof of sales. Say "kept running", not "worked".
- Ad libraries change daily. Date everything.
- Do not put spend, CPMs or results in the report; the libraries do not show them for ordinary ads.
