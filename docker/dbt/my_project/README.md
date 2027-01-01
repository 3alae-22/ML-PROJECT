# Projet dbt

- `staging/` : `stg_fishing` (somme des heures) et `stg_copernicus` (moyennes), par jour et cellule de 0,25°.
- `marts/` : `mart_weekly_zone`, une ligne par semaine et zone de 0,5°.
- `tests/` : total des heures conservé, et une seule ligne par semaine et zone.

Commandes à lancer depuis la racine du dépôt :

```powershell
docker compose -f docker/docker-compose.yaml run --rm dbt run
docker compose -f docker/docker-compose.yaml run --rm dbt test
```
