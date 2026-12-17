# ANKA Türkiye — Teknik Mimari

**Durum:** Mimari temel / v0.2  
**Ürün deposu:** `aiveratech/anka-turkiye`  
**Referans:** God's Eye View yalnızca teknik ve UX referansıdır; ANKA'nın kod tabanı ve ürün kimliği bağımsız geliştirilir.

## 1. Ürün amacı

ANKA Türkiye; Türkiye'ye ilişkin doğrulanabilir coğrafi, çevresel ve afet verilerini tek bir harita merkezli çalışma alanında birleştiren gözlem ve analiz platformudur. Platform kamuya açık veya açıkça kullanım izni alınmış veri kaynaklarını kullanır. Her veri katmanı kaynağını, güncelleme zamanını, kapsamını ve varsa gecikmesini gösterir.

## 2. Ürün ilkeleri

- **Bağımsız ürün:** God's Eye View'dan kod kopyalamak veya fork'u ürün deposu yapmak yerine, genel UX ve teknik yaklaşımlardan ilham alınır; ANKA'nın uygulaması kendi ihtiyaçlarına göre yazılır.
- **Kaynak şeffaflığı:** Her gözlemde kaynak, zaman damgası, birim, coğrafi kapsam ve kalite/eksiklik bilgisi tutulur.
- **Güvenli veri kullanımı:** Yalnızca kamuya açık veya açıkça yetkilendirilmiş veriler; API koşulları ve yeniden kullanım/lisans hükümleri doğrulanmadan entegrasyon yapılmaz.
- **İnsan denetimi:** Uyarılar ve AI analizleri karar desteğidir; kritik afet kararları yetkili insanlarca verilir.
- **Mahremiyet:** Bireyleri tanıma, kimlik çözümleme, gizli kişi takibi veya kişisel hareket profili oluşturma özellikleri geliştirilmez.
- **Dayanıklılık:** Kaynak kesintileri, eski veri ve kısmi kapsama kullanıcıya açıkça gösterilir; başarısız yenileme son iyi veriyi sessizce silmez.

## 3. Hedef mimari

```text
Web / Mobile Browser
        |
        v
ANKA Web UI (TypeScript, component-based)
        |
        +---- CesiumJS map & layer controller
        |
        v
ANKA API (Python / FastAPI)
        |
        +---- Auth & role policy
        +---- Data-source adapters
        +---- Normalization & validation
        +---- Alert / analysis services
        +---- AI orchestration (local-first)
        |
        v
PostgreSQL + PostGIS
        |
        +---- Observations & source metadata
        +---- Administrative boundaries
        +---- User workspaces & audit events
```

Bu hedef mimaridir; mevcut dört dosyalı HTML/CSS/JavaScript prototipinin tamamı henüz bu mimariye taşınmış değildir. Taşıma aşamalı yapılır; çalışan prototip bir anda kırılmaz.

## 4. Uygulama katmanları

### Web istemcisi
- CesiumJS ile 2D/3D harita, Türkiye başlangıç görünümü ve katman kontrolü.
- Modül bazlı paneller: Earth, Air, Water, Sky, Food, Energy, Maritime ve Disaster.
- Mobil uyumlu arayüz; klavye erişilebilirliği ve düşük bant genişliği davranışı.
- Harita görselleştirmesi ile veri toplama/işleme sorumlulukları ayrıdır.

### API ve veri katmanı
- FastAPI REST API; sürümlenmiş uç noktalar.
- PostgreSQL/PostGIS; geometri, gözlem, kaynak ve zaman serisi saklama.
- Her kaynak için ayrı adapter: zaman aşımı, oran sınırı, şema doğrulama, önbellek ve kaynak atfı.
- Kaynak verisi normalize edilmeden doğrudan UI'ya aktarılmaz.

### AI katmanı
- Yerel model öncelikli yönlendirici; model yoksa açıkça belirtilen sınırlı kural tabanlı yanıt.
- Yalnızca yetkili veri araçlarına erişim; her yanıtta kullanılan veri kaynaklarını belirtme.
- AI, doğrulanmamış bilgiyi gerçek gözlem gibi sunmaz ve kritik eylemleri otomatik gerçekleştirmez.

## 5. Veri sözleşmesi

Her gözlem en az şu alanları taşır:

