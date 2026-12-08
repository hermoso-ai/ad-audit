# TikTok Ad Library (EU ads only) and TikTok organic

## The library

```
https://library.tiktok.com/ads?region=all&adv_name=<Registered legal name>
```

Two things make it unlike Meta's:

1. **The search is an exact match on the advertiser's registered legal entity**, not the brand. "Duolingo"
   finds nothing; "Duolingo, Inc." finds its ads. Get the entity from the brand's terms or imprint page
   and put it in the `tiktok_entity` column of `competitors.csv`.
2. **It covers ads shown in the EU only** (it is TikTok's EU transparency library). A US-only advertiser
   returns nothing for any name.

When it works it shows each ad's first and last shown dates, so rows can go into `ads.csv` with
`library` = `tiktok` and real dates.

## Organic TikTok is often the better read

For brands that grow through creators, search the brand on TikTok and read the most-played videos by
accounts other than the brand. In the [brand studies](https://hermoso.ai/research/), Cal AI's creators
posted with their own promo codes, and Equals' most-played TikTok later ran as a Meta ad. Note any creator
video that matches a paid ad in `competitors.md`; it is not scored, but it tells you where a winning ad
came from.
