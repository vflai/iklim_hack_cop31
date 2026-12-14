"""Katmanlar: dizi uretimi + yerel XYZ karo (PNG). Her sey diskteki rasterlardan."""
import io, functools
import numpy as np
from PIL import Image
from matplotlib import colormaps
from scipy.ndimage import map_coordinates
from . import config as C, grid as G, dataset as D, popdata
from .models import landcover, hindcast, forecast, urban_growth, downscale

LC_COLORS = np.array([[34, 139, 34], [154, 205, 50], [190, 235, 120], [240, 210, 90], [200, 80, 70], [180, 170, 150], [60, 120, 220]], np.uint8)

CATALOG = [
    {"group": "Uydu Bantları", "items": [
        ("truecolor", "Gerçek Renk (B4,B3,B2)", "Doğal renkli görüntü"), ("falseir", "Yalancı Renk Kızılötesi (B8,B4,B3)", "Bitki kırmızı görünür"),
        ("swir", "SWIR Kentsel (B12,B11,B4)", "Yapılaşma ve çıplak alan ayrımı"), ("veghealth", "Bitki Sağlığı (B11,B8,B2)", "Nem ve bitki canlılığı")]},
    {"group": "İndeksler", "items": [("ndvi", "NDVI", "Bitki örtüsü yoğunluğu"), ("ndbi", "NDBI", "Yapılaşma göstergesi"),
                                     ("ndwi", "NDWI", "Su ve nem"), ("albedo", "Albedo", "Yüzey yansıtma oranı")]},
    {"group": "Termal", "items": [("lst", "Yüzey Sıcaklığı (M3, 10 m)", "Landsat termal + ML keskinleştirme"),
                                  ("apparent", "Hissedilen (deneysel)", "ERA5 hava sıcaklığı + yüzey sapması")]},
    {"group": "ML Katmanları", "items": [("landcover", "Arazi Örtüsü (M1)", "7 sınıflı ML haritası"),
                                         ("trees", "Ağaç Segmentasyonu (10 m)", "10 m çözünürlükte ağaç parçaları"),
                                         ("growth2030", "Yapılaşma Olasılığı 2030 (M4)", "Önümüzdeki yıllarda yapılaşma ihtimali"),
                                         ("fc_p50", "LST Tahmini P50 (M5)", "2026–2030 BAU tahmini"),
                                         ("fc_unc", "Belirsizlik P90−P10 (M5)", "Tahmin aralığı genişliği")]},
    {"group": "Değişim", "items": [("dlst", "ΔLST", "İki yıl arası sıcaklık farkı"), ("dndvi", "ΔNDVI", "Bitki değişimi"),
                                   ("greenloss", "Yeşil Kaybı", "Ağaç olasılığı azalışı"), ("newbuilt", "Yeni Yapılaşma", "Yapılaşma artışı")]},
    {"group": "Nüfus", "items": [("pop", "Nüfus", "Hücre başına kişi"), ("pop65", "65+ Nüfus", "Yaşlı nüfus tahmini")]},
    {"group": "Analiz", "items": [("scenario", "Senaryo ΔT", "Son hesaplanan senaryonun serinlemesi")]},
]
SPEC = {  # palet, vmin, vmax
    "ndvi": ("RdYlGn", -0.1, 0.8), "ndbi": ("RdYlBu_r", -0.5, 0.3), "ndwi": ("Blues", -0.6, 0.3), "albedo": ("magma", 0.05, 0.35),
    "lst": ("Spectral_r", 27, 41), "apparent": ("Spectral_r", 30, 42), "growth2030": ("YlOrRd", 0, 0.6), "fc_p50": ("Spectral_r", 27, 41),
    "fc_unc": ("viridis", 0, 6), "dlst": ("coolwarm", -5, 5), "dndvi": ("RdYlGn", -0.3, 0.3), "greenloss": ("Reds", 0, 0.5),
    "newbuilt": ("Oranges", 0, 0.8), "pop": ("YlGnBu", 0, 60), "pop65": ("YlGnBu", 0, 6), "scenario": ("Blues_r", -2.5, 0)}
RGB = {"truecolor": ("b4", "b3", "b2"), "falseir": ("b8", "b4", "b3"), "swir": ("b12", "b11", "b4"), "veghealth": ("b11", "b8", "b2")}
_scenario = {"dT": None}


def set_scenario(dT):
    _scenario["dT"] = dT


