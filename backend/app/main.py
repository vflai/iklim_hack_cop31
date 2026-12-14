import io, csv, json, functools
import numpy as np
from fastapi import FastAPI, Response, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from . import config as C, copernicus as cp, grid as G, dataset as D, features as F, layers, scenario, neighborhoods, popdata
from .models import common as M, landcover, lst as m2, hindcast, forecast, attribution

from . import fetch_models
fetch_models.ensure()

app = FastAPI(title="SerinKent")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def is_demo():
    return C.FORCE_DEMO or not cp.has_keys() or (C.RAW / "DEMO").exists()


@app.get("/api/status")
def status():
    q = cp.quota(); reg = M.registry()
    return {"mode": "DEMO" if is_demo() else "CANLI", "quota_left": cp.remaining(), "pu": q["pu"],
            "years": [{"year": y, "type": layers.year_type(y)} for y in range(2017, 2031)],
            "bbox": C.BBOX, "maptiler": C.MAPTILER_KEY, "metrics": reg,
            "climate": "ERA5" if (C.RAW / "era5_summer.json").exists() else "sabit (iklimsiz mod)",
            "assumptions": C.ASSUMPTIONS}


@app.get("/api/layers")
def catalog():
    return [{"group": g["group"], "items": [{"id": i, "label": l, "desc": d, "legend": layers.legend(i)} for i, l, d in g["items"]]}
            for g in layers.CATALOG]


@app.get("/api/istanbul/districts")
def ist_districts():
    from . import regions
    try:
        return regions.districts()
    except Exception as e:
        raise HTTPException(502, str(e))


@app.get("/api/regions")
def regions_list():
    from . import regions
    return regions.listing()


@app.post("/api/regions")
def regions_start(body: dict):
    from . import regions
    try:
        return regions.start(int(body["id"]), bool(body.get("demo")), bool(body.get("force")))
    except (KeyError, ValueError) as e:
        raise HTTPException(409 if str(e).startswith("CONFIRM") else 400, str(e))


@app.post("/api/regions/{slug}/cancel")
def regions_cancel(slug: str):
    from . import regions
    return regions.cancel(slug)


@app.get("/api/istanbul/boundaries")
def ist_boundaries():
    from . import regions
    try:
        return regions.boundaries()
    except Exception as e:
        raise HTTPException(502, str(e))


@app.middleware("http")
async def region_proxy(request, call_next):
    r = request.query_params.get("r")
    path = request.url.path
    if r and (path.startswith("/api/") or path.startswith("/tiles/")) and not path.startswith(("/api/regions", "/api/istanbul")):
        from starlette.concurrency import run_in_threadpool
        from . import regions
        body = await request.body()
        q = [(k, v) for k, v in request.query_params.multi_items() if k != "r"]
        try:
            content, code, ct, cc = await run_in_threadpool(regions.forward, r, request.method, path, q, body, request.headers.get("content-type"))
        except KeyError:
            return Response('{"detail":"bölge yok"}', 404, media_type="application/json")
        except Exception as e:
            return Response('{"detail":"bölge sunucusu: %s"}' % str(e)[:80].replace('"', ""), 502, media_type="application/json")
        return Response(content, code, media_type=ct, headers={"Cache-Control": cc} if cc else None)
    return await call_next(request)


@app.get("/api/daily/dates")
def daily_dates():
    from . import daily
    return daily.available()


@app.get("/api/daily/info")
def daily_info(layer: str = "d_ndvi", date: str = ""):
    from . import daily
    import datetime as _dt
    try:
        return daily.info(layer, date or _dt.date.today().isoformat())
    except LookupError as e:
        raise HTTPException(404, str(e))
    except Exception as e:
        raise HTTPException(502, "Uydu verisi alınamadı: " + str(e)[:120])


@app.get("/tiles/daily/{layer}/{date}/{z}/{x}/{y}.png")
def daily_tiles(layer: str, date: str, z: int, x: int, y: int, opacity: float = 0.9, area: str = ""):
    try:
        data = layers.tile(layer, date, z, x, y, None, opacity, area)
    except (KeyError, LookupError):
        raise HTTPException(404, "görüntü yok")
    except Exception as e:
        raise HTTPException(502, str(e)[:120])
    return Response(data, media_type="image/png", headers={"Cache-Control": "max-age=600"})


