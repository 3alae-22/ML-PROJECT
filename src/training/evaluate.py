import numpy as np
import pandas as pd

from src.build_features.build_features import KEYS, LAST_KNOWN, WINDOWS

TOP_N = 10
VALID_WEEKS = 52
TEST_WEEKS = 52
REGIONS = {"south of 28N": (-90, 28), "28-32N": (28, 32), "north of 32N": (32, 90)}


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


def fixed_score(df, past):
    """Mean weekly hours of each zone over the last 52 weeks of past."""
    recent = past[past["week"].isin(sorted(past["week"].unique())[-52:])]
    usual = recent.groupby(KEYS, as_index=False)["fishing_hours"].mean().rename(columns={"fishing_hours": "usual"})
    return df[KEYS].merge(usual, on=KEYS, how="left")["usual"].to_numpy()


def fixed_share(df, past):
    """Same n zones every week: the top n of the last 52 weeks of past."""
    return top_share(df, fixed_score(df, past))


def rolling_share(df, window):
    """Top n of the mean hours over the last known weeks."""
    return top_share(df, df[f"hours_mean_{window}"])


def best_window(valid):
    """Window of the rolling baseline, always chosen on the validation weeks."""
    return max(WINDOWS, key=lambda w: rolling_share(valid, w))


def seasonal_score(df):
    """Recent activity plus the same week one year ago."""
    return (df["hours_mean_12"] + df["hours_lag_52"]).to_numpy()


def baseline_scores(df, past, window):
    """Scores of every baseline, by name."""
    return {
        "last known week": df[LAST_KNOWN].to_numpy(),
        "fixed zones": fixed_score(df, past),
        f"rolling mean of {window} weeks": df[f"hours_mean_{window}"].to_numpy(),
        "12 weeks + last year": seasonal_score(df),
    }


def best_baseline(df, past, window):
    """Return (share, name) of the best baseline on df."""
    return max((top_share(df, score), name) for name, score in baseline_scores(df, past, window).items())


def gain_over(df, score, reference, draws=5000):
    """Gain in share over a reference score, its 95% interval (weekly bootstrap) and the weeks won."""
    total = df.groupby("week")["fishing_hours"].sum().to_numpy()
    ours, theirs = (top_zones(df, s).groupby("week")["fishing_hours"].sum().to_numpy() for s in (score, reference))
    weeks = np.random.default_rng(0).integers(0, len(total), (draws, len(total)))
    gains = (ours - theirs)[weeks].sum(axis=1) / total[weeks].sum(axis=1)
    low, high = np.percentile(gains, [2.5, 97.5])
    return {"gain": (ours - theirs).sum() / total.sum(), "low": low, "high": high, "weeks_won": int((ours > theirs).sum())}


def by_region(df, score):
    """Where the real hours are, where the top n is, and what it captures in each region."""
    top = top_zones(df, score)
    rows = {}
    for name, (low, high) in REGIONS.items():
        real = df.loc[df["zone_lat"].between(low, high), "fishing_hours"].sum()
        picked = top[top["zone_lat"].between(low, high)]
        rows[name] = {
            "share_of_real_hours": real / df["fishing_hours"].sum(),
            "zones_in_top": len(picked) / df["week"].nunique(),
            "captured": picked["fishing_hours"].sum() / real if real else float("nan"),
        }
    return pd.DataFrame(rows).T


if __name__ == "__main__":
    import mlflow

    from src.build_features.build_features import FEATURES
    from src.db import get_engine
    from src.training.train_and_register import MODEL_NAME, registered_state, set_tracking

    data = pd.read_sql_table("table_features", get_engine(), schema="dev")
    train, valid, test = split_weeks(data)
    window = best_window(valid)
    for name, part, past in [("valid", valid, train), ("test", test, valid)]:
        print(f"{name}: {part['week'].min().date()} -> {part['week'].max().date()}, "
              f"{part['week'].nunique()} weeks, baseline {baseline_share(part):.4f}, "
              f"fixed zones {fixed_share(part, past):.4f}, "
              f"12 weeks + last year {top_share(part, seasonal_score(part)):.4f}, "
              f"best possible {top_share(part, part['fishing_hours']):.4f}")
        print("  rolling means:", ", ".join(f"{w} weeks {rolling_share(part, w):.4f}" for w in WINDOWS))

    set_tracking()
    version = registered_state(mlflow.MlflowClient())[0].get("champion")
    if version:
        champion = mlflow.xgboost.load_model(f"models:/{MODEL_NAME}/{version}").predict(test[FEATURES])
        print(f"champion v{version} on test: {top_share(test, champion):.4f}")
        for name, score in baseline_scores(test, valid, window).items():
            gain = gain_over(test, champion, score)
            print(f"  against {name}: {gain['gain']:+.4f} [{gain['low']:+.4f}, {gain['high']:+.4f}], "
                  f"{gain['weeks_won']} weeks won")
