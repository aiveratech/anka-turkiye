# ANKA Backend API — v0.2

FastAPI tabanlı ilk çalışan servis katmanı. Data Engine'in normalizasyon sözleşmesini kullanarak kaynaklı gözlemleri kabul eder.

## Uç noktalar

- `GET /health` — servis sağlık durumu ve sürüm.
- `POST /observations` — gözlemi doğrular, UTC'ye normalize eder ve prototip belleğine ekler.
- `GET /observations` — gözlemleri listeler; `source_id`, `measurement_type` ve `limit` filtreleri desteklenir.
- `GET /docs` — FastAPI tarafından üretilen OpenAPI arayüzü.

Her yanıtta request ID döndürülür; ayrıca `X-Request-ID` yanıt başlığı eklenir. Kaynak atfı ve lisans referansı zorunludur. Kalite varsayılanı `unverified` değeridir.

## Kurulum

Depo kök dizininden:

```bash
python -m pip install -e engines/data-engine
python -m pip install -e "backend/api[test]"
uvicorn anka_api.app:app --app-dir backend/api/src --reload
```

API varsayılan olarak `http://127.0.0.1:8000` adresinde çalışır.

## Test

```bash
PYTHONPATH=backend/api/src:engines/data-engine/src python -m unittest discover -s backend/api/tests -v
```

## Önemli prototip sınırları

- Gözlemler yalnızca süreç belleğinde tutulur; servis yeniden başlayınca silinir.
- Kaynak metadata şu aşamada istekte taşınır; henüz güvenilir bir kaynak kayıt defteriyle doğrulanmaz.
- Authentication, authorization middleware, rate limiting, CORS politikası, kalıcı veritabanı, kuyruk ve dağıtık audit entegrasyonu henüz yoktur.
- Bu nedenle internete açık üretim servisi olarak kullanılmamalıdır.
