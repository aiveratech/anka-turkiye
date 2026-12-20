# Water Watch — kaynak değerlendirmesi

Bu belge, Su Gözlem modülüne aday veri kaynaklarının erişim ve ölçüm kapsamını ayırır. Bu aşamada canlı veri adaptörü etkin değildir.

## 1. Copernicus Land Monitoring Service — Water Bodies

- Ürün: Water Bodies 2020-present, global, monthly, version 2.
- Kaynak: Sentinel-2 MSI.
- Kapsam: Küresel; Türkiye'yi kapsar.
- Mekânsal çözünürlük: 300 m raster.
- Zamansal kapsam: 2020–günümüz.
- Güncellik: Aylık; ürün sayfası güncellik bilgisini aylık olarak tanımlar.
- Kalite: CLMS ürün sayfasında doğrulanmış (Validated) olarak işaretlenir.
- Erişim: Copernicus Data Space Ecosystem üzerinden Copernicus Browser, S3/EODATA ve OData; ayrıca Sentinel Hub BYOC koleksiyonlarıyla API erişimi belgelenmiştir.
- Kullanım: İç su yüzeyi alanı ve mevsimsel değişimlerin izlenmesi için adaydır.
- Sınırlama: Baraj doluluk yüzdesi, su kotu, debi veya anlık taşkın uyarısı değildir. 300 m aylık raster, küçük su kütleleri ve hızlı değişimler için yeterli olmayabilir.
- Lisans/atıf: CLMS dokümantasyonu ürünün ücretsiz olduğunu ve her amaçla kullanılabildiğini belirtir; ürün atfı ve veri politikası yine de uygulamada korunmalıdır.
- Durum: Kaynak ve ürün özellikleri doğrulandı; ANKA kimlik bilgileri, koleksiyon erişimi, veri indirme ve raster işleme hattı henüz kurulmadı. Canlı entegrasyon sayılmaz.

Resmî belgeler:
- Ürün sayfası: https://land.copernicus.eu/en/products/water-bodies/water-bodies-global-v2-0-300m/
- API ve erişim dokümantasyonu: https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/clms/bio-geophysical-parameters/water-bodies/water-bodies/wb_global_300m_monthly_v2.html

## 2. Meteoroloji Genel Müdürlüğü — yağış ve kuraklık

- MGM resmî sayfası gerçekleşen toplam yağışlar, havzalara göre yağış, yağış değerlendirmeleri ve meteorolojik kuraklık analizlerini yayımlar.
- MGM'nin MEVBİS sistemi istasyon gözlemleri ve arşiv verilerine erişim sunar. Resmî sayfada yağış miktarı verilerinin istasyon türüne göre günlük erişim aralıkları açıklanır.
- Erişim modeli: MEVBİS kullanıcı tabanlı erişim ve veri sunum/satış arayüzü olarak tanımlanmıştır. Bu araştırmada kamuya açık, belgelenmiş ve kimlik bilgisi gerektirmeyen bir makine API'si doğrulanmadı.
- Durum: Veri ürünleri mevcut; ANKA tarafından otomatik kullanım, API sözleşmesi ve yeniden kullanım koşulları doğrulanmadı. Scraping veya belgelenmemiş uç nokta kullanılmayacak.

Resmî belge:
- https://mgm.gov.tr/site/bilgi-edinme.aspx?r=d
- MEVBİS: https://mevbis.mgm.gov.tr

## 3. DSİ — baraj ve su seviyesi

- Bu incelemede DSİ baraj doluluk, rezervuar kotu veya akım gözlemleri için kamuya açık, belgelenmiş ve otomatik erişime uygun bir API/indirilebilir veri sözleşmesi doğrulanmadı.
- Durum: Beklemede. Resmî veri erişim yöntemi, güncelleme sıklığı, kullanım ve yeniden dağıtım koşulları yazılı olarak doğrulanmadan adaptör geliştirilmeyecek.

## Entegrasyon sırası ve kabul kapıları

1. Copernicus Water Bodies için CDSE/Sentinel Hub erişim yolunu, koleksiyon kimliğini, örnek bir Türkiye alanı indirmesini ve veri atfını doğrula.
2. Raster verisini kaynak tarihi, üretim tarihi, çözünürlük, CRS, kalite katmanı ve kaynak URI'siyle sakla; aylık ürünleri anlık ölçüm gibi gösterme.
3. MGM için MEVBİS/kurumsal veri erişimi ve yeniden kullanım koşullarını doğrula; kamuya açık web sayfasını API kabul etme.
4. DSİ için resmî veri paylaşım yöntemi ve lisans/izin doğrulaması tamamlanmadan baraj doluluk göstergesi yayımlama.
5. API sözleşmesi, PostGIS şeması, kaynak atfı, güncellik kontrolleri ve başarısızlık testleri tamamlanmadan hiçbir kaynak canlı olarak işaretlenmeyecek.

## Kaynak güvenliği ve kullanıcı arayüzü

- Eksik veri, sıfır su veya sıfır yağış olarak yorumlanmayacak.
- Aylık uydu su yüzeyi sınıflaması, istasyon ölçümü veya baraj doluluk oranı olarak etiketlenmeyecek.
- Her ölçümde kaynak, ölçüm/ürün tarihi, erişim zamanı, mekânsal çözünürlük, kalite durumu ve veri kapsamı gösterilecek.
- Bu değerlendirme bir kaynak incelemesidir; henüz canlı veri entegrasyonu değildir.
