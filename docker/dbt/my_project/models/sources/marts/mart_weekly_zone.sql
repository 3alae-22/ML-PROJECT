{{ config(materialized='table') }}

-- zone_lat and zone_lon are the centers of 0.5 degree zones (2 x 2 cells of 0.25)
WITH fishing AS (
    SELECT
        DATE_TRUNC('week', date)::date AS week,
        FLOOR(lat_grid / 0.5) * 0.5 + 0.125 AS zone_lat,
        FLOOR(lon_grid / 0.5) * 0.5 + 0.125 AS zone_lon,
        SUM(hours) AS fishing_hours,
        SUM(seiner_hours) AS seiner_hours,
        SUM(trawler_hours) AS trawler_hours,
        SUM(other_hours) AS other_hours
    FROM {{ ref('stg_fishing') }}
    GROUP BY 1, 2, 3
),

ocean AS (
    SELECT
        DATE_TRUNC('week', date)::date AS week,
        FLOOR(lat_grid / 0.5) * 0.5 + 0.125 AS zone_lat,
        FLOOR(lon_grid / 0.5) * 0.5 + 0.125 AS zone_lon,
        AVG(sst) AS sst,
        AVG(salinity) AS salinity,
        AVG(current_u) AS current_u,
        AVG(current_v) AS current_v
    FROM {{ ref('stg_copernicus') }}
    WHERE sst IS NOT NULL
    GROUP BY 1, 2, 3
),

-- complete weeks only
bounds AS (
    SELECT MIN(date) AS first_day, MAX(date) AS last_day
    FROM {{ ref('stg_fishing') }}
),

weeks AS (
    SELECT w::date AS week
    FROM bounds, GENERATE_SERIES(DATE_TRUNC('week', first_day), last_day, INTERVAL '1 week') w
    WHERE w::date >= first_day AND w::date + 6 <= last_day
),

zones AS (
    SELECT zone_lat, zone_lon FROM fishing
    UNION
    SELECT zone_lat, zone_lon FROM ocean
)

SELECT
    w.week,
    z.zone_lat,
    z.zone_lon,
    COALESCE(f.fishing_hours, 0) AS fishing_hours,
    COALESCE(f.seiner_hours, 0) AS seiner_hours,
    COALESCE(f.trawler_hours, 0) AS trawler_hours,
    COALESCE(f.other_hours, 0) AS other_hours,
    o.sst,
    o.salinity,
    o.current_u,
    o.current_v
FROM weeks w
CROSS JOIN zones z
LEFT JOIN fishing f USING (week, zone_lat, zone_lon)
LEFT JOIN ocean o USING (week, zone_lat, zone_lon)
