# Yapay zekâ kullanım beyanı

Bu projede kod geliştirme, arayüz, belge ve sunum hazırlığı sırasında **Claude (Anthropic)** yapay zekâ asistanı kullanıldı.

| Alan | Yapay zekânın rolü | Ekibin rolü |
|---|---|---|
| Kod (FastAPI, React, veri hattı) | Taslak ve tekrar eden kod yazımı | Gereksinim, inceleme, çalıştırma, düzeltme |
| Modeller (LightGBM, CatBoost) | Eğitim ve doğrulama kodu | Veri seçimi, metriklerin yorumu, sınırların belirlenmesi |
| Arayüz | Bileşen ve stil önerisi | Tasarım yönü ve kabul |
| Sunum ve Prompt Book | Metin ve düzen taslağı | İçerik, sayıların kontrolü |

Sonuçlardaki tüm sayılar uygulamanın ürettiği verilerden alınmıştır; yapay zekâ tarafından uydurulan istatistik kullanılmamıştır. Model sınırları (yüzey sıcaklığı ≠ hava sıcaklığı, nüfus ve 65+ verisinin yaklaşık olması, 2018–2019'un model ile tamamlanması) `docs/MODEL_KARTI.md` içinde açıkça yazılıdır. Akademik kaynak künyeleri jüriye sunulmadan önce ekip tarafından doğrulanmalıdır.
