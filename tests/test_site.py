"""The built page, checked without a browser."""

from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from library_fixture import ROOT
from silicon_shader import site


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.ids, self.assets, self.images = [], [], []
        self.feed(html)

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        if "id" in attributes:
            self.ids.append(attributes["id"])
        if tag == "img":
            self.images.append(attributes)
        links = [attributes.get("src"), attributes.get("href")]
        links += [
            part.split()[0]
            for part in (attributes.get("srcset") or "").split(", ")
            if part
        ]
        self.assets += [
            link
            for link in links
            if link and not re.match(r"https?:|#|data:|\./$", link)
        ]


class BuiltSite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.out = Path(cls.folder.name) / "site"
        site.build(cls.out)
        cls.html = (cls.out / "index.html").read_text()
        cls.page = Page(cls.html)
        cls.script = (cls.out / "app.js").read_text()

    def test_no_placeholder_is_left(self):
        self.assertNotIn("{{", self.html)

    def test_the_first_screen_is_a_result_before_any_script(self):
        first = self.html.split('id="choose"')[0]
        self.assertIn("Max 32 tie on average, but trade places on the way.", first)
        self.assertIn('<td data-a="fps">98.5</td>', first)
        self.assertEqual(first.count("<li class="), 7)
        self.assertEqual(first.count(" sure'"), 4)
        self.assertRegex(first, r'data-path="a.line" d="M0 [\d.]+')

    def test_every_element_the_script_looks_up_exists(self):
        wanted = set(re.findall(r"\$\('([\w-]+)'\)", self.script))
        self.assertGreater(len(wanted), 20)
        self.assertEqual(sorted(wanted - set(self.page.ids)), [])
        self.assertEqual(len(self.page.ids), len(set(self.page.ids)))

    def test_every_local_file_it_points_at_was_built(self):
        self.assertGreater(len(self.page.assets), 15)
        missing = [a for a in self.page.assets if not (self.out / a).is_file()]
        self.assertEqual(missing, [])
        styles = (self.out / "style.css").read_text()
        for asset in re.findall(r"url\((assets/[^)]+)\)", styles):
            self.assertTrue((self.out / asset).is_file(), asset)

    def test_every_picture_has_alt_text(self):
        self.assertTrue(all("alt" in image for image in self.page.images))

    def test_nothing_loads_from_another_site(self):
        for tag in re.findall(r"<(?:script|link|img|source|iframe)[^>]*>", self.html):
            if "canonical" not in tag:
                self.assertNotIn("http", tag)
        self.assertNotRegex(
            self.script + (self.out / "style.css").read_text(),
            r"url\(['\"]?http|fetch\(",
        )

    def test_no_dynamic_html_injection(self):
        for forbidden in (
            "innerHTML",
            "outerHTML",
            "insertAdjacentHTML",
            "document.write",
            "eval(",
        ):
            self.assertNotIn(forbidden, self.script)

    def test_noscript_fallback_points_at_the_data(self):
        self.assertRegex(self.html, r"<noscript>.*data\.json.*</noscript>")

    def test_the_index_keeps_the_fields_older_copies_of_the_cli_read(self):
        index = json.loads((self.out / "data.json").read_text())
        for entry in index["entries"]:
            for key in (
                "digest",
                "metadata",
                "runs",
                "evidence",
                "benchmark",
                "status",
            ):
                self.assertIn(key, entry)

    def test_recorded_terminal_holds_no_private_path(self):
        terminal = (ROOT / "site/terminal.html").read_text()
        self.assertIn("Rolled back", terminal)
        self.assertNotRegex(terminal, r"/Users/|/private/|/var/|/home/")

    def test_it_refuses_to_build_over_its_own_source(self):
        with self.assertRaises(ValueError):
            site.build(site.SITE)
        with self.assertRaises(ValueError):
            site.build(ROOT / "docs")

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_arithmetic_behind_the_page(self):
        result = subprocess.run(
            ["node", "--test", str(ROOT / "tests/model.test.mjs")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
