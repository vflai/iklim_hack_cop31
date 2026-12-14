import io
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import os

for p in ("C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
    if os.path.exists(p):
        pdfmetrics.registerFont(TTFont("TR", p)); FONT = "TR"; break
else:
    FONT = "Helvetica"


def neighborhood_pdf(r):
    fig, ax = plt.subplots(figsize=(6.5, 3))
    ys = sorted(int(y) for y in r["series"]); ax.plot(ys, [r["series"][str(y)] for y in ys], "k-", label="Gözlem / ML")
    fy = sorted(int(y) for y in r["forecast"]); f = [r["forecast"][str(y)] for y in fy]
    ax.plot(fy, [v[1] for v in f], "r--", label="Tahmin (BAU)"); ax.fill_between(fy, [v[0] for v in f], [v[2] for v in f], color="gray", alpha=.3)
    ax.set_ylabel("Yüzey sıcaklığı (°C)"); ax.legend(); ax.grid(alpha=.3); fig.tight_layout()
    img = io.BytesIO(); fig.savefig(img, format="png", dpi=150); plt.close(fig); img.seek(0)
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=A4); W, H = A4
    c.setFont(FONT, 18); c.drawString(50, H - 60, f"SerinKent mahalle karnesi: {r['name']}")
    c.setFont(FONT, 10); c.drawString(50, H - 78, f"{r['district']} · Sıra {r['rank']} / {r['n']} · Yüzey sıcaklığı (hava sıcaklığı değil)")
    rows = [("Yüzey sıcaklığı (2025)", f"{r['lst']:.1f} °C"), ("2017→2025 değişim", f"{r['lst_change']:+.1f} °C"),
            ("2030 tahmini (P10–P90)", f"{r['forecast']['2030'][1]:.1f} [{r['forecast']['2030'][0]:.1f}–{r['forecast']['2030'][2]:.1f}] °C"),
            ("Ağaç örtüsü", f"%{r['tree_frac']*100:.1f}"), ("Nüfus / 65+", f"{int(r['pop']):,} / {int(r['pop65']):,}"),
            ("Kırılganlık", f"{r['vulnerability']:.2f}"), ("3-30-300", f"{r['score_3_30_300']} / 3")]
    y = H - 120
    for k, v in rows:
        c.setFont(FONT, 11); c.drawString(50, y, k); c.drawString(260, y, v); y -= 20
    a = r.get("attribution")
    if a:
        y -= 10; c.setFont(FONT, 12); c.drawString(50, y, "Isınmanın nedenleri (SHAP, °C)"); y -= 18
        for k, v in a["components"].items():
            c.setFont(FONT, 10); c.drawString(60, y, f"{k}: {v:+.2f}"); y -= 15
    c.drawImage(ImageReader(img), 50, 90, width=480, height=222)
    c.setFont(FONT, 8); c.drawString(50, 60, "Kaynak: Copernicus Sentinel-2, Landsat 8/9 (CDSE), ERA5-Land. 2026–2030 ML tahmindir; hata payı için model kartına bakın.")
    c.save(); return buf.getvalue()
