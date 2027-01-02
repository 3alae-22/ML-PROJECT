from dotenv import load_dotenv

# copernicusmarine reads its credentials at import time
load_dotenv()

import copernicusmarine  # noqa: E402

from src.ingestion.area import BOUNDS  # noqa: E402

DATASET = "cmems_mod_glo_phy_my_0.083deg_P1D-m"


def open_copernicus(date_start=None, date_end=None):
    return copernicusmarine.open_dataset(
        dataset_id=DATASET,
        variables=["thetao", "so", "uo", "vo"],
        minimum_depth=0,
        maximum_depth=1,
        start_datetime=date_start,
        end_datetime=date_end,
        **BOUNDS,
    )
