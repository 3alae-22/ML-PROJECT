import mlflow
import numpy as np
import pandas as pd
from mlflow.exceptions import MlflowException

from src.build_features.build_features import FEATURES, LAST_KNOWN
from src.db import get_engine
from src.training.train_and_register import MODEL_NAME, set_tracking


def predict():
    """Rank every zone for the latest predictable week and save it to dev.predictions."""
    set_tracking()
    engine = get_engine()
    df = pd.read_sql_table("table_features", engine, schema="dev")
    df = df[df["week"] == df["week"].max()]
    try:
        version = mlflow.MlflowClient().get_model_version_by_alias(MODEL_NAME, "champion").version
    except MlflowException:
        print("No champion model yet, nothing to predict")
        return None
    model = mlflow.xgboost.load_model(f"models:/{MODEL_NAME}/{version}")
    out = df[["week", "zone_lat", "zone_lon", LAST_KNOWN, "pelagic_closed_share"]]
    out = out.rename(columns={LAST_KNOWN: "last_known_hours"})
    out["predicted_hours"] = np.expm1(model.predict(df[FEATURES])).clip(min=0)
    out = out.sort_values("predicted_hours", ascending=False).reset_index(drop=True)
    out["rank"] = out.index + 1
    out["model_version"] = version
    out.to_sql("predictions", engine, schema="dev", if_exists="replace", index=False)
    print(out.head(10).to_string(index=False))
    return version


if __name__ == "__main__":
    predict()
