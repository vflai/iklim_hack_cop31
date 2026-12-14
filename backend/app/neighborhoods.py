"""Mahalle analizi: OSM sinirlari (yoksa 500 m kare grid), istatistik, kirilganlik, 3-30-300."""
import json, os
import numpy as np
from rasterio import features as rfeat
from shapely.geometry import shape, box, mapping
from . import config as C, grid as G, dataset as D, open_data, popdata
from .models import landcover, hindcast, forecast, attribution

DISTRICTS = {"Bağcılar": (28.857, 41.040), "Esenler": (28.876, 41.043), "Güngören": (28.875, 41.021),
             "Bahçelievler": (28.862, 40.997)}


_DIST = os.getenv("SERINKENT_DISTRICT", "")
_DPOLY = None


def _district_poly():
    global _DPOLY
    f = C.DATA / "district.geojson"
    if _DPOLY is None and f.exists():
        from shapely.ops import unary_union
        _DPOLY = unary_union([shape(x["geometry"]) for x in json.loads(f.read_text(encoding="utf-8"))["features"]]).buffer(0)
    return _DPOLY


_GEOMS = None


def _district_geoms():
    """Analiz alanina degen ilcelerin OSM siniri (bir kez indirilir, onbellege alinir)."""
    global _GEOMS
    if _GEOMS is not None:
        return _GEOMS
    _GEOMS = {}
    try:
        from . import regions, open_data as OD
        from shapely.geometry import box as _box
        bb = _box(*C.BBOX)
        for d in regions.districts():
            if not _box(*d["bbox"]).intersects(bb):
                continue
            f = C.CACHE / f"distgeom_{d['id']}.json"
            if f.exists():
                gj = json.loads(f.read_text(encoding="utf-8"))
            else:
                gj = OD._rel_to_geojson(regions._op(f"[out:json][timeout:90];rel({d['id']});out geom;")["elements"])
                f.write_text(json.dumps(gj), encoding="utf-8")
            from shapely.ops import unary_union
            _GEOMS[d["name"]] = unary_union([shape(x["geometry"]) for x in gj["features"]]).buffer(0)
    except Exception:
        _GEOMS = {}
    return _GEOMS


def district_of(lon, lat):
    if _DIST:
        return _DIST
    from shapely.geometry import Point
    gs = _district_geoms()
    if gs:
        pt = Point(lon, lat)
        for n, g in gs.items():
            if g.contains(pt):
                return n
        n, g = min(gs.items(), key=lambda kv: kv[1].distance(pt))
        if g.distance(pt) < 0.004:
            return n
    d = min(DISTRICTS, key=lambda d: (DISTRICTS[d][0] - lon) ** 2 + (DISTRICTS[d][1] - lat) ** 2)
    return d if (DISTRICTS[d][0] - lon) ** 2 + (DISTRICTS[d][1] - lat) ** 2 < 0.03 ** 2 else "Bölge"


def polygons():
    gj = open_data.osm_neighborhoods()
    out = []
    if gj and gj["features"]:
        bb = box(*C.BBOX)
        for f in gj["features"]:
            g0 = shape(f["geometry"])
            g = g0.intersection(bb)
            dp = _district_poly()
            if dp is not None:                 # secilen ilce: yalnizca onun mahalleleri
                if not dp.contains(g0.representative_point()) or g.is_empty or g.area / g0.area < 0.6:
                    continue
            elif g.is_empty or g.area < 1e-6 or g.area / g0.area < 0.85:
                continue              # veri alani disinda kalan mahalleler analiz edilmez
            g = g0
            c = g.representative_point()
            dn = district_of(c.x, c.y)
            if not _DIST and _district_geoms():   # varsayilan alanda yalniz tamamen icindeki ilceler
                dg = _district_geoms().get(dn)
                if dg is None or not dg.within(bb.buffer(0.004)):
                    continue
            out.append((f["properties"]["name"].replace(" Mahallesi", ""), dn, g))
        if len(out) >= 5:
            return out, "OSM"
    out = []
    step = 500 / 111320 / 0.755
    stepy = 500 / 110950
    k = 0
    x = C.BBOX[0]
    while x < C.BBOX[2]:
        y = C.BBOX[1]
        while y < C.BBOX[3]:
            g = box(x, y, min(x + step, C.BBOX[2]), min(y + stepy, C.BBOX[3]))
            k += 1
            out.append((f"Hücre {k}", district_of(g.centroid.x, g.centroid.y), g))
            y += stepy
        x += step
    return out, "GRID"


