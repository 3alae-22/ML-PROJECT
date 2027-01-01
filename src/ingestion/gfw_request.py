import os
import time

import requests
from dotenv import load_dotenv

load_dotenv()

URL = "https://gateway.api.globalfishingwatch.org/v3/4wings/report"
DATASET = "public-global-fishing-effort"
POLYGON = [[-15.0, 29.25], [-15.0, 36.0], [-9.25, 36.0], [-9.25, 29.25], [-15.0, 29.25]]


def fetch_gfw(date_start, date_end, retries=4):
    params = {
        "spatial-resolution": "HIGH",
        "temporal-resolution": "DAILY",
        "group-by": "GEARTYPE",
        "datasets[0]": f"{DATASET}:latest",
        "date-range": f"{date_start},{date_end}",
        "format": "JSON",
    }
    body = {"geojson": {"type": "Polygon", "coordinates": [POLYGON]}}
    headers = {"Authorization": f"Bearer {os.environ['API_KEY']}"}
    for attempt in range(retries):
        try:
            response = requests.post(URL, params=params, json=body, headers=headers, timeout=300)
            if response.status_code not in (429, 502, 503, 504, 524):
                break
        except requests.ConnectionError:
            if attempt == retries - 1:
                raise
        time.sleep(15 * (attempt + 1))
    response.raise_for_status()
    records = []
    for entry in response.json()["entries"]:
        for name, values in entry.items():
            if name.startswith(DATASET):
                records.extend(values or [])
    return records