@app.get("/tiles/{layer}/{year}/{z}/{x}/{y}.png")
def tiles(layer: str, year: int, z: int, x: int, y: int, b: int = 2025, opacity: float = 0.85, area: str = ""):
    try:
        data = layers.tile(layer, year, z, x, y, b, opacity, area)
    except KeyError:
        raise HTTPException(404, "katman yok")
    return Response(data, media_type="image/png", headers={"Cache-Control": "no-cache"})


@functools.lru_cache(maxsize=1)
def _nb():
    return neighborhoods.build()


@app.get("/api/neighborhoods")
def nbs(year: int = 2025):
    d = _nb()
    feats = []
    for r in d["neighborhoods"]:
        y = year if str(year) in map(str, r["series"]) else None
        if year > 2025:
            v = r["forecast"][str(year)] if str(year) in r["forecast"] else None
            val, lo, hi = (v[1], v[0], v[2]) if v else (None, None, None)
        else:
            val = r["series"].get(str(year)); lo = hi = None
        p = {k: r[k] for k in ("id", "name", "district", "area_km2", "lst", "lst_p90", "lst_change", "tree_frac", "built_frac", "pop", "pop65",
                                "vulnerability", "heat_class", "score_3_30_300", "rank", "n", "r3", "r30", "r300", "series", "forecast", "attribution")}
        p.update(value=val, lo=lo, hi=hi)
        feats.append({"type": "Feature", "geometry": r["geometry"], "properties": p})
    return {"type": "FeatureCollection", "source": d["source"], "features": feats}


@app.get("/api/vectors")
def vec(kind: str = "trees", area: str = ""):
    from . import vectors
    try:
        return vectors.vectors(kind, area)
    except KeyError:
        raise HTTPException(404, "tur yok")


@app.get("/api/boundaries")
def boundaries():
    """Il ve ilce sinirlari (mahallelerin birlestirilmesi) + ilce ozeti."""
    from shapely.geometry import shape, mapping
    from shapely.ops import unary_union
    rows = _nb()["neighborhoods"]
    feats, by = [], {}
    for r in rows:
        by.setdefault(r["district"], []).append(r)
    allg = []
    for d, rr in by.items():
        g = unary_union([shape(r["geometry"]) for r in rr]).buffer(0)
        allg.append(g)
        area = sum(r["area_km2"] for r in rr)
        lst = sum(r["lst"] * r["area_km2"] for r in rr) / area
        feats.append({"type": "Feature", "geometry": mapping(g), "properties": {"name": d, "lst": lst, "n": len(rr), "area_km2": area,
                      "pop": sum(r["pop"] for r in rr), "tree": sum(r["tree_frac"] * r["area_km2"] for r in rr) / area * 100}})
    city = unary_union(allg).buffer(0)
    return {"districts": {"type": "FeatureCollection", "features": feats},
            "city": {"type": "Feature", "geometry": mapping(city), "properties": {"name": "İstanbul"}}}


@app.get("/api/areas")
def areas():
    rows = _nb()["neighborhoods"]
    ds = {}
    for r in rows:
        ds.setdefault(r["district"], []).append({"id": r["id"], "name": r["name"], "centroid": r["centroid"]})
    return {"districts": [{"name": k, "neighborhoods": sorted(v, key=lambda a: a["name"])} for k, v in sorted(ds.items())]}


@functools.lru_cache(maxsize=1)
def _lst_edges():
    a = layers.array("lst", 2025); m = layers.area_mask("") > 0.5
    return [31.0, 33.0, 35.0, 37.0]


def _heat_classes(area):
    """Isi sinifi: analiz alaninin 2025 yaz LST beslilerine gore, secili alandaki piksel yuzdeleri."""
    a = layers.array("lst", 2025); m = layers.area_mask(area) > 0.5
    e = _lst_edges(); cl = np.digitize(a[m], e)
    n = max(1, int(m.sum())); lo = [None] + e; hi = e + [None]
    return [{"cls": c, "pct": float((cl == c).sum() / n * 100), "area_km2": float((cl == c).sum() * G.CELL_M2 / 9 / 1e6), "lo": lo[c], "hi": hi[c]} for c in range(5)]


