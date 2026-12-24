import math
import random
import statistics
import unittest

from library_fixture import entries, library, pair
from silicon_shader import analysis
from silicon_shader.analysis import (
    BINS,
    Flight,
    STRETCHES,
    Track,
    block_error,
    contrast,
    locate,
    stretch_noise,
)


def drift(rng, count, keep=0.8):
    """An autocorrelated series with unit spread, like FPS along a flight."""
    value, series = rng.gauss(0, 1), []
    for _ in range(count):
        value = keep * value + rng.gauss(0, math.sqrt(1 - keep**2))
        series.append(value)
    return series


def track(rng, launch=1.0, stretch=0.0, quick=0.5, bumps=None):
    level = 100 + rng.gauss(0, launch)
    each = [rng.gauss(0, stretch) for _ in STRETCHES]
    for k, size in (bumps or {}).items():
        each[k] += size
    fps = [
        level + each[i * len(STRETCHES) // BINS] + quick * x
        for i, x in enumerate(drift(rng, BINS))
    ]
    return Track(statistics.fmean(fps), fps)


class PlacingFrames(unittest.TestCase):
    def test_every_recorded_frame_lands_on_the_route_in_order(self):
        for entry in entries():
            if entry["bundle"]["schema_version"] != 2:
                continue
            for run in entry["bundle"]["runs"].values():
                flight = Flight(run)
                self.assertEqual(flight.ticks, sorted(flight.ticks))
                self.assertLess(abs(flight.ticks[0]), 2)
                self.assertGreater(flight.ticks[-1], analysis.TICKS - 6)

    def test_bins_agree_with_the_published_average(self):
        for entry in entries():
            if entry["bundle"]["schema_version"] != 2:
                continue
            for run in entry["bundle"]["runs"].values():
                flight = Flight(run)
                harmonic = statistics.harmonic_mean(flight.fps)
                self.assertAlmostEqual(
                    harmonic, run["metrics"]["average_fps"], delta=0.6
                )


class WithinAFlight(unittest.TestCase):
    def test_block_error_matches_actual_resampling(self):
        rng = random.Random(5)
        series = drift(rng, BINS)
        wrapped = series * 2
        means = []
        for _ in range(20000):
            draw = []
            while len(draw) < BINS:
                start = rng.randrange(BINS)
                draw += wrapped[start : start + 7]
            means.append(statistics.fmean(draw))
        self.assertAlmostEqual(
            block_error(series, 7) / statistics.pstdev(means), 1, delta=0.03
        )

    def test_block_error_sees_drift_that_a_plain_error_misses(self):
        # 0.5 is the correlation between neighbouring bins in the published pairs.
        rng = random.Random(6)
        runs = [drift(rng, BINS, 0.5) for _ in range(800)]
        truth = statistics.pstdev([statistics.fmean(r) for r in runs])
        plain = statistics.fmean([statistics.stdev(r) / math.sqrt(BINS) for r in runs])
        blocks = statistics.fmean([block_error(r) for r in runs])
        self.assertLess(plain, truth * 0.62)
        self.assertGreater(blocks, truth * 0.75)


class Verdicts(unittest.TestCase):
    def test_same_setup_relaunched_is_always_a_tie(self):
        self.assertEqual(len(library()["repeats"]), 3)
        for repeat in library()["repeats"]:
            self.assertEqual(repeat["verdict"], "tie")

    def test_no_verdict_depends_on_the_low_reading_block_error(self):
        noise = library()["noise"]
        for result in library()["pairs"].values():
            wider = result["flight"] * 1.33 / 1.96
            spread = result["launches"] * noise["sd"] ** 2
            total = analysis.t95(noise["df"]) * math.sqrt(spread + wider**2)
            if result["verdict"] != "tie":
                real = abs(result["delta"]) > total
                self.assertEqual("real" if real else "unclear", result["verdict"])

    def test_counting_only_the_flight_would_have_been_fooled(self):
        fooled = [r for r in library()["repeats"] if abs(r["delta"]) > r["flight"]]
        self.assertEqual(len(fooled), 2)

    def test_published_pairs(self):
        self.assertEqual(pair("Vibrant 16", "Max 32")["verdict"], "tie")
        self.assertEqual(pair("Max 32", "Control 8007")["verdict"], "real")
        self.assertEqual(pair("Clear Water 24", "Max 32")["verdict"], "unclear")

    def test_no_repeats_means_no_verdict(self):
        rng = random.Random(1)
        result = contrast([track(rng)], [track(rng)], (None, 0))
        self.assertEqual((result["verdict"], result["total"]), ("unknown", None))

    def test_a_gap_under_five_is_a_tie_however_quiet_the_launches(self):
        flat = [Track(f, [f] * BINS) for f in (100.0, 104.0, 110.0)]
        self.assertEqual(contrast(flat[1:2], flat[:1], (0.01, 5))["verdict"], "tie")
        self.assertEqual(contrast(flat[2:], flat[:1], (0.01, 5))["verdict"], "real")

    def test_interval_covers_the_true_gap(self):
        rng = random.Random(9)
        inside = 0
        for _ in range(1000):
            repeats = [track(rng).average for _ in range(3)]
            noise = (statistics.stdev(repeats), 2)
            result = contrast([track(rng)], [track(rng)], noise)
            inside += abs(result["delta"]) <= result["total"]
        self.assertGreater(inside / 1000, 0.93)


class Places(unittest.TestCase):
    """The claim: a filled stretch differs from the rest of the flight by more than luck."""

    def test_identical_launches_are_not_told_apart(self):
        audit = library()["audit"]
        self.assertEqual((audit["same_flagged"], audit["same_cells"]), (0, 42))

    def test_finds_slowdowns_planted_in_real_frames_and_only_there(self):
        audit = library()["audit"]
        found = {size: hits / tried for size, hits, tried in audit["planted"]}
        self.assertGreater(found[6], 0.9)
        self.assertLess(found[3], 0.5)  # The page says small ones are missed.
        self.assertEqual(audit["elsewhere"], 0)

    def simulate(self, bumps, trials=600):
        """Share of comparisons with any wrong stretch, and with every planted one found."""
        rng = random.Random(77)
        wrong = found = 0
        for _ in range(trials):
            repeats = [track(rng, stretch=0.5) for _ in range(3)]
            noise = stretch_noise([repeats])
            result = locate(
                [track(rng, stretch=0.5, bumps=bumps)], [track(rng, stretch=0.5)], noise
            )
            wrong += any(w["sure"] for k, w in enumerate(result) if k not in bumps)
            found += all(result[k]["sure"] for k in bumps)
        return wrong / trials, found / trials

    def test_all_seven_intervals_hold_together(self):
        self.assertLess(self.simulate({})[0], 0.05)

    def test_a_large_local_difference_is_found(self):
        self.assertGreater(self.simulate({1: 6.0, 4: -6.0})[1], 0.85)

    def test_a_whole_flight_shift_moves_no_stretch(self):
        rng = random.Random(3)
        noise = stretch_noise([[track(rng, stretch=0.5) for _ in range(3)]])
        a, b = track(rng), track(rng)
        moved = Track(a.average + 9, [f + 9 for f in a.fps])
        self.assertEqual(locate([a], [b], noise), locate([moved], [b], noise))

    def test_the_opening_pair(self):
        result = pair("Max 32", "Far Horizon")
        self.assertEqual(result["verdict"], "tie")
        settled = {
            n: w["lead"] for n, w in zip(STRETCHES, result["where"]) if w["sure"]
        }
        self.assertEqual(
            settled, {"beach": -3.9, "village": -3.6, "open bay": 3.9, "west bay": 3.2}
        )

    def test_far_horizon_keeps_its_shape_against_every_other_borderless_flight(self):
        far, others = None, []
        for entry in entries():
            bundle = entry["bundle"]
            if bundle["schema_version"] != 2:
                continue
            settings = bundle["metadata"]["candidate"]["settings"]
            if settings["visual_properties"].get("window_mode") != "borderless":
                continue
            own, control = (
                Flight(bundle["runs"][k]) for k in ("candidate", "baseline")
            )
            others.append(control)
            if "Far Horizon" in entry["presentation"]["title"]:
                far = own
            else:
                others.append(own)
        self.assertEqual(len(others), 5)
        noise = library()["noise"]
        noise = (noise["stretch_sd"], noise["stretch_df"])
        results = [locate([far], [other], noise) for other in others]
        self.assertTrue(all(r[0]["lead"] > 2 and r[4]["lead"] < -2 for r in results))
        settled = [sum(r[k]["sure"] for r in results) for k in (0, 4)]
        self.assertEqual(settled, [4, 3])  # The README and the site say so.

    def test_leads_are_relative_so_they_cancel(self):
        for result in library()["pairs"].values():
            self.assertAlmostEqual(
                sum(w["lead"] for w in result["where"]), 0, delta=0.4
            )


if __name__ == "__main__":
    unittest.main()
