import mlflow
import numpy as np
import pandas as pd

from src.build_features.build_features import FEATURES, KEYS, LAST_KNOWN
from src.db import get_engine
from src.training.evaluate import baseline_scores, best_baseline, best_window, split_weeks
from src.training.train_and_register import MODEL_NAME, registered_state, set_tracking


def baseline_forecast(df, week):
    """Return (name, hours) for week, with the best baseline of the validation weeks."""
    train, valid, _ = split_weeks(df)
    window = best_window(valid)
    _, name = best_baseline(valid, train, window)
    return name, baseline_scores(week, df[df["fishing_hours"].notna()], window)[name]


def predict():
    """Rank every zone for the latest predictable week and save it to dev.predictions."""
    set_tracking()
    engine = get_engine()
    df = pd.read_sql_table("table_features", engine, schema="dev")
    week = df[df["week"] == df["week"].max()]
    aliases, tags = registered_state(mlflow.MlflowClient())
    version = aliases.get("serving")
    if version and tags.get("forecast") == "model":
        model = mlflow.xgboost.load_model(f"models:/{MODEL_NAME}/{version}")
        method, hours = "model", np.expm1(model.predict(week[FEATURES])).clip(min=0)
    else:
        version = None
        method, hours = baseline_forecast(df, week)
    out = week[["week", *KEYS, LAST_KNOWN, "pelagic_closed_share"]].rename(columns={LAST_KNOWN: "last_known_hours"})
    out["predicted_hours"] = hours
    out = out.sort_values(["predicted_hours", *KEYS], ascending=[False, True, True]).reset_index(drop=True)
    out["rank"] = out.index + 1
    out["method"] = method
    out["model_version"] = version
    out.to_sql("predictions", engine, schema="dev", if_exists="replace", index=False)
    print(f"forecast by {method}, model version {version}")
    print(out.head(10).to_string(index=False))
    return method


if __name__ == "__main__":
    predict()
