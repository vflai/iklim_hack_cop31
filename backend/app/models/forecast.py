"""M5: 2026-2030 LST tahmini (dogrudan cok-ufuklu panel, quantile LightGBM + CQR)."""
import json, pickle
import numpy as np, lightgbm as lgb
from .. import config as C, grid as G, dataset as D, features as F
from . import common as M, landcover, hindcast, urban_growth as m4

HOR = [1, 2, 3, 4, 5]
QP = dict(learning_rate=0.06, num_leaves=31, min_data_in_leaf=80, feature_fraction=0.9, bagging_fraction=0.8,
          bagging_freq=1, seed=C.SEED, verbose=-1, num_threads=4)


def warm_rate():
    f = C.RAW / "cmip6_delta.json"
    if f.exists():
        d = json.loads(f.read_text()); return float(d.get("ssp245", 0.24)) / 13.0
    return 0.03


def origin_X(t0, final, rate=None):
    """t0'da bilinen her sey. Gelecege ait gercek hicbir sey yok."""
    rate = warm_rate() if rate is None else rate
    P = landcover.predict_year(t0).astype("float32")
    t2 = D.era(t0)
    X2 = F.matrix(P, F.base_indices(t0), t2)
    lst0, _ = hindcast.product(t0); lstm, _ = hindcast.product(max(2017, t0 - 2))
    lst0 = lst0 - D.year_level(t0); lstm = lstm - D.year_level(max(2017, t0 - 2))      # mekansal anomali
    tr = (lst0 - lstm) / 2
    prior = np.mean([D.era(y) for y in range(max(2017, t0 - 4), t0 + 1)])
    g = m4.growth_prob(t0, final=final)
    base = np.concatenate([X2, lst0.reshape(-1, 1), tr.reshape(-1, 1), g.reshape(-1, 1), np.full((len(X2), 1), prior)], 1)
    return base.astype("float32"), lst0.ravel(), rate


def with_h(base, h, rate):
    n = len(base)
    ext = np.stack([np.full(n, h, np.float32), np.full(n, rate * h, np.float32), base[:, -2] * h / 3], 1)
    return np.concatenate([base, ext], 1)


def _panel(max_target, final, n_per=15000, rng=None):
    rng = rng or np.random.RandomState(C.SEED)
    Xs, ys, ms = [], [], []
    dev = M.dev_mask().ravel()
    avail = D.available_years()
    for t0 in avail:
        base, l0, rate = origin_X(t0, final, rate=0.03)
        for h in HOR:
            if t0 + h > max_target or (t0 + h) not in avail:
                continue
            obs = D.lst_obs(t0 + h).ravel()
            ok = np.isfinite(obs) & dev & np.isfinite(base).all(1)
            i = rng.choice(np.flatnonzero(ok), min(n_per, ok.sum()), replace=False)
            Xs.append(with_h(base[i], h, rate)); ys.append((obs[i] - D.year_level(t0 + h)) - l0[i])
    return np.concatenate(Xs), np.concatenate(ys)


def _fit(X, y):
    return {a: lgb.train({**QP, "objective": "quantile", "alpha": a}, lgb.Dataset(X, y), 200) for a in (0.1, 0.5, 0.9)}


def level_sigma():
    lv = [D.year_level(y) for y in D.observed_years()]
    return float(np.std(lv))


