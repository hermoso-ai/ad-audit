"""Tests for the ad-audit scripts. Standard library only:

    python3 -m unittest discover -s tests -v
"""

import csv
import datetime as dt
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "skills", "ad-audit", "scripts")
sys.path.insert(0, SCRIPTS)

import score_ads as S  # noqa: E402
import parse_meta_library as P  # noqa: E402
import paste_pack as K  # noqa: E402
import parse_linkedin_library as L  # noqa: E402

DAY = dt.date(2026, 12, 8)


def ad(**kw):
    row = {c: "" for c in S.COLUMNS}
    row.update({"brand": "Acme", "library": "meta", "status": "active"})
    row.update({k: str(v) for k, v in kw.items()})
    return row


def write_ads(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=S.COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow(r)


class Dates(unittest.TestCase):
    def test_formats(self):
        for text in ("2026-08-14", "2026/8/14", "14 Aug 2026", "14 August 2026", "Aug 14, 2026", "August 14 2026"):
            self.assertEqual(S.parse_date(text), dt.date(2026, 8, 14), text)

    def test_rejects(self):
        for text in ("", "soon", "31 Feb 2026", "2026-13-01", "14/08/2026"):
            self.assertIsNone(S.parse_date(text), text)

    def test_days_running_active_counts_to_audit_date(self):
        self.assertEqual(S.days_running(ad(start_date="2026-06-11"), DAY), 180)

    def test_days_running_inactive_counts_to_end(self):
        self.assertEqual(S.days_running(ad(start_date="2026-06-11", end_date="2026-06-18", status="inactive"), DAY), 7)

    def test_end_after_audit_date_is_capped(self):
        self.assertEqual(S.days_running(ad(start_date="2026-12-01", end_date="2027-01-01"), DAY), 7)

    def test_missing_start(self):
        self.assertIsNone(S.days_running(ad(), DAY))

    def test_bands(self):
        self.assertEqual([S.run_band(d) for d in (None, 0, 29, 30, 89, 90, 179, 180, 900)],
                         ["unknown", "under 30 days", "under 30 days", "30 to 89 days", "30 to 89 days",
                          "90 to 179 days", "90 to 179 days", "180+ days", "180+ days"])


class Detection(unittest.TestCase):
    def test_mechanics(self):
        cases = {
            "POV: you finally found a soda you like": "pov",
            "3 reasons I'll never go back to regular soda": "list-tease",
            "350lbs to 217lbs in a year": "before-after",
            "93% of teams miss this": "shock-stat",
            "Still eyeballing your calories?": "provocative-question",
            "If you can't fall asleep, watch this": "direct-callout",
            "Tired of flat, sugary soda": "open-mid-problem",
            "omg this changed everything": "big-reaction",
            "A clean, simple notebook": "",
        }
        for text, want in cases.items():
            self.assertEqual(S.detect_mechanic(text), want, text)

    def test_labelled_mechanic_wins_and_is_normalised(self):
        r = S.score_all([ad(hook="A can slides into frame", hook_mechanic="Object into frame")], DAY)[0]
        self.assertEqual(r["mechanic"], "object-into-frame")
        r = S.score_all([ad(hook="x", hook_mechanic="question")], DAY)[0]
        self.assertEqual(r["mechanic"], "provocative-question")
        r = S.score_all([ad(hook="x", hook_mechanic="interpretive dance")], DAY)[0]
        self.assertEqual(r["mechanic"], "other")

    def test_offers(self):
        self.assertTrue(S.offer_profile(ad(primary_text="20% off this week"))[0])
        self.assertTrue(S.offer_profile(ad(primary_text="only 2 for $5 at the store"))[0])
        self.assertTrue(S.offer_profile(ad(primary_text="Buy 2, get 1 free"))[0])
        specific, generic, risk, _ = S.offer_profile(ad(primary_text="Start your free trial. Cancel anytime."))
        self.assertEqual((specific, generic, risk), (False, True, True))
        self.assertEqual(S.offer_profile(ad(primary_text="A soda that tastes like soda"))[:3], (False, False, False))

    def test_first_line_is_first_sentence(self):
        self.assertEqual(S.first_line("\n  Hello there. Second sentence.\nThird"), "Hello there.")

    def test_prices_are_price_value(self):
        for text in ("Starting at just $59/month plus $7/worker.", "Plans from $49", "Only $12 a month",
                     "$6 per person, billed monthly"):
            self.assertIn("price-value", S.row_angles(ad(primary_text=text)), text)
        self.assertNotIn("price-value", S.row_angles(ad(primary_text="Get a $150 gift card for a demo")))

    def test_angles_from_keywords(self):
        self.assertIn("health-ingredients", S.row_angles(ad(primary_text="5g sugar and prebiotics for your gut")))
        self.assertIn("comparison", S.row_angles(ad(primary_text="Better than the old way, switch from spreadsheets")))

    def test_b2b_lead_magnet_angle(self):
        self.assertIn("free-resource", S.row_angles(ad(primary_text="Follow our step-by-step guide for writing a business plan.")))

    def test_labelled_angles_win(self):
        self.assertEqual(S.row_angles(ad(angle="Founder-Story; price-value", primary_text="5g sugar")),
                         ["founder-story", "price-value"])

    def test_partnership_ads_are_creator_angle(self):
        self.assertIn("creator-ugc", S.row_angles(ad(advertiser="Jane with Acme", primary_text="love it")))


class Scoring(unittest.TestCase):
    def test_total_is_sum_and_bounded(self):
        rows = [
            ad(start_date="2025-01-01", format="video", video_seconds=8, copies=6, multiple_versions="yes",
               primary_text="3 reasons our customers switched. 20% off today, money-back guarantee. " + "word " * 30,
               headline="Shop the sale", cta="Shop now"),
            ad(),
        ]
        for r in S.score_all(rows, DAY):
            parts = sum(float(r[k]) for k in ("score_run", "score_scale", "score_format", "score_hook",
                                               "score_offer", "score_cta"))
            self.assertAlmostEqual(parts, float(r["score_total"]), places=4)
            self.assertGreaterEqual(r["score_total"], 0)
            self.assertLessEqual(r["score_total"], 100)
        top = S.score_all(rows, DAY)[0]
        self.assertEqual(top["score_run"], 45)  # started 2025-01-01: more than a year
        self.assertEqual(top["score_scale"], 10)
        self.assertEqual(top["score_format"], 10)
        self.assertEqual(top["score_offer"], 10)
        self.assertEqual(top["score_cta"], 10)

    def test_run_score_rises_to_180_days_then_a_year(self):
        for days, want in ((0, 0), (90, 20), (180, 40), (365, 45), (900, 45)):
            start = (DAY - dt.timedelta(days=days)).isoformat()
            self.assertEqual(S.score_all([ad(start_date=start)], DAY)[0]["score_run"], want, days)

    def test_longer_runner_ranks_first_all_else_equal(self):
        rows = [ad(ad_id="new", start_date="2026-12-01", primary_text="Same copy A"),
                ad(ad_id="old", start_date="2026-03-01", primary_text="Same copy B")]
        self.assertEqual(S.score_all(rows, DAY)[0]["ad_id"], "old")

    def test_format_base_rates(self):
        self.assertEqual(S.score_format("video", 8), 10.0)       # 10 s or less: 166-day median, the best
        self.assertEqual(S.score_format("video", 90), 4.7)       # over a minute: 78 days
        self.assertEqual(S.score_format("image", None), 9.0)     # 150 days
        self.assertEqual(S.score_format("catalog", None), 4.4)   # 73 days
        self.assertEqual(S.score_format("document", None), 5.0)  # no base rate: neutral
        self.assertEqual(S.normalise_format("Single image"), "image")
        self.assertEqual(S.normalise_format("DPA"), "catalog")

    def test_same_copy_across_ads_is_scale(self):
        rows = [ad(ad_id=str(i), primary_text="AI can now count your calories, just from a photo") for i in range(3)]
        rows.append(ad(ad_id="x", brand="Other", primary_text="AI can now count your calories, just from a photo"))
        scored = {r["ad_id"]: r for r in S.score_all(rows, DAY)}
        self.assertEqual(scored["0"]["same_copy_ads"], 2)
        self.assertEqual(scored["0"]["score_scale"], 8)
        self.assertEqual(scored["x"]["same_copy_ads"], 0)  # another brand's identical copy is not this brand's scale

    def test_copies_column_counts(self):
        self.assertEqual(S.score_all([ad(copies=2)], DAY)[0]["score_scale"], 5)
        self.assertEqual(S.score_all([ad(copies=1)], DAY)[0]["score_scale"], 0)
        self.assertEqual(S.score_all([ad(copies="junk")], DAY)[0]["score_scale"], 0)

    def test_hook_points(self):
        plain = S.score_all([ad(primary_text="A clean notebook")], DAY)[0]["score_hook"]
        numbered = S.score_all([ad(primary_text="A clean notebook for 4 people")], DAY)[0]["score_hook"]
        self.assertEqual(numbered - plain, 4)
        emoji = S.score_all([ad(primary_text="🔥 A clean notebook")], DAY)[0]
        self.assertEqual(emoji["score_hook"], plain - 2)
        self.assertIn("opens with an emoji", emoji["flags"])
        long_line = S.score_all([ad(primary_text="A clean notebook " * 10)], DAY)[0]["score_hook"]
        self.assertEqual(long_line, plain - 3)

    def test_the_hook_description_is_not_scored(self):
        """`hook` is the agent's note on the creative; the score reads the ad's own first line."""
        a = S.score_all([ad(primary_text="A clean notebook", hook="A shirtless man, caption 'UH OH' 3 times")], DAY)[0]
        b = S.score_all([ad(primary_text="A clean notebook")], DAY)[0]
        self.assertEqual(a["score_hook"], b["score_hook"])
        self.assertEqual(S.hook_text(ad(headline="Only a headline")), "Only a headline")

    def test_acronyms_are_not_shouting(self):
        a = S.score_all([ad(primary_text="Our CRM for teams")], DAY)[0]["score_hook"]
        b = S.score_all([ad(primary_text="Our tool for teams")], DAY)[0]["score_hook"]
        self.assertEqual(a, b)

    def test_not_seen_ads_stop_counting(self):
        r = S.score_all([ad(start_date="2026-10-01", last_seen="2026-11-01")], DAY)[0]
        self.assertEqual(r["days_running"], 31)
        self.assertIn("not seen on 2026-12-08", r["flags"])
        r = S.score_all([ad(start_date="2026-10-01", last_seen="2026-12-08")], DAY)[0]
        self.assertEqual(r["days_running"], 68)

    def test_flags(self):
        r = S.score_all([ad(status="inactive", start_date="2026-06-01", end_date="2026-06-05")], DAY)[0]
        self.assertIn("short test", r["flags"])
        self.assertIn("no start date", S.score_all([ad()], DAY)[0]["flags"])

    def test_ranks_are_dense_from_one(self):
        rows = [ad(ad_id=str(i), start_date="2026-0%d-01" % (i + 1)) for i in range(5)]
        self.assertEqual(sorted(r["rank"] for r in S.score_all(rows, DAY)), [1, 2, 3, 4, 5])


class Summary(unittest.TestCase):
    def rows(self):
        return [
            ad(brand="You", own="yes", ad_id="y1", start_date="2026-11-20", angle="taste-sensory"),
            ad(brand="A", ad_id="a1", start_date="2026-03-01", angle="health-ingredients"),
            ad(brand="A", ad_id="a2", start_date="2026-04-01", angle="health-ingredients"),
            ad(brand="B", ad_id="b1", start_date="2026-05-01", angle="health-ingredients; social-proof"),
            ad(brand="B", ad_id="b2", start_date="2026-12-01", angle="taste-sensory"),
            ad(brand="B", ad_id="b3", start_date="2026-12-02", angle="taste-sensory"),
            ad(brand="B", ad_id="b4", start_date="2026-12-03", angle="taste-sensory"),
        ]

    def test_paid_for_and_gaps(self):
        s = S.summarise(S.score_all(self.rows(), DAY), DAY, ["founder-story", "taste-sensory"])
        self.assertIn("health-ingredients", s["paid_for_angles"])
        self.assertNotIn("taste-sensory", s["paid_for_angles"])  # only new ads: not proven
        self.assertEqual(s["competitors_pay_for_brand_does_not"][0], "health-ingredients")
        self.assertIn("founder-story", s["angles_nobody_runs"])
        self.assertEqual(s["brand_claims_nobody_runs"], ["founder-story"])
        health = next(a for a in s["angles"] if a["angle"] == "health-ingredients")
        self.assertEqual(health["competitor_brands"], ["A", "B"])
        self.assertEqual(health["proven_competitor_ads"], 3)
        self.assertEqual(health["proven_brands"], ["A", "B"])

    def test_one_brands_two_ads_are_not_the_market(self):
        rows = [ad(brand="A", ad_id="a%d" % i, start_date="2026-03-01", angle="sustainability") for i in range(2)]
        s = S.summarise(S.score_all(rows, DAY), DAY)
        self.assertEqual(s["paid_for_angles"], [])
        rows.append(ad(brand="A", ad_id="a3", start_date="2026-03-01", angle="sustainability"))
        self.assertEqual(S.summarise(S.score_all(rows, DAY), DAY)["paid_for_angles"], ["sustainability"])

    def test_top_list_spreads_brands(self):
        rows = [ad(brand="Big", ad_id="b%d" % i, start_date="2026-01-01") for i in range(10)]
        rows += [ad(brand="Small", ad_id="s1", start_date="2026-11-01")]
        top = S.summarise(S.score_all(rows, DAY), DAY)["top_ads"]
        self.assertEqual([t["brand"] for t in top], ["Big", "Big", "Big", "Small"])

    def test_own_brand_first_and_batches(self):
        s = S.summarise(S.score_all(self.rows(), DAY), DAY)
        self.assertTrue(s["brands"][0]["own"])
        b = next(x for x in s["brands"] if x["brand"] == "B")
        self.assertEqual(b["launch_batches"], [{"from": "2026-12-01", "to": "2026-12-03", "ads": 3}])
        self.assertEqual(b["ads"], 4)

    def test_removed_ads_stay_out_of_the_top_list(self):
        rows = [ad(ad_id="gone", start_date="2025-01-01",
                   primary_text="This content was removed because it didn't follow our Advertising Standards."),
                ad(ad_id="ok", start_date="2026-11-01")]
        scored = S.score_all(rows, DAY)
        self.assertEqual(scored[0]["ad_id"], "gone")  # still ranked in scores.csv
        self.assertIn("removed by the library", scored[0]["flags"])
        self.assertEqual([t["rank"] for t in S.summarise(scored, DAY)["top_ads"]], [2])

    def test_launch_batches_need_three(self):
        d = [dt.date(2026, 1, 1), dt.date(2026, 1, 2), dt.date(2026, 3, 1)]
        self.assertEqual(S.launch_batches(d), [])

    def test_markdown_renders(self):
        scored = S.score_all(self.rows(), DAY)
        md = S.summary_markdown(S.summarise(scored, DAY), scored)
        self.assertIn("| You (you) |", md)
        self.assertIn("## Angles", md)


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def run_score(self, rows, date):
        path = os.path.join(self.dir, "ads.csv")
        write_ads(path, rows)
        self.assertEqual(S.main([path, "--date", date, "--out", self.dir]), 0)

    def test_outputs_and_rerun(self):
        first = [ad(ad_id="1", start_date="2026-10-01"), ad(ad_id="2", start_date="2026-11-01"),
                 ad(ad_id="3", brand="Rival", start_date="2026-08-20")]
        self.run_score(first, "2026-11-08")
        for name in ("scores.csv", "summary.json", "summary.md", "rerun-log.csv",
                     os.path.join("history", "2026-11-08", "ads.csv")):
            self.assertTrue(os.path.exists(os.path.join(self.dir, name)), name)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "changes.md")))
        with open(os.path.join(self.dir, "summary.json")) as f:
            self.assertEqual(json.load(f)["ads"], 3)

        second = [ad(ad_id="1", start_date="2026-10-01"), ad(ad_id="4", start_date="2026-12-01"),
                  ad(ad_id="3", brand="Rival", start_date="2026-08-20")]
        # ad 2 is simply missing from the second read: "not seen", not "stopped"
        self.run_score(second, "2026-12-08")
        with open(os.path.join(self.dir, "changes.md")) as f:
            changes = f.read()
        self.assertIn("2026-11-08 to 2026-12-08", changes)
        self.assertIn("## New ads (1)", changes)
        self.assertIn("## Stopped ads (0)", changes)
        self.assertIn("## Not seen this time (1)", changes)
        self.assertIn("Rival: crossed 90 days (now 110)", changes)  # 80 days, then 110
        self.assertIn("Acme: ad meta:4", changes)  # no url or copy: the key labels it
        with open(os.path.join(self.dir, "rerun-log.csv")) as f:
            log = list(csv.DictReader(f))
        self.assertEqual(sorted({r["date"] for r in log}), ["2026-11-08", "2026-12-08"])
        acme_now = next(r for r in log if r["date"] == "2026-12-08" and r["brand"] == "Acme")
        self.assertEqual((acme_now["new_ads"], acme_now["stopped_ads"], acme_now["not_seen_ads"]), ("1", "0", "1"))

    def test_rerun_through_the_parser_keeps_labels_and_sees_stops(self):
        """The real 30-day loop: parse, label, score; parse the next read into the same file; score again."""
        with open(os.path.join(HERE, "fixtures", "meta-page-text.txt"), encoding="utf-8") as f:
            text = f.read()
        out = os.path.join(self.dir, "ads.csv")
        txt = os.path.join(self.dir, "p.txt")
        with open(txt, "w", encoding="utf-8") as f:
            f.write(text)
        P.main([txt, "--brand", "Poppi", "--out", out, "--date", "2026-11-08"])
        rows = S.read_rows(out)
        for r in rows:
            if r["ad_id"] == "1000000000000003":
                r["angle"] = "health-ingredients"
        write_ads(out, rows)
        S.main([out, "--date", "2026-11-08", "--out", self.dir])
        # a month later: ad ...03 has ended, ad ...05 no longer shows up
        later = text.replace("Active\nLibrary ID: 1000000000000003\nStarted running on 28 Sep 2026",
                             "Inactive\nLibrary ID: 1000000000000003\n28 Sep 2026 - 20 Nov 2026")
        start = later.index("Active\nLibrary ID: 1000000000000005")
        end = later.index("Inactive\nLibrary ID: 1000000000000006")
        later = later[:start] + later[end:]
        self.assertNotEqual(later, text)
        with open(txt, "w", encoding="utf-8") as f:
            f.write(later)
        P.main([txt, "--brand", "Poppi", "--out", out, "--date", "2026-12-08"])
        r3 = next(r for r in S.read_rows(out) if r["ad_id"] == "1000000000000003")
        self.assertEqual((r3["status"], r3["end_date"], r3["angle"]), ("inactive", "2026-11-20", "health-ingredients"))
        S.main([out, "--date", "2026-12-08", "--out", self.dir])
        with open(os.path.join(self.dir, "changes.md")) as f:
            changes = f.read()
        self.assertIn("## Stopped ads (1)", changes)
        self.assertIn("## Not seen this time (1)", changes)
        self.assertIn("1000000000000005", changes)

    def test_same_day_rerun_replaces_log_rows(self):
        rows = [ad(ad_id="1", start_date="2026-10-01")]
        self.run_score(rows, "2026-12-08")
        self.run_score(rows, "2026-12-08")
        with open(os.path.join(self.dir, "rerun-log.csv")) as f:
            self.assertEqual(len(list(csv.DictReader(f))), 1)

    def test_empty_file_is_a_clear_error(self):
        path = os.path.join(self.dir, "ads.csv")
        write_ads(path, [])
        with self.assertRaises(SystemExit) as e:
            S.main([path, "--date", "2026-12-08"])
        self.assertIn("no ads yet", str(e.exception))

    def test_missing_brand_column_is_a_clear_error(self):
        path = os.path.join(self.dir, "ads.csv")
        with open(path, "w") as f:
            f.write("name,copy\nx,y\n")
        with self.assertRaises(SystemExit) as e:
            S.main([path])
        self.assertIn("missing column", str(e.exception))

    def test_windows_1252_file(self):
        path = os.path.join(self.dir, "ads.csv")
        with open(path, "wb") as f:
            f.write("brand,start_date,primary_text\r\nAcme,2026-10-01,Caf\xe9 cr\xe8me \x96 20% off\r\n".encode("latin-1"))
        rows = S.read_rows(path)
        self.assertEqual(rows[0]["primary_text"], "Café crème – 20% off")

    def test_unreadable_dates_warn(self):
        import contextlib, io
        path = os.path.join(self.dir, "ads.csv")
        write_ads(path, [ad(start_date="8/14/2026")])
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            S.main([path, "--date", "2026-12-08", "--no-snapshot"])
        self.assertIn("cannot read", err.getvalue())

    def test_unknown_extra_columns_survive(self):
        path = os.path.join(self.dir, "ads.csv")
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["brand", "start_date", "my_note"])
            w.writerow(["Acme", "2026-10-01", "keep me"])
        S.main([path, "--date", "2026-12-08", "--no-snapshot"])
        with open(os.path.join(self.dir, "scores.csv")) as f:
            self.assertEqual(next(csv.DictReader(f))["my_note"], "keep me")
        self.assertFalse(os.path.exists(os.path.join(self.dir, "history")))