@app.get("/api/daily/stats")
def daily_stats(layer: str = "d_thermal", date: str = "", area: str = ""):
    """En guncel goruntuden secili alanin hizli ozeti (nowcast)."""
    from . import daily as DY
    try:
        a, d, k = DY.array(layer, date)
    except Exception as e:
        raise HTTPException(502, str(e))
    a = np.squeeze(a)
    h, w = a.shape
    m = layers.area_mask(area)
    m = m.reshape(G.H30, 3, G.W30, 3).mean((1, 3)) if h == G.H30 else m
    v = a[(m > 0.5) & np.isfinite(a)]
    allv = a[np.isfinite(a)]
    if v.size < 20:
        raise HTTPException(404, "Bu tarihte alanda gecerli piksel yok")
    ref = float(np.median(allv))
    return {"date": d, "sensor": k, "mean": float(v.mean()), "p10": float(np.percentile(v, 10)), "p90": float(np.percentile(v, 90)),
            "max": float(v.max()), "hot_pct": float((v > np.percentile(allv, 75)).mean() * 100), "valid_pct": float(v.size / max(1, (m > 0.5).sum()) * 100), "ref": ref}


@app.get("/api/summary")
def summary(district: str = "", nb: int = 0):
    rows = [r for r in _nb()["neighborhoods"] if (not district or r["district"] == district) and (not nb or r["id"] == nb)]
    if not rows:
        raise HTTPException(404)
    area = sum(r["area_km2"] for r in rows)
    w = lambda k: sum(r[k] * r["area_km2"] for r in rows) / area
    ys = sorted(int(k) for k in rows[0]["series"])
    ser = {y: sum(r["series"][str(y)] * r["area_km2"] for r in rows) / area for y in ys}
    fut = {y: [sum(r["forecast"][str(y)][j] * r["area_km2"] for r in rows) / area for j in range(3)] for y in range(2026, 2031)}
    classes = _heat_classes(f"n:{nb}" if nb else f"d:{district}" if district else "")
    att = {k: sum(r["attribution"]["components"][k] * r["area_km2"] for r in rows) / area for k in rows[0]["attribution"]["components"]}
    tot = sum(r["attribution"]["total"] * r["area_km2"] for r in rows) / area
    return {"district": district or "Tüm bölge", "area_km2": area, "lst": ser[ys[-1]], "series": ser, "forecast": fut,
            "change": w("lst_change"), "classes": classes, "tree_frac": w("tree_frac"), "built_frac": w("built_frac"),
            "pop65_exposed_2030": sum(r["pop65"] for r in rows if r["forecast"]["2030"][1] > 43), "attribution": att, "attribution_total": tot,
            "hot_pct_2030": sum(r["area_km2"] for r in rows if r["forecast"]["2030"][1] > 43) / area * 100,
            "districts": sorted({r["district"] for r in _nb()["neighborhoods"]})}


@app.get("/api/point")
def point(lon: float, lat: float, year: int = 2025):
    x, y = G.to_xy(lon, lat); ix, iy = int(x), int(y)
    if not (0 <= ix < G.W30 and 0 <= iy < G.H30):
        raise HTTPException(404, "alan disinda")
    series = []
    for yr in range(2017, 2026):
        l, obs = hindcast.product(yr)
        series.append({"year": yr, "lst": float(l[iy, ix]), "type": "obs" if obs[iy, ix] else "ml"})
    bau = forecast.bau()
    for k, yr in enumerate(range(2026, 2031)):
        series.append({"year": yr, "lst": float(bau[k, 1, iy, ix]), "lo": float(bau[k, 0, iy, ix]), "hi": float(bau[k, 2, iy, ix]), "type": "fc"})
    sc = layers._scenario["dT"]
    if sc is not None:
        for s in series:
            if s["year"] >= 2025:
                s["scenario"] = s["lst"] + float(sc[iy, ix])
    ixs = D.indices(D.s2(min(year, 2025)))
    P = landcover.predict_year(min(year, 2025)).astype("float32")
    d = D.s2(min(year, 2025))
    X = np.nan_to_num(F.matrix(P, F.base_indices(min(year, 2025)), D.era(min(year, 2025))))[iy * G.W30 + ix:iy * G.W30 + ix + 1]
    contrib = m2.bundle()["mean"].predict(X, pred_contrib=True)[0]
    shap = sorted([{"feature": n, "value": float(X[0, i]), "contrib": float(contrib[i])} for i, n in enumerate(F.NAMES)], key=lambda r: -abs(r["contrib"]))[:8]
    return {"lon": lon, "lat": lat, "bands": {k: float(v[iy, ix]) for k, v in {**d, **ixs}.items() if k != "nobs"},
            "landcover": {n: float(P[i, iy, ix]) for i, n in enumerate(landcover.CLASSES)}, "series": series,
            "shap": shap, "shap_base": float(contrib[-1]), "pred": float(contrib.sum())}


