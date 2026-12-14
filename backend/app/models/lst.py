"""M2: yuzey sicakligi (LightGBM monoton + CatBoost, mekansal CV, CQR)."""
import pickle, json
import numpy as np, lightgbm as lgb
import optuna
from sklearn.linear_model import LinearRegression
from catboost import CatBoostRegressor
from .. import config as C, grid as G, dataset as D, features as F
from . import common as M, landcover

optuna.logging.set_verbosity(optuna.logging.WARNING)
BASE = dict(objective="regression", learning_rate=0.06, num_leaves=31, min_data_in_leaf=60, feature_fraction=0.9,
            bagging_fraction=0.8, bagging_freq=1, seed=C.SEED, verbose=-1, num_threads=4, monotone_constraints=F.MONO_VEC)


def build_table(years):
    """Her yil icin X (H*W,F), y (H*W) ve yil vektoru."""
    Xs, ys, yr = [], [], []
    for y in years:
        P = landcover.predict_year(y).astype("float32")
        X = F.matrix(P, F.base_indices(y), D.era(y)); Xs.append(X)
        ys.append(D.lst_obs(y).ravel()); yr.append(np.full(len(X), y))
    return np.concatenate(Xs), np.concatenate(ys), np.concatenate(yr)


def _tune(X, y, rng, n_trials=8):
    idx = rng.choice(len(X), min(len(X), 30000), replace=False)
    cut = len(idx) // 2
    a, b = idx[:cut], idx[cut:]

    def obj(t):
        p = BASE | dict(num_leaves=t.suggest_int("num_leaves", 15, 63), min_data_in_leaf=t.suggest_int("mdl", 30, 200),
                        learning_rate=t.suggest_float("lr", 0.03, 0.12, log=True), lambda_l2=t.suggest_float("l2", 0, 10))
        m = lgb.train(p, lgb.Dataset(X[a], y[a]), 200)
        return float(np.mean(np.abs(m.predict(X[b]) - y[b])))
    st = optuna.create_study(sampler=optuna.samplers.TPESampler(seed=C.SEED)); st.optimize(obj, n_trials=n_trials)
    bp = st.best_params
    return BASE | dict(num_leaves=bp["num_leaves"], min_data_in_leaf=bp["mdl"], learning_rate=bp["lr"], lambda_l2=bp["l2"])


def _fit(X, y, params, nr=250):
    return lgb.train(params, lgb.Dataset(X, y), nr)


