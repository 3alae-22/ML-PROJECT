import time

import requests

MARINE_URL = "https://marine-api.open-meteo.com/v1/marine"
WIND_URL = "https://archive-api.open-meteo.com/v1/archive"
MARINE_VARS = ["wave_height_max", "wave_period_max", "swell_wave_height_max"]
WIND_VARS = ["wind_speed_10m_max", "wind_direction_10m_dominant"]


def fetch_daily(url, variables, cells, date_start, date_end, retries=4):
    """Return one daily dict per (lat, lon) cell, in the same order."""
    params = {
        "latitude": ",".join(str(lat) for lat, _ in cells),
        "longitude": ",".join(str(lon) for _, lon in cells),
        "daily": ",".join(variables),
        "start_date": date_start,
        "end_date": date_end,
        "timezone": "UTC",
    }
    for attempt in range(retries):
        response = requests.get(url, params=params, timeout=120)
        # only the per-minute limit is worth waiting for
        if response.status_code == 429 and "Minutely" in response.text:
            time.sleep(61)
        elif response.status_code >= 500:
            time.sleep(5 * (attempt + 1))
        else:
            break
    if not response.ok:
        raise RuntimeError(f"Open-Meteo {response.status_code}: {response.text[:200]}")
    data = response.json()
    return [item["daily"] for item in (data if isinstance(data, list) else [data])]
