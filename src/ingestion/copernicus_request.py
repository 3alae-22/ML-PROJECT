from dotenv import load_dotenv

# copernicusmarine reads its credentials at import time
load_dotenv()

import copernicusmarine  # noqa: E402
import pandas as pd  # noqa: E402

from src.ingestion.area import BOUNDS  # noqa: E402

DATASET = "cmems_mod_glo_phy_my_0.083deg_P1D-m"
REQUEST = {
    "dataset_id": DATASET,
    "variables": ["thetao", "so", "uo", "vo"],
    "minimum_depth": 0,
    "maximum_depth": 1,
    **BOUNDS,
}


def last_available_date():
    return pd.Timestamp(copernicusmarine.open_dataset(**REQUEST).time.values[-1]).date()


def download_copernicus(date_start, date_end, folder):
    """Save the rectangle around the area to a NetCDF file and return its path."""
    return copernicusmarine.subset(
        **REQUEST,
        start_datetime=str(date_start),
        end_datetime=str(date_end),
        output_directory=folder,
        output_filename="copernicus.nc",
        overwrite=True,
        disable_progress_bar=True,
    ).file_path
