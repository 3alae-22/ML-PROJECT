"""Study area, shared by every data source."""
import numpy as np

# Moroccan Atlantic coast, [lon, lat]
POLYGON = [
    [-18.5, 20.75], [-16.5, 20.75], [-12.5, 26.5], [-12.5, 27.5], [-9.0, 29.25], [-9.0, 31.0],
    [-5.95, 34.0], [-5.95, 35.8], [-10.0, 35.8], [-15.0, 33.0], [-15.0, 30.0], [-13.1, 29.5],
    [-13.1, 28.2], [-15.0, 27.0], [-18.5, 24.0], [-18.5, 20.75],
]
LONS, LATS = zip(*POLYGON)
BOUNDS = {
    "minimum_longitude": min(LONS),
    "maximum_longitude": max(LONS),
    "minimum_latitude": min(LATS),
    "maximum_latitude": max(LATS),
}


def in_area(lon, lat):
    """True for points inside the polygon (ray casting), for numbers or arrays."""
    lon, lat = np.asarray(lon, dtype=float), np.asarray(lat, dtype=float)
    inside = np.zeros(np.broadcast(lon, lat).shape, dtype=bool)
    for (x1, y1), (x2, y2) in zip(POLYGON, POLYGON[1:]):
        if y1 != y2:
            crosses = (y1 > lat) != (y2 > lat)
            inside ^= crosses & (lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1)
    return inside


def in_study_cell(lon, lat, lon_grid, lat_grid):
    """Keep a point only if it and the center of its 0.25 degree cell are in the area."""
    return in_area(lon, lat) & in_area(lon_grid, lat_grid)
