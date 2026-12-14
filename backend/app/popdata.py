import functools
import numpy as np
from . import config as C, grid as G, dataset as D, open_data
from .models import landcover

ELDERLY_SHARE = 0.095
GROWTH = 0.008


@functools.lru_cache(maxsize=8)
def pop_grid(year=2025):
    """kisi / 30 m hucre. WorldPop 2020 (varsa) yapilasma maskesiyle dagitilir, yillik buyume uygulanir."""
    try:
        p = open_data.worldpop_total().astype("float32")
        b = landcover.predict_year(2021).astype("float32")[4] + 0.05
        # 1 km hucre toplamini koruyarak yapilasmaya gore yeniden dagit
        from scipy import ndimage as ndi
        k = 33
        s_p = ndi.uniform_filter(p, k) ; s_b = ndi.uniform_filter(b, k)
        p = s_p * b / np.maximum(s_b, 1e-6)
    except Exception:
        b = landcover.predict_year(2021).astype("float32")[4]
        p = b * 14.0                                            # sentetik: ~15 bin/km2
    return (p * (1 + GROWTH) ** (year - 2020)).astype("float32")


@functools.lru_cache(maxsize=8)
def pop65(year=2025):
    return pop_grid(year) * ELDERLY_SHARE
