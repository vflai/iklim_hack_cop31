"""M6: geriye donuk yeniden olusturma + eksik piksel doldurma."""
import numpy as np, lightgbm as lgb
from .. import config as C, grid as G, dataset as D, features as F
from . import common as M, landcover, lst as m2


def m2_predict_year(year):
    P = landcover.predict_year(year).astype("float32")
    X = F.matrix(P, F.base_indices(year), D.era(year))
    return m2.predict(np.nan_to_num(X)).reshape(G.H30, G.W30).astype("float32")


def product(year):
    """(lst, observed_mask): gozlem varsa gozlem, yoksa M2 tahmini (M6)."""
    f = C.DERIVED / f"lstp_{year}.npz"
    if f.exists():
        z = np.load(f); return z["lst"], z["obs"]
    pred = m2_predict_year(year)
    try:
        obs = D.lst_obs(year)
    except Exception:
        obs = np.full(pred.shape, np.nan, np.float32)
    ok = np.isfinite(obs)
    lvl = D.year_level(year) if ok.sum() > 100 else float(np.nanmedian(pred))
    lst = np.where(ok, obs, pred + lvl).astype("float32")
    np.savez_compressed(f, lst=lst, obs=ok); return lst, ok


def evaluate(train_years=(2023, 2024, 2025), test_years=(2017, 2018, 2019, 2020)):
    """Ters backtest: yalnizca yeni yillarla egit, eski yillari gozleme karsi yeniden olustur."""
    avail = D.available_years()
    tr = [y for y in train_years if y in avail]; te = [y for y in test_years if y in avail]
    if not te:
        return {"note": "test yillari icin gozlem yok"}
    X, y, _ = m2.build_table(tr)
    ok = np.isfinite(y) & np.isfinite(X).all(1) & np.tile(M.dev_mask().ravel(), len(tr))
    rng = np.random.RandomState(C.SEED); i = rng.choice(np.flatnonzero(ok), min(80000, ok.sum()), replace=False)
    model = lgb.train(m2.BASE, lgb.Dataset(X[i], y[i]), 250)
    Xt, yt, _ = m2.build_table(te)
    okt = np.isfinite(yt) & np.isfinite(Xt).all(1) & np.tile(M.dev_mask().ravel(), len(te))
    p = model.predict(Xt[okt])
    # baseline: egitim yillarinin hucre ortalamasi (yil ortalamasina gore sapma yok)
    cellmean = np.nanmean(np.stack([D.lst_obs(y_) - D.year_level(y_) for y_ in tr]), 0).ravel()
    base = np.tile(cellmean - np.nanmedian(cellmean), len(te))[okt]
    bias = np.nanmedian(yt[okt] - p)
    out = {"mae": float(np.mean(np.abs(p - yt[okt]))), "mae_bias_corrected": float(np.mean(np.abs(p + bias - yt[okt]))),
           "mae_baseline_cellmean": float(np.nanmean(np.abs(base - yt[okt]))), "train": tr, "test": te}
    M.register("M6_hindcast", out); return out