class MetaParser(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(HERE, "fixtures", "meta-page-text.txt"), encoding="utf-8") as f:
            self.text = f.read()

    def parsed(self):
        rows, dropped = P.parse_text(self.text, "Poppi")
        return {r["ad_id"]: r for r in rows}, dropped

    def test_keeps_brand_and_partnerships_drops_retailers(self):
        rows, dropped = self.parsed()
        self.assertEqual(dropped, {"Grocery Mart": 1, "(unreadable card)": 1})
        self.assertEqual(len(rows), 5)  # the repeated Library ID is one ad

    def test_active_ad(self):
        r = self.parsed()[0]["1000000000000002"]
        self.assertEqual((r["status"], r["start_date"], r["end_date"]), ("active", "2026-08-14", ""))
        self.assertEqual((r["format"], r["video_seconds"], r["copies"]), ("video", "13", "3"))
        self.assertEqual(r["primary_text"], "like this post to claim the weekend vibe 😌🥤")
        self.assertEqual(r["url"], "https://www.facebook.com/ads/library/?id=1000000000000002")

    def test_image_ad_headline_above_button(self):
        r = self.parsed()[0]["1000000000000003"]
        self.assertEqual(r["format"], "image")
        self.assertEqual(r["headline"], "Soda's back, but better!")
        self.assertEqual(r["cta"], "Learn More")
        self.assertEqual(r["multiple_versions"], "yes")
        self.assertTrue(r["primary_text"].startswith("Mouthwatering soda flavors"))

    def test_partnership_needs_the_brand_on_one_side(self):
        rx = __import__("re").compile(r"(?<![\w])Poppi(?![\w])", 2)
        self.assertTrue(P.is_partnership("Jane Doe with Poppi", rx))
        self.assertTrue(P.is_partnership("Poppi with Jane Doe", rx))
        self.assertFalse(P.is_partnership("Fun with Food", __import__("re").compile("fun with food", 2)))  # a brand named this way
        self.assertFalse(P.is_partnership("Poppi", rx))

    def test_inactive_range_and_partnership(self):
        r = self.parsed()[0]["1000000000000004"]
        self.assertEqual((r["status"], r["start_date"], r["end_date"]), ("inactive", "2026-08-07", "2026-08-21"))
        self.assertEqual(r["advertiser"], "Jane Example with Poppi")
        self.assertIn("partnership", r["notes"])

    def test_long_video_link_and_us_date(self):
        r = self.parsed()[0]["1000000000000005"]
        self.assertEqual((r["start_date"], r["video_seconds"]), ("2026-11-09", "147"))
        self.assertEqual(r["landing_url"], "drinkpoppi.com")
        self.assertEqual(r["headline"], "")  # the creator's name under the link is not a headline
        self.assertEqual(r["cta"], "Learn more")

    def test_unloaded_video_length_is_unknown(self):
        block = ["Active", "Library ID: 5", "Started running on 1 Dec 2026", "Poppi", "Sponsored", "hi", "0:00 / 0:00"]
        r = P.parse_block(block)
        self.assertEqual((r["format"], r["video_seconds"]), ("video", ""))

    def test_link_ad_headline(self):
        r = self.parsed()[0]["1000000000000006"]
        self.assertEqual(r["headline"], "Poppi Soda + Snacks")
        self.assertEqual(r["landing_url"], "https://www.drinkpoppi.com/")
        self.assertEqual(r["cta"], "Shop now")

    def test_cli_appends_and_dedupes(self):
        d = tempfile.mkdtemp()
        try:
            txt, out = os.path.join(d, "p.txt"), os.path.join(d, "ads.csv")
            with open(txt, "w", encoding="utf-8") as f:
                f.write(self.text)
            self.assertEqual(P.main([txt, "--brand", "Poppi", "--out", out]), 0)
            self.assertEqual(P.main([txt, "--brand", "Poppi", "--out", out]), 0)
            with open(out, encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 5)
            self.assertEqual(S.main([out, "--date", "2026-12-08", "--no-snapshot"]), 0)
        finally:
            shutil.rmtree(d)

    def test_relaunched_ad_loses_its_old_end_date(self):
        d = tempfile.mkdtemp()
        try:
            out = os.path.join(d, "ads.csv")
            ended = dict(ad(ad_id="9", status="inactive", start_date="2026-01-01", end_date="2026-03-01"), library="meta")
            P.append_rows(out, [ended])
            again = dict(ad(ad_id="9", status="active", start_date="2026-01-01"), library="meta")
            self.assertEqual(P.append_rows(out, [again]), (0, 1))
            row = S.read_rows(out)[0]
            self.assertEqual((row["status"], row["end_date"]), ("active", ""))
        finally:
            shutil.rmtree(d)

    def test_not_a_library_page(self):
        d = tempfile.mkdtemp()
        try:
            txt = os.path.join(d, "p.txt")
            with open(txt, "w") as f:
                f.write("hello world\n")
            self.assertEqual(P.main([txt, "--brand", "Poppi", "--out", os.path.join(d, "ads.csv")]), 2)
        finally:
            shutil.rmtree(d)


