SELECT week, zone_lat, zone_lon
FROM {{ ref('mart_weekly_zone') }}
WHERE ABS(seiner_hours + trawler_hours + other_hours - fishing_hours) > 0.001
