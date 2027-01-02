# dbt project

| Folder | Content |
| - | - |
| `staging` | `stg_fishing` (sum of hours) and `stg_copernicus` (averages), per day and 0.25° cell |
| `marts` | `mart_weekly_zone`, one row per week and 0.5° zone |
| `tests` | Total hours are preserved, and there is one row per week and zone |

Run from the root of the repository:

```powershell
docker compose -f docker/docker-compose.yaml run --rm dbt run
docker compose -f docker/docker-compose.yaml run --rm dbt test
```
