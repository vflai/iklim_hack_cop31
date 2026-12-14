"""python -m app.train --all : butun modelleri sirayla ve ayni seed ile egitir."""
import sys, json, time, logging
import numpy as np
from . import config as C, dataset as D, features as F, grid as G
from .models import common as M, landcover, lst, downscale, urban_growth, forecast, hindcast, attribution

log = logging.getLogger("train")


def adversarial_validation():
    """Egitim yillari ile uygulama yili ayirt edilebiliyor mu? (AUC > 0.8 uyari)"""
    import lightgbm as lgb
    from sklearn.metrics import roc_auc_score
    rng = np.random.RandomState(C.SEED)
    A = landcover.features(2021)[::7]; B = landcover.features(2025)[::7]
    X = np.nan_to_num(np.concatenate([A, B])); y = np.r_[np.zeros(len(A)), np.ones(len(B))]
    i = rng.permutation(len(y)); cut = len(y) // 2
    m = lgb.train(dict(objective="binary", verbose=-1, seed=C.SEED, num_threads=4), lgb.Dataset(X[i[:cut]], y[i[:cut]]), 60)
    auc = float(roc_auc_score(y[i[cut:]], m.predict(X[i[cut:]])))
    M.register("adversarial_validation", {"auc": auc, "warning": auc > 0.8}); return auc


def run_all(trials=8):
    t0 = time.time(); out = {}
    out["M1"] = landcover.train(); log.info("M1 %s", out["M1"]["cv_accuracy"])
    for y in D.available_years():
        landcover.predict_year(y)
    out["M1"]["flip_rate"] = landcover.consistency(D.available_years()); M.register("M1_landcover", out["M1"])
    out["M2"] = lst.train(n_trials=trials); log.info("M2 %s", out["M2"]["cv"])
    out["M3"] = downscale.evaluate(D.available_years()[-1])
    out["M6"] = hindcast.evaluate()
    out["M4"] = urban_growth.train(final=False); urban_growth.train(final=True)
    out["M5bt"] = forecast.backtest(); out["M5"] = forecast.train_final()
    out["adv"] = adversarial_validation()
    log.info("bitti %.0f sn", time.time() - t0)
    (C.DERIVED / "train_summary.json").write_text(json.dumps(out, indent=1, default=float))
    return out


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_all()
