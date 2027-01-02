from datetime import datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import dag, task

DBT = "/home/airflow/dbt/bin/dbt {} --project-dir /opt/dbt/my_project --target-path /tmp/dbt --log-path /tmp/dbt"


@dag(
    schedule="@daily",
    start_date=datetime(2024, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=5)},
    tags=["fishing", "data"],
)
def data_pipeline():
    @task
    def extract_gfw():
        from src.ingestion.ingest_fishing_data import main

        return main()

    @task
    def extract_copernicus():
        from src.ingestion.ingest_copernicus import main

        return main()

    dbt_seed = BashOperator(task_id="dbt_seed", bash_command=DBT.format("seed"))
    dbt_run = BashOperator(task_id="dbt_run", bash_command=DBT.format("run"))
    dbt_test = BashOperator(task_id="dbt_test", bash_command=DBT.format("test"))

    @task
    def build_features():
        from src.build_features.build_features import build_features

        build_features()

    @task
    def predict():
        from src.training.predict import predict

        return predict()

    [extract_gfw(), extract_copernicus()] >> dbt_seed >> dbt_run >> dbt_test >> build_features() >> predict()


data_pipeline()
