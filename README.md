# Fishing zone forecast, Moroccan Atlantic coast

Every week, this project predicts the 10 zones (0.5° x 0.5°) where fishing will concentrate next week.

The forecast covers the whole Moroccan Atlantic coast, from Cap Blanc (20.75°N) to Tangier (35.8°N). The area is one polygon, defined in `src/ingestion/area.py` and used by both data sources.

The project uses fishing hours from Global Fishing Watch and ocean data from Copernicus Marine. Airflow runs the pipelines, dbt prepares the data in PostgreSQL, XGBoost makes the forecast, MLflow stores the models and Streamlit shows the map.

## Getting started

You need Docker Desktop, [uv](https://docs.astral.sh/uv/), a Global Fishing Watch API key and a Copernicus Marine account.

1. Copy `src/ingestion/.env.example` to `src/ingestion/.env` and fill in the three values.

2. Load the data. The first run downloads everything since October 2021. Here it took 7 minutes for fishing and 17 minutes for the ocean, with a peak of 2.6 GB of memory. Plan about 5 GB of free disk space.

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

`training_pipeline` runs every Sunday at 03:00 UTC, after `data_pipeline`. It trains a new model and decides what makes the forecast:

1. The new model, the current champion and the baselines are all scored again on the last 52 known weeks.
2. The new model becomes the champion if it strictly beats both the champion and the best baseline.
3. If neither model strictly beats the best baseline, the forecast uses a baseline. The one used is the best on the validation weeks. The same happens when there is no model yet.

MLflow keeps two aliases:

| Alias | Trained on | Used for |
| - | - | - |
| `champion` | Every week before the test | Scores and comparisons |
| `serving` | Every known week, with the settings of the champion | The forecast |

`serving` is trained again after each run, even when the champion stays. It has seen the test weeks, so it is never scored on them.

The `method` column of `dev.predictions` tells what made the forecast, and the map shows it.

## Results

The score is the share of real fishing hours that falls inside the 10 predicted zones. The predicted week comes two weeks after the last complete week of data.

| Period | Model | Last known week | Rolling mean | Fixed zones | 12 weeks + last year | Perfect top 10 |
| - | - | - | - | - | - | - |
| Validation (2025) | 55.4% | 49.4% | 51.1% | 52.0% | 54.4% | 70.7% |
| Test (2026) | 51.1% | 46.3% | 46.9% | 48.7% | 50.1% | 68.0% |

There are four baselines. The first repeats the top 10 of the last known week. The second uses the mean hours of the last 12 known weeks. This window was chosen on the validation, among 4, 12 and 52 weeks. The third always picks the same 10 zones, the best ones of the previous 52 weeks. The fourth adds the mean hours of the last 12 known weeks and the hours of the same week one year ago. It was the best of five simple rules tried on the validation, so its validation score is slightly optimistic.

| Model against (test) | Gain | 95% interval | Weeks won |
| - | - | - | - |
| Last known week | 4.8 points | 0.7 to 8.9 better | 31 of 52 |
| Rolling mean | 4.2 points | 1.0 to 7.4 better | 35 of 52 |
| Fixed zones | 2.5 points | 0.8 worse to 5.4 better | 33 of 52 |
| 12 weeks + last year | 1.1 points | 1.4 worse to 3.4 better | 29 of 52 |

The fourth baseline is the best one. The gain of the model over it, and over the fixed zones, is not proven.

With 5 different random seeds, the same settings score between 50.5% and 51.2% on the test.

| Region (test) | Share of real hours | Zones in the top 10 | Hours captured |
| - | - | - | - |
| South of 28°N | 39.4% | 4.0 | 43.0% |
| 28 to 32°N | 13.9% | 0.5 | 11.8% |
| North of 32°N | 46.7% | 5.5 | 69.7% |

An older version scored 63.8% on a smaller area. The two scores cannot be compared: the area, the number of zones and the total hours are different.

These numbers come from January 2, 2027 and model `fishing_weekly_zones_atlantic_h2` version 1, the champion. The served model is a retrained copy, so it has no test score of its own. To print the baselines and the four comparisons:

```powershell
uv run python -m src.training.evaluate
```

## Gears and closures

Three feature sets were compared on the validation weeks only, with 10 random seeds each.

| Features | Score | Gain over the base (95% interval) |
| - | - | - |
| Base | 54.7% | |
| Base and hours by gear | 55.0% | +0.3 points (0.5 worse to 1.3 better) |
| Base, gears and closures | 54.2% | 0.5 points worse (1.4 worse to 0.5 better) |

No gain is clear, so the model keeps the base features. To run the comparison again:

```powershell
uv run python -m src.training.compare
```

Small pelagic closures are listed in `docker/dbt/my_project/seeds/fishery_closures.csv`, with a source for each row. The map shows them next to each zone. A decision counts only if it was published before the day of the forecast.

## Limits

1. Purse seiners, the boats that catch most sardines, are almost absent from the data: 323 hours out of 1.4 million. Trawlers make up 92% of the hours. The forecast mostly describes trawling.
2. Small boats without AIS do not appear in the data.
3. The list of closures is incomplete and comes from press reports. A period without a row is unknown, not open. Sources disagree on the southern limit of decision PP-09/26 (Dakhla or Cap Blanc).
4. The forecast changes little from one week to the next: 8.1 zones out of 10 stay the same, against 6.1 in reality. The model finds 30% of the zones that newly enter the real top 10.
5. The model rarely picks zones between 28 and 32°N.
6. The validation score is slightly optimistic, because it is the best of 72 settings.
7. Fishing data arrives 5 days late and ocean data about 5 weeks late. The map shows the next week from Friday to Sunday, and the current week from Monday to Thursday.
8. The ranking score is only meant to order the zones. On the test, it adds up to 38% of the real hours.

## Reload the history

Ingestion only loads missing dates. After a change of area, the old dates must be loaded again.

1. Pause both pipelines.

```powershell
docker exec airflow airflow dags pause data_pipeline
docker exec airflow airflow dags pause training_pipeline
```

2. Back up the data and check that the file can be read.

```powershell
mkdir docker/postgres/backups
docker exec fishing_postgres pg_dump -U db_user -d db -n dev -Fc -f /tmp/dev.dump
docker exec fishing_postgres pg_restore -l /tmp/dev.dump
docker cp fishing_postgres:/tmp/dev.dump docker/postgres/backups/dev.dump
```

3. Rename `dev.raw_fishing` and `dev.raw_copernicus` in PostgreSQL. Do not delete them before the new data is checked.

4. Run the two ingestion commands of the first section. If they stop, run them again: they continue with the missing dates.

5. Change `MODEL_NAME` in `src/training/train_and_register.py`, then turn the pipelines on again, `data_pipeline` first.

## Tests

```powershell
uv run pytest
```

GitHub Actions runs them on every push and pull request.

## Notebooks

| File | Content |
| - | - |
| `01_data.ipynb` | Data coverage, hours by latitude and zone size |
| `02_exploration.ipynb` | Seasons, concentration and value of recent weeks |
| `03_model.ipynb` | Model against the baselines, by region, and value of each feature group |
