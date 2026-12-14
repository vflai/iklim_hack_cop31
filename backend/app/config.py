import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

DATA = Path(os.getenv("SERINKENT_DATA", str(ROOT / "data")))
RAW = DATA / "raw"
CACHE = DATA / "cache"
MODELS = DATA / "models"
DERIVED = DATA / "derived"
for p in (RAW, CACHE, MODELS, DERIVED):
    p.mkdir(parents=True, exist_ok=True)

CDSE_CLIENT_ID = os.getenv("CDSE_CLIENT_ID", "").strip()
CDSE_CLIENT_SECRET = os.getenv("CDSE_CLIENT_SECRET", "").strip()
CDS_API_KEY = os.getenv("CDS_API_KEY", "").strip()
CDS_API_URL = os.getenv("CDS_API_URL", "https://cds.climate.copernicus.eu/api").strip()
MAPTILER_KEY = os.getenv("MAPTILER_KEY", "").strip()
MAX_REQUESTS_PER_RUN = int(os.getenv("MAX_REQUESTS_PER_RUN", "1500") or 1500)
FORCE_DEMO = os.getenv("SERINKENT_DEMO", "") == "1"

CDSE_BASE = "https://sh.dataspace.copernicus.eu"
CDSE_TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
PROCESS_URL = CDSE_BASE + "/api/v1/process"
CATALOG_URL = CDSE_BASE + "/api/v1/catalog/1.0.0/search"

# analiz alani (varsayilan: Bagcilar, Esenler, Gungoren, Bahcelievler); SERINKENT_BBOX ile degisir
BBOX = tuple(float(v) for v in os.getenv("SERINKENT_BBOX", "28.80,40.99,28.90,41.07").split(","))
GRID_M = 30
YEARS_ALL = list(range(2017, 2026))
YEARS_THERMAL = list(range(2021, 2026))
YEARS_HINDCAST = [2017, 2018, 2019, 2020]
YEARS_FUTURE = list(range(2026, 2031))
SEED = 42

VAULT_DISTRICT = "Güngören"       # mekansal kasa
VAULT_YEAR = 2025                # yalnizca ileri backtest hedefi

# senaryo varsayimlari (arayuzden degistirilebilir)
ASSUMPTIONS = {
    "tree_cost_try": 2500.0,
    "tree_water_l_year": 1500.0,
    "crown_area_m2": 40.0,
    "elderly_weight": 3.0,
    "cool_roof_albedo": 0.15,
    "cool_roof_cost_per_m2": 350.0,
    "intervention_tree_gain": 0.20,
}
APPARENT_COEF = 0.3   # hissedilen sicaklik katsayisi (deneysel)
