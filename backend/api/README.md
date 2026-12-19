# ANKA Backend API — v0.4

FastAPI tabanlı servis katmanı. Data Engine'in normalizasyon sözleşmesini kullanır; `DATABASE_URL` tanımlandığında PostgreSQL + PostGIS üzerinde kalıcı kayıt yapar. AFAD'ın resmi deprem servisi için AFAD adapter'ı da içerir.

## Uç noktalar

- `GET /health` — servis ve yapılandırılmışsa veritabanı sağlık kontrolü.
- `POST /observations` — gözlemi doğrular, UTC'ye normalize eder ve kaydeder.
- `GET /observations` — kayıtları listeler; `source_id`, `measurement_type`, `observed_from`, `observed_to`, `province`, `min_magnitude`, `max_magnitude`, `limit` filtreleri. Tarih filtreleri saat dilimi içeren ISO-8601 olmalıdır ve iki sınır da kapsayıcıdır.
- `GET /analytics/earthquakes/by-province` — seçilen tarih aralığındaki kayıtlı deprem gözlemlerini il bazında sayar; en büyük büyüklük, ortalama derinlik ve son gözlem zamanını döndürür.
- `POST /sources/afad/earthquakes/sync` — `X-ANKA-Ingestion-Token` başlığıyla korunan AFAD senkronizasyonu.
- `POST /sources/modis/granules/ingest` — dönüştürülmüş MOD35_L2 native-swath GeoJSON verisini doğrular ve kaynak atfıyla içeri aktarır (en fazla 10.000 örnek). HDF4 indirme/dönüştürme bu uç noktanın dışındadır.\n- `GET /sources/afad/earthquakes/coverage` — ANKA'da saklanan deprem kayıtlarının sayısını, tarih aralığını ve il kapsamını raporlar; tarihsel eksiksizlik garantisi vermez. Parametreler: `limit` (1–1000), isteğe bağlı `min_magnitude` (0–10).
- `GET /docs` — OpenAPI arayüzü.

Her yanıtta request ID bulunur; `X-Request-ID` yanıt başlığı da eklenir. Kaynak lisans ve atıf bilgisi zorunludur. Kalite varsayılanı `unverified` değeridir.

## Kurulum

```bash
python -m pip install -e engines/data-engine
python -m pip install -e data-sources/afad
python -m pip install -e "backend/api[test]"
```

Veritabanı kullanacaksanız PostgreSQL üzerinde PostGIS kurun ve migration'ı uygulayın:

```bash
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f database/migrations/001_initial_postgis.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f database/migrations/002_earthquake_query_indexes.sql
export DATABASE_URL="postgresql://anka:PAROLA@localhost:5432/anka"
```

Ardından:

```bash
uvicorn anka_api.app:app --app-dir backend/api/src --reload
```

Veritabanı bağlantısı yapılandırılmadığında API geçici bellek deposuna döner. Bu mod geliştirme ve test içindir; süreç kapanınca veriler kaybolur.

AFAD servisi 10 saniyeden daha sık sorgulanmamalıdır. Senkronizasyon uç noktası yalnızca `ANKA_INGESTION_TOKEN` ortam değişkeni tanımlandığında ve eşleşen `X-ANKA-Ingestion-Token` başlığı gönderildiğinde çalışır. Zamanlanmış GitHub Actions iş akışı 15 dakikada bir çalışır. Render ortamında `ANKA_INGESTION_TOKEN`, GitHub Actions secrets bölümünde aynı değerle `ANKA_INGESTION_TOKEN` ve GitHub Actions variables bölümünde `ANKA_API_URL` tanımlanmalıdır. AFAD kayıtları `unverified` kalite etiketiyle tutulur. Kaynak kayıt kimliği mevcutsa `(source_id, source_record_id)` benzersiz kısıtı aynı kaydın tekrar içe alınmasını engeller; kayıt kimliği olmayan kaynak satırları için bu garanti yoktur. AFAD senkronizasyonu hâlâ son kayıtları çeker; bu özellik tek başına eksiksiz tarihsel arşiv oluşturmaz. İl analizleri yalnızca ANKA veritabanında mevcut olan kayıtları kapsar; eksiksizlik iddiası değildir.

## Test

```bash
PYTHONPATH=backend/api/src:engines/data-engine/src:data-sources/afad python -m unittest discover -s backend/api/tests -v
PYTHONPATH=data-sources/afad python -m unittest discover -s data-sources/afad/tests -v
```

## Üretim öncesi eksikler

Authentication/authorization, rate limiting, CORS allowlist, kalıcı audit, kaynak kayıt defteri yönetimi, migration otomasyonu, backup/restore, secret management ve entegrasyon testleri tamamlanmadan internete açık üretim servisi olarak kullanılmamalıdır.
