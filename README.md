# Prévision des zones de pêche, côte atlantique marocaine

Chaque semaine, le projet répond à une question : quelles sont les 10 zones de 0,5° x 0,5° où la pêche va se concentrer la semaine prochaine ?

## Lancer le projet

Prérequis : Docker Desktop, [uv](https://docs.astral.sh/uv/), une clé API Global Fishing Watch et un compte Copernicus Marine.

1. Copier `src/ingestion/.env.example` vers `src/ingestion/.env` et remplir les trois valeurs.
2. Charger les données (la première fois, depuis octobre 2021) :

```powershell
docker compose -f docker/docker-compose.yaml up -d db
uv sync
uv run python -m src.ingestion.ingest_fishing_data
uv run python -m src.ingestion.ingest_copernicus
```

3. Démarrer tous les services :

```powershell
docker compose -f docker/docker-compose.yaml up -d
```

4. Lancer les deux pipelines, dans cet ordre, depuis Airflow ou en ligne de commande :

```powershell
docker exec airflow airflow dags unpause data_pipeline
docker exec airflow airflow dags trigger data_pipeline
docker exec airflow airflow dags unpause training_pipeline
docker exec airflow airflow dags trigger training_pipeline
```

| Service | Adresse |
| --- | --- |
| Carte du top 10 | http://localhost:8501 |
| Airflow (admin / admin) | http://localhost:8080 |
| MLflow | http://localhost:5001 |
| PostgreSQL | localhost:5000 |

Les mots de passe du fichier compose conviennent à un usage local uniquement.

## Flux

`raw_*` -> `stg_*` -> `mart_weekly_zone` -> `table_features` -> modèle -> `predictions` -> carte

- `data_pipeline` (chaque jour) : télécharge les dates absentes, lance dbt et ses tests, calcule les features et la prédiction.
- `training_pipeline` (chaque semaine) : entraîne un XGBoost, ne le promeut que s'il bat le champion, puis met à jour la prédiction.

L'ingestion accepte `--start` et `--end` pour tester sur quelques jours :

```powershell
uv run python -m src.ingestion.ingest_fishing_data --start 2025-12-01 --end 2025-12-07
```

## Résultats

Part des heures de pêche réelles captée par les 10 zones prédites. Exécution du 1er janvier 2027, modèle version 1.

| Période | Modèle | Baseline | Top 10 parfait |
| --- | --- | --- | --- |
| Validation (30/12/2024 au 28/12/2025) | 67,1 % | 61,7 % | 85,6 % |
| Test (29/12/2025 au 27/12/2026) | 67,7 % | 64,8 % | 88,5 % |

La baseline reprend le top 10 de la semaine précédente.

Sur le test, le modèle gagne 3,0 points (intervalle à 95 % par bootstrap sur les semaines : 0,1 à 5,8). Il fait mieux 33 semaines sur 52, moins bien 18 fois. Le gain est réel mais modeste, et sa borne basse est proche de zéro.

Sur la validation, les variables océan n'améliorent pas le score : 66,8 % avec, 66,9 % sans.

## Tests

```powershell
uv run pytest
docker compose -f docker/docker-compose.yaml run --rm dbt test
```

## Limites

- Les données de pêche arrivent avec 5 jours de retard. La semaine prédite est celle qui suit la dernière semaine complète : en pratique, souvent la semaine en cours.
- Les heures prévues servent à classer les zones. Le modèle apprend sur `log(1 + heures)` et sous-estime les volumes.
- Le même test sert à comparer le champion à ses successeurs à chaque entraînement. À la longue, ce score devient optimiste.
- Copernicus est publié avec environ 5 semaines de retard. Le modèle n'utilise donc que des valeurs vieilles de 6 semaines.
- La météo n'entre pas dans le modèle. Le script `src/ingestion/ingest_weather.py` fonctionne, mais l'historique n'a pas été téléchargé.
- Les heures de pêche viennent des navires visibles par Global Fishing Watch. Les bateaux sans AIS n'apparaissent pas.
