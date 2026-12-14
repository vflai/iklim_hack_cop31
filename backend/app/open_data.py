"""Anahtarsiz acik veri: WorldCover, WorldPop (1 km), OSM (varsa)."""
import json, logging, requests
import numpy as np, rasterio
from rasterio.windows import from_bounds as wb
from rasterio.warp import reproject, Resampling
from . import config as C, grid as G

log = logging.getLogger("open_data")
_clon, _clat = (C.BBOX[0] + C.BBOX[2]) / 2, (C.BBOX[1] + C.BBOX[3]) / 2
_wl, _wo = int(_clat // 3) * 3, int(_clon // 3) * 3
WC_URL = ("/vsicurl/https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
          f"ESA_WorldCover_10m_2021_v200_{'N' if _wl >= 0 else 'S'}{abs(_wl):02d}{'E' if _wo >= 0 else 'W'}{abs(_wo):03d}_Map.tif")
WP_URL = "https://data.worldpop.org/GIS/Population/Global_2000_2020_1km/2020/TUR/tur_ppp_2020_1km_Aggregated.tif"
# WorldCover -> 7 sinif: 0 agac 1 cali 2 cim 3 tarim 4 yapilasmis 5 cipLak 6 su
WC_MAP = {10: 0, 20: 1, 30: 2, 40: 3, 50: 4, 60: 5, 70: 5, 80: 6, 90: 2, 95: 0, 100: 2}


def worldcover():
    f = C.RAW / "worldcover_2021_10m.npy"
    if f.exists():
        return np.load(f)
    with rasterio.open(WC_URL) as r:
        a = r.read(1, window=wb(C.BBOX[0], C.BBOX[1], C.BBOX[2], C.BBOX[3], r.transform),
                   out_shape=(G.H10, G.W10), resampling=Resampling.nearest)
    out = np.full(a.shape, 5, np.uint8)
    for k, v in WC_MAP.items():
        out[a == k] = v
    np.save(f, out); return out


def worldpop_total():
    """30 m gridine yeniden ornekle, toplami korur (kisi / hucre)."""
    f = C.RAW / "worldpop_30m.npy"
    if f.exists():
        return np.load(f)
    tif = C.RAW / "tur_ppp_2020_1km.tif"
    if not tif.exists():
        r = requests.get(WP_URL, timeout=25); r.raise_for_status(); tif.write_bytes(r.content)
    with rasterio.open(tif) as src:
        dst = np.zeros((G.H30, G.W30), np.float32)
        reproject(rasterio.band(src, 1), dst, dst_transform=G.T30, dst_crs="EPSG:4326", resampling=Resampling.average)
        cell_src = abs(src.transform.a * src.transform.e) * 111320 * 110950 * np.cos(np.radians(41.03))
        dens = np.clip(dst, 0, None) / max(cell_src, 1)          # kisi / m2
    pop = (dens * G.CELL_M2).astype(np.float32)
    np.save(f, pop); return pop


def osm_neighborhoods():
    """OSM admin_level=8. Overpass ulasilamazsa None doner (altigen gridine gecilir)."""
    f = C.RAW / "osm_neighborhoods.geojson"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    q = (f'[out:json][timeout:120];rel["boundary"="administrative"]["admin_level"="8"]'
         f'({C.BBOX[1]-.02},{C.BBOX[0]-.02},{C.BBOX[3]+.02},{C.BBOX[2]+.02});out geom;')
    for u in ("https://overpass.openstreetmap.fr/api/interpreter", "https://overpass-api.de/api/interpreter"):
        try:
            r = requests.post(u, data={"data": q}, timeout=180, headers={"User-Agent": "serinkent/0.1"})
            els = r.json().get("elements", [])
            if els:
                gj = _rel_to_geojson(els); f.write_text(json.dumps(gj), encoding="utf-8"); return gj
        except Exception as e:
            log.warning("Overpass %s: %s", u, str(e)[:80])
    return None


def _rel_to_geojson(els):
    from shapely.geometry import Polygon, mapping
    from shapely.ops import unary_union, polygonize, linemerge
    from shapely.geometry import LineString
    feats = []
    for e in els:
        lines = [LineString([(p["lon"], p["lat"]) for p in m["geometry"]]) for m in e.get("members", [])
                 if m.get("role") == "outer" and m.get("geometry") and len(m["geometry"]) > 1]
        if not lines:
            continue
        polys = list(polygonize(linemerge(lines)))
        if not polys:
            continue
        g = unary_union(polys)
        t = e.get("tags", {})
        feats.append({"type": "Feature", "geometry": mapping(g),
                      "properties": {"name": t.get("name", "?"), "district": t.get("is_in:district", "")}})
    return {"type": "FeatureCollection", "features": feats}
