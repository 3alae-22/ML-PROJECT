"""Compare feature sets on the validation weeks only. The test weeks are never read."""
import numpy as np
import pandas as pd

from src.build_features.build_features import BASE_FEATURES, CLOSURE_FEATURES, GEAR_FEATURES
from src.db import get_engine
from src.training.evaluate import baseline_share, fixed_share, split_weeks, top_share, top_zones
from src.training.train_and_register import fit, tune

SETS = {
    "A base": BASE_FEATURES,
    "B + gears": BASE_FEATURES + GEAR_FEATURES,
    "C + closures": BASE_FEATURES + GEAR_FEATURES + CLOSURE_FEATURES,
}
SEEDS = 10


def compare():
    df = pd.read_sql_table("table_features", get_engine(), schema="dev")
    train, valid, _ = split_weeks(df)
    total = valid.groupby("week")["fishing_hours"].sum()
    print(f"last known week {baseline_share(valid):.4f}, fixed zones {fixed_share(valid, train):.4f}, "
          f"best possible {top_share(valid, valid['fishing_hours']):.4f}")
    captured = {}
    for name, features in SETS.items():
        tuned, params = tune(train, valid, features)
        runs = []
        for seed in range(SEEDS):
            score = fit(train, {**params, "random_state": seed}, features).predict(valid[features])
            runs.append(top_zones(valid, score).groupby("week")["fishing_hours"].sum())
        shares = [r.sum() / total.sum() for r in runs]
        captured[name] = sum(runs) / SEEDS
        print(f"{name}: tuned {tuned:.4f}, {SEEDS} seeds {np.mean(shares):.4f} +/- {np.std(shares):.4f}, {params}",
              flush=True)

    # keep a richer set only if the 95% interval of its gain is above 0
    weeks = np.random.default_rng(0).integers(0, len(total), (5000, len(total)))
    for small, big in [("A base", "B + gears"), ("B + gears", "C + closures"), ("A base", "C + closures")]:
        gain = (captured[big] - captured[small]).to_numpy()[weeks].sum(axis=1) / total.to_numpy()[weeks].sum(axis=1)
        low, high = np.percentile(gain, [2.5, 97.5])
        print(f"{big} vs {small}: {gain.mean():+.4f} [{low:+.4f}, {high:+.4f}]")


if __name__ == "__main__":
    compare()
