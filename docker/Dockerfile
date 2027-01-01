FROM apache/airflow:3.2.2

# separate venv: dbt and Airflow pin conflicting versions
RUN python -m venv /home/airflow/dbt && \
    /home/airflow/dbt/bin/pip install --no-cache-dir dbt-core==1.9.* dbt-postgres==1.9.*

RUN pip install --no-cache-dir mlflow==3.10.0 scikit-learn pandas psycopg2-binary

RUN pip install --no-cache-dir xgboost-cpu python-dotenv copernicusmarine
