"""M4: kentsel buyume olasiligi (3 yillik pencere)."""
import pickle
import numpy as np, lightgbm as lgb
from scipy import ndimage as ndi
from sklearn.metrics import roc_auc_score, average_precision_score
from .. import config as C, grid as G, dataset as D
from . import common as M, landcover

H = 3
FN = ["dist_built", "built90", "built270", "trend", "slope", "grass", "bare", "crop", "tree", "dist_water"]
PR = dict(objective="binary", learning_rate=0.06, num_leaves=15, min_data_in_leaf=80, feature_fraction=0.9,
          seed=C.SEED, verbose=-1, num_threads=4, scale_pos_weight=3)


def built(y):
    return landcover.predict_year(y).astype("float32")[4]


def feats(t):
    Pt = landcover.predict_year(t).astype("float32")
    b = Pt[4]; b0 = built(max(2017, t - 2))
    dist = ndi.distance_transform_edt(b < 0.5) * 30
    X = np.stack([dist, D.nbhd(b, 1), D.nbhd(b, 4), D.nbhd(b - b0, 2), D.slope(), Pt[2], Pt[5], Pt[3], Pt[0],
                  D.water_distance(Pt[6])], -1).reshape(-1, len(FN)).astype("float32")
    return X, (b < 0.5).ravel()


def labels(t):
    return (built(t + H) >= 0.5).ravel()


def _rows(ts):
    Xs, ys = [], []
    dev = M.dev_mask().ravel()
    for t in ts:
        X, cand = feats(t); y = labels(t)
        m = cand & dev & np.isfinite(X).all(1)
        Xs.append(X[m]); ys.append(y[m])
    return np.concatenate(Xs), np.concatenate(ys)


def train(final=False):
    avail = [y for y in D.available_years()]
    ts_train = [t for t in avail if t + H <= (2025 if final else 2021)]
    X, y = _rows(ts_train)
    model = lgb.train(PR, lgb.Dataset(X, y), 200)
    out = {"train_origins": ts_train, "n": int(len(y)), "pos_rate": float(y.mean())}
    if not final:
        Xt, yt = _rows([2022])
        p = model.predict(Xt); base = -Xt[:, 0]
        out |= {"roc_auc": float(roc_auc_score(yt, p)), "pr_auc": float(average_precision_score(yt, p)),
                "pr_auc_baseline_dist": float(average_precision_score(yt, base)),
                "base_rate": float(yt.mean()), "test": "2022->2025"}
        pickle.dump(model, open(C.MODELS / "m4_growth_backtest.pkl", "wb"))
        M.register("M4_growth", out)
    else:
        pickle.dump(model, open(C.MODELS / "m4_growth.pkl", "wb"))
    return out


def growth_prob(t, final=True):
    f = C.DERIVED / f"growth_{t}_{int(final)}.npy"
    if f.exists():
        return np.load(f)
    mp = C.MODELS / ("m4_growth.pkl" if final else "m4_growth_backtest.pkl")
    model = pickle.load(open(mp, "rb"))
    X, cand = feats(t)
    p = np.where(cand, model.predict(np.nan_to_num(X)), 1.0).astype("float32").reshape(G.H30, G.W30)
    p[~cand.reshape(G.H30, G.W30)] = 0
    np.save(f, p); return p


def prob_by_2030(t=2025):
    p = growth_prob(t)
    return (1 - (1 - p) ** ((2030 - t) / H)).astype("float32")
