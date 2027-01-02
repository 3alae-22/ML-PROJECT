from datetime import date
from unittest.mock import MagicMock

import mlflow
import numpy as np
import pandas as pd
import pytest
import xarray as xr

from src.build_features.build_features import (
    BASE_FEATURES, CLOSURE_FEATURES, GEAR_FEATURES, GEARS, HORIZON, LAST_KNOWN, OCEAN, OCEAN_LAG,
    closed_share, make_features,
)
from src.db import group_dates
from src.ingestion.area import in_area
from src.ingestion.ingest_copernicus import to_rows
from src.training import predict as prediction
from src.training import promote as promotion
from src.training.evaluate import (
    TEST_WEEKS, VALID_WEEKS, baseline_scores, baseline_share, best_baseline, best_window, by_region, fixed_share,
    gain_over, rolling_share, seasonal_score, split_weeks, top_share,
)
from src.training.predict import baseline_forecast
from src.training.promote import choose
from src.training.train_and_register import MODEL_NAME, fit, registered_state

WEEKS = pd.date_range("2022-01-03", periods=120, freq="7D")
FEATURES = BASE_FEATURES + GEAR_FEATURES + CLOSURE_FEATURES
CLOSURES = pd.DataFrame({
    "lat_min": [30.0], "lat_max": [31.0], "start_date": ["2023-07-01"],
    "end_date": ["2023-07-20"], "published_on": ["2023-06-20"],
})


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
    before, after = make_features(mart, CLOSURES), make_features(changed, CLOSURES)
    for frame in (before, after):
        frame.drop(frame[frame["week"] > cut].index, inplace=True)
    pd.testing.assert_frame_equal(before[FEATURES], after[FEATURES])


def test_ocean_features_respect_publication_delay(mart):
    cut = WEEKS[80]
    changed = mart.copy()
    changed.loc[changed["week"] > cut - pd.Timedelta(weeks=OCEAN_LAG), OCEAN] = 9999.0
    before, after = make_features(mart, CLOSURES), make_features(changed, CLOSURES)
    pd.testing.assert_frame_equal(
        before.loc[before["week"] == cut, FEATURES], after.loc[after["week"] == cut, FEATURES]
    )


def last_published_week(predicted, delay_days):
    """Last complete week published on the Friday before the predicted week."""
    last_day = predicted - pd.Timedelta(days=3) - pd.Timedelta(days=delay_days)
    return max(w for w in WEEKS if w + pd.Timedelta(days=6) <= last_day)


def test_horizon_matches_the_fishing_delay(mart):
    out = make_features(mart, CLOSURES)
    predicted = out["week"].max()
    assert last_published_week(predicted, delay_days=5) == WEEKS[-1]
    known = mart[mart["week"] == WEEKS[-1]].sort_values(["zone_lat", "zone_lon"])
    np.testing.assert_allclose(out.loc[out["week"] == predicted, LAST_KNOWN], known["fishing_hours"])


def test_ocean_lag_matches_the_ocean_delay(mart):
    out = make_features(mart, CLOSURES)
    predicted = out["week"].max()
    known = mart[mart["week"] == last_published_week(predicted, delay_days=35)].sort_values(["zone_lat", "zone_lon"])
    for column in OCEAN:
        feature = next(f for f in BASE_FEATURES if f.startswith(f"{column}_lag_"))
        np.testing.assert_allclose(out.loc[out["week"] == predicted, feature], known[column])


def test_season_covers_the_full_circle(mart):
    out = make_features(mart, CLOSURES)
    assert out["season_sin"].min() < -0.9 and out["season_sin"].max() > 0.9


def test_active_mean_covers_12_weeks(mart):
    mart.loc[mart["week"] > WEEKS[-7], "fishing_hours"] = 0.0  # active 6 weeks, then empty 6 weeks
    out = make_features(mart, CLOSURES)
    np.testing.assert_allclose(out.loc[out["week"] == out["week"].max(), "active_mean_12"], 0.5)


def test_predicted_week_is_added_without_target(mart):
    out = make_features(mart, CLOSURES)
    last = out[out["week"] == out["week"].max()]
    assert last["week"].iloc[0] == WEEKS[-1] + pd.Timedelta(weeks=HORIZON)
    assert last["fishing_hours"].isna().all()
    previous = mart[mart["week"] == WEEKS[-1]].sort_values(["zone_lat", "zone_lon"])
    np.testing.assert_allclose(last[LAST_KNOWN], previous["fishing_hours"])


