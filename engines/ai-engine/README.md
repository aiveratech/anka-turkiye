# ANKA AI Engine

ANKA modüllerinin ürettiği bulguları kaynak kanıtlarıyla ilişkilendirmek için ilk sürüm AI çekirdeği.

## v0.1 kapsamı

- Kaynak kimliği ve gözlem zamanı taşıyan değişmez Evidence modeli.
- Verified, partial, unverified ve stale kalite etiketleri.
- Supported, insufficient_evidence ve conflicting_evidence bulgu durumları.
- Kanıt yetersizse desteklenmiş sonuç üretmeme.
- Sayısal güven skoru uydurmama; confidence alanı varsayılan olarak boş.
- Çatışmalı kanıtta insan incelemesi gerekliliğini belirtme.

## Kurulum ve test

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

## Önemli sınırlar

Bu sürüm bir LLM çalıştırmaz, model indirmez veya yerel model sunucusuna bağlanmaz. Bir kanıtın gerçekten doğru olduğunu doğrulamaz; yalnızca gelen kalite etiketlerini ve çelişki işaretini muhafazakâr biçimde işler. Gerçek model adaptörü, retrieval, prompt yönetimi, değerlendirme veri setleri ve insan onay akışı sonraki aşamalardır.

ANKA AI, afet ve kritik altyapı gibi yüksek etkili alanlarda tek başına karar vermez. Sonuçlar kaynaklarıyla sunulmalı ve yetkili insan denetiminden geçmelidir.
