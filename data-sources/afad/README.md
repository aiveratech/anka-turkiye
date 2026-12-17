# ANKA AFAD Earthquake Source

AFAD Deprem Dairesi'nin resmi Earthquake Web Service kaynağından son deprem kayıtlarını alır ve ANKA Observation giriş formatına dönüştürür.

## Resmi servis

- Dokümantasyon: https://deprem.afad.gov.tr/event-service
- Güncel endpoint: `https://servisnet.afad.gov.tr/apigateway/deprem/apiv2/event/filter`
- JSON alanları: eventID, date, latitude, longitude, depth, magnitude, type, location, province, district.
- Tarihler UTC'dir. AFAD dokümanında belirtilen naif ISO tarih gösterimi UTC kabul edilerek açıkça UTC'ye bağlanır.
- Servis son 1000 olayı sağlar; istek başına en fazla 1000 kayıt.
- AFAD, 10 saniyeden sık sorgulamanın yeni veri sağlamadığını belirtir. Otomatik polling daha sonra en az 10 saniye aralığı ve kontrollü retry ile tasarlanmalıdır.

## Kurulum

```bash
python -m pip install -e data-sources/afad
```

## Güven ve lisans notu

Veriler AFAD kaynaklıdır ve her kayıtta AFAD atfı tutulur. AFAD servis sayfası kaynak atfı ister; bu adapter lisans referansını açıkça "lisans kaydı doğrulanmalı" şeklinde işaretler. Ticari/yeniden dağıtım kullanımı öncesi AFAD kullanım koşulları ve veri yeniden kullanım izinleri ayrıca hukuk/uyum incelemesinden geçirilmelidir.

Her kayıt başlangıçta `unverified` kalır. Kaynağın resmi olması tek başına ANKA'nın bağımsız doğrulaması anlamına gelmez.

## Test

```bash
PYTHONPATH=. python -m unittest discover -s tests -v
```
