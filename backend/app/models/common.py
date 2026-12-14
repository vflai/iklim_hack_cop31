"""Ortak: mekansal blok CV (tamponlu), kasa (vault), metrikler, kayit defteri."""
import json, hashlib, time
import numpy as np
from .. import config as C, grid as G

_L0, _A0, _L1, _A1 = C.BBOX
if C.BBOX == (28.80, 40.99, 28.90, 41.07):
    VAULT_BOX = (28.865, 41.005, 28.895, 41.030)   # Gungoren yaklasik (ilce siniri yok -> dikdortgen)
else:                                              # baska alan: guneydogu kosesinde %25 x %25 kasa
    VAULT_BOX = (_L0 + 0.70 * (_L1 - _L0), _A0 + 0.05 * (_A1 - _A0), _L0 + 0.95 * (_L1 - _L0), _A0 + 0.30 * (_A1 - _A0))
SEED = C.SEED


def vault_mask():
    lon, lat = G.lonlat_grid()
    return (lon >= VAULT_BOX[0]) & (lon <= VAULT_BOX[2]) & (lat >= VAULT_BOX[1]) & (lat <= VAULT_BOX[3])


def vault_buffer_mask(buf_m=1000):
    from scipy import ndimage as ndi
    v = vault_mask()
    return ndi.distance_transform_edt(~v) * 30 <= buf_m


def dev_mask():
    """Gelistirme icin kullanilabilir hucreler: kasa + 1 km tampon disi."""
    return ~vault_buffer_mask()


def assert_no_vault(idx_flat_mask):
    assert not (np.asarray(idx_flat_mask).reshape(G.H30, G.W30) & vault_mask()).any(), "kasa verisi egitimde kullanildi"


def spatial_folds(k=5, buffer_blocks=1, seed=SEED):
    """(fold_id[H,W], block[H,W]) -> her blok bir fold'a. Tampon train_mask ile uygulanir."""
    bx, by, bid = G.block()
    ub = np.unique(bid)
    rng = np.random.RandomState(seed)
    perm = rng.permutation(len(ub))
    fold_of = {b: i % k for i, b in zip(range(len(ub)), ub[perm])}
    f = np.vectorize(fold_of.get)(bid)
    return f, bx, by


def train_test_masks(fold, bx, by, f, buffer_blocks=1):
    test = fold == f
    from scipy import ndimage as ndi
    # tampon: test bloklarina <= buffer_blocks blok (1 km) mesafedeki egitim hucreleri disarida
    dist = ndi.distance_transform_edt(~test) * 30
    train = (dist > buffer_blocks * 1000) & ~test
    return train, test


def metrics_reg(y, p):
    y, p = np.asarray(y), np.asarray(p)
    mae = float(np.mean(np.abs(y - p)))
    ss = float(np.sum((y - y.mean()) ** 2))
    r2 = 1 - float(np.sum((y - p) ** 2)) / ss if ss > 0 else float("nan")
    return {"mae": mae, "rmse": float(np.sqrt(np.mean((y - p) ** 2))), "r2": r2}


REG = C.MODELS / "registry.json"


def register(name, metrics, files=(), extra=None):
    reg = json.loads(REG.read_text()) if REG.exists() else {}
    h = hashlib.sha1()
    for f in sorted(C.RAW.glob("*.tif")):
        h.update(f.name.encode()); h.update(str(f.stat().st_size).encode())
    reg[name] = {"metrics": metrics, "seed": SEED, "data_hash": h.hexdigest()[:12],
                 "trained_at": time.strftime("%Y-%m-%d %H:%M"), **(extra or {})}
    REG.write_text(json.dumps(reg, indent=1, default=float, ensure_ascii=False))


def registry():
    return json.loads(REG.read_text()) if REG.exists() else {}
