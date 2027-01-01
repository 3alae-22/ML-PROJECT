import pandas as pd

from src.build_features.build_features import LAST_KNOWN

TOP_N = 10
VALID_WEEKS = 52
TEST_WEEKS = 52


def split_weeks(df):
    """Chronological split on weeks with a known target."""
    known = df[df["fishing_hours"].notna()]
    weeks = sorted(known["week"].unique())
    test_start = weeks[-TEST_WEEKS]
    valid_start = weeks[-TEST_WEEKS - VALID_WEEKS]
    return (
        known[known["week"] < valid_start],
        known[(known["week"] >= valid_start) & (known["week"] < test_start)],
        known[known["week"] >= test_start],
    )


def top_zones(df, score, n=TOP_N):
    return (
        df.assign(score=score)
        .sort_values(["week", "score", "zone_lat", "zone_lon"], ascending=[True, False, True, True])
        .groupby("week")
        .head(n)
    )


def top_share(df, score, n=TOP_N):
    """Share of real fishing hours captured by the predicted top n zones."""
    return top_zones(df, score, n)["fishing_hours"].sum() / df["fishing_hours"].sum()


def baseline_share(df):
    """Top n of the last week known at prediction time."""
    return top_share(df, df[LAST_KNOWN])


if __name__ == "__main__":
    from src.db import get_engine

    data = pd.read_sql_table("table_features", get_engine(), schema="dev")
    for name, part in zip(["train", "valid", "test"], split_weeks(data)):
        print(f"{name}: {part['week'].min().date()} -> {part['week'].max().date()}, "
              f"{part['week'].nunique()} weeks, baseline {baseline_share(part):.4f}, "
              f"best possible {top_share(part, part['fishing_hours']):.4f}")
