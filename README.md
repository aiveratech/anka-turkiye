# ANKA Türkiye

Türkiye odaklı dijital zekâ ve coğrafi analiz platformu.

## Web v0.1
Harita merkezli, mobil uyumlu ANKA arayüz prototipi. Lacivert/turkuaz tasarım dili, modül navigasyonu, şehir işaretleri ve demo AI soru alanı içerir.

## Çalıştırma
`python -m http.server 8000` komutunu çalıştırın ve `http://localhost:8000` adresini açın.

## Önemli durum notu
Bu ilk sürüm arayüz prototipidir. Harita silüeti şematiktir; gerçek il/ilçe sınırları, canlı veri kaynakları, AI API, kullanıcı doğrulama ve bildirim servisleri henüz entegre edilmemiştir. Gerçekmiş gibi veri gösterilmez.

## Yol haritası
1. CesiumJS ile gerçek Türkiye coğrafi katmanları.
2. FastAPI ve PostgreSQL/PostGIS.
3. Erişim ve lisans koşulları doğrulanmış deprem, meteoroloji ve yangın veri adaptörleri.
4. Yerel/bulut AI yönlendiricisi.
5. Kimlik, rol, denetim ve gizlilik altyapısı.
6. Otomatik testler.

Geliştirme ilkeleri: açık/izinli veri, mahremiyet, insan denetimi, kaynak gösterimi ve izlenebilirlik.