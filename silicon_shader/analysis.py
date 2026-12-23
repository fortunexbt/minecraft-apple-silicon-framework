"""What a pair of recorded flights can and cannot tell you.

Two sources of error sit on every FPS difference, and they are not the same size:

* Within a flight. Frame times are strongly autocorrelated, so the paired difference
  along the route is resampled in two-second blocks (circular block bootstrap).
* Between launches. The same settings, launched again, land on a different average.
  That spread is measured from setups the library holds more than one launch of.

A verdict uses both, plus the documented rule that gaps under 5 FPS are ties.

`locate` answers a different question: on which stretches of the route do two setups
differ more than they do on average? A relaunch mostly moves a whole flight up or down
together, and that shift cancels here, so places can be told apart even when the
averages cannot. Its intervals hold for all seven stretches at once.
"""

import bisect
import math
import random
import statistics
from functools import lru_cache
from typing import NamedTuple

TICKS = 420
BIN_TICKS = 5  # 0.25 s of route
BINS = TICKS // BIN_TICKS
# Two seconds. At the correlation of the real pairs (0.35 to 0.55 from one bin to the next)
# this still reads 15 to 25% low, as any block length does over a flight this short.
# Launch noise is far larger, so no verdict depends on it.
BLOCK_BINS = 8
TIE_FPS = 5.0
STUTTER_NEIGHBOURS = 15

# Seven equal stretches of three seconds, so the camera's whole turn is exactly the fourth.
# I also tried 14 and 21: the same places lead, but a stretch strays more between launches
# (0.5 FPS at 7, 0.8 at 14, 1.1 at 21) and most of them stop being settled.
# Names come from projecting the ground track into the shared photo.
STRETCHES = (
    "beach",
    "village",
    "waterline",
    "turn",
    "open bay",
    "west bay",
    "west end",
)
STRETCH_BINS = BINS // len(STRETCHES)

# Two-sided 95% Student t. Launch repeats are few, so 1.96 would be far too narrow.
T95 = (
    12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
    2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
)  # fmt: skip


def t95(df):
    return T95[df - 1] if df <= len(T95) else 1.96 + 2.5 / df


def _nearest(ordered, p):
    return ordered[max(0, math.ceil(p * len(ordered)) - 1)]


class Track(NamedTuple):
    """The part of a flight a comparison needs: average FPS, and FPS in every bin."""

    average: float
    fps: list