@functools.lru_cache(maxsize=1)
def _pdp():
    ti = F.NAMES.index("tree"); P = landcover.predict_year(2025).astype("float32")
    X = np.nan_to_num(F.matrix(P, F.base_indices(2025), D.era(2025)))
    rng = np.random.RandomState(C.SEED); s = X[rng.choice(len(X), 3000, replace=False)]
    out = []
    for v in np.linspace(0, 0.6, 7):
        t = s.copy(); t[:, ti] = v; t[:, F.NAMES.index("tree90")] = np.maximum(t[:, F.NAMES.index("tree90")], v * .7)
        t[:, F.NAMES.index("ndvi")] = np.maximum(t[:, F.NAMES.index("ndvi")], 0.1 + v)
        p = m2.bundle()["mean"].predict(t); out.append({"tree": float(v), "lst": float(p.mean()), "lo": float(np.percentile(p, 10)), "hi": float(np.percentile(p, 90))})
    return out


@app.get("/api/tree_effect")
def tree_effect():
    from . import trees
    return trees.effect()


@app.get("/api/ale")
def ale():
    return _pdp()


class ScenarioIn(BaseModel):
    area: str = ""
    budget: float | None = None
    trees: int | None = None
    mode: str = "tree"
    assumptions: dict | None = None


@app.post("/api/scenario")
def run_scenario(s: ScenarioIn):
    r = scenario.run(budget=s.budget, trees=s.trees, mode=s.mode, assumptions=s.assumptions, area=s.area)
    layers.set_scenario(r["dT"]); layers._cache.clear()
    recs = recommendations(r)
    return {"kpi": r["kpi"], "recommendations": recs, "assumptions": r["assumptions"], "sites": planting_sites(r)}


def planting_sites(r, limit=100, gap=2):
    """Makul dikim noktalari: oncelik puanina gore, birbirine en az `gap` hucre (~60 m) uzak. Her nokta cevresindeki bos hucreleri temsil eder."""
    sc = r["score0"]; ok = sc > 0
    per = C.ASSUMPTIONS["intervention_tree_gain"] * scenario.AREA / C.ASSUMPTIONS["crown_area_m2"]
    ys, xs = np.where(ok)
    order = np.argsort(sc[ys, xs])[::-1]
    taken = np.zeros(sc.shape, bool); pts = []
    for i in order:
        y, x = ys[i], xs[i]
        if taken[y, x]:
            continue
        y0, y1, x0, x1 = max(0, y - gap), y + gap + 1, max(0, x - gap), x + gap + 1
        grp = ok[y0:y1, x0:x1] & ~taken[y0:y1, x0:x1]
        n = int(grp.sum())
        taken[y0:y1, x0:x1] |= ok[y0:y1, x0:x1]
        lon = G.LON0 + (x + .5) / G.W30 * (G.LON1 - G.LON0); lat = G.LAT1 - (y + .5) / G.H30 * (G.LAT1 - G.LAT0)
        pts.append((float(sc[y, x]), lon, lat, n, float(r["dT"][y, x])))
        if len(pts) >= limit:
            break
    feats = []
    if pts:
        q = np.quantile([p[0] for p in pts], [1 / 3, 2 / 3])
        for k, (v, lon, lat, n, dt) in enumerate(pts):
            pri = 3 if v >= q[1] else 2 if v >= q[0] else 1
            feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
                          "properties": {"rank": k + 1, "pri": pri, "trees": max(1, int(n * per)), "dT": round(dt, 2)}})
    return {"type": "FeatureCollection", "features": feats}


class ActionsIn(BaseModel):
    area: str = ""
    budget: float = 1e7


