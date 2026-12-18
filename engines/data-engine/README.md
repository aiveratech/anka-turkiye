# ANKA Data Engine

ANKA'nın farklı sağlayıcılardan gelen ölçüm ve olayları ortak, kaynak izlenebilir bir sözleşmeye dönüştüren ilk Python paketi.

## İlk sürüm

- Kaynak metadata ve atıf bilgisi.
- Kanonik gözlem modeli.
- UTC'ye normalize edilen timezone-aware ISO-8601 zaman damgaları.
- WGS84 koordinat çifti doğrulaması.
- Ölçüm türü, birim, değer ve kalite durumu doğrulaması.
- GeoJSON Point serileştirmesi.
- Kaynaklar arası zaman-konum korelasyonu ve yinelenen kayıt kontrolü.
- Harici bağımlılık yok; Python 3.11+.

## Veri füzyonu

`correlate_observations` farklı kaynaklardan gelen gözlemleri varsayılan olarak 25 km ve 1 saatlik pencerede ilişkilendirir. Eşikler çağrıda değiştirilebilir. Aynı kaynağın kayıtları birbirine bağlanmaz. Aynı `source_id + source_record_id` kimliğine sahip birebir aynı kayıtlar tekilleştirilir; çelişen kopyalar hata üretir.

Önemli: Bu sürüm farklı ölçüm türlerini tek bir sayısal değere dönüştürmez. AFAD deprem kaydı ve MODIS bulut-maskesi kendi anlamlarını, kaynak kimliklerini ve ham değerlerini korur. Üretilen bağlantı yalnızca zamansal/mekânsal ilişki adayıdır; nedensellik veya doğrulanmış etki anlamına gelmez.

## Kurulum ve test

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

## Veri güveni

Kaynak lisansı/koşulları `license_ref` ile izlenir. Sağlayıcı verisi varsayılan olarak `unverified` niteliğindedir; yalnızca açık doğrulama adımlarından geçen kayıtlar `verified` yapılmalıdır. Bu paket henüz HTTP istemcisi, kuyruk, veritabanı, önbellek veya otomatik kaynak taraması içermez.

Her sağlayıcı için ayrı adapter kullanılmalıdır. Eksik zaman dilimi, koordinat veya ölçüm değeri uydurulmaz.
