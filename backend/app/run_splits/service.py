"""The splits of a stored run, and how much of it was recorded."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

import activities.activity.models as activities_models
import google_health.stops as google_health_stops
import run_splits.splits as run_splits
import segments.service as segments_service

# Run, trail run, virtual run, track run, treadmill run (as ``activityTypeIsRunning``).
RUNNING_TYPES = frozenset({1, 2, 3, 34, 40})


@dataclass(frozen=True)
class PartialTrack:
    """The GPS track, and the heart rate with it, covers only part of the tour."""

    missing_start_s: int
    missing_end_s: int
    covered_percent: int


def is_run(activity: activities_models.Activity) -> bool:
    return activity.activity_type in RUNNING_TYPES


def partial_track(activity: activities_models.Activity) -> PartialTrack | None:
    """What the track misses, as the import noted it; None when it covers the tour."""
    noted = (activity.import_info or {}).get("partial_track")
    total = float(activity.total_elapsed_time or 0)
    if not noted or total <= 0:
        return None
    start, end = int(noted.get("missing_start_s") or 0), int(noted.get("missing_end_s") or 0)
    covered = max(0.0, min(1.0, (total - start - end) / total))
    return PartialTrack(missing_start_s=start, missing_end_s=end, covered_percent=round(covered * 100))


def splits_of(activity: activities_models.Activity, db: Session) -> run_splits.RunSplits | None:
    """The run's kilometres; None when it is no run, has no track or is under a kilometre."""
    if not is_run(activity):
        return None
    track = segments_service.load_track(activity.id, db)
    if track is None:
        return None
    return run_splits.compute_splits(
        track.points,
        track.heart_rate,
        track.elevation,
        google_health_stops.detect_long_stops(track.points),
        float(activity.distance) if activity.distance else None,
    )
