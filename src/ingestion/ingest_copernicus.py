import pandas as pd

from src.ingestion.area import in_study_cell
from src.ingestion.common import ingest, run_cli, snap
from src.ingestion.copernicus_request import open_copernicus

DDL = """
CREATE TABLE IF NOT EXISTS dev.raw_copernicus(
    date DATE, lat FLOAT, lon FLOAT,
    lat_grid FLOAT, lon_grid FLOAT,
    sst FLOAT, salinity FLOAT,
    current_u FLOAT, current_v FLOAT,
    PRIMARY KEY (date, lat, lon)
)"""
COLUMNS = ["date", "lat", "lon", "lat_grid", "lon_grid", "sst", "salinity", "current_u", "current_v"]


def to_rows(ds):
    df = ds.isel(depth=0).to_dataframe().reset_index()
    out = pd.DataFrame({
        "date": df["time"].dt.date,
        "lat": df["latitude"].astype(float).round(4),
        "lon": df["longitude"].astype(float).round(4),
        "lat_grid": df["latitude"].astype(float).map(snap),
        "lon_grid": df["longitude"].astype(float).map(snap),
    })
    for source, target in [("thetao", "sst"), ("so", "salinity"), ("uo", "current_u"), ("vo", "current_v")]:
        out[target] = df[source].astype(float)
    # drop land (NaN) and points outside the area
    out = out[out["sst"].notna() & in_study_cell(out["lon"], out["lat"], out["lon_grid"], out["lat_grid"])]
    return list(out[COLUMNS].itertuples(index=False, name=None))


def main(start=None, end=None):
    available = pd.Timestamp(open_copernicus().time.values[-1]).date()
    end = min(end, available) if end else available

    # the source stores years in one chunk: read the whole gap once, insert by month
    loaded = None

    def fetch_rows(first, last):
        nonlocal loaded
        if loaded is None:
            loaded = open_copernicus(str(first), str(end)).load()
        return to_rows(loaded.sel(time=slice(str(first), str(last))))

    return ingest("raw_copernicus", DDL, COLUMNS, fetch_rows, start, end)


if __name__ == "__main__":
    run_cli(main)