class MetaParserCopiedText(unittest.TestCase):
    """Select all + Copy keeps blank lines, repeats the page name and drops button labels."""

    def setUp(self):
        with open(os.path.join(HERE, "fixtures", "meta-copied-text.txt"), encoding="utf-8") as f:
            rows, self.dropped = P.parse_text(f.read(), "Poppi")
        self.rows = {r["ad_id"]: r for r in rows}

    def test_paid_for_by_cards(self):
        r = self.rows["2000000000000006"]
        self.assertEqual((r["advertiser"], r["primary_text"]), ("Poppi", "Vote for the next flavor."))

    def test_word_boundary_match(self):
        self.assertEqual(self.dropped, {"PoppiFanPage": 1})
        self.assertEqual(len(self.rows), 5)

    def test_headline_after_blank_line(self):
        r = self.rows["2000000000000002"]
        self.assertEqual(r["headline"], "Soda's back, but better!")
        self.assertEqual(r["primary_text"], "Mouthwatering soda flavors with 5g sugar, ingredients you can love and prebiotics.")
        self.assertEqual((r["copies"], r["multiple_versions"], r["cta"]), ("2", "yes", ""))

    def test_long_second_paragraph_stays_copy(self):
        r = self.rows["2000000000000004"]
        self.assertEqual(r["headline"], "")
        self.assertEqual(len(r["primary_text"].splitlines()), 2)

    def test_video_and_link(self):
        self.assertEqual(self.rows["2000000000000001"]["video_seconds"], "13")
        r = self.rows["2000000000000005"]
        self.assertEqual((r["landing_url"], r["headline"], r["end_date"]),
                         ("drinkpoppi.com", "Poppi is now at the corner store!", "2026-11-04"))


