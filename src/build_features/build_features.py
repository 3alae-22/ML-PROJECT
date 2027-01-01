import numpy as np
import pandas as pd

from src.db import get_engine

KEYS = ["zone_lat", "zone_lon"]
OCEAN = ["sst", "salinity", "current_u", "current_v"]
# Copernicus is published about 5 weeks late
OCEAN_LAG = 6
LAGS = [1, 2, 3, 4, 8, 52]
WINDOWS = [4, 12, 52]


def make_features(df):
    """Add one row per zone for the next week, then features known before each week."""
    df = df.copy()
    df["week"] = pd.to_datetime(df["week"])
    next_week = df[df["week"] == df["week"].max()][["week", *KEYS]].copy()
    next_week["week"] += pd.Timedelta(weeks=1)
    df = pd.concat([df, next_week]).sort_values([*KEYS, "week"]).reset_index(drop=True)

    hours = df.groupby(KEYS)["fishing_hours"]
    for lag in LAGS:
        df[f"hours_lag_{lag}"] = hours.shift(lag)
    previous = hours.shift(1)
    zones = [df[k] for k in KEYS]
    for window in WINDOWS:
        df[f"hours_mean_{window}"] = previous.groupby(zones).transform(
            lambda s, w=window: s.rolling(w, min_periods=1).mean()
        )
    df["active_mean_12"] = (previous > 0).where(previous.notna()).astype(float).groupby(zones).transform(
        lambda s: s.rolling(12, min_periods=1).mean()
    )

    # hours of the 8 surrounding zones last week
    grid = df.pivot(index="week", columns=KEYS, values="hours_lag_1")
    neighbours = pd.DataFrame(0.0, index=grid.index, columns=grid.columns)
    for lat, lon in grid.columns:
        around = [
            (lat + i * 0.5, lon + j * 0.5)
            for i in (-1, 0, 1) for j in (-1, 0, 1)
            if (i, j) != (0, 0) and (lat + i * 0.5, lon + j * 0.5) in grid.columns
        ]
        neighbours[(lat, lon)] = grid[around].sum(axis=1)
    df["neighbour_hours_lag_1"] = neighbours.stack(KEYS, future_stack=True).reindex(
        pd.MultiIndex.from_frame(df[["week", *KEYS]])
    ).to_numpy()

    for column in OCEAN:
        df[f"{column}_lag_{OCEAN_LAG}"] = df.groupby(KEYS)[column].shift(OCEAN_LAG)

    angle = 2 * np.pi * df["week"].dt.dayofyear / 365.25
    df["season_sin"] = np.sin(angle)
    df["season_cos"] = np.cos(angle)
    return df.drop(columns=OCEAN).sort_values(["week", *KEYS]).reset_index(drop=True)


FEATURES = [
    *KEYS, "season_sin", "season_cos",
    *[f"hours_lag_{lag}" for lag in LAGS],
    *[f"hours_mean_{w}" for w in WINDOWS],
    "active_mean_12", "neighbour_hours_lag_1",
    *[f"{c}_lag_{OCEAN_LAG}" for c in OCEAN],
]


def build_features():
    engine = get_engine()
    df = make_features(pd.read_sql_table("mart_weekly_zone", engine, schema="dev"))
    df.to_sql("table_features", engine, schema="dev", if_exists="replace", index=False)
    print(f"table_features: {df.shape}, next week {df['week'].max().date()}")


if __name__ == "__main__":
    build_features()