def test_closed_share():
    weeks = pd.Series(pd.to_datetime(["2023-06-19", "2023-06-26", "2023-07-03", "2023-07-17", "2023-07-24"]))
    share = closed_share(weeks, pd.Series(30.5, index=weeks.index), CLOSURES)
    # unknown before publication and after the end, 2 days closed in the week of June 26
    np.testing.assert_allclose(share, [np.nan, 2 / 7, 1, 3 / 7, np.nan])
    assert closed_share(weeks, pd.Series(35.0, index=weeks.index), CLOSURES).isna().all()


def test_closure_is_ignored_until_published_before_the_forecast():
    week = pd.Series(pd.to_datetime(["2023-07-03"]))  # forecast made on 2023-06-30
    lat = pd.Series([30.5])
    assert closed_share(week, lat, CLOSURES.assign(published_on="2023-06-29")).iloc[0] == 1
    assert closed_share(week, lat, CLOSURES.assign(published_on="2023-06-30")).isna().all()
    assert closed_share(week, lat, CLOSURES.assign(published_on=None)).isna().all()


def test_split_is_chronological(mart):
    train, valid, test = split_weeks(make_features(mart, CLOSURES))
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


def test_by_region():
    df = pd.DataFrame({
        "week": WEEKS[0], "zone_lat": [24.125, 30.125] + [33.0 + i for i in range(10)], "zone_lon": 0,
        "fishing_hours": [80.0, 10.0] + [1.0] * 10,
    })
    out = by_region(df, df["fishing_hours"])
    assert out["share_of_real_hours"].tolist() == pytest.approx([0.8, 0.1, 0.1])
    assert out["zones_in_top"].tolist() == [1, 1, 8]
    assert out["captured"].tolist() == pytest.approx([1, 1, 0.8])


def test_fixed_share_uses_the_last_52_weeks():
    zones = {"zone_lat": list(range(11)), "zone_lon": 0}
    # zone 0 is the best long ago but the worst recently
    old = pd.DataFrame({"week": WEEKS[0], **zones, "fishing_hours": [1000.0] + [1.0] * 10})
    recent = [pd.DataFrame({"week": w, **zones, "fishing_hours": [0.0] + [1.0] * 10}) for w in WEEKS[1:53]]
    target = pd.DataFrame({"week": WEEKS[60], **zones, "fishing_hours": [50.0] + [5.0] * 10})
    assert fixed_share(target, pd.concat([old, *recent])) == pytest.approx(0.5)


def test_rolling_window_is_the_best_one_on_validation():
    df = pd.DataFrame({
        "week": WEEKS[0], "zone_lat": list(range(11)), "zone_lon": 0, "fishing_hours": [50.0] + [5.0] * 10,
        "hours_mean_4": [0.0] + [1.0] * 10, "hours_mean_12": [2.0] + [1.0] * 10, "hours_mean_52": [0.0] + [1.0] * 10,
    })
    assert rolling_share(df, 4) == pytest.approx(0.5)
    assert rolling_share(df, 12) == pytest.approx(0.95)
    assert best_window(df) == 12


def test_seasonal_baseline_adds_recent_hours_and_last_year():
    target = pd.DataFrame({
        "week": WEEKS[60], "zone_lat": list(range(11)), "zone_lon": 0, "fishing_hours": [50.0] + [5.0] * 10,
        LAST_KNOWN: [0.0] + [1.0] * 10, "hours_mean_12": [6.0] + [4.0, 9.0] * 5, "hours_lag_52": [5.0] + [6.0, 1.0] * 5,
    })
    # zone 0 is first only when both parts are added
    assert seasonal_score(target).tolist() == [11.0] + [10.0] * 10
    scores = baseline_scores(target, target, 12)
    assert len(scores) == 4
    assert scores["12 weeks + last year"].tolist() == seasonal_score(target).tolist()


def test_gain_over():
    week = pd.DataFrame({"zone_lat": list(range(11)), "zone_lon": 0, "fishing_hours": [50.0] + [5.0] * 10})
    df = pd.concat([week.assign(week=w) for w in WEEKS[:4]], ignore_index=True)
    good, bad = df["fishing_hours"], -df["fishing_hours"]
    assert gain_over(df, good, bad) == pytest.approx({"gain": 0.45, "low": 0.45, "high": 0.45, "weeks_won": 4})
    assert gain_over(df, good, good)["weeks_won"] == 0


def test_group_dates_finds_gaps():
    days = [date(2025, 1, d) for d in (1, 2, 3, 7, 8)]
    assert group_dates(days, 2) == [
        (date(2025, 1, 1), date(2025, 1, 2)),
        (date(2025, 1, 3), date(2025, 1, 3)),
        (date(2025, 1, 7), date(2025, 1, 8)),
    ]


