# ANKA Trust Engine

ANKA genelinde veri kökeni, temel rol kontrolü ve denetim izi için ilk güven katmanı.

## v0.1 kapsamı

- Kaynak kimliği, lisans referansı, atıf, kayıt kimliği ve toplama zamanını zorunlu tutan provenance modeli.
- UTC'ye normalize edilen, değişmez audit event modeli.
- Süreç içinde çalışan, thread-safe ve append-only audit log.
- Rol eşleşmesine dayalı, varsayılanı deny olan basit erişim kararı.

## Kurulum ve test

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

## Güvenlik sınırları

Bu paket üretim kimlik doğrulaması değildir. Kullanıcı/servis kimliği doğrulamaz, token veya oturum yönetmez, veritabanına kalıcı audit yazmaz ve dağıtık sistemler arasında politika senkronizasyonu yapmaz. Gerçek uygulamada kimlik doğrulama sağlayıcısı, merkezi politika motoru, kalıcı ve bütünlüğü korunan audit depolaması, erişim denetimi testleri ve güvenlik incelemesi gerekir.

Yetki yapılandırması boşsa erişim reddedilir. Bu temel rol kesişimi tek başına hassas afet veya kritik altyapı verileri için yeterli güvenlik kontrolü sayılmaz.