def label_raster(polys):
    shapes = [(g, i + 1) for i, (_, _, g) in enumerate(polys)]
    return rfeat.rasterize(shapes, out_shape=(G.H30, G.W30), transform=G.T30, fill=0, dtype="int32")


def _norm(a):
    a = np.asarray(a, float)
    lo, hi = np.nanmin(a), np.nanmax(a)
    return (a - lo) / (hi - lo + 1e-9)


def build(force=False):
    f = C.DERIVED / "neighborhoods.json"
    if f.exists() and not force:
        return json.loads(f.read_text(encoding="utf-8"))
    polys, src = polygons()
    lab = label_raster(polys)
    years = D.available_years()
    L = {y: hindcast.product(y) for y in years}
    bau = forecast.bau()
    pop, p65 = popdata.pop_grid(2025), popdata.pop65(2025)
    P25 = landcover.predict_year(2025).astype("float32")
    tree, built = P25[0], P25[4]
    park = (P25[0] + P25[2]) > 0.6
    rows = []
    for i, (name, dist, g) in enumerate(polys):
        m = lab == i + 1
        if m.sum() < 8:
            continue
        series = {int(y): float(np.nanmean(L[y][0][m])) for y in years}
        fut = {2026 + k: [float(np.nanmean(bau[k, j][m])) for j in range(3)] for k in range(5)}
        att = attribution.explain(years[0], years[-1], m) if len(years) > 1 else None
        area_km2 = float(m.sum() * G.CELL_M2 / 1e6)
        t_frac = float(tree[m].mean())
        b_frac = float(built[m].mean())
        rows.append({"id": i + 1, "name": name, "district": dist, "area_km2": area_km2,
                     "lst": series[years[-1]], "lst_p90": float(np.nanpercentile(L[years[-1]][0][m], 90)),
                     "lst_change": (series[years[-1]] - D.year_level(years[-1])) - (series[years[0]] - D.year_level(years[0])), "series": series, "forecast": fut,
                     "tree_frac": t_frac, "built_frac": b_frac, "pop": float(pop[m].sum()), "pop65": float(p65[m].sum()),
                     "density": float(pop[m].sum() / max(area_km2, 1e-6)), "attribution": att,
                     "r3": bool((tree[m] >= 0.1).mean() >= 0.5), "r30": bool(t_frac >= 0.30),
                     "r300": bool(park[m].mean() > 0.02),
                     "centroid": [g.centroid.x, g.centroid.y], "geometry": mapping(g)})
    lst = [r["lst"] for r in rows]
    eld = _norm([r["pop65"] / max(r["pop"], 1) for r in rows]) + _norm([r["density"] for r in rows])
    n_l, n_e, n_t = _norm(lst), _norm(eld), _norm([r["tree_frac"] for r in rows])
    cls = np.digitize(n_l, [0.2, 0.4, 0.6, 0.8])
    for k, r in enumerate(rows):
        r["vulnerability"] = float(n_l[k] * n_e[k] * (1 - n_t[k]))
        r["heat_class"] = int(cls[k])
        r["score_3_30_300"] = int(r["r3"]) + int(r["r30"]) + int(r["r300"])
    order = np.argsort([-r["vulnerability"] for r in rows])
    for rank, k in enumerate(order, 1):
        rows[k]["rank"] = rank
        rows[k]["n"] = len(rows)
    out = {"source": src, "years": years, "neighborhoods": rows}
    f.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return json.loads(f.read_text(encoding="utf-8"))
