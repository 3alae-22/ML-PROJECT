import numpy as np
import pandas as pd

from src.db import get_engine

KEYS = ["zone_lat", "zone_lon"]
GEARS = ["seiner_hours", "trawler_hours", "other_hours"]
OCEAN = ["sst", "salinity", "current_u", "current_v"]
# weeks between the last complete week of data and the predicted week
HORIZON = 2
# Copernicus is published about 5 weeks late
OCEAN_LAG = 7
# fishing data is 5 days late: the forecast is made on the Friday before the predicted week
FORECAST_LEAD = pd.Timedelta(days=3)
LAGS = [HORIZON, 3, 4, 5, 8, 52]
LAST_KNOWN = f"hours_lag_{HORIZON}"
NEIGHBOURS = f"neighbour_hours_lag_{HORIZON}"
WINDOWS = [4, 12, 52]
GEAR_LAGS = [HORIZON, 3, 4]


def closed_share(weeks, lats, closures):
    """Share of each week under a small pelagic closure, from the latest decision known at forecast time.

    NaN when no known decision covers the zone, or after the end of the latest one.
    """
    share = pd.Series(np.nan, index=weeks.index)
    week_end = weeks + pd.Timedelta(days=7)
    dates = ["start_date", "end_date", "published_on"]
    closures = closures.assign(**{c: pd.to_datetime(closures[c]) for c in dates})
    for c in closures.dropna(subset="published_on").sort_values("published_on").itertuples():
        known = (lats >= c.lat_min) & (lats < c.lat_max) & (c.published_on < weeks - FORECAST_LEAD)
        closed = week_end.clip(upper=c.end_date) - weeks.clip(lower=c.start_date)
        value = (closed / pd.Timedelta(days=7)).clip(lower=0).where(weeks < c.end_date)
        share = share.mask(known, value)
    return share


def make_features(df, closures):
    """Add the weeks to predict, then features known HORIZON weeks before each week."""
    df = df.copy()
    df["week"] = pd.to_datetime(df["week"])
    last = df.loc[df["week"] == df["week"].max(), ["week", *KEYS]]
    future = [last.assign(week=last["week"] + pd.Timedelta(weeks=i)) for i in range(1, HORIZON + 1)]
    df = pd.concat([df, *future]).sort_values([*KEYS, "week"]).reset_index(drop=True)

    hours = df.groupby(KEYS)["fishing_hours"]
    for lag in LAGS:
        df[f"hours_lag_{lag}"] = hours.shift(lag)
    for gear in GEARS:
        for lag in GEAR_LAGS:
            df[f"{gear}_lag_{lag}"] = df.groupby(KEYS)[gear].shift(lag)
    previous = hours.shift(HORIZON)
    zones = [df[k] for k in KEYS]
    for window in WINDOWS:
        df[f"hours_mean_{window}"] = previous.groupby(zones).transform(
            lambda s, w=window: s.rolling(w, min_periods=1).mean()
        )
    df["active_mean_12"] = (previous > 0).where(previous.notna()).astype(float).groupby(zones).transform(
        lambda s: s.rolling(12, min_periods=1).mean()
    )

    # hours of the 8 surrounding zones in the last known week
    grid = df.pivot(index="week", columns=KEYS, values=LAST_KNOWN)
    neighbours = pd.DataFrame(0.0, index=grid.index, columns=grid.columns)
    for lat, lon in grid.columns:
        around = [
            (lat + i * 0.5, lon + j * 0.5)
            for i in (-1, 0, 1) for j in (-1, 0, 1)
            if (i, j) != (0, 0) and (lat + i * 0.5, lon + j * 0.5) in grid.columns
        ]
        neighbours[(lat, lon)] = grid[around].sum(axis=1)
    df[NEIGHBOURS] = neighbours.stack(KEYS, future_stack=True).reindex(
        pd.MultiIndex.from_frame(df[["week", *KEYS]])
    ).to_numpy()

    for column in OCEAN:
        df[f"{column}_lag_{OCEAN_LAG}"] = df.groupby(KEYS)[column].shift(OCEAN_LAG)

    df["pelagic_closed_share"] = closed_share(df["week"], df["zone_lat"], closures)

    angle = 2 * np.pi * df["week"].dt.dayofyear / 365.25
    df["season_sin"] = np.sin(angle)
    df["season_cos"] = np.cos(angle)
    return df.drop(columns=[*OCEAN, *GEARS]).sort_values(["week", *KEYS]).reset_index(drop=True)


BASE_FEATURES = [
    *KEYS, "season_sin", "season_cos",
    *[f"hours_lag_{lag}" for lag in LAGS],
    *[f"hours_mean_{w}" for w in WINDOWS],
    "active_mean_12", NEIGHBOURS,
    *[f"{c}_lag_{OCEAN_LAG}" for c in OCEAN],
]
GEAR_FEATURES = [f"{gear}_lag_{lag}" for gear in GEARS for lag in GEAR_LAGS]
CLOSURE_FEATURES = ["pelagic_closed_share"]
# gears and closures gave no clear gain on validation (src/training/compare.py)
FEATURES = BASE_FEATURES


def build_features():
    engine = get_engine()
    df = make_features(
        pd.read_sql_table("mart_weekly_zone", engine, schema="dev"),
        pd.read_sql_table("fishery_closures", engine, schema="dev"),
    )
    df.to_sql("table_features", engine, schema="dev", if_exists="replace", index=False)
    print(f"table_features: {df.shape}, predicted week {df['week'].max().date()}")


if __name__ == "__main__":
    build_features()