class Flight:
    """One recorded run, with every frame placed on the route by its game tick."""

    def __init__(self, run):
        samples = run["route_receipt"]["samples"]
        times = [s["t"] for s in samples]
        ticks = [s["tick"] for s in samples]
        self.intervals = run["intervals_ms"]
        self.metrics = run["metrics"]
        self.average = self.metrics["average_fps"]
        self.ticks = []
        elapsed = 0.0
        for interval in self.intervals:
            i = min(max(bisect.bisect_right(times, elapsed) - 1, 0), len(times) - 2)
            span = times[i + 1] - times[i]
            self.ticks.append(
                ticks[i] + (elapsed - times[i]) / span * (ticks[i + 1] - ticks[i])
            )
            elapsed += interval / 1000

        self.fps = self.rates(self.intervals)

    def rates(self, intervals):
        """FPS in each quarter-second of route, for these frames at this flight's ticks."""
        frames = [0] * BINS
        spent = [0.0] * BINS
        for tick, interval in zip(self.ticks, intervals):
            b = int(tick // BIN_TICKS)
            if 0 <= b < BINS:
                frames[b] += 1
                spent[b] += interval
        # A stall can swallow a whole bin. Carry the stalled frame's rate across it.
        fps = []
        for b in range(BINS):
            if frames[b]:
                fps.append(1000 * frames[b] / spent[b])
            else:
                at = max(bisect.bisect_right(self.ticks, b * BIN_TICKS) - 1, 0)
                fps.append(1000 / intervals[at])
        return fps

    def ribbon(self, reach=2):
        """5th, 50th and 95th percentile frame time around each bin (about 1.25 s)."""
        rows = []
        for b in range(BINS):
            lo = bisect.bisect_left(self.ticks, (b - reach) * BIN_TICKS)
            hi = bisect.bisect_left(self.ticks, (b + reach + 1) * BIN_TICKS)
            near = sorted(self.intervals[lo : max(hi, lo + 1)] or self.intervals[-1:])
            rows.append([round(_nearest(near, p), 2) for p in (0.05, 0.5, 0.95)])
        return rows

    def events(self):
        """Every stutter by the documented definition, or else the longest frame."""
        found = self.metrics["local_outliers"]["events"]
        frames = [e["frame"] - 1 for e in found]
        longest = max(range(len(self.intervals)), key=self.intervals.__getitem__)
        result = []
        for i in sorted({*frames, longest}):
            lo = max(0, i - STUTTER_NEIGHBOURS)
            around = self.intervals[lo : i + STUTTER_NEIGHBOURS + 1]
            result.append(
                {
                    "tick": round(min(max(self.ticks[i], 0), TICKS), 1),
                    "ms": round(self.intervals[i], 1),
                    "stutter": i in frames,
                    "around": [round(x, 1) for x in around],
                    "at": i - lo,
                }
            )
        return result


def block_error(difference, block=BLOCK_BINS):
    """Standard error of the mean of an autocorrelated series.

    This is the circular block bootstrap with its resampling taken to infinity: whole
    blocks are drawn independently, so the spread of the block sums gives it exactly.
    """
    wrapped = difference + difference[:block]
    sums = [sum(wrapped[i : i + block]) for i in range(len(difference))]
    count = math.ceil(len(difference) / block)
    return statistics.pstdev(sums) / (block * math.sqrt(count))


def launch_noise(groups):
    """Pooled spread of average FPS between launches of identical setups."""
    squares, df = 0.0, 0
    for averages in groups:
        if len(averages) > 1:
            mean = statistics.fmean(averages)
            squares += sum((x - mean) ** 2 for x in averages)
            df += len(averages) - 1
    return (math.sqrt(squares / df), df) if df else (None, 0)


def difference(plus, minus):
    return [
        sum(f.fps[b] for f in plus) - sum(f.fps[b] for f in minus) for b in range(BINS)
    ]


def stretches(along):
    return [
        statistics.fmean(along[i : i + STRETCH_BINS])
        for i in range(0, BINS, STRETCH_BINS)
    ]


def stretch_noise(groups):
    """How far one stretch strays between launches once the launch's overall shift is out."""
    squares, df = 0.0, 0
    for flights in groups:
        if len(flights) < 2:
            continue
        rows = [stretches(f.fps) for f in flights]
        shifts = [statistics.fmean(row) for row in rows]
        typical = [statistics.fmean(column) for column in zip(*rows)]
        centre = statistics.fmean(typical)
        squares += sum(
            (value - typical[k] - shift + centre) ** 2
            for row, shift in zip(rows, shifts)
            for k, value in enumerate(row)
        )
        df += (len(rows) - 1) * (len(STRETCHES) - 1)
    return (math.sqrt(squares / df), df) if df else (None, 0)


@lru_cache(maxsize=8)
def simultaneous(df, trials=40000):
    """The 95% point of the largest of seven centred t statistics, by simulation."""
    rng = random.Random(20260929)
    k = len(STRETCHES)
    largest = []
    for _ in range(trials):
        draws = [rng.gauss(0, 1) for _ in range(k)]
        centre = statistics.fmean(draws)
        spread = math.sqrt(rng.gammavariate(df / 2, 2) / df)
        largest.append(max(abs(x - centre) for x in draws) / spread)
    return sorted(largest)[int(0.95 * trials)] / math.sqrt(1 - 1 / k)


def locate(plus, minus, noise):
    """Where `plus` does better or worse than its average gap to `minus`."""
    sd, df = noise
    if not df:
        return None
    along = difference(plus, minus)
    parts = stretches(along)
    centre = statistics.fmean(parts)
    launches = len(plus) + len(minus)
    k = len(STRETCHES)
    result = []
    for i, part in enumerate(parts):
        # Launch noise already contains some of this. Adding it again widens the interval
        # wherever these two flights were themselves unsteady, which held-out launches need.
        inside = block_error(along[i * STRETCH_BINS : (i + 1) * STRETCH_BINS], 4)
        error = math.sqrt(launches * sd**2 * (1 - 1 / k) + inside**2)
        half = simultaneous(df) * error
        result.append(
            {
                "lead": round(part - centre, 1),
                "half": round(half, 1),
                "sure": abs(part - centre) > half,
            }
        )
    return result


def audit(flights):
    """Try to fool `locate` with launches of one unchanged setup.

    Every comparison uses launch noise estimated without the flight under test.
    Slowdowns are then planted in single stretches of the recorded frames.
    """
    if len(flights) < 3:
        return None
    false = cells = 0
    planted = {size: [0, 0] for size in (3, 4, 5, 6, 8)}
    elsewhere = 0
    for test in flights:
        others = [f for f in flights if f is not test]
        noise = stretch_noise([others])
        for other in others:
            result = locate([test], [other], noise)
            false += sum(r["sure"] for r in result)
            cells += len(result)
            for size, score in planted.items():
                for k in range(len(STRETCHES)):
                    start, end = (
                        k * TICKS // len(STRETCHES),
                        (k + 1) * TICKS // len(STRETCHES),
                    )
                    slowed = [
                        1000 / (1000 / ms - size) if start <= tick < end else ms
                        for tick, ms in zip(test.ticks, test.intervals)
                    ]
                    found = locate([Track(0, test.rates(slowed))], [other], noise)
                    score[0] += found[k]["sure"] and found[k]["lead"] < 0
                    score[1] += 1
                    elsewhere += sum(r["sure"] for j, r in enumerate(found) if j != k)
    return {
        "same_flagged": false,
        "same_cells": cells,
        "planted": [[size, *score] for size, score in planted.items()],
        "elsewhere": elsewhere,
    }


def contrast(plus, minus, noise):
    """Average FPS of `plus` minus `minus`, two equally long lists of flights.

    One flight each compares two launches directly. Two each compares every setup
    with its own control flight first, for launches made under different conditions.
    """
    delta = sum(f.average for f in plus) - sum(f.average for f in minus)
    along = difference(plus, minus)
    flight = 1.96 * block_error(along)
    sd, df = noise
    launches = len(plus) + len(minus)
    result = {
        "delta": round(delta, 2),
        "flight": round(flight, 2),
        "launches": launches,
        "total": None,
        "verdict": "unknown",
    }
    if df:
        total = t95(df) * math.sqrt(launches * sd**2 + (flight / 1.96) ** 2)
        result["total"] = round(total, 2)
        if abs(delta) < TIE_FPS:
            result["verdict"] = "tie"
        else:
            result["verdict"] = "real" if abs(delta) > total else "unclear"
    return result


def calibrate(noise, flight_error, trials=20000):
    """Simulated relaunches: how often each rule calls a difference real."""
    sd, df = noise
    rng = random.Random(20260929)

    def rates(true_gap):
        naive = full = 0
        for _ in range(trials):
            error = math.hypot(math.sqrt(2) * sd, flight_error)
            delta = true_gap + rng.gauss(0, error)
            # The rule has to estimate the launch spread from as few repeats as we had.
            estimate = sd * math.sqrt(sum(rng.gauss(0, 1) ** 2 for _ in range(df)) / df)
            total = t95(df) * math.sqrt(2 * estimate**2 + flight_error**2)
            naive += abs(delta) > 1.96 * flight_error
            full += abs(delta) >= TIE_FPS and abs(delta) > total
        return {"flight_only": naive / trials, "rule": full / trials}

    return {"trials": trials, "same": rates(0), "gap": {g: rates(g) for g in (5, 10)}}
