# Model kartı

Tüm modeller sabit seed (42) ile eğitilir (`python -m app.train`). Metrikler, veri özeti ve sürüm bilgisi `data/models/registry.json` dosyasına yazılır.

## Doğrulama düzeni

- **Mekânsal blok CV:** 1 km'lik bloklar, 5 fold. Test bloğunun çevresindeki 1 km'lik şerit eğitimden çıkarılır.
- **Kilitli alan:** Güngören çevresindeki dikdörtgen (28.865–28.895 D, 41.005–41.030 K) ve 1 km tamponu eğitim ve ayarda hiç kullanılmaz; sonuç eğitimin sonunda bir kez raporlanır. Eğitim kodu kasa hücresi görürse `assert` ile durur.
- **Zaman bölmesi:** Tahmin modellerinde eğitim yılları test yıllarından önce gelir.
- **Ön işleme:** Hiperparametre araması (Optuna) her fold'un yalnızca eğitim kısmında yapılır.
- Pytest ile kanıtlananlar: fold'ların tamponlu ayrık olması, kasa hücrelerinin eğitime girmemesi, etiket karıştırılınca skorun düşmesi, %2 girdi gürültüsünde tahminin 0,3 °C'den az oynaması, SHAP bileşenlerinin toplamının tahmin farkına eşit olması, tahmin aralığının sıralı olması, senaryoda hiçbir hücrenin ısınmaması.

## Veri notu: yıllık düzey farkı

Landsat yaz kompozitleri her yıl farklı günlerden oluşuyor; alan medyanı yıldan yıla birkaç °C oynuyor. 2018 ve 2019 kompozitleri bulut/şerit nedeniyle bozuk çıktı (anomali std 4,5 ve 7,6 °C) ve gözlem sayılmadı, bu yıllar M2 ile yeniden oluşturuldu. M2 ve M5 **yıl düzeyinden arındırılmış mekânsal anomali** üzerinde çalışır; yıl düzeyi ayrıca eklenir. ERA5 lisansı kabul edilmediği için düzey iklimden açıklanamıyor.

## M1: Arazi örtüsü (LightGBM, 7 sınıf)

Girdi: Sentinel-2 B2,B3,B4,B8,B11,B12, indeksler, 3×3 komşuluk. Etiket: ESA WorldCover 2021. Alan %86 yapılaşmış olduğu için sınıflar çok dengesiz.

| | Sonuç |
|---|---|
| Mekânsal CV doğruluğu | %89,6 ± 1,1 |
| NDVI eşik baseline | %38,2 |
| Kilitli alan doğruluğu | %92,1 |
| F1 | yapılaşmış 0,95, ağaç 0,61, çim 0,30, tarım 0,17; çalı, su ve çıplak ≈ 0 |
| Yıllar arası mantıksız geçiş | %2,0 |

Diğer yıllara uygulama tahmindir. Nadir sınıflar zayıf; ağaç sınıfı kullanılabilir.

## M2: Yüzey sıcaklığı (monoton LightGBM + CatBoost, ortalama)

Özellikler: sınıf olasılıkları, indeksler, albedo, yükseklik, eğim, suya uzaklık, 90/270 m komşuluk ağaç ve yapılaşma oranı, yıl yaz sıcaklığı. Ağaç/NDVI azalan, yapılaşma/NDBI artan monoton kısıtlıdır. Hedefin kendisinden türeyen özellik yoktur. Hedef kalitesi: nobs ≥ 3, medyan ± 4 MAD kırpma.

| | MAE (°C) | R² |
|---|---|---|
| LightGBM | 1,16 ± 0,04 | 0,31 |
| CatBoost | 1,16 ± 0,04 | 0,32 |
| Ortalama | **1,15 ± 0,04** | **0,32** |
| Basit doğrusal baseline | 1,32 ± 0,05 | 0,17 |
| Bir yıl dışarıda (2017 / 2025) | 0,92 / 0,75 | 0,63 / 0,56 |
| Kilitli alan | 0,99 | 0,50 |

Conformal (CQR) P10–P90 kapsaması: **%80,7**. Optuna: fold başına 8 deneme (zaman nedeniyle düşük). Doğruluk beklenenin altında kaldı: Landsat termali 100 m çözünürlüklü, 30 m'ye örneklenmiş.

## M3: Termal keskinleştirme (LightGBM + artık)

2025 bağımsız yıl, 90 m girdi → 30 m gözlem karşılaştırması:

