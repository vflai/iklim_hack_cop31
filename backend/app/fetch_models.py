"""Eğitilmiş ağırlıklar yoksa Hugging Face'ten indirir."""
import os, urllib.request
from .config import MODELS

REPO = os.environ.get("HF_MODEL_REPO", "momererkoc/serinkent-models")
FILES = ["registry.json", "m1_landcover.pkl", "m2_lst.pkl", "m4_growth.pkl", "m4_growth_backtest.pkl", "m5_forecast.pkl"]


def ensure() -> None:
    MODELS.mkdir(parents=True, exist_ok=True)
    for f in FILES:
        p = MODELS / f
        if p.exists():
            continue
        url = f"https://huggingface.co/{REPO}/resolve/main/{f}"
        try:
            print(f"[modeller] indiriliyor: {f}")
            urllib.request.urlretrieve(url, p)
        except Exception as e:
            print(f"[modeller] {f} indirilemedi ({e}). `python -m app.train` ile eğitebilirsiniz.")
            if p.exists():
                p.unlink()