@app.post("/api/actions")
def actions(a: ActionsIn):
    """Oncelikli 3 uygulama: agac dikimi ve serin cati secenekleri, mahalle bazinda, etkileriyle."""
    A = C.ASSUMPTIONS; lab, _ = _labels()
    P0, _ix = scenario._base(2025)
    cands = []
    for mode in ("tree", "roof"):
        r = scenario.run(budget=a.budget, mode=mode, area=a.area)
        for rec in recommendations(r):
            m = (lab == rec["id"]) & (r["chosen"] == 1)
            if mode == "tree":
                qty = rec["trees"]; cost = qty * A["tree_cost_try"]; water = qty * A["tree_water_l_year"] / 1000
            else:
                qty = float((P0[4] * scenario.AREA)[m].sum()); cost = qty * A["cool_roof_cost_per_m2"]; water = 0
            if qty <= 0:
                continue
            cands.append({"kind": mode, "id": rec["id"], "name": rec["name"], "district": rec["district"], "centroid": rec["centroid"], "qty": int(qty),
                          "dT": round(rec["dT"], 2), "cost_try": float(cost), "water_m3_year": float(water), "pop": rec["pop"], "pop65": rec["pop65"],
                          "person_degC": rec["person_degC"], "excess": round(rec["excess"], 2), "tree_pct": round(rec["tree_pct"], 1)})
    cands.sort(key=lambda c: -c["person_degC"])
    out = []
    for kind in ("tree", "roof"):
        c = next((c for c in cands if c["kind"] == kind), None)
        if c:
            out.append(c)
    rest = [c for c in cands if c not in out and not any(o["id"] == c["id"] and o["kind"] == c["kind"] for o in out)]
    if rest:
        out.append(rest[0])
    out.sort(key=lambda c: -c["person_degC"])
    for i, c in enumerate(out):
        c["rank"] = i + 1
    return {"actions": out}


@functools.lru_cache(maxsize=1)
def _labels():
    polys, _ = neighborhoods.polygons()
    return neighborhoods.label_raster(polys), polys


def recommendations(r):
    """Mahalle bazinda oneri: neden burasi? sicaklik fazlasi, nufus, 65+, agac bosluğu."""
    lab, polys = _labels()
    nbs_ = {n["id"]: n for n in _nb()["neighborhoods"]}
    pop, p65 = popdata.pop_grid(2025), popdata.pop65(2025)
    lst, _ = hindcast.product(2025)
    med = float(np.nanmedian(lst))
    out = []
    for i in np.unique(lab[(r["chosen"] == 1) & (lab > 0)]):
        m = (lab == i); sel = m & (r["chosen"] == 1)
        n = nbs_.get(int(i))
        if not n:
            continue
        pc = float((pop[m] * -r["dT"][m]).sum())
        out.append({"id": int(i), "name": n["name"], "district": n["district"], "centroid": n["centroid"],
                    "trees": int(sel.sum() * C.ASSUMPTIONS["intervention_tree_gain"] * scenario.AREA / C.ASSUMPTIONS["crown_area_m2"]),
                    "cells": int(sel.sum()), "dT": float(r["dT"][sel].mean()), "person_degC": pc,
                    "excess": float(np.nanmean(lst[m]) - med), "tree_pct": n["tree_frac"] * 100,
                    "pop": int(pop[m].sum()), "pop65": int(p65[m].sum())})
    out.sort(key=lambda x: -x["person_degC"])
    return out[:8]


@app.get("/api/report/csv")
def rep_csv():
    rows = _nb()["neighborhoods"]; buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["mahalle", "ilce", "lst_2025", "degisim_2017_2025", "tahmin_2030_p50", "p10", "p90", "agac_orani", "nufus", "nufus65", "kirilganlik", "sira"])
    for r in rows:
        f = r["forecast"]["2030"]; w.writerow([r["name"], r["district"], round(r["lst"], 2), round(r["lst_change"], 2), round(f[1], 2), round(f[0], 2), round(f[2], 2),
                                              round(r["tree_frac"], 3), int(r["pop"]), int(r["pop65"]), round(r["vulnerability"], 3), r["rank"]])
    return Response(buf.getvalue().encode("utf-8-sig"), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=serinkent_mahalleler.csv"})


@app.get("/api/report/geojson")
def rep_geo():
    return Response(json.dumps(nbs(2025), ensure_ascii=False), media_type="application/geo+json",
                    headers={"Content-Disposition": "attachment; filename=serinkent_mahalleler.geojson"})


@app.get("/api/report/pdf")
def rep_pdf(id: int | None = None):
    from .report import neighborhood_pdf
    rows = _nb()["neighborhoods"]
    r = next((x for x in rows if x["id"] == id), None) or sorted(rows, key=lambda x: x["rank"])[0]
    return Response(neighborhood_pdf(r), media_type="application/pdf", headers={"Content-Disposition": f"attachment; filename=karne_{r['id']}.pdf"})


import os
_dist = C.ROOT / "frontend" / "dist"
if _dist.exists():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="web")
