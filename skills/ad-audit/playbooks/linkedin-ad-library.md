# LinkedIn Ad Library (B2B)

Use it for software, services and anything sold to businesses.

## The link

```
https://www.linkedin.com/ad-library/search?accountOwner=<Company>
```

`accountOwner` is the company name as LinkedIn shows it. The search results page is served as ordinary
HTML, so a fetch that returns the raw HTML (curl, or a fetch tool with a raw mode) can save it without a
browser. A fetch that converts the page to markdown or text will not work with the parser. If the page says
"Failed to load", try `keyword=<company>` or open it in a browser and save it.

## What you get

- Each result: the advertiser, the ad's first lines, the headline, the button, and a "View details" link
  to `https://www.linkedin.com/ad-library/detail/<id>`.
- The detail page adds the format ("Single Image Ad", "Video Ad", "Document Ad", "Carousel Ad", "Text Ad",
  "Conversation Ad") and who paid for it.
- **Run dates appear only for ads served in the EU.** For other ads leave `start_date` empty. The search
  can be sorted "Oldest to newest" and filtered by date (it only covers ads from the past year), which
  orders ads even without exact dates.

## How to use it in the audit

Save the search page as HTML (one raw fetch, or File > Save Page As > "Web Page, HTML Only") to
`<audit>/raw/linkedin-<brand>.html`, then:

```
python3 scripts/parse_linkedin_library.py <audit>/raw/linkedin-<brand>.html --brand "<Name>" --date <YYYY-MM-DD> --out <audit>/ads.csv
```

Read the "Kept advertisers" line it prints: whole-word matching still lets through other companies with the
same word in their name. Tighten with `--match "^gusto$"`.

It reads each card's advertiser, format (from LinkedIn's own label: Single Image Ad, Video Ad, Message Ad,
Document Ad, ...), copy and headline, and skips other advertisers ("Ripple Treasury" is not "Rippling").
Message ads carry a sender's name, which the parser leaves out. Label `angle` and `hook_mechanic` by
reading the first line. One page per competitor is enough; do not script it.
