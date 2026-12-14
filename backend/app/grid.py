"""Ortak 30 m analiz gridi (EPSG:4326, sabit boyut)."""
import numpy as np
from rasterio.transform import from_bounds
from . import config as C

W10, H10 = 840, 888
W30, H30 = W10 // 3, H10 // 3
LON0, LAT0, LON1, LAT1 = C.BBOX
T10 = from_bounds(LON0, LAT0, LON1, LAT1, W10, H10)
T30 = from_bounds(LON0, LAT0, LON1, LAT1, W30, H30)
CELL_M2 = (LON1 - LON0) / W30 * 111320 * np.cos(np.radians(41.03)) * (LAT1 - LAT0) / H30 * 110950


def lonlat_grid():
    lons = LON0 + (np.arange(W30) + .5) * (LON1 - LON0) / W30
    lats = LAT1 - (np.arange(H30) + .5) * (LAT1 - LAT0) / H30
    return np.meshgrid(lons, lats)


def to_xy(lon, lat):
    return (lon - LON0) / (LON1 - LON0) * W30, (LAT1 - lat) / (LAT1 - LAT0) * H30


def block(size_m=1000):
    """1 km blok kimligi (mekansal CV)."""
    lon, lat = lonlat_grid()
    bx = ((lon - LON0) * 111320 * np.cos(np.radians(41.03)) // size_m).astype(int)
    by = ((LAT1 - lat) * 110950 // size_m).astype(int)
    return bx, by, bx * 100 + by
