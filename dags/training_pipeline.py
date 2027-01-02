from datetime import datetime, timedelta

from airflow.sdk import dag, task


@dag(
    # Sunday 03:00 UTC, after the data_pipeline run of midnight
    schedule="0 3 * * 0",
    start_date=datetime(2024, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 1, "retry_delay": timedelta(minutes=10)},
    tags=["fishing", "training"],
)
def training_pipeline():
    @task
    def train():
        from src.training.train_and_register import train_and_register

        return train_and_register()

    @task
    def promote(version):
        from src.training.promote import promote

        return promote(version)

    @task
    def predict():
        from src.training.predict import predict

        return predict()

    promote(train()) >> predict()


training_pipeline()