@pytest.mark.parametrize("challenger, champion, baseline, expected", [
    (0.71, 0.70, 0.6, "challenger"),
    (0.70, 0.70, 0.6, "champion"),  # a tie keeps the champion
    (0.65, 0.50, 0.6, "challenger"),
    (0.55, 0.59, 0.6, "baseline"),  # the champion fell below the baseline
    (0.60, 0.60, 0.6, "baseline"),  # a model must strictly beat the baseline
    (0.70, None, 0.6, "challenger"),
    (0.50, None, 0.6, "baseline"),
])
def test_what_makes_the_forecast(challenger, champion, baseline, expected):
    assert choose(challenger, champion, baseline) == expected


def test_baseline_forecast_uses_the_best_baseline_of_validation(mart):
    zones = mart.groupby(["zone_lat", "zone_lon"]).ngroup()
    mart["fishing_hours"] = np.where(mart["week"] < WEEKS[-1], zones * 10.0, 7.0)
    df = make_features(mart, CLOSURES)
    train, valid, _ = split_weeks(df)
    week = df[df["week"] == df["week"].max()]
    name, hours = baseline_forecast(df, week)
    assert name == best_baseline(valid, train, best_window(valid))[1]
    assert len(hours) == len(week) and not np.isnan(hours).any()


@pytest.fixture
def registry(mart, tmp_path, monkeypatch):
    """Temporary MLflow registry, and a fake database that keeps the last forecast."""
    uri = f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}"
    monkeypatch.setenv("MLFLOW_TRACKING_URI", uri)
    mlflow.set_tracking_uri(uri)
    mlflow.create_experiment("weekly_zones", (tmp_path / "artifacts").as_uri())
    mlflow.set_experiment("weekly_zones")
    df = make_features(mart, CLOSURES)
    engine, saved = MagicMock(), {}
    conn = engine.begin.return_value.__enter__.return_value

    def read(table, connection, **kwargs):
        saved["locked_first"] = connection is conn and conn.execute.called
        return df

    def write(self, name, connection, **kwargs):
        assert connection is conn
        saved["forecast"] = self

    for module in (prediction, promotion):
        monkeypatch.setattr(module, "get_engine", lambda: engine)
    monkeypatch.setattr(pd, "read_sql_table", read)
    monkeypatch.setattr(pd.DataFrame, "to_sql", write)

    def register(params):
        train, valid, _ = split_weeks(df)
        params = {"objective": "reg:squarederror", "max_depth": 3, "min_child_weight": 1, "n_estimators": 5,
                  "learning_rate": 0.03, "subsample": 0.8, "colsample_bytree": 0.8, "random_state": 42, **params}
        with mlflow.start_run():
            mlflow.log_params(params)
            info = mlflow.xgboost.log_model(fit(pd.concat([train, valid]), params), name="model",
                                            registered_model_name=MODEL_NAME)
        return str(info.registered_model_version)

    return df, register, saved


def test_serving_is_refitted_and_never_evaluated(registry, monkeypatch):
    df, register, saved = registry
    monkeypatch.setattr(promotion, "best_baseline", lambda *args: (0.0, "fixed zones"))
    client = mlflow.MlflowClient()

    prediction.predict()
    assert saved["forecast"]["method"].iloc[0] != "model"  # no model yet
    assert saved["locked_first"]

    first = register({"max_depth": 2})
    assert promotion.promote(first) == "challenger"
    aliases, _ = registered_state(client)
    assert aliases == {"champion": first, "serving": "2"}
    run = client.get_run(client.get_model_version(MODEL_NAME, "2").run_id).data
    assert run.params["max_depth"] == "2"
    assert run.params["trained_until"] == str(WEEKS[-1].date())
    prediction.predict()
    assert saved["forecast"]["model_version"].iloc[0] == "2"

    # the champion stays, but serving is refitted; the default challenger is never a serving model
    assert promotion.promote() == "champion"
    assert registered_state(client)[0] == {"champion": first, "serving": "3"}
    with pytest.raises(ValueError):
        promotion.promote("3")

    # the champion falls below the baseline: the forecast no longer uses a model
    monkeypatch.setattr(promotion, "best_baseline", lambda *args: (1.1, "fixed zones"))
    assert promotion.promote(first) == "baseline"
    prediction.predict()
    assert saved["forecast"]["method"].iloc[0] != "model"
    assert saved["forecast"]["model_version"].isna().all()
