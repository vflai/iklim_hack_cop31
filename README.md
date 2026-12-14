# SerinKent

İstanbul için kentsel ısı adası haritası ve ağaçlandırma senaryosu aracı. Veri kaynağı Copernicus: Sentinel-2, Landsat 8/9 (CDSE), ERA5-Land ve CMIP6. Hazır analiz alanı: Bağcılar, Esenler, Güngören ve Bahçelievler (62 mahalle). Arayüzden ilçe ve mahalle seçilir; harita seçilen bölgenin sınırına göre yüklenir.

## Neler var

- Uydu bantları (gerçek renk, yalancı renk, SWIR), NDVI/NDBI/NDWI/albedo ve yüzey sıcaklığı katmanları, 2017–2025
- 10 m ağaç segmentasyonu ve ağacın serinletme etkisi (ağaçtan uzaklığa göre sıcaklık profili)
- Arazi örtüsü, yapılaşma olasılığı ve 2026–2030 sıcaklık tahmini (belirsizlik bandıyla)
- Senaryo: bütçe veya ağaç sayısı ver, nereye dikilirse kaç °C serinleme, kaç kişi, ne kadar su ve para
- Mahalle karnesi: kırılganlık, 3-30-300 skoru, 2017–2030 çizgisi, ısınmanın nedenleri (SHAP)
- CSV, GeoJSON ve PDF çıktısı
- Harita çıktısı: A4/A3, yatay/dikey, seçilen ölçekte PDF ya da PNG; başlık, notlar ve bilgi kutusu düzenlenebilir
- Ağaç dikim analizi: önerilen alanlar haritada poligon olarak görünür

## Çalıştırma

```powershell
cd backend
python -m venv .venv --system-site-packages
.venv\Scripts\pip install -r requirements.txt
cd ..
copy .env.example .env      # anahtarları doldur
.\run.ps1                    # arayüz: http://127.0.0.1:5173
```

Linux/macOS/Git Bash için `./run.sh`.

Veriyi bir kez indirmek ve modelleri eğitmek için:

```powershell
cd backend
.venv\Scripts\python -m app.prefetch
.venv\Scripts\python -m app.train
.venv\Scripts\python -m pytest app/tests -q
```

Prefetch yaklaşık 45 istek ve 3.800 PU harcar. İstekler `data/cache/quota.json` içinde sayılır, bir çalıştırmada `MAX_REQUESTS_PER_RUN` (varsayılan 1500) aşılmaz.

## Başka bir bölge

Arayüzde **Bölgeler** sekmesinden İstanbul'un 39 ilçesinden birini seçip analiz başlatabilirsin. Gerçek veri aylık Copernicus kotasından (PU) harcar; maliyet başlamadan önce gösterilir. "Örnek veriyle dene" kota harcamaz.

Komut satırıyla:

Herhangi bir alan (en fazla 25 × 25 km) için veri indirip modelleri eğitmek:

```powershell
cd backend
.venv\Scripts\python -m app.area --name kadikoy --bbox 29.00 40.97 29.08 41.01
```

Çıktı `data/areas/kadikoy` altına yazılır; komut sonunda sunucuyu o alanla açan satırı yazar. Alan büyüklüğüne göre Copernicus kotasından yaklaşık 40–400 PU/yıl harcar (9 yıl için 20–30 dk).

## Klasörler

| Yol | İçerik |
|---|---|
| `backend/app` | FastAPI, veri indirme, özellikler, modeller, senaryo |
| `backend/app/models` | M1–M7 modelleri |
| `frontend` | React + Vite + MapLibre arayüzü |
| `docs` | Model kartı, sunum notları, ekran görüntüleri |
| `data` | İndirilen ham veri ve eğitilmiş modeller (git dışı) |

## Önemli notlar

- Gösterilen değerler **yüzey sıcaklığıdır**, hava sıcaklığı değildir.
- Yıllık Landsat kompozitleri farklı günlere denk geldiği için yıllar arası mutlak fark güvenilir değil. Mahalle değişimleri yıl ortalamasından arındırılmış (göreli) hesaplanır.
- ERA5-Land ve CMIP6 için CDS sayfalarında veri seti lisansının kabul edilmesi gerekir. Kabul edilene kadar iklim girdisi sabit trend olarak çalışır; `python -m app.prefetch` kabulden sonra gerçek veriyi çeker.
- Metrikler ve sınırlılıklar için `docs/MODEL_KARTI.md` dosyasına bak.

Harita altlığı: Esri World Imagery (anahtar yoksa), MapTiler (anahtar varsa). Mahalle sınırları: OpenStreetMap katılımcıları.
