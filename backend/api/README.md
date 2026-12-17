# ANKA Backend API — v0.1 contracts

Framework bağımsız API sözleşmeleri ve route registry başlangıcı.

## Kapsam

- Ortak başarılı/hatalı yanıt modeli ve request ID.
- Health durumları: healthy, degraded, unavailable.
- HTTP method/path/operation ID için basit route kaydı.
- Yinelenen route tanımını reddetme.

## Kurulum ve test

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

## Sınırlar

Bu paket henüz HTTP sunucusu değildir. FastAPI/ASGI uygulaması, authentication middleware, rate limiting, CORS, OpenAPI üretimi, veritabanı, kuyruk ve gerçek motor adaptörleri henüz eklenmemiştir. Route registry yalnızca sözleşme tanımıdır; internete açık servis olarak kullanılmamalıdır.
