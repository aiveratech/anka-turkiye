# ANKA Türkiye

**Türkiye odaklı, bağımsız coğrafi gözlem ve analiz platformu.**

ANKA; deprem, çevre, hava, su ve afet dayanıklılığı verilerini kaynaklarıyla birlikte harita merkezli bir çalışma alanında birleştirmeyi hedefler.

> **Ürün bağımsızlığı:** God's Eye View yalnızca teknik/UX referansıdır. ANKA kendi deposunda, kendi mimarisi ve ürün kimliğiyle geliştirilir. Bu depo bir God's Eye View fork'u değildir.

## Mevcut sürüm

Depodaki `index.html`, `styles.css` ve `app.js` mobil uyumlu web prototipini içerir. Prototipte CesiumJS 2D/3D harita görünümü, OpenStreetMap ve NASA GIBS MODIS Terra gerçek renkli uydu altlığı arasında geçiş, geoBoundaries idari sınır katmanı ve ANKA Backend API üzerinden AFAD deprem gözlemlerini haritada ve olay listesinde gösteren ilk katman bulunur. Deprem katmanı API'nin AFAD senkronizasyon uç noktasını çağırır; API ile web istemcisi aynı origin'de değilse `window.ANKA_API_BASE_URL` yapılandırılmalıdır.

**Üretim durumu:** Bu prototip henüz üretime hazır bir platform değildir. API tarafında kalıcı PostGIS yazımı, kaynak kayıt kimliğiyle mükerrer kayıt kontrolü, sunucu taraflı tarih/il/büyüklük filtreleri ve il bazlı deprem özeti kodlanmıştır. Depo CI hattında Python, veri motoru, AFAD/MODIS adaptörleri, backend API, dashboard ve PostGIS entegrasyon testleri çalıştırılmaktadır; son MODIS tek-granül hattı PR'ının tüm CI işleri başarılı tamamlanmıştır. Buna rağmen migration'ların canlı veritabanına uygulanması, canlı sunucuya dağıtım ve gerçek tarayıcı doğrulaması henüz teyit edilmemiştir. NASA LAADS hattı için gerçek veri indirme ve gerçek HDF4 granülüyle uçtan uca doğrulama da beklemektedir. AFAD son kayıt senkronizasyonu eksiksiz tarihsel arşiv anlamına gelmez. Dış veri servisleri için erişim, lisans ve yeniden kullanım koşulları doğrulanmadan canlı entegrasyon taahhüt edilmez. Veri alınamadığında arayüz bunu açıkça belirtmelidir.

## Çalıştırma

Statik arayüzü sunmak için depo kökünde:

```bash
python -m http.server 8000
```

Backend ve AFAD katmanını çalıştırmak için ayrıca [Backend API rehberini](backend/api/README.md) izleyin. Web istemcisi varsayılan olarak aynı origin'deki `/sources/afad/earthquakes/sync` yolunu çağırır. API ayrı bir host'taysa `app.js` yüklenmeden önce `window.ANKA_API_BASE_URL` tanımlanmalıdır. Statik sunucu tek başına AFAD katmanını çalıştırmaz.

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


### Uydu görüntüsü zaman seçimi

Ana haritadaki NASA GIBS MODIS Terra True Color katmanında tarih seçilebilir. Tarih aralığı 24 Şubat 2000'den varsayılan son tarihe (UTC bugün - 2 gün) kadardır. Her gün için görüntü bulunması garanti edilmez; veri kapsamı ve gecikme NASA GIBS ürününe bağlıdır. Ayrıntılar: [NASA GIBS veri kaynağı notları](data-sources/README.md).


### Uydu görüntülerini karşılaştırma

Ana panelde **Tarihleri karşılaştır** seçeneği iki farklı NASA GIBS MODIS Terra görüntüsünü yan yana gösterir. Sol panelin harita hareketi sağ panele eşzamanlı aktarılır; iki tarihin seçimi bağımsızdır. Bu, görsel inceleme aracıdır; otomatik değişim veya hasar tespiti değildir. Veri kapsamı için [kaynak notlarına](data-sources/README.md) bakın.


Karşılaştırma görünümünde Türkiye geneli, coğrafi bölgeler ve Sivas, İstanbul, İzmir, Hatay çevresi için odak alanı seçilebilir. Bunlar yaklaşık kamera alanlarıdır; resmî sınır veya otomatik değişim analizi değildir.
