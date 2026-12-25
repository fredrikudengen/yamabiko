"""Response shapes for a run's splits."""

from pydantic import BaseModel


class SplitOut(BaseModel):
    """One kilometre, or the shorter remainder at the end."""

    number: int
    distance_m: float
    moving_s: float
    pace_s_per_km: float
    average_hr: float | None
    net_elevation_m: float | None
    gps_gap: bool


class RunSplitsOut(BaseModel):
    """A run's splits. ``splits`` is empty when there is nothing to show."""

    splits: list[SplitOut]
    fastest: int | None
    slowest: int | None
    # Seconds of the run before the GPS track starts and after it ends, when it misses a part.
    missing_start_s: int | None
    missing_end_s: int | None