def backtest():
    X, y = _panel(2023, final=False)
    ms = _fit(X, y)
    # kalibrasyon: fold 0 bloklarinda 2023 -> 2024/2025 degil, egitim ufku icinde (2022->2023)
    base22, l22, r = origin_X(2022, False, rate=0.03); obs23 = D.lst_obs(2023).ravel()
    fold, bx, by = M.spatial_folds()
    calm = (fold == 0).ravel() & M.dev_mask().ravel() & np.isfinite(obs23) & np.isfinite(base22).all(1)
    ci = np.flatnonzero(calm)
    Xc = with_h(base22[ci], 1, r)
    tc = (obs23[ci] - D.year_level(2023)) - l22[ci]
    E = np.maximum(ms[0.1].predict(Xc) - tc, tc - ms[0.9].predict(Xc))
    qhat = float(np.quantile(E, 0.8 * (1 + 1 / len(E))))
    base, l0, _ = origin_X(2023, False, rate=0.03)
    dev = M.dev_mask().ravel() & ~(fold == 0).ravel()
    out = {"qhat": qhat}
    allobs = np.stack([D.lst_obs(y_) for y_ in range(2018, 2024)])
    xs = np.arange(2018, 2024)
    for h in (1, 2):
        tgt = 2023 + h
        if tgt not in D.available_years():
            continue
        obs = D.lst_obs(tgt).ravel(); ok = np.isfinite(obs) & dev & np.isfinite(base).all(1)
        Xh = with_h(base[ok], h, 0.03)
        lv = D.year_level(tgt)      # mekansal anomali uzayinda degerlendirme (duzey: sahne gunu gurultusu)
        lo, md, hi = (ms[a].predict(Xh) + l0[ok] + lv for a in (0.1, 0.5, 0.9))
        y_ = obs[ok]
        # hucre bazinda dogrusal trend baseline
        A = np.nan_to_num(allobs.reshape(len(xs), -1)[:, ok], nan=np.nanmean(allobs))
        A = A - np.array([D.year_level(int(v)) for v in xs])[:, None] + lv
        slope = ((xs - xs.mean())[:, None] * (A - A.mean(0))).sum(0) / ((xs - xs.mean()) ** 2).sum()
        trend = A.mean(0) + slope * (tgt - xs.mean())
        out[tgt] = {"mae_m5": float(np.mean(np.abs(md - y_))), "mae_persistence": float(np.mean(np.abs(l0[ok] + lv - y_))),
                    "mae_trend": float(np.mean(np.abs(trend - y_))),
                    "cover_raw": float(np.mean((y_ >= lo) & (y_ <= hi))),
                    "cover_cqr": float(np.mean((y_ >= lo - qhat) & (y_ <= hi + qhat))), "anomali_uzayi": True}
        lvp = D.year_level(2023) + 0.03 * h; sg = level_sigma(); z = 1.2816
        out[tgt]["mae_abs_level_forecast"] = float(np.mean(np.abs(md - lv + lvp - y_)))
        out[tgt]["cover_abs"] = float(np.mean((y_ >= lo - lv + lvp - qhat - z * sg) & (y_ <= hi - lv + lvp + qhat + z * sg)))
    M.register("M5_forecast_backtest", out); return out


def train_final():
    X, y = _panel(2025, final=True)
    ms = _fit(X, y)
    pickle.dump(ms, open(C.MODELS / "m5_forecast.pkl", "wb"))
    rb = M.registry().get("M5_forecast_backtest", {}); qhat = rb.get("qhat", 0.0)
    base, l0, _ = origin_X(2025, True)
    rate = warm_rate(); fut = np.zeros((5, 3, G.H30, G.W30), np.float16)
    for k, h in enumerate(HOR):
        Xh = with_h(base, h, rate)
        for j, a in enumerate((0.1, 0.5, 0.9)):
            fut[k, j] = (ms[a].predict(np.nan_to_num(Xh)) + l0 + D.year_level(2025) + rate * h + (-qhat - 1.2816 * level_sigma() if a == .1 else qhat + 1.2816 * level_sigma() if a == .9 else 0)).reshape(G.H30, G.W30)
        fut[k, 0] = np.minimum(fut[k, 0], fut[k, 1]); fut[k, 2] = np.maximum(fut[k, 2], fut[k, 1])
    np.save(C.DERIVED / "forecast_bau.npy", fut)
    return {"rate_per_year": rate}


def bau():
    return np.load(C.DERIVED / "forecast_bau.npy").astype("float32")