class LinkedInParser(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(HERE, "fixtures", "linkedin-search.html"), encoding="utf-8") as f:
            self.rows, self.dropped = L.parse_html(f.read(), "Acme Payroll", match=r"^acme payroll$")
        self.by_id = {r["ad_id"]: r for r in self.rows}

    def test_cards(self):
        self.assertEqual(sorted(self.by_id), ["111", "222"])  # the repeated detail id is one ad
        self.assertEqual(self.dropped, {"Acme Payroll Treasury": 1})
        v = self.by_id["111"]
        self.assertEqual((v["format"], v["headline"], v["library"]), ("video", "Run payroll in minutes", "linkedin"))
        self.assertEqual(v["primary_text"], "Payroll prep, minus the busywork. Run payroll in 5 minutes & get back to work.")
        self.assertEqual(v["url"], "https://www.linkedin.com/ad-library/detail/111")
        self.assertEqual(self.by_id["222"]["format"], "conversation")
        self.assertNotIn("A Sender", self.by_id["222"]["primary_text"])  # the sender's name is not copy

    def test_double_escaped_text(self):
        self.assertEqual(L.text_of("strategy &amp;amp; spend"), "strategy & spend")
        self.assertEqual(L.text_of("30 hours/month (amp; save money"), "30 hours/month (& save money")
        self.assertEqual(L.text_of("a camp; site"), "a camp; site")

    def test_undated_rows_score_without_run_points(self):
        r = S.score_all(self.rows, DAY)[0]
        self.assertEqual(r["score_run"], 0)
        self.assertIn("no start date", r["flags"])

    def test_not_a_linkedin_page(self):
        d = tempfile.mkdtemp()
        try:
            f = os.path.join(d, "x.html")
            with open(f, "w") as h:
                h.write("<html>Failed to load</html>")
            self.assertEqual(L.main([f, "--brand", "Acme", "--out", os.path.join(d, "ads.csv")]), 2)
        finally:
            shutil.rmtree(d)


