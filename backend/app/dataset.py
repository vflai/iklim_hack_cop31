"""Ham rasterlardan 30 m ozellik yiginlari uretir (yil bazli)."""
import json, functools
import numpy as np, rasterio
from scipy import ndimage as ndi
from . import config as C, grid as G, climate

MAX_STD = 3.2
YEARS_TRY = list(range(2017, 2026))
BANDS = ["b2", "b3", "b4", "b8", "b11", "b12"]


def _agg3(a):
    h, w = a.shape[-2] // 3 * 3, a.shape[-1] // 3 * 3
    a = a[..., :h, :w].reshape(*a.shape[:-2], h // 3, 3, w // 3, 3)
    with np.errstate(all="ignore"):
        return np.nanmean(a, axis=(-3, -1))


@functools.lru_cache(maxsize=None)
def s2(year):
    with rasterio.open(C.RAW / f"s2_{year}.tif") as r:
        a = r.read().astype("float32")
    a[:6][~np.isfinite(a[:6])] = np.nan
    b = _agg3(a)
    return {k: b[i] for i, k in enumerate(BANDS)} | {"nobs": b[6]}


def indices(d):
    e = 1e-6
    ndvi = (d["b8"] - d["b4"]) / (d["b8"] + d["b4"] + e)
    ndbi = (d["b11"] - d["b8"]) / (d["b11"] + d["b8"] + e)
    ndwi = (d["b3"] - d["b8"]) / (d["b3"] + d["b8"] + e)
    alb = 0.356 * d["b2"] + 0.130 * d["b4"] + 0.373 * d["b8"] + 0.085 * d["b11"] + 0.072 * d["b12"] - 0.0018
    return {"ndvi": ndvi, "ndbi": ndbi, "ndwi": ndwi, "albedo": alb}


def emissivity(ndvi):
    pv = np.clip((ndvi - 0.2) / 0.3, 0, 1) ** 2
    return np.where(ndvi < 0.2, 0.97, np.where(ndvi > 0.5, 0.99, 0.986 + 0.004 * pv))


def lst_obs(year):
    """Tek kanal yontemi; nobs<3, MAD disi degerler NaN."""
    with rasterio.open(C.RAW / f"lst_bt_{year}.tif") as r:
        bt, n = r.read(1).astype("float32"), r.read(2)
    ndvi = indices(s2(year))["ndvi"]
    eps = emissivity(np.nan_to_num(ndvi, nan=0.1))
    lam, rho = 10.895, 14388.0
    lst = bt / (1 + (lam * bt / rho) * np.log(eps)) - 273.15
    lst[(n < 3) | ~np.isfinite(bt)] = np.nan
    med = np.nanmedian(lst); mad = np.nanmedian(np.abs(lst - med)) + 1e-6
    lst[np.abs(lst - med) > 4 * 1.4826 * mad] = np.nan
    if np.nanstd(lst) > MAX_STD:      # bulut/serit kirli kompozit: gozlem sayilmaz, M6 yeniden olusturur
        lst[:] = np.nan
    return lst


@functools.lru_cache(maxsize=None)
def year_level(year):
    """Yilin alan medyani (Landsat sahne gunlerine bagli duzey). Anomali hedefi icin cikarilir."""
    v = float(np.nanmedian(lst_obs(year))) if np.isfinite(lst_obs(year)).any() else np.nan
    if np.isfinite(v):
        return v
    ok = [float(np.nanmedian(l)) for l in (lst_obs(y) for y in YEARS_TRY if y != year) if np.isfinite(l).any()]
    return float(np.mean(ok))


@functools.lru_cache(maxsize=None)
def dem():
    with rasterio.open(C.RAW / "dem.tif") as r:
        return r.read(1).astype("float32")


def slope():
    gy, gx = np.gradient(dem(), 30)
    return np.degrees(np.arctan(np.hypot(gx, gy))).astype("float32")


def observed_years():
    return [y for y in available_years() if np.isfinite(lst_obs(y)).any()]


def available_years():
    return [y for y in C.YEARS_ALL if (C.RAW / f"s2_{y}.tif").exists() and (C.RAW / f"lst_bt_{y}.tif").exists()]


def era(year):
    e = climate.era5_or_default()
    return float(e.get(str(year), {"t2m": 25.0})["t2m"])


def nbhd(a, radius_px):
    """Dairesel olmayan, hizli ortalama komsuluk (kare)."""
    return ndi.uniform_filter(np.nan_to_num(a), size=2 * radius_px + 1, mode="nearest")


def water_distance(water_prob):
    m = water_prob > 0.5
    if not m.any():
        return np.full(water_prob.shape, 5000.0, np.float32)
    return (ndi.distance_transform_edt(~m) * 30).astype("float32")
