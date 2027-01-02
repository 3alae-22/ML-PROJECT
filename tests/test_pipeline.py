from datetime import date

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from src.build_features.build_features import (
    BASE_FEATURES, GEAR_FEATURES, GEARS, HORIZON, LAST_KNOWN, OCEAN, OCEAN_LAG,
    make_features,
)
from src.db import group_dates
from src.ingestion.area import in_area
from src.ingestion.ingest_copernicus import to_rows
from src.training.evaluate import TEST_WEEKS, VALID_WEEKS, baseline_share, fixed_share, split_weeks, top_share
from src.training.promote import should_promote

WEEKS = pd.date_range("2022-01-03", periods=120, freq="7D")
FEATURES = BASE_FEATURES + GEAR_FEATURES


@pytest.fixture
def mart():
    rng = np.random.default_rng(0)
    rows = [
        {"week": w, "zone_lat": lat, "zone_lon": lon, "fishing_hours": rng.exponential(10),
         **{c: rng.exponential(3) for c in GEARS}, **{c: rng.normal() for c in OCEAN}}
        for w in WEEKS for lat in (30.125, 30.625, 31.125) for lon in (-10.875, -10.375)
    ]
    return pd.DataFrame(rows)


@pytest.mark.parametrize("name, lon, lat, expected", [
    ("Dakhla", -16.1, 23.6, True),
    ("Laayoune", -13.5, 27.1, True),
    ("Agadir", -9.7, 30.4, True),
    ("Casablanca", -7.7, 33.65, True),
    ("Tangier", -6.0, 35.75, True),
    ("Las Palmas", -15.4, 28.1, False),
    ("Lanzarote", -13.5, 29.0, False),
    ("Cadiz", -6.35, 36.5, False),
    ("Al Hoceima", -3.9, 35.3, False),
])
def test_study_area(name, lon, lat, expected):
    assert in_area(lon, lat) == expected


def test_copernicus_rows_drop_land_and_outside_points():
    lats, lons = [28.0, 30.5], [-15.5, -10.0, -9.5]
    values = np.full((1, 1, 2, 3), 20.0)
    values[0, 0, 1, 2] = np.nan  # land
    dims = ("time", "depth", "latitude", "longitude")
    ds = xr.Dataset(
        {v: (dims, values) for v in ("thetao", "so", "uo", "vo")},
        {"time": [np.datetime64("2025-01-01")], "depth": [0.5], "latitude": lats, "longitude": lons},
    )
    assert [(r[1], r[2]) for r in to_rows(ds)] == [(30.5, -10.0)]


def test_features_only_use_weeks_known_at_prediction_time(mart):
    cut = WEEKS[80]
    changed = mart.copy()
    changed.loc[changed["week"] > cut - pd.Timedelta(weeks=HORIZON), ["fishing_hours", *GEARS, *OCEAN]] = 9999.0
    before, after = make_features(mart), make_features(changed)
    for frame in (before, after):
        frame.drop(frame[frame["week"] > cut].index, inplace=True)
    pd.testing.assert_frame_equal(before[FEATURES], after[FEATURES])


def test_ocean_features_respect_publication_delay(mart):
    cut = WEEKS[80]
    changed = mart.copy()
    changed.loc[changed["week"] > cut - pd.Timedelta(weeks=OCEAN_LAG), OCEAN] = 9999.0
    before, after = make_features(mart), make_features(changed)
    pd.testing.assert_frame_equal(
        before.loc[before["week"] == cut, FEATURES], after.loc[after["week"] == cut, FEATURES]
    )


def test_predicted_week_is_added_without_target(mart):
    out = make_features(mart)
    last = out[out["week"] == out["week"].max()]
    assert last["week"].iloc[0] == WEEKS[-1] + pd.Timedelta(weeks=HORIZON)
    assert last["fishing_hours"].isna().all()
    previous = mart[mart["week"] == WEEKS[-1]].sort_values(["zone_lat", "zone_lon"])
    np.testing.assert_allclose(last[LAST_KNOWN], previous["fishing_hours"])


def test_split_is_chronological(mart):
    train, valid, test = split_weeks(make_features(mart))
    assert train["week"].max() < valid["week"].min()
    assert valid["week"].max() < test["week"].min()
    assert (valid["week"].nunique(), test["week"].nunique()) == (VALID_WEEKS, TEST_WEEKS)


def test_top_share():
    df = pd.DataFrame({
        "week": WEEKS[0], "zone_lat": [1, 2, 3], "zone_lon": 0,
        "fishing_hours": [60.0, 30.0, 10.0], LAST_KNOWN: [0.0, 5.0, 1.0],
    })
    assert top_share(df, df["fishing_hours"], n=1) == pytest.approx(0.6)
    assert top_share(df, df[LAST_KNOWN], n=1) == pytest.approx(0.3)
    assert baseline_share(df) == pytest.approx(1.0)


def test_fixed_share_uses_the_last_52_weeks():
    zones = {"zone_lat": list(range(11)), "zone_lon": 0}
    # zone 0 is the best long ago but the worst recently
    old = pd.DataFrame({"week": WEEKS[0], **zones, "fishing_hours": [1000.0] + [1.0] * 10})
    recent = [pd.DataFrame({"week": w, **zones, "fishing_hours": [0.0] + [1.0] * 10}) for w in WEEKS[1:53]]
    target = pd.DataFrame({"week": WEEKS[60], **zones, "fishing_hours": [50.0] + [5.0] * 10})
    assert fixed_share(target, pd.concat([old, *recent])) == pytest.approx(0.5)


def test_group_dates_finds_gaps():
    days = [date(2025, 1, d) for d in (1, 2, 3, 7, 8)]
    assert group_dates(days, 2) == [
        (date(2025, 1, 1), date(2025, 1, 2)),
        (date(2025, 1, 3), date(2025, 1, 3)),
        (date(2025, 1, 7), date(2025, 1, 8)),
    ]


def test_promotion_rule():
    assert should_promote(0.7, None, 0.6)
    assert not should_promote(0.5, None, 0.6)
    assert should_promote(0.71, 0.7, 0.6)
    assert not should_promote(0.7, 0.7, 0.6)
