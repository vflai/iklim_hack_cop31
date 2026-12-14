"""Gunluk / son uydu goruntusu: Catalog ile tarihleri bulur, Process API ile secilen gunu indirir."""
import datetime as dt, functools
import numpy as np
import rasterio
from rasterio.io import MemoryFile
from . import config as C, copernicus as cp, grid as G

SENSOR = {"d_truecolor": "s2", "d_ndvi": "s2", "d_thermal": "l8"}
COLL = {"s2": "sentinel-2-l2a", "l8": "landsat-ot-l1"}
CLOUD_OK = 40
LABEL = {"s2": "Sentinel-2", "l8": "Landsat 8/9"}

S2_RGB = """//VERSION=3
function setup(){return {input:[{bands:["B04","B03","B02","SCL"],units:["REFLECTANCE","REFLECTANCE","REFLECTANCE","DN"]}],output:{bands:4,sampleType:"FLOAT32"}};}
function evaluatePixel(s){var c=s.SCL;return [s.B04,s.B03,s.B02,(c==8||c==9||c==10||c==3||c==0||c==1)?0:1];}
"""
S2_NDVI = """//VERSION=3
function setup(){return {input:[{bands:["B04","B08","SCL"],units:["REFLECTANCE","REFLECTANCE","DN"]}],output:{bands:1,sampleType:"FLOAT32"}};}
function evaluatePixel(s){var c=s.SCL;if(c==8||c==9||c==10||c==3||c==0||c==1)return [NaN];return [(s.B08-s.B04)/(s.B08+s.B04+1e-6)];}
"""
L8_BT = """//VERSION=3
function setup(){return {input:[{bands:["B10","BQA"],units:["BRIGHTNESS_TEMPERATURE","DN"]}],output:{bands:1,sampleType:"FLOAT32"}};}
function evaluatePixel(s){var q=s.BQA;if(((q>>4)&1)==1||((q>>5)&3)==3||s.B10<=0)return [NaN];return [s.B10-273.15];}
"""


def _d(s):
    return dt.date.fromisoformat(str(s)[:10])


def available(days=120):
    """Son `days` gundeki sahne tarihleri (kaynak basina)."""
    today = dt.date.today()
    out = {}
    for k, cloud in (("s2", 80), ("l8", 80)):
        try:
            j = cp.catalog(COLL[k], C.BBOX, (today - dt.timedelta(days)).isoformat(), today.isoformat(), limit=100, cloud=cloud)
            seen = {}
            for f in j.get("features", []):
                d = f["properties"]["datetime"][:10]
                cc = f["properties"].get("eo:cloud_cover")
                seen[d] = min(seen.get(d, 100), cc if cc is not None else 0)
            out[k] = [{"date": d, "cloud": round(c)} for d, c in sorted(seen.items())]
        except Exception as e:      # ag/kota sorunu
            out[k] = []; out[k + "_err"] = str(e)[:120]
    out["latest"] = {k: next((a["date"] for a in reversed(out[k]) if a["cloud"] <= CLOUD_OK), out[k][-1]["date"] if out[k] else None) for k in ("s2", "l8")}
    out["latest_any"] = {k: (out[k][-1]["date"] if out[k] else None) for k in ("s2", "l8")}
    out["today"] = today.isoformat()
    return out


def resolve(layer, date):
    """Istenen tarihe (dahil) en yakin onceki sahne."""
    k = SENSOR[layer]
    av = available()[k]
    want = _d(date)
    prior = [a for a in av if _d(a["date"]) <= want]
    if not prior:
        raise LookupError("Bu tarihten once sahne yok")
    clear = [a for a in prior if a["cloud"] <= CLOUD_OK]
    exact = [a for a in prior if a["date"] == str(want)]
    pick = exact[0] if exact and exact[0]["cloud"] <= CLOUD_OK else (clear or prior)[-1]
    return pick["date"], k


@functools.lru_cache(maxsize=8)
def array(layer, date):
    d, k = resolve(layer, date)
    return _fetch(layer, d, k), d, k


def _fetch(layer, d, k):
    if k == "s2":
        data = [{"type": "sentinel-2-l2a", "dataFilter": {"timeRange": {"from": f"{d}T00:00:00Z", "to": f"{d}T23:59:59Z"}}}]
        es, size = (S2_RGB if layer == "d_truecolor" else S2_NDVI), (G.W10, G.H10)
    else:
        data = [{"type": "landsat-ot-l1", "dataFilter": {"timeRange": {"from": f"{d}T00:00:00Z", "to": f"{d}T23:59:59Z"}}}]
        es, size = L8_BT, (G.W30, G.H30)
    raw = cp.process(es, data, C.BBOX, size, cache_tag="daily")
    with MemoryFile(raw) as m, m.open() as r:
        a = r.read().astype("float32")
    if layer == "d_truecolor":
        rgb = np.clip(np.moveaxis(a[:3], 0, -1) / 0.3, 0, 1) ** 0.6 * 255
        return rgb.astype(np.uint8)
    return a[0]


def info(layer, date):
    a, d, k = array(layer, date)
    lo = hi = None
    if layer == "d_thermal":
        lo, hi = float(np.nanpercentile(a, 2)), float(np.nanpercentile(a, 98))
    return {"layer": layer, "requested": str(date), "date": d, "sensor": LABEL[k], "age_days": (dt.date.today() - _d(d)).days,
            "lo": lo, "hi": hi, "exact": d == str(date)[:10],
            "cloud": next((x["cloud"] for x in available()[k] if x["date"] == d), None)}
