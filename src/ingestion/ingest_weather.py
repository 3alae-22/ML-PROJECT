import numpy as np

from src.ingestion.common import ingest, run_cli
from src.ingestion.open_meteo_request import MARINE_URL, MARINE_VARS, WIND_URL, WIND_VARS, fetch_daily

DDL = """
CREATE TABLE IF NOT EXISTS dev.raw_marine_weather(
    date DATE, lat FLOAT, lon FLOAT,
    wave_height_max FLOAT, wave_period_max FLOAT,
    swell_height_max FLOAT, wind_speed_max FLOAT,
    wind_dir FLOAT,
    PRIMARY KEY (date, lat, lon)
)"""
COLUMNS = ["date", "lat", "lon", "wave_height_max", "wave_period_max",
           "swell_height_max", "wind_speed_max", "wind_dir"]
BATCH = 100
GRID_POINTS = [
    (round(float(lat), 2), round(float(lon), 2))
    for lat in np.arange(29.25, 36.25, 0.25)
    for lon in np.arange(-15.0, -9.25, 0.25)
]


def fetch_rows(first, last):
    rows = []
    for i in range(0, len(GRID_POINTS), BATCH):
        batch = GRID_POINTS[i:i + BATCH]
        marine = fetch_daily(MARINE_URL, MARINE_VARS, batch, first, last)
        # land cells have no waves
        ocean = [(c, m) for c, m in zip(batch, marine) if any(v is not None for v in m["wave_height_max"])]
        if not ocean:
            continue
        wind = fetch_daily(WIND_URL, WIND_VARS, [c for c, _ in ocean], first, last)
        for ((lat, lon), m), w in zip(ocean, wind):
            rows.extend(
                (day, lat, lon, *values)
                for day, *values in zip(m["time"], *(m[v] for v in MARINE_VARS), *(w[v] for v in WIND_VARS))
            )
    return rows


def main(start=None, end=None):
    return ingest("raw_marine_weather", DDL, COLUMNS, fetch_rows, start, end, max_days=14)


if __name__ == "__main__":
    run_cli(main)
