from datetime import timedelta

from src.ingestion.area import in_study_cell
from src.ingestion.common import ingest, run_cli, snap
from src.ingestion.gfw_request import fetch_gfw

DDL = """
CREATE TABLE IF NOT EXISTS dev.raw_fishing(
    date DATE, lat FLOAT, lon FLOAT,
    lat_grid FLOAT, lon_grid FLOAT,
    hours FLOAT, geartype VARCHAR(50), vessel_ids INT,
    PRIMARY KEY (date, lat, lon, geartype)
)"""
COLUMNS = ["date", "lat", "lon", "lat_grid", "lon_grid", "hours", "geartype", "vessel_ids"]


def fetch_rows(first, last):
    # the API excludes the end date
    records = fetch_gfw(first, last + timedelta(days=1))
    return [
        (e["date"], e["lat"], e["lon"], snap(e["lat"]), snap(e["lon"]),
         e["hours"], e["geartype"] or "", e["vesselIDs"])
        for e in records
        if str(first) <= e["date"] <= str(last)
        and in_study_cell(e["lon"], e["lat"], snap(e["lon"]), snap(e["lat"]))
    ]


def main(start=None, end=None):
    return ingest("raw_fishing", DDL, COLUMNS, fetch_rows, start, end, max_days=92)


if __name__ == "__main__":
    run_cli(main)
