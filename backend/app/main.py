import io, csv, json, functools
import numpy as np
from fastapi import FastAPI, Response, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from . import config as C, copernicus as cp, grid as G, dataset as D, features as F, layers, scenario, neighborhoods, popdata
from .models import common as M, landcover, lst as m2, hindcast, forecast, attribution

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


@app.get("/tiles/{layer}/{year}/{z}/{x}/{y}.png")
def tiles(layer: str, year: int, z: int, x: int, y: int, b: int = 2025, opacity: float = 0.85):
    try:
        data = layers.tile(layer, year, z, x, y, b, opacity)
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


@app.get("/api/summary")
def summary(district: str = ""):
    rows = [r for r in _nb()["neighborhoods"] if not district or r["district"] == district]
    if not rows:
        raise HTTPException(404)
    area = sum(r["area_km2"] for r in rows)
    w = lambda k: sum(r[k] * r["area_km2"] for r in rows) / area
    ys = sorted(int(k) for k in rows[0]["series"])
    ser = {y: sum(r["series"][str(y)] * r["area_km2"] for r in rows) / area for y in ys}
    fut = {y: [sum(r["forecast"][str(y)][j] * r["area_km2"] for r in rows) / area for j in range(3)] for y in range(2026, 2031)}
    classes = []
    for c in range(5):
        rr = [r for r in rows if r["heat_class"] == c]
        classes.append({"cls": c, "n": len(rr), "area_km2": sum(r["area_km2"] for r in rr), "pct": sum(r["area_km2"] for r in rr) / area * 100})
    att = {k: sum(r["attribution"]["components"][k] * r["area_km2"] for r in rows) / area for k in rows[0]["attribution"]["components"]}
    tot = sum(r["attribution"]["total"] * r["area_km2"] for r in rows) / area
    return {"district": district or "Pilot alan", "area_km2": area, "lst": ser[ys[-1]], "series": ser, "forecast": fut,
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
    budget: float | None = None
    trees: int | None = None
    mode: str = "tree"
    assumptions: dict | None = None


@app.post("/api/scenario")
def run_scenario(s: ScenarioIn):
    r = scenario.run(budget=s.budget, trees=s.trees, mode=s.mode, assumptions=s.assumptions)
    layers.set_scenario(r["dT"]); layers._cache.clear()
    pts = np.argwhere(r["chosen"] == 1)
    lon = G.LON0 + (pts[:, 1] + .5) / G.W30 * (G.LON1 - G.LON0); lat = G.LAT1 - (pts[:, 0] + .5) / G.H30 * (G.LAT1 - G.LAT0)
    gj = {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [float(a), float(b)]},
                                                     "properties": {"dT": float(r["dT"][i, j])}} for (i, j), a, b in zip(pts[:600], lon[:600], lat[:600])]}
    return {"kpi": r["kpi"], "points": gj, "assumptions": r["assumptions"]}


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
