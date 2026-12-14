# Nasıl kullanılır

## 1. İlçe seç, analiz kendiliğinden başlasın
![Genel](img/genel.png)
Haritada bir ilçeye tıklayın ya da soldan seçin. İlçe daha önce analiz edilmediyse uydu verisi o an indirilip işlenir; ilerleme ve neden zaman aldığı kartta yazar. Proje yaklaşık 300 dakikada kurulduğu için İstanbul'un 39 ilçesinin tamamı önceden analiz edilmedi.

## 2. Günlük uydu görüntüsü
![Termal](img/termal.png)
Alttaki çubuktan tarih seçin ya da **Son veri**'ye basın. Termal, NDVI, gerçek renk ve yüksek çözünürlük arasında geçin.

| NDVI | Gerçek renk | Yüksek çözünürlük |
|---|---|---|
| ![](img/ndvi.png) | ![](img/gercek-renk.png) | ![](img/yuksek-cozunurluk.png) |

## 3. Mahalle karnesi ve nedenler
![Paneller](img/paneller.png)
Isı sınıfı dağılımı, 2017–2025 yaz çizgisi, ağaç etkisi ve SHAP ile "bu nokta neden sıcak" açıklaması.

## 4. Ağaç dikim analizi
![Dikim](img/dikim.png)
**Ağaç dikim analizi** yalnızca boş alanlara numaralı noktalar önerir. Altta öncelikli 2–3 uygulama (ağaç veya serin çatı) ve etkileri görünür.

![Öncelikli](img/oncelikli.png)

## 5. Harita çıktısı
![Çıktı penceresi](img/cikti-penceresi.png)
**Harita çıktısı** ile A4/A3, yatay/dikey, seçilen ölçekte PDF ya da PNG alın. Başlık, notlar, hazırlayan ve logo düzenlenebilir.

![A4](img/harita-a4.png)

## Analiz nasıl yapılır
1. Sınır: OpenStreetMap ilçe/mahalle poligonu.
2. Veri: Sentinel-2 ve Landsat bantları yalnızca o alan için indirilir.
3. M1 arazi örtüsü (LightGBM, 7 sınıf) → M2 yüzey sıcaklığı (LightGBM + CatBoost, monoton kısıt) → SHAP açıklaması.
4. Senaryo: yalnızca boş hücreler, öncelik = serinleme × çevre nüfusu × sıcaklık fazlası.
5. Ayrıntı ve metrikler: [Model kartı](MODEL_KARTI.md).
