"""M2/M5 ortak ozellik matrisi. Hedef (LST) kullanilmaz (L3)."""
import numpy as np
from scipy import ndimage as ndi
from . import config as C, grid as G, dataset as D

NAMES = ["tree", "shrub", "grass", "crop", "built", "bare", "water", "ndvi", "ndbi", "ndwi", "albedo",
         "dem", "slope", "water_dist", "tree90", "built90", "tree270", "built270", "t2m"]
# + monoton (sicaklik artar), - azalir, 0 serbest
MONO = {"tree": -1, "ndvi": -1, "built": 1, "ndbi": 1, "tree90": -1, "built90": 1}
MONO_VEC = [MONO.get(n, 0) for n in NAMES]
LAND_GROUPS = {"yesil_kaybi": ["tree", "shrub", "grass", "ndvi", "tree90", "tree270"],
               "yapilasma": ["built", "ndbi", "built90", "built270", "albedo", "bare"],
               "iklim": ["t2m"]}

_static = {}


def static():
    if not _static:
        _static["dem"] = D.dem(); _static["slope"] = D.slope()
    return _static


def base_indices(year):
    ix = D.indices(D.s2(year))
    return {k: np.nan_to_num(v, nan=float(np.nanmedian(v))) for k, v in ix.items()}


def matrix(P, ix, t2m, water_dist=None):
    """P: (7,H,W) sinif olasiliklari, ix: indeks sozlugu. Donus (H*W, F)."""
    P = P.astype("float32")
    st = static()
    wd = water_dist if water_dist is not None else D.water_distance(P[6])
    cols = {n: P[i] for i, n in enumerate(NAMES[:7])}
    cols.update(ndvi=ix["ndvi"], ndbi=ix["ndbi"], ndwi=ix["ndwi"], albedo=ix["albedo"],
                dem=st["dem"], slope=st["slope"], water_dist=wd,
                tree90=D.nbhd(P[0], 1), built90=D.nbhd(P[4], 1),
                tree270=D.nbhd(P[0], 4), built270=D.nbhd(P[4], 4),
                t2m=np.full(P.shape[1:], t2m, np.float32))
    return np.stack([cols[n] for n in NAMES], -1).reshape(-1, len(NAMES)).astype("float32")
