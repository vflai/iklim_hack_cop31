"""Yeni bir bolge icin veri indir + modelleri egit.
Ornek: python -m app.area --name kadikoy --bbox 29.00 40.97 29.08 41.01
Alan en fazla 25 x 25 km. Sonuc data/areas/<ad> altinda; sunucu icin SERINKENT_DATA ve SERINKENT_BBOX kullanilir."""
import argparse, os, subprocess, sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--name", required=True)
ap.add_argument("--bbox", nargs=4, type=float, required=True, metavar=("LON0", "LAT0", "LON1", "LAT1"))
ap.add_argument("--demo", action="store_true", help="gercek veri yerine sentetik")
a = ap.parse_args()
root = Path(__file__).resolve().parents[2]
data = root / "data" / "areas" / a.name
env = {**os.environ, "SERINKENT_DATA": str(data), "SERINKENT_BBOX": ",".join(map(str, a.bbox))}
if a.demo:
    env["SERINKENT_DEMO"] = "1"
cwd = root / "backend"
for step in (["-m", "app.prefetch"] + (["--demo"] if a.demo else []), ["-m", "app.train"]):
    subprocess.run([sys.executable, *step], env=env, cwd=cwd, check=True)
print(f"\nHazir. Calistirmak icin:\n  $env:SERINKENT_DATA='{data}'; $env:SERINKENT_BBOX='{env['SERINKENT_BBOX']}'; python -m uvicorn app.main:app --port 8000")
