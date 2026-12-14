"""CDS: ERA5-Land yaz sicakligi ve CMIP6 isinma farki. Hata olursa iklimsiz mod."""
import json, logging
from . import config as C

log = logging.getLogger("climate")
ERA_FILE = C.RAW / "era5_summer.json"
CMIP_FILE = C.RAW / "cmip6_delta.json"
DEFAULT_WARMING_PER_DECADE = 0.3


def _client():
    import cdsapi
    return cdsapi.Client(url=C.CDS_API_URL, key=C.CDS_API_KEY, quiet=True, timeout=600, retry_max=3)


def fetch_era5(years=C.YEARS_ALL):
    """Haziran-Agustos ortalama 2 m sicaklik ve toprak nemi (pilot alan hucresi)."""
    if ERA_FILE.exists():
        return json.loads(ERA_FILE.read_text())
    import xarray as xr
    c = _client()
    area = [C.BBOX[3] + 0.1, C.BBOX[0] - 0.1, C.BBOX[1] - 0.1, C.BBOX[2] + 0.1]
    nc = C.RAW / "era5_land.nc"
    try:
        c.retrieve("reanalysis-era5-land-monthly-means", {
            "product_type": "monthly_averaged_reanalysis",
            "variable": ["2m_temperature", "volumetric_soil_water_layer_1"],
            "year": [str(y) for y in years], "month": ["06", "07", "08"], "time": "00:00",
            "area": area, "data_format": "netcdf", "download_format": "unarchived"}, str(nc))
    except Exception as e:  # lisans/kuyruk/ag
        log.error("ERA5-Land indirilemedi: %s. Lisansi su sayfada kabul et: "
                  "https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land-monthly-means", e)
        raise
    import zipfile
    if zipfile.is_zipfile(nc):
        with zipfile.ZipFile(nc) as z:
            z.extractall(C.RAW / "era5_unz"); nc = next((C.RAW / "era5_unz").glob("*.nc"))
    ds = xr.open_dataset(nc)
    tname = "valid_time" if "valid_time" in ds.coords else "time"
    out = {}
    for y in years:
        sel = ds.sel({tname: ds[tname].dt.year == y})
        t = float(sel["t2m"].mean()) - 273.15
        sm = float(sel["swvl1"].mean()) if "swvl1" in sel else None
        out[str(y)] = {"t2m": t, "soil": sm}
    ERA_FILE.write_text(json.dumps(out)); return out


def fetch_cmip6_delta():
    """2026-2030 ortalamasi - 2015-2024 ortalamasi (yaz, K). Olmazsa 0.3 C/10 yil."""
    if CMIP_FILE.exists():
        return json.loads(CMIP_FILE.read_text())
    d = {"source": "default", "ssp245": DEFAULT_WARMING_PER_DECADE * 0.8, "ssp585": DEFAULT_WARMING_PER_DECADE * 0.8}
    try:
        import xarray as xr
        c = _client(); res = {}
        for ssp, key in (("ssp2_4_5", "ssp245"), ("ssp5_8_5", "ssp585")):
            nc = C.RAW / f"cmip6_{key}.nc"
            c.retrieve("projections-cmip6", {
                "temporal_resolution": "monthly", "experiment": ssp, "variable": "near_surface_air_temperature",
                "model": "mpi_esm1_2_lr", "year": [str(y) for y in range(2015, 2031)],
                "month": ["06", "07", "08"], "area": [42, 28, 40, 30], "data_format": "netcdf"}, str(nc))
            ds = xr.open_dataset(nc); tn = "time" if "time" in ds.coords else "valid_time"
            v = ds["tas"].mean(dim=[x for x in ds["tas"].dims if x != tn])
            yr = v[tn].dt.year
            res[key] = float(v.where(yr >= 2026).mean() - v.where(yr <= 2024).mean())
        d = {"source": "cmip6", **res}
    except Exception as e:
        log.error("CMIP6 indirilemedi (%s). 0.3 C/10 yil varsayildi. Lisans: "
                  "https://cds.climate.copernicus.eu/datasets/projections-cmip6", e)
    CMIP_FILE.write_text(json.dumps(d)); return d


def era5_or_default(years=C.YEARS_ALL):
    """Anahtar yoksa ya da indirme hatasi varsa iklimsiz (sabit) mod."""
    if ERA_FILE.exists():
        return json.loads(ERA_FILE.read_text())
    return {str(y): {"t2m": 24.0 + 0.04 * (y - 2017), "soil": 0.2, "synthetic": True} for y in years}
