{{ config(materialized='table') }}

SELECT
    date,
    lat_grid,
    lon_grid,
    AVG(NULLIF(sst, 'NaN'::float)) AS sst,
    AVG(NULLIF(salinity, 'NaN'::float)) AS salinity,
    AVG(NULLIF(current_u, 'NaN'::float)) AS current_u,
    AVG(NULLIF(current_v, 'NaN'::float)) AS current_v
FROM {{ source('dev', 'raw_copernicus') }}
GROUP BY date, lat_grid, lon_grid
