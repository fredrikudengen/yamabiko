"""A run cut into kilometres: the pace, heart rate and climb of each.

Worked out from the GPS track. Time is moving time: long stops are left out, as
everywhere else a time is compared. The track is scaled to the run's own
distance, so the splits add up to what the page says, unless the two are too far
apart to be the same stretch (the GPS started late); then the track is used as it is.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import pairwise

import google_health.stops as google_health_stops
import segments.matching as segments_matching

SPLIT_M = 1000.0
# A shorter remainder is left out: its pace is mostly GPS noise.
MIN_LAST_SPLIT_M = 100.0
# How far the track may be from the run's distance and still be scaled to it
# (the same bounds as the pace chart, ``paceProfile.ts``).
SCALE_BOUNDS = (0.9, 1.15)


@dataclass(frozen=True)
class Split:
    """One kilometre, or the shorter remainder at the end."""

    number: int
    distance_m: float
    moving_s: float
    average_hr: float | None
    net_elevation_m: float | None
    # The GPS dropped out in here: the way across is a straight line, so the pace may be off.
    gps_gap: bool

    @property
    def is_full(self) -> bool:
        return self.distance_m >= SPLIT_M

    @property
    def pace_s(self) -> float:
        """Seconds per kilometre."""
        return self.moving_s / self.distance_m * 1000


@dataclass(frozen=True)
class RunSplits:
    """A run's kilometres, and the pace of its two halves (seconds per kilometre)."""

    splits: list[Split]
    distance_m: float
    first_half_pace_s: float
    second_half_pace_s: float

    @property
    def full(self) -> list[Split]:
        return [split for split in self.splits if split.is_full]

    @property
    def fastest(self) -> Split | None:
        """The fastest whole kilometre; None when there is no other to compare with."""
        return min(self.full, key=lambda split: split.pace_s) if len(self.full) > 1 else None

    @property
    def slowest(self) -> Split | None:
        """The slowest whole kilometre; None when there is no other to compare with."""
        return max(self.full, key=lambda split: split.pace_s) if len(self.full) > 1 else None


def _interpolator(xs: Sequence[float], ys: Sequence[float]) -> Callable[[float], float]:
    """Straight lines between the points; ``xs`` must not decrease."""

    def at(x: float) -> float:
        i = bisect_right(xs, x)
        if i == 0:
            return ys[0]
        if i == len(xs):
            return ys[-1]
        return ys[i - 1] + (ys[i] - ys[i - 1]) * (x - xs[i - 1]) / (xs[i] - xs[i - 1])

    return at


def compute_splits(
    points: Sequence[google_health_stops.TrackPoint],
    heart_rate: Sequence[segments_matching.Sample] = (),
    elevation: Sequence[segments_matching.Sample] = (),
    stops: Sequence[google_health_stops.LongStop] = (),
    distance_m: float | None = None,
) -> RunSplits | None:
    """Cut a track into kilometres.

    Args:
        points: The GPS points in time order.
        heart_rate: Heart-rate samples on the same time axis.
        elevation: Height samples on the same time axis.
        stops: Long stops; neither their time nor the drift during them counts.
        distance_m: The run's own distance, which the track is scaled to.

    Returns:
        The splits, or None when the track is shorter than one kilometre.
    """
    windows = [(stop.trimmed_start, stop.trimmed_start + stop.trimmed_duration) for stop in stops]

    def stopped_in(start: float, end: float) -> float:
        return sum(max(0.0, min(end, b) - max(start, a)) for a, b in windows)

    along = [0.0]
    moving = [0.0]
    for a, b in pairwise(points):
        step = b.t - a.t
        stopped = stopped_in(a.t, b.t)
        still = step > 0 and stopped >= step
        along.append(along[-1] + (0.0 if still else google_health_stops.distance_m(a, b)))
        moving.append(moving[-1] + max(0.0, step - stopped))
    if along[-1] < SPLIT_M * SCALE_BOUNDS[0]:
        return None
    scale = distance_m / along[-1] if distance_m else 1.0
    if SCALE_BOUNDS[0] <= scale <= SCALE_BOUNDS[1]:
        along = [d * scale for d in along]
    total = along[-1]
    if total < SPLIT_M:
        return None

    moving_at = _interpolator(along, moving)
    clock_at = _interpolator(along, [point.t for point in points])
    height_at = _interpolator([s.t for s in elevation], [s.value for s in elevation]) if elevation else None
    gaps = [(a.t, b.t) for a, b in pairwise(points) if b.t - a.t > google_health_stops.GAP_THRESHOLD_S]

    splits: list[Split] = []
    start = 0.0
    while total - start >= (MIN_LAST_SPLIT_M if splits else SPLIT_M):
        end = min(start + SPLIT_M, total)
        t0, t1 = clock_at(start), clock_at(end)
        beats = [s.value for s in heart_rate if t0 <= s.t <= t1 and s.value > 0]
        splits.append(
            Split(
                number=len(splits) + 1,
                distance_m=end - start,
                moving_s=moving_at(end) - moving_at(start),
                average_hr=sum(beats) / len(beats) if beats else None,
                net_elevation_m=height_at(t1) - height_at(t0) if height_at else None,
                gps_gap=any(a < t1 and b > t0 for a, b in gaps),
            )
        )
        start = end

    half = moving_at(total / 2)
    return RunSplits(
        splits=splits,
        distance_m=total,
        first_half_pace_s=half / (total / 2) * 1000,
        second_half_pace_s=(moving[-1] - half) / (total / 2) * 1000,
    )
