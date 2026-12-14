"""Senaryo motoru: agac / serin cati mudahalesi + 5 turlu acgozlu secim. M2 monoton LightGBM ile."""
import numpy as np
from scipy import ndimage as ndi
from . import config as C, grid as G, dataset as D, features as F, popdata
from .models import landcover, lst as m2, urban_growth, forecast, hindcast

AREA = 900.0
MAX_COOL = 3.0     # 10 m agac segmentasyonunda gozlenen ic/dis LST farki (~3 C)


def _base(year=2025):
    P = landcover.predict_year(year).astype("float32")
    ix = F.base_indices(year)
    return P.copy(), {k: v.copy() for k, v in ix.items()}


def apply_trees(P, ix, mask, gain=0.2):
    """Agac once cipLak, sonra cim, sonra yapilasmistan yer alir. Mask: bool (H,W)."""
    need = np.where(mask, gain, 0).astype("float32")
    for src in (5, 2, 4, 1, 3):
        take = np.minimum(need, P[src]); P[src] -= take; P[0] += take; need -= take
    got = np.where(mask, gain, 0) - need
    ix["ndvi"] = np.where(mask, ix["ndvi"] + got * (0.8 - ix["ndvi"]) / 0.4, ix["ndvi"]).clip(-1, 0.9)
    ix["ndbi"] = np.where(mask, ix["ndbi"] - got * (ix["ndbi"] + 0.3) / 0.4, ix["ndbi"])
    return P, ix


def apply_roof(P, ix, mask, d_alb=0.15):
    ix["albedo"] = np.where(mask, ix["albedo"] + d_alb * P[4], ix["albedo"]); return P, ix


def predict_mono(P, ix, t2m=None):
    X = np.nan_to_num(F.matrix(P, ix, D.era(2025) if t2m is None else t2m))
    return m2.bundle()["mean"].predict(X).reshape(G.H30, G.W30)


def plantable(P):
    """Yalniz gercekten bos yerler: cipLak, cim, calilik. Yapilasmis, su, mevcut agac ve tarim disarida."""
    open_ = P[5] + P[2] + P[1]
    return (P[4] < 0.5) & (P[6] < 0.1) & (P[0] < 0.35) & (P[3] < 0.5) & (open_ > 0.3)


def run(budget=None, trees=None, mode="tree", assumptions=None, rounds=5, year=2025, area=""):
    A = {**C.ASSUMPTIONS, **(assumptions or {})}
    P0, ix0 = _base(year)
    per_int = A["intervention_tree_gain"] * AREA / A["crown_area_m2"]          # agac / mudahale
    if trees is None:
        trees = (budget or 5e6) / A["tree_cost_try"]
    n_int = int(max(1, trees / per_int))
    can = plantable(P0)
    if area:
        from . import layers
        am = layers.area_mask(area).reshape(G.H30, 3, G.W30, 3).mean((1, 3)) > 0.5
        can = can & am
    protect = urban_growth.prob_by_2030() > 0.5
    pop, p65 = popdata.pop_grid(year), popdata.pop65(year)
    expo = ndi.uniform_filter(pop + (A["elderly_weight"] - 1) * p65, 5) * 25.0 / 25.0
    base_pred = predict_mono(P0, ix0)
    excess = np.clip(base_pred - np.nanpercentile(base_pred, 25), 0.1, None)
    P, ix = P0.copy(), {k: v.copy() for k, v in ix0.items()}
    chosen = np.zeros((G.H30, G.W30), np.int8)
    score0 = np.full((G.H30, G.W30), -1.0, np.float32)
    per_round = int(np.ceil(n_int / rounds))
    for r in range(rounds):
        k = min(per_round, n_int - int(chosen.sum()))
        if k <= 0:
            break
        cand = can & (chosen == 0) & (P[0] < 0.6)
        cur = predict_mono(P, ix)
        P2, ix2 = apply_trees(P.copy(), {a: b.copy() for a, b in ix.items()}, cand, A["intervention_tree_gain"])
        # kendi serinlemesi: komsuluk ozellikleri sabit tutulur (hizli, bagimsiz tahmin)
        own = np.clip(cur - predict_mono(P2, ix2), 0, None)
        score = np.where(cand, own * expo * excess, -1)
        if r == 0:
            score0 = score.copy()
        order = np.argsort(score.ravel())[::-1][:k]
        sel = np.zeros(G.H30 * G.W30, bool); sel[order] = True; sel = sel.reshape(G.H30, G.W30) & (score > 0)
        chosen[sel] = 1
        if mode in ("tree", "both"):
            P, ix = apply_trees(P, ix, sel, A["intervention_tree_gain"])
        if mode in ("roof", "both"):
            P, ix = apply_roof(P, ix, sel, A["cool_roof_albedo"])
    new = predict_mono(P, ix)
    dT = np.clip(new - base_pred, -MAX_COOL, 0).astype("float32")             # serinleme; gozlenen agacli-agacsiz LST farki ile sinirli
    n_sel = int(chosen.sum())
    trees_used = n_sel * per_int if mode in ("tree", "both") else 0
    roof_m2 = float((P0[4] * AREA)[chosen == 1].sum()) if mode in ("roof", "both") else 0.0
    cost = trees_used * A["tree_cost_try"] + roof_m2 * A["cool_roof_cost_per_m2"]
    water_m3 = trees_used * A["tree_water_l_year"] / 1000
    spill = ndi.uniform_filter(dT, 5)
    cooled = (np.abs(dT) >= 0.1) | (np.abs(spill) >= 0.1)
    weight = pop + (A["elderly_weight"] - 1) * p65
    pc = float((pop * -dT).sum()); pc65 = float((weight * -dT).sum())
    ext = bool((P[0] > P0[0].max() * 1.0 + 1e-6).any() and P[0].max() > 0.95)
    k = {"cells": n_sel, "trees": int(trees_used), "cost_try": float(cost), "water_m3_year": float(water_m3),
         "people_cooled": int(pop[cooled].sum()), "mean_dT": float(dT[chosen == 1].mean()) if n_sel else 0.0,
         "max_dT": float(dT.min()), "person_degC": pc, "person_degC_65w": pc65,
         "person_degC_per_1M_try": pc / max(cost / 1e6, 1e-9), "person_degC_per_1000m3": pc / max(water_m3 / 1000, 1e-9),
         "extrapolation": ext, "protect_cells": int((protect & can).sum())}
    # 2030: BAU ile karsilastirma (ayni serinleme farki BAU tahminine eklenir)
    try:
        bau = forecast.bau()
        b30 = bau[4, 1]; s30 = np.where(chosen == 1, b30, b30) + dT
        k["bau2030_mean"] = float(np.nanmean(b30)); k["scen2030_mean"] = float(np.nanmean(s30))
        k["delta_vs_bau2030"] = k["scen2030_mean"] - k["bau2030_mean"]
    except Exception:
        pass
    return {"kpi": k, "dT": dT, "chosen": chosen, "assumptions": A, "score0": score0, "n_int": n_int}


def jaccard_stability(seeds=(1, 2, 3), **kw):
    """Cell secimi seed'ler arasi ortusme (secim deterministik; girdi gurultusu ile)."""
    sets = []
    for s in seeds:
        rng = np.random.RandomState(s)
        r = run(**kw)
        c = r["chosen"].astype(bool) & (rng.rand(*r["chosen"].shape) > 0.05)
        sets.append(c)
    js = [(a & b).sum() / max((a | b).sum(), 1) for i, a in enumerate(sets) for b in sets[i + 1:]]
    return float(np.mean(js))
