import copy
import json
from pathlib import Path
import tempfile
import unittest

from library_fixture import ROOT, library, pair, setup
from silicon_shader import registry, trial
from silicon_shader.verdict import between, places, say, say_stretch


class Words(unittest.TestCase):
    def words(self, a, b):
        return say(setup(a), setup(b), pair(a, b))

    def test_side_does_not_change_the_finding(self):
        for a, b in (("Max 32", "Far Horizon"), ("Max 32", "Control 8007")):
            there, back = self.words(a, b), self.words(b, a)
            self.assertEqual(there["body"].split(". ")[0], back["body"].split(". ")[0])
        faster = self.words("Max 32", "Control 8007")["title"]
        self.assertEqual(
            faster, "Control 8007 is faster than Max 32, and the gap is real."
        )

    def test_tie_that_trades_places_says_who_gains_where(self):
        words = self.words("Max 32", "Far Horizon")
        self.assertIn("trade places", words["title"])
        self.assertIn("Max 32 does best over the open bay and west bay", words["body"])
        self.assertIn("Far Horizon does best over the beach and village", words["body"])

    def test_unsettled_stretch_admits_luck(self):
        a, b = setup("Max 32"), setup("Far Horizon")
        where = pair("Max 32", "Far Horizon")["where"]
        for stretch in where:
            said = say_stretch(a, b, stretch, "bay")
            self.assertEqual("could be luck" in said, not stretch["sure"])

    def test_different_macs_are_never_compared(self):
        a = {**setup("Max 32"), "flights": [1, 2]}
        b = {**copy.deepcopy(setup("Far Horizon")), "flights": [1, 2]}
        b["hardware"]["family"] = "M1"
        self.assertIsNone(between(a, b, library()["noise"]))
        self.assertIn("different Macs", say(a, b, None)["title"])

    def test_places(self):
        self.assertEqual(places(["beach"]), "beach")
        self.assertEqual(
            places(["beach", "village", "turn"]), "beach, village and turn"
        )


class FromTheIndex(unittest.TestCase):
    """The CLI only downloads the index, so it has to reach the site's numbers from it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.index = Path(folder.name) / "data.json"
        registry.build(ROOT / "contributions", self.index)

    def test_every_pair_matches_the_library(self):
        entries, noise = trial.setups(self.index)
        self.assertEqual(len(entries), 4)
        for a in entries:
            for b in entries:
                if a is b:
                    continue
                result = trial.compare(a, b, noise)
                wanted = pair(a["name"], b["name"])
                self.assertEqual(result["verdict"], wanted["verdict"])
                self.assertAlmostEqual(result["delta"], wanted["delta"], delta=0.011)
                self.assertEqual(
                    [w["sure"] for w in result["where"]],
                    [w["sure"] for w in wanted["where"]],
                )

    def test_index_from_before_the_rebuild_still_works(self):
        index = json.loads(self.index.read_text())
        del index["noise"]
        for entry in index["entries"]:
            entry.pop("tracks", None)
        self.index.write_text(json.dumps(index))
        entries, noise = trial.setups(self.index)
        self.assertEqual(trial.pick(entries, "max-32")["name"], "Max 32")
        with self.assertRaisesRegex(ValueError, "no flights yet"):
            trial.compare(entries[0], entries[1], noise)


if __name__ == "__main__":
    unittest.main()
