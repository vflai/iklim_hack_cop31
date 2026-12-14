"""M7: iki yil arasi isinmanin SHAP ile bilesenlere ayrilmasi."""
import numpy as np
from .. import grid as G, dataset as D, features as F
from . import landcover, lst as m2


def _contrib(year, mask):
    P = landcover.predict_year(year).astype("float32")
    X = np.nan_to_num(F.matrix(P, F.base_indices(year), D.era(year)))[mask.ravel()]
    return m2.bundle()["mean"].predict(X, pred_contrib=True)


def explain(year_a, year_b, mask=None):
    mask = np.ones((G.H30, G.W30), bool) if mask is None else mask
    ca, cb = _contrib(year_a, mask), _contrib(year_b, mask)
    d = (cb - ca).mean(0)                        # son sutun = taban deger (farki 0)
    groups = {g: float(sum(d[F.NAMES.index(n)] for n in ns)) for g, ns in F.LAND_GROUPS.items()}
    used = {n for ns in F.LAND_GROUPS.values() for n in ns}
    groups["diger"] = float(sum(d[i] for i, n in enumerate(F.NAMES) if n not in used))
    total = float((cb.sum(1) - ca.sum(1)).mean())
    return {"components": groups, "total": total, "sum_components": float(sum(groups.values()))}
