{{ config(materialized='table') }}

-- geartype: the one with the most hours in the cell
SELECT
    date,
    lat_grid,
    lon_grid,
    SUM(hours) AS hours,
    (ARRAY_AGG(NULLIF(geartype, '') ORDER BY hours DESC))[1] AS geartype,
    SUM(vessel_ids) AS vessel_ids
FROM {{ source('dev', 'raw_fishing') }}
WHERE hours <> 'NaN'::float
GROUP BY date, lat_grid, lon_grid
