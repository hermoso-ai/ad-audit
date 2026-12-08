# Google Ads Transparency Center (Search, YouTube, Display, Shopping)

Good for volume and format, weak for run length.

## The link

```
https://adstransparency.google.com/?region=US&domain=<brand.com>
```

Searching by domain catches every advertiser account pointing at the site. You can also search the
advertiser's legal name.

## What you get

- The list shows roughly how many ads ("~300 ads") and a thumbnail per creative.
- Opening a creative shows **Last shown** and **Format** (Text, Image, Video) and how many variations.
  The first-shown date is rarely shown, so most Google rows go into `ads.csv` without a `start_date`.
- Text (search) ads show the headline and description in the preview; copy them into `headline` and
  `primary_text`.

## How to use it in the audit

1. Note the ad count and the format mix per brand in `competitors.md` (a brand with 300 Google ads and
   20 Meta ads is a search-first advertiser).
2. Add the 5 to 10 most recent creatives per brand to `ads.csv` with `library` = `google`, `status` =
   `active` if last shown in the past week, and the copy you can read.
3. Compare them with each other, not with dated Meta ads: undated rows get 0 run points.

Open creatives one at a time, as a person would; do not script it.
