{{ config(materialized='table') }}

-- hours by gear group, "other" includes unknown gears
SELECT
    date,
    lat_grid,
    lon_grid,
    SUM(hours) AS hours,
    SUM(CASE WHEN geartype LIKE '%seine%' THEN hours ELSE 0 END) AS seiner_hours,
    SUM(CASE WHEN geartype = 'trawlers' THEN hours ELSE 0 END) AS trawler_hours,
    SUM(CASE WHEN geartype LIKE '%seine%' OR geartype = 'trawlers' THEN 0 ELSE hours END) AS other_hours,
    SUM(vessel_ids) AS vessel_ids
FROM {{ source('dev', 'raw_fishing') }}
WHERE hours <> 'NaN'::float
GROUP BY date, lat_grid, lon_grid
