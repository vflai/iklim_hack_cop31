"""Anahtar yokken: gercek dosyalarla ayni formatta sentetik veri uretir (DEMO modu)."""
import numpy as np, rasterio
from scipy import ndimage as ndi
from . import config as C, grid as G


def _field(rng, shape, sigma):
    f = ndi.gaussian_filter(rng.normal(size=shape), sigma)
    return (f - f.min()) / (f.max() - f.min())


def generate(years=C.YEARS_ALL):
    rng = np.random.RandomState(C.SEED)
    (C.RAW / "DEMO").write_text("sentetik veri")
    green = _field(rng, (G.H10, G.W10), 25)
    water = (_field(rng, (G.H10, G.W10), 60) > 0.93).astype("float32")
    tree0 = np.clip((green - 0.55) * 3, 0, 1) * (1 - water)
    wc = np.full((G.H10, G.W10), 4, np.uint8); wc[tree0 > 0.5] = 0; wc[(tree0 > 0.2) & (tree0 <= 0.5)] = 2; wc[water > 0] = 6
    if not (C.RAW / "worldcover_2021_10m.npy").exists():
        np.save(C.RAW / "worldcover_2021_10m.npy", wc)
    prof = dict(driver="GTiff", crs="EPSG:4326")
    if not (C.RAW / "dem.tif").exists():
        dem = 40 + 60 * ndi.zoom(_field(rng, (G.H30 // 4, G.W30 // 4), 6), 4, order=1)[:G.H30, :G.W30]
        with rasterio.open(C.RAW / "dem.tif", "w", height=G.H30, width=G.W30, count=1, dtype="float32", transform=G.T30, **prof) as o:
            o.write(dem.astype("float32"), 1)
    for k, y in enumerate(years):
        t = np.clip(tree0 - 0.004 * k * (rng.rand(*tree0.shape) < .3) + rng.normal(0, .03, tree0.shape), 0, 1)
        b = np.clip(1 - t - water, 0, 1)
        nir = 0.05 + 0.40 * t + 0.18 * b + 0.02 * rng.normal(size=t.shape)
        red = 0.04 + 0.05 * t + 0.16 * b + 0.01 * rng.normal(size=t.shape)
        bands = [0.05 + 0.1 * b, 0.07 + 0.1 * t + 0.1 * b, red, nir, 0.12 + 0.2 * b - 0.05 * t, 0.10 + 0.18 * b - 0.04 * t, np.full(t.shape, 20.)]
        if not (C.RAW / f"s2_{y}.tif").exists():
            with rasterio.open(C.RAW / f"s2_{y}.tif", "w", height=G.H10, width=G.W10, count=7, dtype="float32", transform=G.T10, **prof) as o:
                o.write(np.stack(bands).astype("float32"))
        t3 = t.reshape(G.H30, 3, G.W30, 3).mean((1, 3)); b3 = b.reshape(G.H30, 3, G.W30, 3).mean((1, 3))
        bt = 303 + 9 * b3 - 8 * t3 + 0.2 * (y - 2017) + rng.normal(0, 0.4, t3.shape)
        if not (C.RAW / f"lst_bt_{y}.tif").exists():
            with rasterio.open(C.RAW / f"lst_bt_{y}.tif", "w", height=G.H30, width=G.W30, count=2, dtype="float32", transform=G.T30, **prof) as o:
                o.write(np.stack([bt, np.full(bt.shape, 5.)]).astype("float32"))
    print("DEMO verisi hazir:", C.RAW)