def train(years=None, n_trials=8):
    years = years or D.available_years()
    X, y, yr = build_table(years)
    N = G.H30 * G.W30
    ok = np.isfinite(y) & np.isfinite(X).all(1)
    dev = np.tile(M.dev_mask().ravel(), len(years)) & ok
    fold, bx, by = M.spatial_folds()
    rng = np.random.RandomState(C.SEED)
    res = {"lgb": [], "cat": [], "blend": [], "lin": [], "cov": [], "width": []}
    for f in range(5):
        tr, te = M.train_test_masks(fold, bx, by, f)
        trf = np.tile(tr.ravel(), len(years)) & dev; tef = np.tile(te.ravel(), len(years)) & dev
        M.assert_no_vault(trf[:N])
        i = rng.choice(np.flatnonzero(trf), min(60000, trf.sum()), replace=False)
        params = _tune(X[i], y[i], rng, n_trials)
        ml = _fit(X[i], y[i], params)
        mc = CatBoostRegressor(iterations=300, depth=6, learning_rate=0.08, random_seed=C.SEED, verbose=0, thread_count=4).fit(X[i], y[i])
        j = rng.choice(np.flatnonzero(tef), min(30000, tef.sum()), replace=False)
        pl, pc = ml.predict(X[j]), mc.predict(X[j])
        res["lgb"].append(M.metrics_reg(y[j], pl)); res["cat"].append(M.metrics_reg(y[j], pc))
        res["blend"].append(M.metrics_reg(y[j], .5 * pl + .5 * pc))
        lin = LinearRegression().fit(X[i][:, [F.NAMES.index("t2m"), F.NAMES.index("built")]], y[i])
        res["lin"].append(M.metrics_reg(y[j], lin.predict(X[j][:, [F.NAMES.index("t2m"), F.NAMES.index("built")]])))
    agg = {k: {m: [float(np.mean([r[m] for r in v])), float(np.std([r[m] for r in v]))] for m in ("mae", "r2")}
           for k, v in res.items() if k in ("lgb", "cat", "blend", "lin")}
    # leave-one-year-out (tek yil icin hizli: son yil)
    loyo = {}
    for ty in (years[0], years[-1]):
        trf = (yr != ty) & dev & (~M.vault_buffer_mask().ravel().repeat(1).take(np.arange(len(yr)) % N))
        tef = (yr == ty) & dev
        i = rng.choice(np.flatnonzero(trf), 60000, replace=False)
        m = _fit(X[i], y[i], BASE)
        j = rng.choice(np.flatnonzero(tef), min(20000, tef.sum()), replace=False)
        loyo[int(ty)] = M.metrics_reg(y[j], m.predict(X[j]))
    # nihai model + CQR (kalibrasyon: fold 0 bloklari)
    cal_te, _ = M.train_test_masks(fold, bx, by, 0)[1], None
    calf = np.tile(cal_te.ravel(), len(years)) & dev
    trf = np.tile(~M.vault_buffer_mask().ravel() & ~cal_te.ravel(), len(years)) & ok
    i = rng.choice(np.flatnonzero(trf), 80000, replace=False)
    best = _tune(X[i], y[i], rng, n_trials)
    mean = _fit(X[i], y[i], best, 300)
    cat = CatBoostRegressor(iterations=300, depth=6, learning_rate=0.08, random_seed=C.SEED, verbose=0, thread_count=4).fit(X[i], y[i])
    lo = _fit(best | dict(objective="quantile", alpha=0.1, monotone_constraints=[0] * len(F.NAMES)), X[i], y[i]) if False else \
        lgb.train({**best, "objective": "quantile", "alpha": 0.1, "monotone_constraints": [0] * len(F.NAMES)}, lgb.Dataset(X[i], y[i]), 250)
    hi = lgb.train({**best, "objective": "quantile", "alpha": 0.9, "monotone_constraints": [0] * len(F.NAMES)}, lgb.Dataset(X[i], y[i]), 250)
    c = rng.choice(np.flatnonzero(calf), min(20000, calf.sum()), replace=False)
    half = len(c) // 2
    E = np.maximum(lo.predict(X[c[:half]]) - y[c[:half]], y[c[:half]] - hi.predict(X[c[:half]]))
    qhat = float(np.quantile(E, min(1.0, 0.8 * (1 + 1 / len(E)))))
    cv = c[half:]
    cover = float(np.mean((y[cv] >= lo.predict(X[cv]) - qhat) & (y[cv] <= hi.predict(X[cv]) + qhat)))
    # kasa (tek sefer)
    vf = np.tile(M.vault_mask().ravel(), len(years)) & ok
    v = rng.choice(np.flatnonzero(vf), min(30000, vf.sum()), replace=False)
    pv = .5 * mean.predict(X[v]) + .5 * cat.predict(X[v])
    out = {"cv": agg, "loyo": loyo, "cqr_qhat": qhat, "cqr_coverage": cover, "vault": M.metrics_reg(y[v], pv),
           "n_trials": n_trials, "years": list(map(int, years))}
    pickle.dump({"mean": mean, "cat": cat, "lo": lo, "hi": hi, "qhat": qhat}, open(C.MODELS / "m2_lst.pkl", "wb"))
    M.register("M2_lst", out)
    return out


_m = None
def bundle():
    global _m
    if _m is None:
        _m = pickle.load(open(C.MODELS / "m2_lst.pkl", "rb"))
    return _m


def predict(X, interval=False):
    b = bundle()
    p = .5 * b["mean"].predict(X) + .5 * b["cat"].predict(X)
    if not interval:
        return p
    return p, b["lo"].predict(X) - b["qhat"], b["hi"].predict(X) + b["qhat"]
