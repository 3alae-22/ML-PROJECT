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

4. Activer les deux pipelines. Chacun démarre aussitôt ; attendre la fin du premier (environ 5 minutes) avant d’activer le second :

```powershell
docker exec airflow airflow dags unpause data_pipeline
docker exec airflow airflow dags unpause training_pipeline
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
- `training_pipeline` (chaque semaine) : entraîne un XGBoost, ne le promeut que s'il bat le champion (ou la meilleure baseline s'il n'y a pas de champion), puis met à jour la prédiction.

L'ingestion accepte `--start` et `--end` pour tester sur quelques jours :

```powershell
uv run python -m src.ingestion.ingest_fishing_data --start 2025-12-01 --end 2025-12-07
```

## Résultats

Part des heures de pêche réelles captée par les 10 zones prédites, deux semaines après la dernière semaine de données complète. Exécution du 1er janvier 2027, modèle `fishing_weekly_zones_h2` version 1.

| Période | Modèle | Dernière semaine connue | Zones fixes | Top 10 parfait |
| --- | --- | --- | --- | --- |
| Validation (30/12/2024 au 28/12/2025) | 63,8 % | 56,1 % | 57,4 % | 85,6 % |
| Test (29/12/2025 au 27/12/2026) | 63,8 % | 55,7 % | 58,1 % | 88,5 % |

Deux baselines sans modèle :

- **Dernière semaine connue** : le top 10 de la dernière semaine connue au moment de prédire, donc deux semaines avant la semaine visée.
- **Zones fixes** : toujours les 10 mêmes zones, celles qui ont eu le plus d'heures pendant les 52 semaines précédant la période.

Gain du modèle sur le test, avec un intervalle à 95 % par bootstrap sur les semaines :

- 5,7 points sur les zones fixes, la baseline la plus forte (2,4 à 8,9). Il fait mieux 42 semaines sur 52.
- 8,1 points sur la dernière semaine connue (4,5 à 11,9). Il fait mieux 38 semaines sur 52.

À titre de repère, le top 10 de la semaine juste avant la semaine visée ferait 64,8 %, un peu mieux que le modèle. Cette semaine n'est pas encore publiée quand on prédit : elle ne peut pas servir en pratique.

Une première version prédisait une semaine après les données : 67,7 % contre 64,8 % sur le test. Elle a été remplacée car elle visait une semaine déjà commencée. Le test a donc été consulté pour deux versions, sans servir à aucun réglage.

## Tests

```powershell
uv run pytest
docker compose -f docker/docker-compose.yaml run --rm dbt test
```

## Notebooks

- `01_donnees.ipynb` : couverture, agrégations, choix de la taille des zones.
- `02_exploration.ipynb` : volume, saison, concentration, intérêt du passé récent.
- `03_modele.ipynb` : modèle face à la baseline, apport de chaque groupe de features.

Ils sont enregistrés avec leurs résultats. Pour les relancer, démarrer les services puis ouvrir les fichiers avec l'environnement `.venv` créé par `uv sync`.

## Limites

- Les prédictions changent peu : sur le test, 8,7 zones sur 10 sont les mêmes d'une semaine à l'autre, contre 5,5 en réalité. Le modèle ne trouve que 36 % des zones qui entrent dans le vrai top 10.
- Le score de validation est le meilleur de 72 réglages, il est donc un peu optimiste. Changer seulement la graine aléatoire le fait varier d'environ 1,5 point.
- Les données de pêche arrivent avec 5 jours de retard. La carte montre la semaine suivante du vendredi au dimanche, et la semaine en cours du lundi au jeudi.
- Les heures prévues servent à classer les zones. Le modèle apprend sur `log(1 + heures)` et sous-estime les volumes.
- Le même test sert à comparer le champion à ses successeurs à chaque entraînement. À la longue, ce score devient optimiste.
- Copernicus est publié avec environ 5 semaines de retard. Le modèle n'utilise donc que des valeurs vieilles de 7 semaines.
- Les heures de pêche viennent des navires visibles par Global Fishing Watch. Les bateaux sans AIS n'apparaissent pas.
