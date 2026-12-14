"""M3: termal keskinlestirme 30 m -> 10 m (TsHARP mantigi, LightGBM + artik)."""
import numpy as np, lightgbm as lgb, rasterio
from scipy import ndimage as ndi
from .. import config as C, grid as G, dataset as D
from . import common as M

FE = ["b3", "b4", "b8", "b11", "b12", "ndvi", "ndbi", "ndwi", "albedo"]
P = dict(objective="regression", learning_rate=0.08, num_leaves=31, min_data_in_leaf=50, seed=C.SEED, verbose=-1, num_threads=4)


def s2_10(year):
    with rasterio.open(C.RAW / f"s2_{year}.tif") as r:
        a = r.read().astype("float32")
    d = {k: a[i] for i, k in enumerate(D.BANDS)}
    for k in d:
        d[k] = np.where(np.isfinite(d[k]), d[k], np.nanmedian(d[k]))
    d.update(D.indices(d)); return d


def _stack(d):
    return np.stack([d[k] for k in FE], -1)


def _agg(a, k):
    h, w = a.shape[0] // k * k, a.shape[1] // k * k
    with np.errstate(all="ignore"):
        return np.nanmean(a[:h, :w].reshape(h // k, k, w // k, k, -1), axis=(1, 3)) if a.ndim == 3 else \
            np.nanmean(a[:h, :w].reshape(h // k, k, w // k, k), axis=(1, 3))


def evaluate(test_year):
    """Artik duzeltmesi YOK; 90 m'ye toplanmis girdi, bagimsiz yil, 30 m gozleme karsi."""
    yrs = [y for y in D.available_years() if y != test_year]
    Xtr, ytr = [], []
    for y in yrs:
        f = _agg(_stack(D.indices(D.s2(y)) | D.s2(y)), 3) if False else None
    def f30(y):
        d = D.s2(y); d = d | D.indices(d)
        return np.stack([np.nan_to_num(d[k]) for k in FE], -1)
    for y in yrs:
        X = _agg(f30(y), 3); l = _agg(D.lst_obs(y), 3)           # 90 m
        m = np.isfinite(l); Xtr.append(X[m]); ytr.append(l[m])
    model = lgb.train(P, lgb.Dataset(np.concatenate(Xtr), np.concatenate(ytr)), 200)
    obs30 = D.lst_obs(test_year); h, w = obs30.shape[0] // 3 * 3, obs30.shape[1] // 3 * 3
    coarse = _agg(obs30, 3)                                       # 90 m "uydu" girdisi
    x30 = f30(test_year)[:h, :w]
    pred30 = model.predict(x30.reshape(-1, len(FE))).reshape(h, w)
    pred_c = _agg(pred30, 3)
    pred30 = pred30 + (np.nanmean(coarse) - np.nanmean(pred_c)); pred_c = _agg(pred30, 3)
    res = ndi.zoom(np.nan_to_num(coarse - pred_c), 3, order=1)[:h, :w]
    ml = pred30 + res * 0                                         # artiksiz
    ml_res = pred30 + res
    bil = ndi.zoom(np.nan_to_num(coarse, nan=float(np.nanmean(coarse))), 3, order=1)[:h, :w]
    m = np.isfinite(obs30[:h, :w]) & M.dev_mask()[:h, :w]
    out = {"mae_ml_no_residual": float(np.mean(np.abs(ml[m] - obs30[:h, :w][m]))),
           "mae_ml_residual": float(np.mean(np.abs(ml_res[m] - obs30[:h, :w][m]))),
           "mae_bilinear": float(np.mean(np.abs(bil[m] - obs30[:h, :w][m]))), "test_year": test_year}
    M.register("M3_downscale", out); return out


def lst10(year, lst30):
    """Gozlem/dolgu LST 30 m -> 10 m."""
    f = C.DERIVED / f"lst10_{year}.npy"
    if f.exists():
        return np.load(f)
    d = D.s2(year); d = d | D.indices(d)
    X30 = np.stack([np.nan_to_num(d[k]) for k in FE], -1)
    ok = np.isfinite(lst30)
    model = lgb.train(P, lgb.Dataset(X30[ok], lst30[ok]), 200)
    d10 = s2_10(year); X10 = _stack(d10)
    p10 = model.predict(X10.reshape(-1, len(FE))).reshape(X10.shape[:2])
    res = np.nan_to_num(lst30 - _agg(p10, 3))
    out = (p10 + ndi.zoom(res, 3, order=1)[:p10.shape[0], :p10.shape[1]]).astype("float16")
    np.save(f, out); return out