@functools.lru_cache(maxsize=16)
def _s2_10(year):
    return downscale.s2_10(year)


def year_type(y):
    if y > 2025:
        return "ML tahmin"
    if y in D.available_years():
        return "Gözlem"
    return "ML yeniden oluşturma"


def _lst(year, hi=True):
    if year > 2025:
        return forecast.bau()[year - 2026, 1]
    lst, _ = hindcast.product(year)
    return downscale.lst10(year, lst).astype("float32") if hi else lst


def array(layer, year, b=None):
    """(H,W) float | (H,W,3) uint8 (rgb) | ('cat', uint8 index)"""
    if layer in RGB:
        d = _s2_10(min(year, 2025)); x = np.stack([d[k] for k in RGB[layer]], -1)
        return (np.clip(x / 0.3, 0, 1) ** 0.6 * 255).astype(np.uint8)
    y = min(year, 2025)
    if layer in ("ndvi", "ndbi", "ndwi", "albedo"):
        return D.indices(D.s2(y))[layer]
    if layer == "lst":
        return _lst(year)
    if layer == "apparent":
        l = _lst(year, hi=False)
        return D.era(y) + C.APPARENT_COEF * (l - np.nanmean(l)) + 8
    if layer == "trees":
        from . import trees
        return ("mask", trees.mask10())
    if layer == "landcover":
        return ("cat", landcover.predict_year(y).astype("float32").argmax(0))
    if layer == "growth2030":
        return urban_growth.prob_by_2030(y if y <= 2025 else 2025)
    if layer == "fc_p50":
        return forecast.bau()[max(year, 2026) - 2026, 1]
    if layer == "fc_unc":
        f = forecast.bau()[max(year, 2026) - 2026]; return f[2] - f[0]
    b = b or 2025
    if layer == "dlst":
        return _lst(b, hi=False) - _lst(year, hi=False)
    if layer == "dndvi":
        return D.indices(D.s2(min(b, 2025)))["ndvi"] - D.indices(D.s2(y))["ndvi"]
    if layer == "greenloss":
        return np.clip(landcover.predict_year(y).astype("float32")[0] - landcover.predict_year(min(b, 2025)).astype("float32")[0], 0, None)
    if layer == "newbuilt":
        return np.clip(landcover.predict_year(min(b, 2025)).astype("float32")[4] - landcover.predict_year(y).astype("float32")[4], 0, None)
    if layer == "pop":
        return popdata.pop_grid(min(year, 2030))
    if layer == "pop65":
        return popdata.pop65(min(year, 2030))
    if layer == "scenario":
        return _scenario["dT"] if _scenario["dT"] is not None else np.zeros((G.H30, G.W30), np.float32)
    raise KeyError(layer)


_cache = {}


_masks = {}


def area_mask(area=""):
    """10 m cozunurlukte alan maskesi (float 0-1). area: '' tum analiz alani | d:Ilce | n:id"""
    if area in _masks:
        return _masks[area]
    from rasterio import features as rf
    from . import neighborhoods
    polys, _ = neighborhoods.polygons()
    shapes = []
    for i, (name, dist, g) in enumerate(polys):
        if not area or (area.startswith("d:") and dist == area[2:]) or (area.startswith("n:") and str(i + 1) == area[2:]):
            shapes.append((g, 1))
    m = rf.rasterize(shapes, out_shape=(G.H10, G.W10), transform=G.T10, fill=0, dtype="uint8") if shapes else np.zeros((G.H10, G.W10), np.uint8)
    from scipy.ndimage import gaussian_filter
    _masks[area] = gaussian_filter(m.astype("float32"), 1.0)
    return _masks[area]


