# ANKA Türkiye

**Türkiye odaklı, bağımsız coğrafi gözlem ve analiz platformu.**

ANKA; deprem, çevre, hava, su ve afet dayanıklılığı verilerini kaynaklarıyla birlikte harita merkezli bir çalışma alanında birleştirmeyi hedefler.

> **Ürün bağımsızlığı:** God's Eye View yalnızca teknik/UX referansıdır. ANKA kendi deposunda, kendi mimarisi ve ürün kimliğiyle geliştirilir. Bu depo bir God's Eye View fork'u değildir.

## Mevcut sürüm

Depodaki `index.html`, `styles.css` ve `app.js` mobil uyumlu web prototipini içerir. Prototipte CesiumJS harita görünümü, idari sınır katmanı denemesi, AFAD deprem servisi denemesi ve modül panelleri bulunur.

**Üretim durumu:** Bu prototip henüz üretime hazır bir platform değildir. API, veritabanı, kullanıcı doğrulama, gerçek AI servisi ve otomatik testler tamamlanmamıştır. Dış veri servisleri için erişim, lisans ve yeniden kullanım koşulları doğrulanmadan canlı entegrasyon taahhüt edilmez. Veri alınamadığında arayüz bunu açıkça belirtmelidir.

## Çalıştırma

Python 3 ile depo kökünde:

```bash
python -m http.server 8000
```

Ardından [http://localhost:8000](http://localhost:8000) adresini açın. Bu yöntem yalnızca statik prototipi sunar; backend başlatmaz.

## Ürün modülleri

- **Earth Watch:** deprem ve jeolojik tehlikeler
- **Air Watch:** hava kalitesi ve atmosfer
- **Sky Watch:** meteoroloji ve iklim
- **Water Watch:** su kaynakları ve kuraklık
- **Fire / Environment:** orman yangını ve çevresel gözlem
- **Disaster & Resilience:** afet koordinasyonuna destek ve altyapı dayanıklılığı
- **ANKA AI:** kaynak gösteren coğrafi veri asistanı

## Teknik yön

Hedef mimari, aşamalı olarak kurulacaktır:

- Web istemcisi: TypeScript tabanlı modüler arayüz ve CesiumJS
- API: Python / FastAPI
- Veri tabanı: PostgreSQL + PostGIS
- AI: yerel model öncelikli, kontrollü araç erişimli yönlendirici
- Kalite: adapter bazlı veri doğrulama, otomatik test, kaynak ve lisans kaydı

Ayrıntı: [Teknik Mimari](docs/ARCHITECTURE.md).

## Geliştirme ilkeleri

1. Yalnızca açıkça erişilebilir veya kullanım izni doğrulanmış veri.
2. Her veri katmanında kaynak, ölçüm zamanı, güncellik ve kapsam bilgisi.
3. Eksik veya eski veri hiçbir zaman güncelmiş gibi gösterilmez.
4. Kritik afet kararlarında insan denetimi.
5. Mahremiyet ve veri minimizasyonu.
6. Yüz tanıma, kimlik çözümleme, gizli kişi takibi, silahlandırma, hedef seçimi veya otonom saldırı işlevleri yoktur.

## Yol haritası

1. Bağımsız ürün mimarisi ve depo temeli.
2. Harita çekirdeği ve katman yönetimi.
3. Kaynak koşulları doğrulanmış deprem ve afet veri adaptörleri.
4. Hava, meteoroloji, su ve çevre veri adaptörleri.
5. FastAPI ve PostGIS altyapısı.
6. Yerel AI, kullanıcı rolleri, denetim ve güvenlik.
7. Otomatik testler, dağıtım ve operasyon izleme.

Her aşama testleri ve kaynak belgeleriyle doğrulanmadan tamamlanmış sayılmaz.