class PastePack(unittest.TestCase):
    def test_links_and_files(self):
        d = tempfile.mkdtemp()
        try:
            comp = os.path.join(d, "competitors.csv")
            with open(comp, "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["name", "domain", "own", "linkedin", "tiktok_entity"])
                w.writerow(["Olipop", "https://www.drinkolipop.com/", "yes", "", ""])
                w.writerow(["Health-Ade", "health-ade.com", "", "Health-Ade Kombucha", "Health-Ade, LLC"])
            out = os.path.join(d, "audit")
            self.assertEqual(K.main([comp, "--country", "gb", "--out", out]), 0)
            with open(os.path.join(out, "paste-pack.md")) as f:
                md = f.read()
            self.assertIn("## Olipop (your brand)", md)
            self.assertIn("country=GB", md)
            self.assertIn("domain=drinkolipop.com", md)
            self.assertIn("accountOwner=Health-Ade%20Kombucha", md)
            self.assertIn("`%s/raw/meta-health-ade.txt`" % out, md)  # the real folder, not a fixed one
            self.assertIn("linkedin-health-ade.html", md)  # the LinkedIn parser reads saved HTML
            self.assertNotIn("tiktok-olipop", md)  # no entity name, no TikTok link
            self.assertTrue(os.path.isdir(os.path.join(out, "raw")))
            with open(os.path.join(out, "ads.csv")) as f:
                self.assertEqual(next(csv.reader(f)), S.COLUMNS)
        finally:
            shutil.rmtree(d)

    def test_bad_country(self):
        with self.assertRaises(SystemExit):
            K.main(["x.csv", "--country", "USA"])


if __name__ == "__main__":
    unittest.main()
