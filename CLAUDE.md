Prévision des zones de pêche, côte atlantique marocaine
Objectif

Répondre à : « Quelles sont les 10 zones où la pêche va se concentrer la semaine prochaine ? »

Une ligne = une zone de 0,5° x 0,5° et une semaine.
Un seul modèle, à la place des 14 actuels (7 horizons x 2 étages).
Aucune nouvelle source de données : tout est déjà dans Postgres.
Stack

Python 3.12 (uv), PostgreSQL 14, dbt, Airflow 3.2, MLflow 3.10, XGBoost, Docker Compose.

Organisation
src/ingestion/ : appels API (GFW, Copernicus Marine, Open-Meteo) et chargement dans dev.raw_*
docker/dbt/my_project/models/sources/ : staging -> intermediate -> marts
src/cleaning/, src/build_features/, src/training/ : étapes Python
dags/ : data_pipeline.py et training_pipeline.py
notebooks/ : historique. Ne pas lire en entier (fichiers de plusieurs Mo) ni modifier.

Flux : raw_* -> stg_* -> int_grid_spine -> int_features -> mrt_table -> table_clean -> table_features

Méthode de travail : autonome

Réalise tout le plan, dans l'ordre, sans attendre d'accord entre les étapes.

Travaille sur la branche weekly-zones. Un commit par étape, seulement si sa vérification passe. Jamais de push.
Après chaque étape : exécute le code, vérifie le résultat, coche la case du plan.
En cas d'échec : cherche la cause et corrige. Après 3 tentatives sur le même problème, note-le et passe à ce qui n'en dépend pas.
Solution la plus simple possible. Nouvelles dépendances autorisées : streamlit, pytest, et ce qui est nécessaire pour réparer le DAG.
Commentaires de code en anglais. README et JOURNAL.md en français.
Tiens JOURNAL.md : pour chaque étape, le problème, le choix, l'alternative écartée, la preuve que ça marche.

Arrête-toi et demande seulement si :

il manque une clé API, un accès ou des données ;
une action supprimerait des données raw_* ou un volume Docker ;
il faudrait retélécharger tout l'historique.

Honnêteté :

N'invente aucun chiffre. Tout résultat du README vient d'une exécution réelle.
Si le modèle ne bat pas la baseline, écris-le. Ne modifie ni le test ni la métrique pour l'améliorer.
Ne marque jamais comme terminé ce qui n'a pas été exécuté.
Règles ML
Découpage temporel uniquement, jamais aléatoire.
Seuils et hyperparamètres réglés sur la validation. Le test sert une seule fois, à la fin.
Toute feature de la semaine S n'utilise que des données connues avant S.
Toujours comparer à la baseline : le top 10 de la semaine précédente.
Métrique principale : part des heures de pêche réelles captée par le top 10 prédit.
Problèmes connus
[x] stg_fishing.sql : DISTINCT ON garde un seul point par cellule et perd les autres heures. Il faut agréger avec SUM(hours). is_fishing n'est pas touché.
[ ] stg_copernicus.sql : même problème, il faut AVG.
[ ] stg_* sont incrémentaux : lancer dbt run --full-refresh après correction.
[ ] data_pipeline.py : l'étape de cleaning est absente et l'import de build_features est cassé.
[ ] cleaning.py et build_features.py utilisent localhost:5000, inaccessible depuis un conteneur (db:5432).
[ ] L'image Airflow n'a ni copernicusmarine, ni python-dotenv, ni le CLI Docker.
[ ] TwoStageModel.predict plante : .values avec geartype en texte.
[ ] Le champion MLflow est toujours la dernière version, sans comparaison.
[ ] Seuils réglés sur le jeu de test dans 04_training_exp2.ipynb.
Plan
[x] 0. État des lieux : conteneurs lancés, tables raw_* présentes, nombre de lignes et dates couvertes
[ ] 1. Corriger les agrégations dans staging, comparer le total des heures à celui de raw_fishing
[ ] 2. Mesurer la part de zones-semaines actives à 0,5°. Sous 0,10 environ, agrandir les zones. Puis créer mart_weekly_zone
[ ] 3. Mesurer la baseline sur validation et test
[ ] 4. Entraîner un seul XGBoost, le suivre dans MLflow, le comparer à la baseline
[ ] 5. Réparer les DAGs, promouvoir seulement si le modèle bat le champion
[ ] 6. Application Streamlit : carte et top 10 des zones
[ ] 7. Tests pytest et tests dbt, README, suppression du code devenu inutile
Projet terminé quand
[ ] docker compose up -d démarre tous les services sans erreur
[ ] dbt run et dbt test passent
[ ] data_pipeline et training_pipeline finissent en succès dans Airflow
[ ] Le modèle est dans MLflow, se recharge et prédit
[ ] Streamlit affiche la carte des 10 zones
[ ] pytest passe, dont un test anti-fuite temporelle
[ ] Le README permet de tout relancer et compare modèle et baseline
Sécurité
Ne jamais lire ni afficher les fichiers .env.
Ne jamais supprimer ni modifier les tables raw_*. Les tables dérivées (stg_*, int_*, mrt_*, mart_*, table_*) peuvent être reconstruites.
Ne jamais lancer docker compose down -v ni supprimer docker/postgres/data.
Ne rien modifier hors de ce dossier.