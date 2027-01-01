SELECT week, zone_lat, zone_lon
FROM {{ ref('mart_weekly_zone') }}
GROUP BY 1, 2, 3
HAVING COUNT(*) > 1
