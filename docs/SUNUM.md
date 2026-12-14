# SerinKent: sunum notları

**Cümle:** "Hangi mahallede, nereye kaç ağaç dikersek kaç kişi kaç derece serinler?"

## Akış (5 dk)

1. **Katmanlar (1 dk):** Gerçek renk → termal. Sıcak noktalar (çatılar, otoparklar) mor/kırmızı, parklar mavi. Yüzey sıcaklığı olduğunu söyle.
2. **Ağaç segmentasyonu (1 dk):** 10 m ağaç parçaları yeşil. Sağ kartta: büyük parçalar çevresinden yaklaşık 2 °C serin, ağaçtan uzaklaştıkça sıcaklık artıyor.
3. **Mahalleler (1 dk):** Isı sınıfı görünümü, kırılganlık sırası, tooltip. Bir mahalleye tıkla: 2017–2030 çizgisi, "neden sıcak" SHAP çubukları.
4. **Tahmin (1 dk):** 2030 BAU katmanı ve bandı. Bandın geniş olmasının nedenini açıkça söyle (yıl düzeyi belirsizliği).
5. **Senaryo (1 dk):** 10 milyon ₺ → yaklaşık 4.000 ağaç → serinleyen kişi, su, kişi·°C/1M ₺.

## Dürüst taraf (soru gelirse)

- Termal çözünürlük 100 m; 10 m katman görsel keskinleştirmedir ve bilinear baseline'ı geçemedi.
- Arazi örtüsü doğruluğu %89,6 ama nadir sınıflar zayıf.
- Tahmin, kalıcılık baseline'ından 2024'te %5, 2025'te %12 iyi.
- ERA5/CMIP6 lisansları onaylanınca iklim girdisi gerçek veriye geçer.
- Senaryo serinlemesi hücre başına −3 °C ile sınırlı.

## Sayılar

| | |
|---|---|
| Alan | 4 ilçe, ≈ 75 km², 91 OSM mahallesi |
| Veri | Sentinel-2 ve Landsat 9 yıl (2017–2025), ≈ 3.800 PU |
| LST modeli | MAE 1,15 °C (mekânsal CV), kilitli alan 0,99 °C |
| Ağaç etkisi | büyük parçalar yaklaşık −2,0 °C, orta −1,5 °C |
