"""Segmentasyon maskelerini secilen alan icin vektore cevirir (GeoJSON)."""
import numpy as np
from rasterio import features as rf
from shapely.geometry import shape, mapping
from . import config as C, grid as G, dataset as D
from . import layers, trees
from .models import downscale

_cache = {}


def _mask(kind):
    if kind == "trees":
        return trees.mask10()
    d = downscale.s2_10(2025); ix = D.indices(d)
    ndmi = (d["b8"] - d["b11"]) / (d["b8"] + d["b11"] + 1e-6)
    if kind == "moist":
        return (ndmi > 0.18) & (ix["ndvi"] > 0.3)
    if kind == "green":
        return (ix["ndvi"] > 0.35) & ~trees.mask10()
    raise KeyError(kind)


def vectors(kind, area=""):
    key = (kind, area)
    if key in _cache:
        return _cache[key]
    m = _mask(kind) & (layers.area_mask(area) > 0.5)
    from scipy import ndimage as ndi
    m = ndi.binary_opening(m, iterations=1) if kind != "trees" else m
    out = []
    for g, v in rf.shapes(m.astype("uint8"), mask=m, transform=G.T10, connectivity=8):
        p = shape(g)
        if p.area < (200 / (111320 * 110950)) * 1.0 * 0 + 2.0e-8:     # ~ 200 m2
            continue
        p = p.simplify(4e-6)
        out.append({"type": "Feature", "geometry": mapping(p), "properties": {"a": round(p.area * 111320 * 110950 * 0.7547)}})
    out = out[:9000]
    _cache[key] = {"type": "FeatureCollection", "features": out}
    return _cache[key]
