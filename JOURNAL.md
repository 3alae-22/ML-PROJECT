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

## Étape 2 : table hebdomadaire

- **Problème** : trop de zones vides rendraient le modèle inutile. Seuil fixé à 0,10 de zones-semaines actives.
- **Mesure** : 0,112 à 0,5° (182 zones, 273 semaines, du 4 octobre 2021 au 27 décembre 2026). On garde 0,5°.
- **Choix** : `mart_weekly_zone` part de `stg_fishing` et ne garde que les semaines complètes. Les zones sont désignées par leur centre.
- **Alternative écartée** : partir de `int_grid_spine`, dont la grille météo exclut des cellules côtières pêchées.
- **Preuve** : 198 074,19 h dans la table, 198 074,19 h dans `raw_fishing` sur les mêmes semaines.

## Étape 3 : baseline

- **Choix** : validation et test d'un an chacun, pour couvrir toutes les saisons. Métrique : heures réelles dans le top 10 prédit, divisées par les heures totales de la période.
- **Mesure** (top 10 de la semaine précédente) : validation 0,6166, test 0,6477. Un top 10 parfait ferait 0,8563 et 0,8853.

## Données historiques

- **Choix** (validé par l'utilisateur) : télécharger la pêche et Copernicus depuis octobre 2021. La météo reste hors du modèle.
- **Piège rencontré** : Copernicus range ses données par blocs de 2081 jours. Une requête par mois relisait les mêmes blocs à chaque fois. On lit maintenant toute la période manquante une fois, puis on insère par mois.
- **Preuve** : 1881 jours et 11 259 666 lignes dans `raw_copernicus`.
- **Limite** : une trentaine de jours n'ont aucune pêche dans l'API. Ils restent absents de `raw_fishing` et sont redemandés à chaque exécution (16 petites requêtes).

## Étape 4 : modèle

- **Problème** : 14 modèles à maintenir, seuils réglés sur le test.
- **Choix** : un XGBoost qui prédit `log(1 + heures)` par zone. Le classement ne demande aucun seuil. 12 combinaisons testées sur la validation, réentraînement sur train + validation, puis mesure sur le test.
- **Fuite évitée** : Copernicus paraît avec environ 5 semaines de retard. Utiliser la semaine précédente aurait été impossible en conditions réelles, d'où un décalage de 6 semaines.
- **Alternative écartée** : garder les deux étages (classification puis régression).
- **Preuve** : test 0,6772 contre 0,6477 pour la baseline. Rechargé depuis MLflow, le modèle redonne 0,6772. Gain de 0,0295, intervalle à 95 % de 0,001 à 0,058.
- **Constat** : l'océan n'aide pas sur la validation (0,6683 avec, 0,6685 sans). Variables gardées car la source est intégrée, mais elles pourraient partir.

## Étape 5 : DAGs

- **Problème** : imports cassés, adresses `localhost`, paquets manquants, `docker exec` impossible depuis Airflow, champion toujours remplacé.
- **Choix** : les DAGs appellent le code de `src/`. dbt est installé dans l'image Airflow, dans son propre environnement. `promote` compare le nouveau modèle au champion sur les mêmes semaines, et à la baseline s'il n'y a pas de champion.
- **Alternative écartée** : monter le socket Docker dans Airflow, ce qui donnerait au conteneur le contrôle de la machine.
- **Simplification du compose** : un seul conteneur Airflow remplace les cinq précédents.
- **Problème rencontré** : une panne DNS a fait échouer `extract_gfw` une fois. L'appel réessaie maintenant sur une erreur de connexion.
- **Preuve** : `data_pipeline` et `training_pipeline` finissent en succès. Version 1 promue.

## Étape 6 : application

- **Choix** : Streamlit lit seulement `dev.predictions`, écrite par les pipelines. L'image n'a besoin ni de MLflow ni de XGBoost.
- **Preuve** : page ouverte dans un navigateur, 10 zones sur la carte et dans le tableau.

## Étape 7 : tests et nettoyage

- **Supprimé** : `cleaning.py`, `int_*`, `mrt_table`, `stg_openmeteo_weather`, `main.py`. Le nettoyage n'a plus d'objet : la moyenne ignore les valeurs manquantes et XGBoost accepte celles qui restent.
- **Preuve** : 7 tests pytest et 6 tests dbt passent. En remplaçant volontairement `shift(1)` par `shift(0)`, le test anti-fuite échoue comme prévu.

## Vérification finale (1er janvier 2027)

Après `docker compose down` puis `up -d` :

- les cinq services démarrent sans erreur en 46 s, `dbt_container` finit avec le code 0 ;
- `dbt run` : 3 modèles sur 3, `dbt test` : 6 sur 6, `pytest` : 7 sur 7 ;
- `data_pipeline` et `training_pipeline` finissent en succès une nouvelle fois ;
- le second modèle fait jeu égal (0,6772) et n'est pas promu : la version 1 reste championne ;
- Streamlit affiche les 10 zones.

## Prédire la semaine suivante

- **Problème** : avec 5 jours de retard sur la pêche, la semaine prédite avait déjà commencé.
- **Choix** : `HORIZON = 2`. Toutes les features, et la baseline, s'arrêtent deux semaines avant la semaine visée. Copernicus passe à 7 semaines de décalage. Le modèle est enregistré sous un nouveau nom, car ses scores ne se comparent pas à ceux de l'ancien.
- **Alternative écartée** : garder l'ancien modèle et l'appliquer une semaine plus loin. Il aurait reçu des données différentes de celles de son entraînement.
- **Preuve** : test 0,6379 contre 0,5570 pour la baseline, gain de 0,0809, intervalle à 95 % de 0,045 à 0,119. 7 tests passent, et le test anti-fuite échoue bien si l'on remet un décalage d'une semaine.
- **Limite** : la semaine juste avant la cible donnerait 0,6477, mais elle n'est pas disponible à temps.
- **Problème rencontré** : l'application lisait la nouvelle colonne avant que `predictions` soit réécrite (`KeyError`). Elle demande maintenant ses colonnes dans la requête SQL et affiche un message clair si elles manquent.

## Connexion à Airflow

- **Problème** : `airflow standalone` impose son propre gestionnaire de connexion. Le compte admin / admin était refusé (401).
- **Choix** : lancer les quatre composants Airflow dans le même conteneur. Si l'un s'arrête, le conteneur s'arrête aussi.
- **Alternative écartée** : garder `standalone` et chercher son mot de passe généré dans les journaux.
- **Preuve** : connexion admin / admin réussie, les deux DAGs sont visibles et `training_pipeline` finit en succès.

## Notebooks

- **Problème** : les quatre anciens notebooks lisaient des tables supprimées et décrivaient les 14 modèles.
- **Choix** : les remplacer par trois notebooks qui importent le code de `src/`, pour ne pas le dupliquer.
- **Alternative écartée** : garder les anciens à côté. Ils restent dans l'historique git.
- **Constat** : avec une seule graine, chaque groupe de features semblait utile. Avec 10 graines, seules les moyennes passées dépassent nettement le hasard.
- **Preuve** : les trois notebooks s'exécutent du début à la fin sans erreur.

## Retrait de la météo

- **Problème** : la météo n'était utilisée ni par dbt, ni par les features, ni par le modèle.
- **Choix** : supprimer son ingestion, sa source dbt, `raw_marine_weather` (7 jours d’essai, accord de l’utilisateur) et les anciennes tables dérivées qui en dépendaient (`stg_openmeteo_weather`, `int_grid_spine`, `int_features`, `mrt_table`).
- **Alternative écartée** : la garder pour plus tard. Seule une prévision météo de la semaine visée serait utile, et cette source ne la fournissait pas.
- **Preuve** : `dbt run`, `dbt test`, `pytest` et le chargement des DAGs passent après le retrait.
