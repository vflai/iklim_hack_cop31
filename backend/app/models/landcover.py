"""M1: LightGBM piksel siniflandirici (7 sinif)."""
import json, pickle
import numpy as np, lightgbm as lgb
from scipy import ndimage as ndi
from sklearn.metrics import accuracy_score, f1_score
from .. import config as C, grid as G, dataset as D, open_data
from . import common as M

CLASSES = ["agac", "cali", "cim", "tarim", "yapilasmis", "cipLak", "su"]
FEATS = ["b2", "b3", "b4", "b8", "b11", "b12", "ndvi", "ndbi", "ndwi", "albedo", "ndvi_n", "ndbi_n", "alb_n"]
PARAMS = dict(objective="multiclass", num_class=7, learning_rate=0.08, num_leaves=31, min_data_in_leaf=40,
              feature_fraction=0.9, bagging_fraction=0.8, bagging_freq=1, seed=C.SEED, verbose=-1, num_threads=4)


def features(year):
    d = D.s2(year); ix = D.indices(d)
    f = {k: d[k] for k in D.BANDS} | ix
    f["ndvi_n"] = ndi.uniform_filter(np.nan_to_num(ix["ndvi"]), 3)
    f["ndbi_n"] = ndi.uniform_filter(np.nan_to_num(ix["ndbi"]), 3)
    f["alb_n"] = ndi.uniform_filter(np.nan_to_num(ix["albedo"]), 3)
    X = np.stack([f[k] for k in FEATS], -1).reshape(-1, len(FEATS))
    return X


def labels():
    wc = open_data.worldcover()
    h, w = G.H30 * 3, G.W30 * 3
    oh = np.stack([(wc[:h, :w] == c).astype("float32") for c in range(7)])
    oh = oh.reshape(7, G.H30, 3, G.W30, 3).mean((2, 4))
    return oh.argmax(0).ravel()


def _sample(mask, n, rng):
    idx = np.flatnonzero(mask)
    return rng.choice(idx, min(n, len(idx)), replace=False)


def ndvi_baseline(X):
    nd = X[:, FEATS.index("ndvi")]; nw = X[:, FEATS.index("ndwi")]
    out = np.full(len(X), 4)
    out[nd > 0.55] = 0; out[(nd > 0.35) & (nd <= 0.55)] = 2; out[(nd > 0.2) & (nd <= 0.35)] = 3
    out[(nd < 0.1) & (X[:, FEATS.index("ndbi")] > 0.0)] = 5; out[nw > 0.2] = 6
    return out


def train(nrounds=150):
    X = features(2021); y = labels()
    ok = np.isfinite(X).all(1)
    dev = M.dev_mask().ravel() & ok
    fold, bx, by = M.spatial_folds()
    rng = np.random.RandomState(C.SEED)
    accs, base_accs, f1s = [], [], []
    for f in range(5):
        tr, te = M.train_test_masks(fold, bx, by, f)
        tr = tr.ravel() & dev; te = te.ravel() & dev
        M.assert_no_vault(tr)
        i = _sample(tr, 40000, rng)
        m = lgb.train(PARAMS, lgb.Dataset(X[i], y[i]), nrounds)
        j = _sample(te, 30000, rng)
        p = m.predict(X[j]).argmax(1)
        accs.append(accuracy_score(y[j], p)); base_accs.append(accuracy_score(y[j], ndvi_baseline(X[j])))
        f1s.append(f1_score(y[j], p, average=None, labels=range(7), zero_division=0))
    i = _sample(dev, 80000, rng)
    model = lgb.train(PARAMS, lgb.Dataset(X[i], y[i]), nrounds)
    pickle.dump(model, open(C.MODELS / "m1_landcover.pkl", "wb"))
    # kasa: tek seferlik rapor
    v = M.vault_mask().ravel() & ok
    jv = _sample(v, 30000, rng)
    vault_acc = accuracy_score(y[jv], model.predict(X[jv]).argmax(1))
    res = {"cv_accuracy": [float(np.mean(accs)), float(np.std(accs))],
           "baseline_accuracy": float(np.mean(base_accs)),
           "f1_per_class": dict(zip(CLASSES, map(float, np.mean(f1s, 0)))), "vault_accuracy": float(vault_acc)}
    M.register("M1_landcover", res)
    return res


_model = None
def model():
    global _model
    if _model is None:
        _model = pickle.load(open(C.MODELS / "m1_landcover.pkl", "rb"))
    return _model


def predict_year(year):
    """(7,H,W) float16 sinif olasiliklari; diske onbellekler."""
    f = C.DERIVED / f"lc_{year}.npy"
    if f.exists():
        return np.load(f)
    X = features(year); ok = np.isfinite(X).all(1)
    P = np.zeros((len(X), 7), np.float32); P[:, 4] = 1
    P[ok] = model().predict(X[ok])
    out = P.T.reshape(7, G.H30, G.W30).astype("float16")
    np.save(f, out); return out


def consistency(years):
    """Mantiksiz gecis orani: su->yapilasmis->su ya da yapilasmis->agac->yapilasmis."""
    cls = [predict_year(y).argmax(0) for y in years]
    bad = 0; tot = 0
    for a, b, c in zip(cls, cls[1:], cls[2:]):
        flip = (a == c) & (a != b)
        bad += int(flip.sum()); tot += a.size
    return bad / max(tot, 1)