- `source_id`: sağlayıcı/adapter kimliği
- `source_record_id`: sağlayıcıdaki kayıt kimliği (varsa)
- `observed_at`: olayın/ölçümün zamanı (UTC)
- `ingested_at`: ANKA'nın alma zamanı (UTC)
- `geometry`: koordinat/geometri (SRID açıkça tanımlı)
- `value`, `unit`, `measurement_type`: ölçüm ve birimi
- `quality`: doğrulama ve kalite durumu
- `license_ref`: kaynak kullanım koşullarına referans

Eksik alanlar uydurulmaz. Zaman dilimi, koordinat sırası ve ölçü birimleri adapter katmanında normalize edilir.

## 6. İlk teslimat sırası

1. **Foundation:** depo yapısı, ürün kararları, API sözleşmesi, geliştirme ve test kuralları.
2. **Map core:** bağımsız harita uygulaması, Türkiye görünümü, idari sınırlar, katman kayıt sistemi.
3. **Earth module:** AFAD erişim koşulları doğrulanmış adapter, normalizasyon, kaynak etiketi ve testler.
4. **Air / weather:** UHKİA ve MGM erişim, API ve yeniden kullanım koşulları doğrulanmış bağlantılar; uygun değilse yalnızca izinli alternatifler.
5. **Water / fire / resilience:** veri sözleşmesine uyan, lisansı doğrulanmış adapter'lar.
6. **API & storage:** FastAPI, PostgreSQL/PostGIS, migration ve gözlem geçmişi.
7. **AI & identity:** yerel AI yönlendiricisi, kullanıcı rolleri, denetim kayıtları ve güvenlik kontrolleri.

Her aşama otomatik test, kaynak dokümantasyonu ve gözlemlenebilir hata davranışı olmadan tamamlanmış sayılmaz.

## 7. Güvenlik ve kapsam dışı özellikler

ANKA; silahlandırma, hedef seçimi, saldırı planlama, otonom hedefe yönelme/angajman, saldırı amaçlı sürü koordinasyonu, bireyleri yüz veya kimlik üzerinden tanıma ve gizli kişi takibi için tasarlanmaz. Afet ve kamu güvenliği modülleri toplulaştırılmış/coğrafi risk verileri ve yetkili insan denetimi ile sınırlıdır.

## 8. Şu anki durum

Depodaki `index.html`, `styles.css` ve `app.js` ilk web prototipidir. CesiumJS ve AFAD bağlantısı prototipte denenmektedir; uçtan uca güvenilir üretim entegrasyonu olarak kabul edilmez. API, veritabanı, gerçek AI servisi, kimlik sistemi ve otomatik test altyapısı henüz kurulmamıştır.


## 9. Repository workspace layout

The repository is organized by deployable applications, shared engines, product modules, and platform services:

```text
anka-turkiye/
├── apps/
│   ├── web/
│   ├── android/
│   └── windows/
├── engines/
│   ├── geo-engine/
│   ├── data-engine/
│   ├── ai-engine/
│   ├── time-engine/
│   └── trust-engine/
├── modules/
│   ├── global-eye/
│   ├── earth-watch/
│   ├── life-finder/
│   ├── disaster-rescue/
│   ├── cyber-watch/
│   ├── maritime-watch/
│   ├── sky-watch/
│   ├── infra-watch/
│   ├── world-pulse/
│   └── predictive-ai/
├── backend/
├── database/
├── data-sources/
├── infrastructure/
├── tests/
├── docs/
└── .github/workflows/
```

### Module boundaries and safety

- **Global Eye:** public/authorized geospatial overview; no covert surveillance or individual tracking.
- **Life Finder:** only authorized, human-supervised disaster assistance workflows with a lawful basis, strict access controls and audit logs. No face recognition, mass identification, device tracking or covert location discovery.
- **Cyber Watch:** defensive visibility for owned or explicitly authorized systems only; no unauthorized access, exploitation or attack automation.
- **Disaster Rescue:** aggregated hazard and resource coordination support; humans retain operational control.
- **Predictive AI:** explainable, uncertainty-aware risk estimates; never presents forecasts as facts or optimizes targeting/attacks.

Directories are scaffolding, not claims that these applications or services are implemented. Each module must add its own requirements, data contract, source/licensing review, tests and threat model before implementation.
