# Fishing zone forecast, Moroccan Atlantic coast

Every week, this project predicts the 10 zones (0.5° x 0.5°) where fishing will concentrate next week.

It uses fishing hours from Global Fishing Watch and ocean data from Copernicus Marine. Airflow runs the pipelines, dbt prepares the data in PostgreSQL, XGBoost makes the forecast, MLflow stores the models and Streamlit shows the map.

## Getting started

You need Docker Desktop, [uv](https://docs.astral.sh/uv/), a Global Fishing Watch API key and a Copernicus Marine account.

1. Copy `src/ingestion/.env.example` to `src/ingestion/.env` and fill in the three values.

2. Load the data. The first run downloads everything since October 2021.

```powershell
docker compose -f docker/docker-compose.yaml up -d db
uv sync
uv run python -m src.ingestion.ingest_fishing_data
uv run python -m src.ingestion.ingest_copernicus
```

3. Start all the services.

```powershell
docker compose -f docker/docker-compose.yaml up -d
```

4. Turn on the first pipeline and wait for it to finish (about 5 minutes).

```powershell
docker exec airflow airflow dags unpause data_pipeline
```

5. Turn on the second pipeline.

```powershell
docker exec airflow airflow dags unpause training_pipeline
```

| Service | Address |
| - | - |
| Map | http://localhost:8501 |
| Airflow (admin / admin) | http://localhost:8080 |
| MLflow | http://localhost:5001 |
| PostgreSQL | localhost:5000 |

The passwords in the compose file are for local use only.

## How it works

`data_pipeline` runs every day. It downloads the missing dates, runs dbt and its tests, builds the features and updates the forecast.

`training_pipeline` runs every week. It trains a new model and keeps it only if it beats the current one. The first model must beat the best baseline.

## Results

The score is the share of real fishing hours that falls inside the 10 predicted zones. The predicted week comes two weeks after the last complete week of data.

| Period | Model | Last known week | Fixed zones | Perfect top 10 |
| - | - | - | - | - |
| Validation (2025) | 63.8% | 56.1% | 57.4% | 85.6% |
| Test (2026) | 63.8% | 55.7% | 58.1% | 88.5% |

The first baseline repeats the top 10 of the last known week. The second one always picks the same 10 zones, the best ones of the previous 52 weeks.

On the test, the model gains 5.7 points over the best baseline (95% interval: 2.4 to 8.9) and does better in 42 weeks out of 52.

These numbers come from the run of January 1, 2027.

## Limits

1. The forecast changes little from one week to the next. The model finds only 36% of the zones that newly enter the real top 10.
2. The validation score is slightly optimistic, because it is the best of 72 settings. The test was also checked for two versions of the project.
3. Fishing data arrives 5 days late and ocean data about 5 weeks late. The map shows the next week from Friday to Sunday, and the current week from Monday to Thursday.
4. Predicted hours are only meant to rank the zones. They underestimate the real volumes.
5. Boats without AIS do not appear in the data.

## Tests

```powershell
uv run pytest
```

## Notebooks

| File | Content |
| - | - |
| `01_data.ipynb` | Data coverage and zone size |
| `02_exploration.ipynb` | Seasons, concentration and value of recent weeks |
| `03_model.ipynb` | Model against the baseline, and value of each feature group |
