# ANKA Data Engine

ANKA'nın farklı sağlayıcılardan gelen ölçüm ve olayları ortak, kaynak izlenebilir bir sözleşmeye dönüştüren ilk Python paketi.

## İlk sürüm

- Kaynak metadata ve atıf bilgisi.
- Kanonik gözlem modeli.
- UTC'ye normalize edilen timezone-aware ISO-8601 zaman damgaları.
- WGS84 koordinat çifti doğrulaması.
- Ölçüm türü, birim, değer ve kalite durumu doğrulaması.
- GeoJSON Point serileştirmesi.
- Harici bağımlılık yok; Python 3.11+.

## Kurulum ve test

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

## Veri güveni

Kaynak lisansı/koşulları `license_ref` ile izlenir. Sağlayıcı verisi varsayılan olarak `unverified` niteliğindedir; yalnızca açık doğrulama adımlarından geçen kayıtlar `verified` yapılmalıdır. Bu paket henüz HTTP istemcisi, kuyruk, veritabanı, önbellek veya otomatik kaynak taraması içermez.

Bu sürüm sağlayıcıya özgü payload'ları kendi başına yorumlamaz; her sağlayıcı için ayrı adapter yazılmalıdır. Eksik zaman dilimi, koordinat veya ölçüm değeri uydurulmaz.
