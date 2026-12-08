# Days running: the one free signal that tracks money

The public ad libraries do not show spend, clicks or sales. They do show when each ad started and, for
ended ads, when it stopped. That date is the best free evidence of what works: an advertiser keeps paying
for an ad that earns its budget and switches off one that does not.

## What we measured

From [Hermoso Research No. 1](https://hermoso.ai/research/longest-running-ad-formats/), 2,073 active US
Meta ads from 1,179 advertisers, read on 26 October 2026:

| | Value |
|---|---|
| Median time live | 109 days |
| Share live 180 days or more | 28% |
| Ads shown as one version, median days live | 124 |
| Ads grouped with several versions, median days live | 72 |

Long runners tend to be one creative left alone. A pile of variants is usually a test still running.

## How to read it

- **Under 30 days:** new or a test. Tells you what a competitor is trying, not what works.
- **30 to 89 days:** surviving. Worth reading, not yet proof.
- **90 to 179 days:** proven for most budgets.
- **180 days or more:** a long runner. Read these first and closest.
- **An ended ad that ran 100+ days** was a winner that got replaced, often in a batch (see `patterns.md`).
  Use "all ads", not "active", so these show up.
- **An ended ad that ran under 14 days** was probably a test that lost. It is evidence of what not to make.

## What it cannot tell you

Every number above describes which ads *survive*, not which ones *sell*. Some long runners are forgotten,
and a brand with a small budget may leave everything on. Weigh run length together with scale (the same
creative copied across several ads, or the same caption on many videos) and with how many competitors
run the same angle. Three brands paying for the same idea for months is much stronger than one.

## Dates in the libraries

- **Meta** shows "Started running on <date>" for active ads and "<start> - <end>" for ended ads, per ad.
  This is the audit's main source.
- **Google Ads Transparency Center** shows "Last shown" per creative; it rarely shows the first date in
  the list view, so Google ads usually go into the audit without a start date.
- **LinkedIn** shows run dates only for ads served in the EU. Elsewhere, leave the start date empty and
  use the library's "Oldest to newest" sort and date filter to order ads instead.

Scored ads with no start date get 0 of the 45 run points and the flag `no start date`, so they cannot
outrank ads with proof. Compare them with each other, not with dated Meta ads.
