# Meta Ad Library (Facebook, Instagram, Messenger, Threads)

The main source for this audit: every ad shows its start date, and ended ads show their end date.
No login needed. [More on using it](https://hermoso.ai/blog/how-to-use-meta-ad-library/).

## The link

```
https://www.facebook.com/ads/library/?active_status=all&ad_type=all&country=US&q=<Brand>&search_type=keyword_unordered&media_type=all
```

- `active_status=all` (not `active`) so ended long runners, the past winners, are included.
- `country`: the market you sell in, two letters. `ALL` works too.
- The keyword search also returns other advertisers that mention the brand (retailers, delivery apps) and
  unrelated companies that share its name. `parse_meta_library.py` keeps only ads whose advertiser name
  matches the brand as a whole word and prints both the advertisers it kept and the ones it skipped: read
  both. Pass `--match` to tighten or widen it (`--match "spindrift sparkling|with spindrift"` dropped a
  hotel; `--match "quickbooks|intuit"` kept all of a brand's pages).
- To see one page's own view, type the brand into the library's search box with "All ads" selected and
  pick it from the suggestions (several pages can share a name: pick by follower count and handle). The URL
  gains `view_all_page_id=<id>`; set `active_status=all` in it. A brand's ads can run from more than one
  page, so this view can show fewer ads than the keyword search.
- A page view that says "No ads match" for active ads is how you confirm a brand has stopped advertising
  there. Say so in the report; it is often the most useful finding.

## Reading it

1. Open the link and wait for the results count ("~2,100 results").
2. Scroll down two or three times so 20 to 40 ads load. Do not script the scrolling or reload in a loop;
   read the page the way a person would, one search per brand.
3. Save the page's visible text (an agent's "get page text", or Select all + Copy into a .txt file).
4. `python3 scripts/parse_meta_library.py <file> --brand "<Brand>" --date <YYYY-MM-DD> --out <audit>/ads.csv`

What each ad card gives you, and the column it lands in:

| On the card | Column |
|---|---|
| Active / Inactive | `status` |
| Library ID | `ad_id`, `url` |
| Started running on 14 Aug 2026, or 7 Aug 2026 - 21 Aug 2026 | `start_date`, `end_date` |
| This ad has multiple versions | `multiple_versions` |
| 3 ads use this creative and text | `copies` |
| The advertiser ("Jane Doe with Poppi" is a partnership ad from a creator's page) | `advertiser` |
| Text under "Sponsored" | `primary_text` |
| 0:00 / 0:13 | `format` = video, `video_seconds` = 13 |
| DRINKPOPPI.COM, then a line | `landing_url`, `headline` |
| Shop now, Learn more | `cta` |

The page text cannot tell a carousel or catalog ad from a single image; the parser writes `image` and says
so in `notes`. Fix it by eye for the ads that matter (the top 30 by days running).

Two kinds of text, both parsed: an agent's "get page text" keeps the button labels; Select all + Copy drops
them but keeps the blank line before an image ad's headline. Issue and political ads ("Sponsored · Paid for
by ...") also show spend ranges; the parser reads their copy and ignores the rest. Cards Meta has taken
down read "This content was removed..." and are flagged `removed by the library`.

## Then look

For the 10 longest-running ads per competitor, open the ad (the `url` column) and write in `hook` what
happens in the first two seconds, then fill `hook_mechanic` and `angle` (see `knowledge/`). This is the
part of the audit that needs eyes; the scorer cannot watch a video.

## Limits

No spend or results for ordinary ads. Reach and targeting appear only for ads shown in the EU. The page
must be in English for the parser to read dates (Facebook language setting). Meta decides the order of
keyword results, so a sample of 20 to 40 is a sample, not a census.
