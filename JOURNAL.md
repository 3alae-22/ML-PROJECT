# Journal

## Étape 0 : état des lieux

- **Problème** : le clone ne contient pas `docker/postgres/data`. La base du projet démarre vide : aucune table `raw_*`.
- **Constat** : le `postgres_container` déjà présent sur la machine appartient à un autre projet. Il n'a pas été touché.
- **Choix** : renommer le conteneur de ce projet en `fishing_postgres`, et créer `mlflow_db` avec un script d'initialisation (rien ne la créait).
- **Alternative écartée** : supprimer l'ancien conteneur pour libérer le nom.
- **Preuve** : `information_schema.tables` renvoie 0 table dans le schéma `dev` au premier démarrage.

## Étape 1 : agrégations dans staging

- **Problème** : `DISTINCT ON` gardait un seul point par cellule de 0,25°.
- **Choix** : `SUM(hours)` pour la pêche, `AVG` pour Copernicus. Les deux modèles passent en `table` : ils relisaient déjà toute la source, l'incrémental n'apportait que le risque de garder d'anciennes valeurs.
- **Alternative écartée** : garder l'incrémental et penser à `--full-refresh`.
- **Preuve** (pêche, 1er au 7 décembre 2025) : brut 691,51 h, `stg_fishing` 691,51 h, ancienne version 170,85 h.
- **Limite** : `mrt_table` ne garde que 669,18 h, car la grille vient des cellules météo et exclut des cellules côtières. La table hebdomadaire devra partir de `stg_fishing`.

Copernicus vérifié sur les mêmes 7 jours : `stg_copernicus.sst` est égal à la moyenne des points bruts valides.

## Ingestion incrémentale

- **Problème** : chaque lancement redemandait tout l'historique. Trois scripts et le DAG dupliquaient le même code.
- **Choix** : `missing_ranges` compare le calendrier aux dates déjà en base et ne demande que les trous. Une plage = une transaction, donc une date est complète ou absente.
- **Alternative écartée** : repartir de `MAX(date)`, qui ne comble pas un trou au milieu.
- **Preuve** : 1er au 4 décembre 2025, puis les mêmes dates (0 plage demandée), puis jusqu'au 7 (seuls les 5, 6 et 7 sont demandés), pour les trois sources.
- **Pièges rencontrés** : `copernicusmarine` lit ses identifiants à l'import, le `.env` doit être chargé avant. L'API GFW est appelée avec une fin décalée d'un jour, puis filtrée sur les dates voulues.
- **Limite** : Open-Meteo gratuit est plafonné à 10 000 appels par jour. L'historique météo complet dépasse probablement ce quota.