def tile(layer, year, z, x, y, b=None, opacity=0.85, area=""):
    daily = layer.startswith("d_")
    key = (layer, year, b)
    if key not in _cache:
        if len(_cache) > 12:
            _cache.clear()
        if daily:
            from . import daily as DY
            _cache[key] = DY.array(layer, year)[0]
        else:
            _cache[key] = array(layer, year, b)
    arr = _cache[key]
    n = 2.0 ** z
    px = (x + (np.arange(256) + .5) / 256) / n
    py = (y + (np.arange(256) + .5) / 256) / n
    lon = px * 360 - 180
    lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * py))))
    LON, LAT = np.meshgrid(lon, lat)
    inside = (LON >= G.LON0) & (LON <= G.LON1) & (LAT >= G.LAT0) & (LAT <= G.LAT1)
    if not inside.any():
        return _blank()
    am = area_mask(area)
    mfx = (LON - G.LON0) / (G.LON1 - G.LON0) * G.W10 - .5
    mfy = (G.LAT1 - LAT) / (G.LAT1 - G.LAT0) * G.H10 - .5
    cover = np.where(inside, map_coordinates(am, [mfy, mfx], order=1, mode="nearest"), 0).astype("float32")
    inside = cover > 0.02
    if not inside.any():
        return _blank()
    cat = isinstance(arr, tuple)
    kind = arr[0] if cat else None
    a = arr[1] if cat else arr
    H, W = a.shape[:2]
    fx = (LON - G.LON0) / (G.LON1 - G.LON0) * W - .5
    fy = (G.LAT1 - LAT) / (G.LAT1 - G.LAT0) * H - .5
    rgba = np.zeros((256, 256, 4), np.uint8)
    if layer in RGB or layer == "d_truecolor":
        ch = [map_coordinates(a[..., i].astype("float32"), [fy, fx], order=1, mode="nearest") for i in range(3)]
        rgba[..., :3] = np.stack(ch, -1).astype(np.uint8)
        rgba[..., 3] = (inside * 255)
    elif kind == "mask":
        v = map_coordinates(a.astype("float32"), [fy, fx], order=1, mode="nearest")
        rgba[..., :3] = (20, 150, 60); rgba[..., 3] = (inside & (v > 0.5)) * 235
    elif cat:
        idx = np.clip(np.round(map_coordinates(a.astype("float32"), [fy, fx], order=0, mode="nearest")).astype(int), 0, 6)
        rgba[..., :3] = LC_COLORS[idx]; rgba[..., 3] = (inside * 255 * opacity).astype(np.uint8)
    else:
        nanm = map_coordinates(np.isnan(a).astype("float32"), [fy, fx], order=0, mode="nearest") > 0.5 if daily else None
        v = map_coordinates(np.nan_to_num(a.astype("float32"), nan=float(np.nanmedian(a))), [fy, fx], order=3 if a.shape[0] < 400 else 1, mode="nearest")
        if daily:
            v = np.where(nanm, np.nan, v)
        cm, lo, hi = SPEC[layer] if layer in SPEC else _dspec(layer, a)
        t = np.clip((v - lo) / (hi - lo), 0, 1)
        col = (colormaps[cm](t)[..., :3] * 255).astype(np.uint8)
        rgba[..., :3] = col; edge = np.clip(np.minimum.reduce([(LON - G.LON0) / (G.LON1 - G.LON0), (G.LON1 - LON) / (G.LON1 - G.LON0), (LAT - G.LAT0) / (G.LAT1 - G.LAT0), (G.LAT1 - LAT) / (G.LAT1 - G.LAT0)]) / 0.02, 0, 1)
        rgba[..., 3] = (inside & np.isfinite(v)) * (255 * opacity * edge).astype(np.uint8)
        if layer == "scenario":
            rgba[..., 3] = np.where(v < -0.05, rgba[..., 3], 0)
    rgba[..., 3] = (rgba[..., 3].astype("float32") * cover).astype(np.uint8)
    buf = io.BytesIO(); Image.fromarray(rgba, "RGBA").save(buf, "PNG"); return buf.getvalue()


def _dspec(layer, a):
    if layer == "d_ndvi":
        return "RdYlGn", -0.1, 0.8
    lo, hi = float(np.nanpercentile(a, 5)), float(np.nanpercentile(a, 95))
    lo = min(max(lo, 5.0), 38.0); hi = min(max(hi, lo + 6.0), 60.0)
    return "Spectral_r", lo, hi


def _blank():
    buf = io.BytesIO(); Image.new("RGBA", (256, 256), (0, 0, 0, 0)).save(buf, "PNG"); return buf.getvalue()


def legend(layer):
    if layer in SPEC:
        cm, lo, hi = SPEC[layer]
        return {"palette": [("#%02x%02x%02x" % tuple(int(c * 255) for c in colormaps[cm](t)[:3])) for t in np.linspace(0, 1, 8)], "min": lo, "max": hi}
    if layer == "landcover":
        return {"classes": [(n, "#%02x%02x%02x" % tuple(c)) for n, c in zip(landcover.CLASSES, LC_COLORS)]}
    return {}
