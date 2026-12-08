# Instructions for AI agents

This repository is one skill: a competitor ad audit. When someone asks you to run an ad audit, research a
brand's competitors' ads, find ad angles or decide which ads to make next:

1. Read `skills/ad-audit/SKILL.md` and follow it step by step. It is written for any agent, not one product.
2. The scripts are in `skills/ad-audit/scripts/` and need only Python 3.9+ (no packages, no API keys):
   - `parse_meta_library.py`: Meta Ad Library page text -> `ads.csv` rows
   - `parse_linkedin_library.py`: a saved LinkedIn Ad Library search page -> `ads.csv` rows
   - `paste_pack.py`: prefilled library links for a person to open when you have no browser
   - `score_ads.py`: scores, the market summary, and the 30-day rerun comparison
3. The evidence behind the scoring is in `skills/ad-audit/knowledge/`, and how to read each library is in
   `skills/ad-audit/playbooks/`. Cite them; do not invent numbers.
4. Write everything into `audits/<domain>/` in the user's working directory, starting from the files in
   `skills/ad-audit/templates/`.
5. Read the ad libraries one search per brand, the way a person would. Never script requests against them,
   loop, or work around a login wall or rate limit.

To check the scripts: `python3 -m unittest discover -s tests`.
