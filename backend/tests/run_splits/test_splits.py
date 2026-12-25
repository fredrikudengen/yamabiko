"""Cutting a run into kilometres."""

import pytest

import google_health.stops as google_health_stops
import run_splits.splits as run_splits
from segments.matching import Sample

M_PER_DEGREE = 111_320


def track(*legs, step=5):
    """Points northwards; each leg is ``(metres, seconds)``."""
    points = [google_health_stops.TrackPoint(0, 60.0, 5.0)]
    t = metres = 0.0
    for length, seconds in legs:
        n = max(1, round(seconds / step))
        for i in range(1, n + 1):
            points.append(
                google_health_stops.TrackPoint(
                    t + seconds * i / n, 60.0 + (metres + length * i / n) / M_PER_DEGREE, 5.0
                )
            )
        t += seconds
        metres += length
    return points


def test_each_kilometre_gets_its_own_pace_and_the_rest_its_pace_per_kilometre():
    result = run_splits.compute_splits(track((1000, 360), (1000, 420), (500, 150)))

    assert [round(s.pace_s) for s in result.splits] == pytest.approx([360, 420, 300], abs=2)
    assert result.splits[-1].distance_m == pytest.approx(500, abs=5)
    assert result.fastest.number == 1  # the last one is faster, but no whole kilometre
    assert result.slowest.number == 2


def test_a_short_remainder_is_left_out():
    result = run_splits.compute_splits(track((2000, 720)), distance_m=2050)

    assert len(result.splits) == 2


def test_the_track_is_scaled_to_the_distance_of_the_run():
    points = track((2040, 734.4))

    result = run_splits.compute_splits(points, distance_m=2000)

    assert result.distance_m == pytest.approx(2000)
    assert [s.is_full for s in result.splits] == [True, True]


def test_a_track_of_part_of_the_run_is_not_stretched_over_all_of_it():
    result = run_splits.compute_splits(track((1450, 580)), distance_m=2989)

    assert result.distance_m == pytest.approx(1450, abs=5)
    assert result.splits[0].pace_s == pytest.approx(400, abs=2)


def test_a_long_stop_counts_neither_as_time_nor_as_way():
    points = track((500, 180), (30, 400), (600, 216))
    stop = google_health_stops.LongStop(180, 400, 180, 400, 30)

    result = run_splits.compute_splits(points, stops=[stop])

    assert result.splits[0].moving_s == pytest.approx(360, abs=3)
    assert result.distance_m == pytest.approx(1100, abs=5)


def test_heart_rate_and_climb_belong_to_their_own_kilometre():
    heart_rate = [Sample(t, 130 if t < 360 else 150) for t in range(0, 721, 5)]
    elevation = [Sample(0, 10), Sample(360, 40), Sample(720, 25)]

    result = run_splits.compute_splits(track((2000, 720)), heart_rate, elevation)

    assert [round(s.average_hr) for s in result.splits] == [130, 150]
    assert [round(s.net_elevation_m) for s in result.splits] == [30, -15]


def test_a_gps_gap_marks_only_the_kilometre_it_is_in():
    points = [p for p in track((2000, 720)) if not 100 < p.t < 200]

    result = run_splits.compute_splits(points)

    assert [s.gps_gap for s in result.splits] == [True, False]


def test_the_halves_tell_a_run_that_slowed_down():
    result = run_splits.compute_splits(track((1000, 360), (1000, 420)))

    assert result.first_half_pace_s == pytest.approx(360, abs=2)
    assert result.second_half_pace_s == pytest.approx(420, abs=2)


@pytest.mark.parametrize("metres", [0, 400, 950])
def test_under_a_kilometre_there_are_no_splits(metres):
    assert run_splits.compute_splits(track((metres, 300))) is None


def test_a_single_whole_kilometre_is_neither_fastest_nor_slowest():
    result = run_splits.compute_splits(track((1400, 560)))

    assert result.fastest is None
    assert result.slowest is None
