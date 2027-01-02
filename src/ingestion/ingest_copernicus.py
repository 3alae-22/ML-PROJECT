from tempfile import TemporaryDirectory

import pandas as pd
import xarray as xr

from src.ingestion.area import in_study_cell
from src.ingestion.common import ingest, run_cli, snap
from src.ingestion.copernicus_request import download_copernicus, last_available_date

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
    available = last_available_date()
    end = min(end, available) if end else available

    with TemporaryDirectory() as folder:
        ds = None

        # the source stores years in one time chunk: download the gap once, then read it month by month
        def fetch_rows(first, last):
            nonlocal ds
            if ds is None:
                ds = xr.open_dataset(download_copernicus(first, end, folder))
            return to_rows(ds.sel(time=slice(str(first), str(last))))

        try:
            return ingest("raw_copernicus", DDL, COLUMNS, fetch_rows, start, end)
        finally:
            if ds is not None:
                ds.close()


if __name__ == "__main__":
    run_cli(main)
