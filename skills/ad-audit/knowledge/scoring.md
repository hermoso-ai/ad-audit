# How score_ads.py scores an ad

Each ad gets six scores that add up to a total out of 100. The total ranks the ads in this audit against
each other; it is not a grade of the ad's quality. Run length dominates on purpose, because it is the only
dimension that reflects money actually spent.

| Dimension | Max | How it is scored | Why |
|---|---:|---|---|
| Run | 45 | 40 points rising evenly to 180 days, then 5 more rising to a full year. No start date: 0 | The best free signal there is (`run-length.md`); a 500-day ad is stronger evidence than a 180-day one |
| Scale | 10 | Copies of the same creative and text: 2 = 5, 3 to 4 = 8, 5+ = 10; +2 if Meta shows "multiple versions" | Putting the same ad in several ad sets means more budget behind it |
| Format | 10 | The format's median days live in the 2,073-ad study, scaled so the best (video of 10 s or less, 166 days) = 10 | Base rates from `formats.md`; no base rate = 5 |
| Hook | 15 | Named mechanic 5, number in the first line 4, first line fits before the cut 3, social proof 2, a capitalised word 1, emoji opener -2 | First-line features that are more common in long runners (`copy.md`). "First line" is the ad's own copy (its headline when it has none), never the agent's `hook` note |
| Offer | 10 | A specific offer (a price, % off, 2 for $5, buy one get one) 7, or a general one (free trial, sale, code) 5; +3 for risk reversal (guarantee, free returns, cancel any time) | A clear reason to act now |
| CTA | 10 | A button 4, an explicit ask in the copy 3, copy of 25+ words 3 (15 to 24 words: 1) | Long runners carry more copy and more often "Learn more" (`copy.md`) |

Same caption across several of one brand's ads counts toward Scale even when the library does not group
them, so a brand running one control caption on many videos is visible.

## Flags

- `no start date`: the library did not show one (common for Google and non-EU LinkedIn ads).
- `short test`: ended after less than 14 days.
- `opens with an emoji`.
- `carousel base rate is a small sample` (64 ads in the study).
- `not seen on <date>`: the ad was running at the last read and this read did not find it; its days stop at
  `last_seen`.
- `removed by the library`: the platform took the ad down and shows no creative. It keeps its scores in
  `scores.csv` but is left out of the top list, since there is nothing to learn from.

## Limits

The scorer reads only what is in the CSV. It cannot watch a video: a label you write in `hook`,
`hook_mechanic` and `angle` after looking at the creative is better than its keyword guesses. The base rates
come from active US Meta ads; for Google, LinkedIn or other countries they are a starting point, not a law.
