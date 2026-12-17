# ANKA Time Engine

ANKA olay ve ölçümlerini güvenilir, karşılaştırılabilir zaman çizgilerinde birleştirmek için ilk Python paketi.

## İlk sürüm

- Zaman dilimi belirtilmiş tarih/saat zorunluluğu.
- UTC normalizasyonu.
- Kronolojik sıralama.
- Uçları dahil eden zaman penceresi filtreleme.
- Yapılandırılabilir veri eskimesi (freshness) kontrolü.
- Harici bağımlılık yok; Python 3.11+.

## Kurulum ve test

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

## Zaman politikası

ANKA içindeki olay ve ölçüm zamanları UTC olarak saklanır. Kullanıcı arayüzü yerel saat diliminde sunabilir; ham kaynak zamanı ve kaynak saat dilimi kaybolmamalıdır. Saat dilimi bulunmayan timestamp'ler sessizce UTC kabul edilmez. Gelecek zaman damgaları bu pakette otomatik olarak eski sayılmaz; saat kayması ayrı bir doğrulama kuralıdır.

Bu paket henüz zaman serisi veritabanı, takvim/astronomi hesapları, cron veya gerçek zamanlı akış işlemcisi içermez.
