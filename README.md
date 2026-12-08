# Open Ad Audit: find the ads your competitors keep paying for, and brief the ones you should make next

[![Tests](https://github.com/hermoso-ai/ad-audit/actions/workflows/test.yml/badge.svg)](https://github.com/hermoso-ai/ad-audit/actions/workflows/test.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

Give your AI agent a domain. It reads the brand's site, finds 5 to 8 competitors, reads their ads in the **free
public ad libraries** (Meta, LinkedIn, Google, TikTok), scores every ad, finds the angles competitors keep paying
for and the ones nobody covers, and writes **five ranked ad briefs**. Everything is saved, so the same audit in 30
days shows what changed.

**No account, no API key, no sign-up.** One [Agent Skill](https://agentskills.io) with a knowledge base and four
small Python scripts (standard library only, tested). Works in Claude Code, Codex, Cursor, Gemini CLI and any agent
that can read files.

![A real run: reading a competitor's ads in the Meta Ad Library, then the finished report](assets/demo.gif)

## Give this repo to your agent

Paste this into Claude Code, Codex, Cursor or any agent with file access:

```
Use the ad audit skill at https://github.com/hermoso-ai/ad-audit (install it, or read
skills/ad-audit/SKILL.md and follow it). Run an ad audit for example.com. Show me the competitors
before you read any ads, use only the free public ad libraries, and save everything in
audits/example.com/ so we can run it again in 30 days.
```

## What you get

```
audits/example.com/
├── report.md          the audit: what the market keeps paying for, the gaps, five briefs ranked
├── briefs/01-….md     each brief: evidence, angle, hook, first two seconds, copy (short and long), proof, offer, specs
├── brand.md           what the site sells, prices, offer, proof, claims
├── competitors.md     who was compared and why
├── ads.csv            every ad read, one row each, with links back to the library
├── scores.csv         every ad scored and ranked
├── summary.md/.json   brands, angles, gaps, launch batches, reused captions, top ads
├── history/<date>/    a snapshot for the rerun
├── rerun-log.csv      one row per brand per run
└── changes.md         on a rerun: new ads, stopped ads, ads that crossed 90 or 180 days, angle shifts
```

## Two real audits

Both run on 8 December 2026 with only the free libraries, end to end, by an agent following this skill. Each
report's Limits section says what the run did not do (in the Gusto run, for example, the creatives were not
viewed one by one; its labels come from the ads' copy). Creators' names and handles in the example CSVs are
replaced with "Creator" and "@[creator]"; everything else is as the libraries showed it.

**[OLIPOP](examples/drinkolipop.com/report.md)** (prebiotic soda), against Poppi, Culture Pop, Health-Ade, Bloom,
Zevia, Spindrift and Liquid Death: 225 Meta ads.

> OLIPOP has no ads running on Facebook or Instagram in the US right now, in the middle of its biggest sale. [...]
> What competitors keep paying for is plain: one product, one ingredient or taste claim, on a single image.
> Spindrift's real-fruit packshots have run 503 days, Health-Ade's bottle shot 259, Liquid Death's sugar comparison
> chart 203. Among competitor ads live 90+ days, 22 of 50 are single images; among ads under 30 days, 7 of 59.

Briefs: [side by side](examples/drinkolipop.com/briefs/01-side-by-side.md),
[the fiber number](examples/drinkolipop.com/briefs/02-the-fiber-number.md),
[BOGO season](examples/drinkolipop.com/briefs/03-bogo-season.md),
[pour, fizz, sip](examples/drinkolipop.com/briefs/04-pour-fizz-sip.md),
[better than dessert](examples/drinkolipop.com/briefs/05-better-than-dessert.md).

**[Gusto](examples/gusto.com/report.md)** (payroll software), against Rippling, ADP, Paychex, OnPay, QuickBooks and
Justworks: 348 Meta ads and 67 LinkedIn ads. The finding: Gusto's ads are young (median 21 days) while Justworks'
free guides and Rippling's demo gift cards have run for months, and no ad in the set says what Gusto's pricing page
does, "no contracts, cancel anytime".

## How it works

The libraries do not show spend, but they show **how long every ad has run**, and an advertiser stops paying for
an ad that does not work. So the audit ranks on run length first and reads everything else around it.

| Step | What the agent does | Output |
|---|---|---|
| 1. Brand | Reads the homepage and pricing | `brand.md` |
| 2. Competitors | Web search, proposes 5 to 8, you confirm | `competitors.md`, `competitors.csv` |
| 3. Ads | One search per brand in each library, through its browser; without one, a [paste pack](examples/gusto.com/paste-pack.md) of prefilled links for you | `ads.csv` |
| 4. Score | `score_ads.py`: days running, format, hook, offer, CTA, scale | `scores.csv`, `summary.md` |
| 5. Gaps | Angles at least two competitors keep paying for; angles nobody runs; the brand's own claims nobody else makes | in the report |
| 6. Briefs | Five, ranked, each tied to the ads behind it | `briefs/` |
| 7. Rerun | Same folder in 30 days; the scorer compares with the last snapshot | `changes.md` |

### The score (out of 100)

| | Points | From |
|---|---:|---|
| Days running | 45 | 40 points rising to 180 days, 5 more to a year |
| Scale | 10 | the same creative and copy across several ads |
| Format | 10 | how long that format lasts across 2,073 live Meta ads |
| Hook | 15 | a named hook mechanic, a number in the first line, fits before "See more", no emoji opener |
| Offer | 10 | a specific offer, a general one, risk reversal |
| CTA | 10 | a button, an explicit ask, enough copy to carry it |

The weights and their sources: [`knowledge/scoring.md`](skills/ad-audit/knowledge/scoring.md).

## The evidence inside

The knowledge base comes from [Hermoso Research](https://hermoso.ai/research/), original studies counted from
public ad libraries, each cited where it is used:

- [Which ad formats run the longest on Meta?](https://hermoso.ai/research/longest-running-ad-formats/) 2,073 active
  US ads: single images are 26% of ads live 180+ days, against 10% of new ads.
- [What the copy of long-running ads looks like](https://hermoso.ai/research/ad-copy-in-long-running-ads/): long
  runners carry a median of 31 words against 19 for new ads, in 10 of 10 categories.
- [How long should a video ad be?](https://hermoso.ai/research/video-ad-length-vs-run-time/) Videos of 10 seconds or
  less had the longest median life (166 days).
- Brand studies of [Cal AI](https://hermoso.ai/research/how-cal-ai-runs-its-ads/),
  [Ridge](https://hermoso.ai/research/how-ridge-runs-its-meta-ads/) and
  [Equals](https://hermoso.ai/research/how-equals-runs-its-ads/): batch launches, one caption on many videos,
  creator pages, organic winners that became paid ads.

| File | What it holds |
|---|---|
| [`run-length.md`](skills/ad-audit/knowledge/run-length.md) | Why days running is the signal, and how to read it |
| [`formats.md`](skills/ad-audit/knowledge/formats.md) | Format and video-length base rates |
| [`copy.md`](skills/ad-audit/knowledge/copy.md) | Copy length, first lines and buttons in long runners |
| [`hooks.md`](skills/ad-audit/knowledge/hooks.md) | 17 hook mechanics, and how real programs open |
| [`angles.md`](skills/ad-audit/knowledge/angles.md) | 20 angles, and how "paid for" and "gaps" are decided |
| [`patterns.md`](skills/ad-audit/knowledge/patterns.md) | Patterns from real ad programs, each with the check that finds it |
| [`playbooks/`](skills/ad-audit/playbooks) | How to read the Meta, Google, LinkedIn and TikTok libraries |

## Install

**Claude Code**, as a plugin (adds the skill and an `/ad-audit` command):

```
/plugin marketplace add hermoso-ai/ad-audit
/plugin install ad-audit@ad-audit
```

**Any agent, with the open skills CLI** ([skills.sh](https://skills.sh)):

```bash
npx skills add hermoso-ai/ad-audit
```

**Codex CLI** (it reads the same marketplace file):

```bash
codex plugin marketplace add hermoso-ai/ad-audit && codex plugin add ad-audit@ad-audit
```

**Cursor:** `npx skills add hermoso-ai/ad-audit -a cursor`

**By hand:** copy [`skills/ad-audit`](skills/ad-audit) into your agent's skills folder (for Claude Code,
`~/.claude/skills/` or `.claude/skills/` in a project). Agents that read `AGENTS.md` can use the repo as it is.

The scripts need Python 3.9 or newer and nothing else.

## Using the libraries fairly

The ad libraries are transparency tools the platforms publish so anyone can see who is advertising. The skill
reads them the way a person does: one search per brand, a few scrolls, no scripted loops, no getting around a
login or a rate limit. It takes the angle and the mechanic from a competitor's ad, never its words or footage.

## Run the tests

```bash
python3 -m unittest discover -s tests -v
```

The parsers are tested on page text captured from the real libraries (names replaced), in both forms an agent
sees it (its own page read, and Select all + Copy); the scorer on every rule above; and the 30-day rerun end to
end: parse, label, score, parse a later read into the same file, score again.

## Contributing

Pull requests welcome: a library that changed its page, a sharper rule, a new playbook. Keep it keyless, cite a
public source for any number, and run the tests.

## License

MIT. Made by [Hermoso](https://hermoso.ai), the AI marketing agent and AI ad generator.
