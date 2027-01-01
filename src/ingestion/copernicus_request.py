from dotenv import load_dotenv

# copernicusmarine reads its credentials at import time
load_dotenv()

import copernicusmarine  # noqa: E402

DATASET = "cmems_mod_glo_phy_my_0.083deg_P1D-m"
ZONE = {
    "minimum_longitude": -15.0,
    "maximum_longitude": -9.0,
    "minimum_latitude": 29.25,
    "maximum_latitude": 36.0,
}


def open_copernicus(date_start=None, date_end=None):
    return copernicusmarine.open_dataset(
        dataset_id=DATASET,
        variables=["thetao", "so", "uo", "vo"],
        minimum_depth=0,
        maximum_depth=1,
        start_datetime=date_start,
        end_datetime=date_end,
        **ZONE,
    )
