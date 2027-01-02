import mlflow
import pandas as pd

from src.build_features.build_features import FEATURES
from src.db import get_engine
from src.training.evaluate import best_baseline, best_window, split_weeks, top_share
from src.training.train_and_register import MODEL_NAME, registered_state, set_tracking


def choose(challenger, champion, baseline):
    """What makes the forecast. A model must strictly beat the best baseline, a challenger also the champion."""
    if challenger > max(baseline, champion or 0):
        return "challenger"
    if champion is not None and champion > baseline:
        return "champion"
    return "baseline"


def promote(version=None):
    set_tracking()
    client = mlflow.MlflowClient()
    version = version or max(
        (v.version for v in client.search_model_versions(f"name='{MODEL_NAME}'")), key=int
    )
    df = pd.read_sql_table("table_features", get_engine(), schema="dev")
    _, valid, test = split_weeks(df)

    def share(uri):
        return top_share(test, mlflow.xgboost.load_model(uri).predict(test[FEATURES]))

    # every score is computed again on the current test weeks
    current, _ = registered_state(client)
    challenger = share(f"models:/{MODEL_NAME}/{version}")
    champion = share(f"models:/{MODEL_NAME}/{current}") if current else None
    baseline, name = best_baseline(test, valid, best_window(valid))
    choice = choose(challenger, champion, baseline)
    if choice == "challenger":
        client.set_registered_model_alias(MODEL_NAME, "champion", version)
    # read by predict()
    client.set_registered_model_tag(MODEL_NAME, "forecast", "baseline" if choice == "baseline" else "model")
    print(f"v{version}={challenger:.4f}, champion v{current}={champion}, {name}={baseline:.4f}, forecast by {choice}")
    return choice


if __name__ == "__main__":
    promote()
