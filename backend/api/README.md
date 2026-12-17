# ANKA Backend API — v0.3

FastAPI tabanlı servis katmanı. Data Engine'in normalizasyon sözleşmesini kullanır; `DATABASE_URL` tanımlandığında PostgreSQL + PostGIS üzerinde kalıcı kayıt yapar. AFAD'ın resmi deprem servisi için AFAD adapter'ı da içerir.

## Uç noktalar

- `GET /health` — servis ve yapılandırılmışsa veritabanı sağlık kontrolü.
- `POST /observations` — gözlemi doğrular, UTC'ye normalize eder ve kaydeder.
- `GET /observations` — kayıtları listeler; `source_id`, `measurement_type`, `limit` filtreleri.
- `POST /sources/afad/earthquakes/sync` — AFAD'dan son deprem kayıtlarını alır, normalize eder ve kaynak atfıyla içeri aktarır. Parametreler: `limit` (1–1000), isteğe bağlı `min_magnitude` (0–10).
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
export DATABASE_URL="postgresql://anka:PAROLA@localhost:5432/anka"
```

Ardından:

```bash
uvicorn anka_api.app:app --app-dir backend/api/src --reload
```

Veritabanı bağlantısı yapılandırılmadığında API geçici bellek deposuna döner. Bu mod geliştirme ve test içindir; süreç kapanınca veriler kaybolur.

AFAD servisi 10 saniyeden daha sık sorgulanmamalıdır. Bu uç nokta çağrıyla tetiklenen senkronizasyondur; henüz zamanlanmış polling yoktur. AFAD kayıtları `unverified` kalite etiketiyle tutulur.

## Test

```bash
PYTHONPATH=backend/api/src:engines/data-engine/src:data-sources/afad python -m unittest discover -s backend/api/tests -v
PYTHONPATH=data-sources/afad python -m unittest discover -s data-sources/afad/tests -v
```

## Üretim öncesi eksikler

Authentication/authorization, rate limiting, CORS allowlist, kalıcı audit, kaynak kayıt defteri yönetimi, migration otomasyonu, backup/restore, secret management ve entegrasyon testleri tamamlanmadan internete açık üretim servisi olarak kullanılmamalıdır.
