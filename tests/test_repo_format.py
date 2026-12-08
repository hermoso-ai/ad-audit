"""The skill loads in strict skill loaders, every relative link resolves, and the manifests parse."""

import glob
import json
import os
import re
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


class SkillFormat(unittest.TestCase):
    def test_frontmatter(self):
        for path in glob.glob(os.path.join(ROOT, "skills", "*", "SKILL.md")):
            name = os.path.basename(os.path.dirname(path))
            text = open(path, encoding="utf-8").read()
            m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
            self.assertTrue(m, "%s: no YAML frontmatter" % name)
            fm = dict(l.split(":", 1) for l in m.group(1).splitlines() if re.match(r"^[a-z-]+:", l))
            fm = {k: v.strip() for k, v in fm.items()}
            self.assertEqual(fm.get("name"), name)
            self.assertRegex(fm["name"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
            self.assertTrue(0 < len(fm.get("description", "")) <= 1024)
            for k, v in fm.items():  # an unquoted ": " or " #" breaks strict YAML parsers
                self.assertFalse(not v.startswith(("'", '"')) and (": " in v or " #" in v), "%s: %s" % (name, k))

    def test_relative_links_resolve(self):
        files = glob.glob(os.path.join(ROOT, "**", "*.md"), recursive=True)
        self.assertGreater(len(files), 20)
        for path in files:
            text = open(path, encoding="utf-8").read()
            for href in re.findall(r"\](?!\(<)\((?!https?:|#|mailto:)([^)\s<]+)\)", text):
                target = os.path.normpath(os.path.join(os.path.dirname(path), href.split("#")[0]))
                self.assertTrue(os.path.exists(target), "%s links to missing %s" % (os.path.relpath(path, ROOT), href))

    def test_manifests(self):
        plugin = json.load(open(os.path.join(ROOT, ".claude-plugin", "plugin.json")))
        self.assertRegex(plugin["version"], r"^\d+\.\d+\.\d+$")
        market = json.load(open(os.path.join(ROOT, ".claude-plugin", "marketplace.json")))
        self.assertEqual(market["plugins"][0]["name"], plugin["name"])

    def test_report_template_ends_with_one_labelled_ad(self):
        text = open(os.path.join(ROOT, "skills", "ad-audit", "templates", "report.md"), encoding="utf-8").read()
        self.assertEqual(text.count("**Ad:**"), 1)
        self.assertTrue(text.rstrip().splitlines()[-3].startswith("> **Ad:**"))


if __name__ == "__main__":
    unittest.main()
