"""Pilot alan icin tum veriyi bir kez indirir. python -m app.prefetch [--demo]"""
import sys, logging
from . import config as C, copernicus as cp, evalscripts as E, grid as G

log = logging.getLogger("prefetch")


def s2(year):
    f = C.RAW / f"s2_{year}.tif"
    if f.exists():
        return f
    d = [{"type": "sentinel-2-l2a", "dataFilter": {"timeRange": {"from": f"{year}-06-01T00:00:00Z", "to": f"{year}-08-31T23:59:59Z"},
                                                    "mosaickingOrder": "leastCC", "maxCloudCoverage": 60}}]
    f.write_bytes(cp.process(E.S2_MEDIAN, d, C.BBOX, (G.W10, G.H10), cache_tag="s2")); return f


def lst_bt(year):
    f = C.RAW / f"lst_bt_{year}.tif"
    if f.exists():
        return f
    d = [{"type": "landsat-ot-l1", "dataFilter": {"timeRange": {"from": f"{year}-06-01T00:00:00Z", "to": f"{year}-08-31T23:59:59Z"},
                                                   "maxCloudCoverage": 60}}]
    f.write_bytes(cp.process(E.LANDSAT_BT, d, C.BBOX, (G.W30, G.H30), cache_tag="l1")); return f


def dem():
    f = C.RAW / "dem.tif"
    if f.exists():
        return f
    try:
        d = [{"type": "dem", "dataFilter": {"demInstance": "COPERNICUS_30"}}]
        f.write_bytes(cp.process(E.DEM, d, C.BBOX, (G.W30, G.H30), cache_tag="dem")); return f
    except RuntimeError as e:   # hesap DEM koleksiyonuna yetkili degil -> AWS acik Copernicus DEM
        log.warning("CDSE DEM yok (%s); AWS kopyasi kullaniliyor", str(e)[:60])
        import rasterio
        from rasterio.windows import from_bounds as wb
        from rasterio.enums import Resampling
        la, lo = int((C.BBOX[1] + C.BBOX[3]) / 2), int((C.BBOX[0] + C.BBOX[2]) / 2)
        t = f"N{la:02d}_00_E{lo:03d}_00"
        u = f"/vsicurl/https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_{t}_DEM/Copernicus_DSM_COG_10_{t}_DEM.tif"
        with rasterio.open(u) as r:
            a = r.read(1, window=wb(*C.BBOX, r.transform), out_shape=(G.H30, G.W30), resampling=Resampling.bilinear).astype("float32")
        with rasterio.open(f, "w", driver="GTiff", height=G.H30, width=G.W30, count=1, dtype="float32", crs="EPSG:4326", transform=G.T30) as o:
            o.write(a, 1)
        return f


def run():
    from . import open_data, climate
    cp.new_run()
    dem()
    for y in C.YEARS_ALL:
        s2(y); lst_bt(y); log.info("yil %s tamam %s", y, cp.quota())
    open_data.worldcover(); open_data.osm_neighborhoods()
    try:
        open_data.worldpop_total()
    except Exception as e:
        log.warning("WorldPop yok: %s", e)
    try:
        climate.fetch_era5(); climate.fetch_cmip6_delta()
    except Exception as e:
        log.warning("Iklim verisi yok (iklimsiz mod): %s", e)
    q = cp.quota(); print(f"Toplam istek: {q['requests']}  PU: {q['pu']:.0f}  Kalan: {cp.remaining()}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    if "--demo" in sys.argv or not cp.has_keys():
        from . import demo_data; demo_data.generate()
    else:
        run()
