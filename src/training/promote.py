import mlflow
import pandas as pd
from mlflow.exceptions import MlflowException

from src.build_features.build_features import FEATURES
from src.db import get_engine
from src.training.evaluate import baseline_share, fixed_share, split_weeks, top_share
from src.training.train_and_register import MODEL_NAME, set_tracking


def should_promote(challenger, champion, baseline):
    """The challenger must beat the champion, or the best baseline when there is no champion."""
    return challenger > (baseline if champion is None else champion)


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

    try:
        current = client.get_model_version_by_alias(MODEL_NAME, "champion").version
    except MlflowException:
        current = None
    challenger = share(f"models:/{MODEL_NAME}/{version}")
    champion = share(f"models:/{MODEL_NAME}/{current}") if current else None
    baseline = max(baseline_share(test), fixed_share(test, valid))
    promoted = should_promote(challenger, champion, baseline)
    if promoted:
        client.set_registered_model_alias(MODEL_NAME, "champion", version)
    print(f"v{version}={challenger:.4f}, champion v{current}={champion}, baseline={baseline:.4f}, promoted={promoted}")
    return promoted


if __name__ == "__main__":
    promote()
