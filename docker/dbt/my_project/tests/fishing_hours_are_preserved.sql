WITH raw AS (
    SELECT SUM(hours) AS hours FROM {{ source('dev', 'raw_fishing') }} WHERE hours <> 'NaN'::float
),
stg AS (
    SELECT SUM(hours) AS hours FROM {{ ref('stg_fishing') }}
)
SELECT raw.hours, stg.hours AS stg_hours
FROM raw, stg
WHERE ABS(raw.hours - stg.hours) > 0.01
