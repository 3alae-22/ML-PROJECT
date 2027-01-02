import os
from itertools import product

import mlflow
import numpy as np
import pandas as pd
from xgboost import XGBRegressor

from src.build_features.build_features import FEATURES, HORIZON
from src.db import get_engine
from src.training.evaluate import (
    baseline_share, best_window, by_region, fixed_share, rolling_share, split_weeks, top_share,
)

MODEL_NAME = f"fishing_weekly_zones_atlantic_h{HORIZON}"
EXPERIMENT = "weekly_zones"
TREES = [50, 100, 200, 300, 400, 600]
GRID = {
    "objective": ["reg:squarederror", "reg:tweedie"],
    "max_depth": [3, 5, 7],
    "min_child_weight": [1, 20],
}
FIXED = {"learning_rate": 0.03, "subsample": 0.8, "colsample_bytree": 0.8, "random_state": 42}


def set_tracking():
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5001"))


def registered_state(client):
    """Return (champion version or None, tags). Connection errors are raised, not read as "no champion"."""
    models = client.search_registered_models(filter_string=f"name='{MODEL_NAME}'")
    return (models[0].aliases.get("champion"), models[0].tags) if models else (None, {})


def fit(df, params, features=FEATURES):
    return XGBRegressor(**{**FIXED, **params}).fit(df[features], np.log1p(df["fishing_hours"]))


def tune(train, valid, features=FEATURES):
    """Return (validation share, params), choosing on validation only."""
    results = []
    for values in product(*GRID.values()):
        params = dict(zip(GRID, values))
        model = fit(train, {**params, "n_estimators": max(TREES)}, features)
        for trees in TREES:
            score = model.predict(valid[features], iteration_range=(0, trees))
            results.append((top_share(valid, score), {**params, "n_estimators": trees}))
    return max(results, key=lambda r: r[0])


def train_and_register():
    set_tracking()
    df = pd.read_sql_table("table_features", get_engine(), schema="dev")
    train, valid, test = split_weeks(df)
    valid_share, params = tune(train, valid)
    print(f"validation: model {valid_share:.4f}, baseline {baseline_share(valid):.4f}, {params}")

    # refit on train + validation, the test weeks stay unseen
    model = fit(pd.concat([train, valid]), params)
    score = model.predict(test[FEATURES])
    window = best_window(valid)
    metrics = {
        "valid_share": valid_share,
        "valid_baseline": baseline_share(valid),
        "valid_fixed": fixed_share(valid, train),
        "valid_rolling": rolling_share(valid, window),
        "test_share": top_share(test, score),
        "test_baseline": baseline_share(test),
        "test_fixed": fixed_share(test, valid),
        "test_rolling": rolling_share(test, window),
        "test_best_possible": top_share(test, test["fishing_hours"]),
    }
    print(metrics)
    print(by_region(test, score).round(3).to_string())

    mlflow.set_experiment(EXPERIMENT)
    with mlflow.start_run():
        mlflow.log_params({
            **FIXED, **params,
            "horizon_weeks": HORIZON,
            "rolling_window": window,
            "test_start": test["week"].min().date(),
            "test_end": test["week"].max().date(),
        })
        mlflow.log_metrics(metrics)
        info = mlflow.xgboost.log_model(
            model, name="model", registered_model_name=MODEL_NAME, input_example=test[FEATURES].head(3)
        )
    return str(info.registered_model_version)


if __name__ == "__main__":
    train_and_register()
