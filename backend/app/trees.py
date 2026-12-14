"""10 m ağaç segmentasyonu (M1 pikselde uygulanır) ve ağacın serinletme etkisi."""
import json
import numpy as np
from scipy import ndimage as ndi
from . import config as C, grid as G, dataset as D
from .models import landcover, downscale, hindcast

YEAR = 2025


def mask10(year=YEAR):
    f = C.DERIVED / f"trees10_{year}.npy"
    if f.exists():
        return np.load(f)
    d = downscale.s2_10(year)
    ix = D.indices(d)
    nb = lambda a: ndi.uniform_filter(a, 3)
    cols = {**d, **ix, "ndvi_n": nb(ix["ndvi"]), "ndbi_n": nb(ix["ndbi"]), "alb_n": nb(ix["albedo"])}
    X = np.stack([cols[k] for k in landcover.FEATS], -1).reshape(-1, len(landcover.FEATS))
    p = landcover.model().predict(X)[:, 0].reshape(G.H10, G.W10)
    m = ndi.binary_opening(ndi.uniform_filter(p, 3) > 0.45, iterations=1)
    np.save(f, m); return m


def effect(year=YEAR):
    f = C.DERIVED / f"tree_effect_{year}.json"
    if f.exists():
        return json.loads(f.read_text())
    m = mask10(year)
    lst, _ = hindcast.product(year)
    l10 = downscale.lst10(year, lst).astype("float32")
    dist = ndi.distance_transform_edt(~m) * 10
    inside = l10[m]
    edges = [(0, 20), (20, 50), (50, 100), (100, 200), (200, 1e9)]
    prof = [{"label": f"{int(a)}–{int(b)} m" if b < 1e8 else ">200 m", "lst": float(np.nanmean(l10[(dist > a) & (dist <= b) & ~m]))} for a, b in edges]
    lab, n = ndi.label(m)
    sizes = ndi.sum(m, lab, range(1, n + 1)) * 100        # m2
    ring = (dist > 10) & (dist <= 60)
    classes = []
    for name, lo, hi in (("Küçük (<500 m²)", 0, 500), ("Orta (500–5.000 m²)", 500, 5000), ("Büyük (>5.000 m²)", 5000, 1e12)):
        ids = np.flatnonzero((sizes >= lo) & (sizes < hi)) + 1
        if len(ids) == 0:
            classes.append({"name": name, "n": 0}); continue
        sel = np.isin(lab, ids)
        near = ndi.binary_dilation(sel, iterations=6) & ring & ~m
        classes.append({"name": name, "n": int(len(ids)), "area_ha": float(sizes[ids - 1].sum() / 1e4),
                        "inside": float(np.nanmean(l10[sel])), "around": float(np.nanmean(l10[near])),
                        "cooling": float(np.nanmean(l10[near]) - np.nanmean(l10[sel]))})
    out = {"year": year, "coverage_pct": float(m.mean() * 100), "segments": int(n), "area_ha": float(m.sum() * 100 / 1e4),
           "inside_mean": float(np.nanmean(inside)), "outside_mean": float(np.nanmean(l10[~m])),
           "cooling_inside_vs_outside": float(np.nanmean(l10[~m]) - np.nanmean(inside)), "profile": prof, "classes": classes}
    f.write_text(json.dumps(out)); return out