| | MAE (°C) |
|---|---|
| ML, artıksız | 1,01 |
| ML + artık düzeltmesi | 0,72 |
| Bilinear büyütme (baseline) | **0,38** |

**Baseline'ı geçemedi.** Haritadaki 10 m katman bu yüzden "keskinleştirilmiş görsel" olarak okunmalı; mutlak değer iddiası 30 m gözlemdir.

## M4: Kentsel büyüme (LightGBM, 3 yıllık pencere)

Etiket: yapılaşmamış → 3 yıl sonra yapılaşmış. Eğitim: 2017 ve 2018 başlangıçları; test: 2022→2025.

| | PR-AUC | ROC-AUC |
|---|---|---|
| Model | **0,67** | 0,77 |
| Yalnızca yapılaşmaya uzaklık | 0,36 | — |

Pozitif oranı %29. Eğitim kesiti az (2 başlangıç yılı).

## M5: 2026–2030 sıcaklık tahmini (çok ufuklu quantile LightGBM + CQR)

Tahmin = M2'nin hücre anomalisi bilgisi + yıl düzeyi (2025 düzeyi + ısınma trendi). Backtest (2023'e kadar eğit, 2024 ve 2025'i tahmin et), anomali uzayında:

| Hedef yıl | M5 MAE | Kalıcılık | Hücre trendi | P10–P90 kapsama |
|---|---|---|---|---|
| 2024 | 1,24 | 1,30 | 1,68 | %66 |
| 2025 | 0,82 | 0,93 | 1,60 | %75 |

Kalıcılık baseline'ından 2024'te %5, 2025'te %12 iyi. Yıl düzeyi dahil edilince mutlak hata ≈ 3,2 °C: düzey gün seçimiyle oynuyor ve tahmin edilemiyor. Bu yüzden 2026–2030 bantlarına yıl düzeyi belirsizliği (σ ≈ 2,4 °C) eklendi; bantlar geniştir. Ağaç senaryosu BAU üzerine M2'nin hücre bazlı farkını ekler.

## M6: Yeniden oluşturma (hindcast)

Yalnızca 2023–2025 ile eğitilip 2017, 2020, 2021, 2022 gözlemine karşı:

| | MAE (°C) |
|---|---|
| Model | 1,10 |
| Hücre ortalaması baseline | 1,07 |

Baseline'dan iyi değil; bu yüzden yalnızca bozuk 2018–2019 kompozitleri ve eksik pikseller için dolgu olarak kullanılır. Haritada "ML yeniden oluşturma" etiketiyle ayrılır.

## M7: Isınma açıklaması

M2'nin LightGBM bileşeninin SHAP katkıları iki yıl arasında farkı alınıp yeşil kaybı / yapılaşma / iklim / diğer olarak toplanır. Bileşenler toplamı model farkına eşittir (testli). Nedensellik iddiası değil, modelin açıklamasıdır.

## Ağaç etkisi ve senaryo

- 10 m ağaç maskesi: M1'in piksele uygulanması. Büyük ağaç parçaları (>5.000 m²) çevre halkasına göre yaklaşık 2,0 °C, orta parçalar 1,5 °C daha serin; ağaçlı ve ağaçsız alan ortalamaları arası fark yaklaşık 3,0 °C. Bu bir gözlem farkıdır (ağaçlar serin yerlere de dikilir).
- Senaryo hücre başına serinlemeyi **−3 °C ile sınırlar** (gözlenen ağaçlı-ağaçsız farkı). Optimizasyon 5 turlu açgözlüdür; skor = kendi serinlemesi × çevredeki (nüfus + 2 × 65+) × sıcaklık fazlası.
- Maliyet 2.500 ₺/ağaç, su 1.500 L/ağaç/yıl, taç alanı 40 m², 65+ ağırlığı 3: hepsi varsayımdır ve arayüzden değiştirilebilir.

## Sınırlılıklar

- Analiz alanı pilot dikdörtgendir (≈ 75 km²); şehrin tamamı değil.
- Nüfus 1 km WorldPop verisinin yapılaşma maskesiyle dağıtılmasıdır (ağa erişilemezse sentetik yoğunluk); 65+ oranı sabit %9,5'tir.
- ERA5/CMIP6 lisansları kabul edilmedikçe iklim girdisi gerçek değildir.
- Optuna 8 deneme; U-Net eğitilmedi.
- Hissedilen sıcaklık deneyseldir (katsayı 0,3, `config.py`).
