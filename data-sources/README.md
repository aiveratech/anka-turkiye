# Data Sources

Harici veri sağlayıcılarının katalogları, erişim/lisans incelemeleri, adapter tanımları ve kaynak atıfları.

## İlk adapter

- [AFAD Earthquake Source](afad/README.md): AFAD'ın resmi Earthquake Web Service üzerinden son deprem kayıtlarını alır.
- Resmi servis dokümantasyonu: https://deprem.afad.gov.tr/event-service

Koşulları doğrulanmayan servisler etkinleştirilmez. AFAD adapter'ı kaynak atfını kaydeder; yeniden kullanım/ticari lisans koşullarının ayrıca doğrulanması gerektiğini belirtir.


## Harita altlığı: NASA GIBS MODIS Terra

- Katman: `MODIS_Terra_CorrectedReflectance_TrueColor`
- Servis: NASA Global Imagery Browse Services (GIBS), EPSG:3857 WMTS/XYZ erişimi.
- Arayüzde kullanılan zaman: UTC tarihinden iki gün önce; servis gecikmesi ve ürün bulunabilirliği nedeniyle en güncel görüntü garantisi verilmez.
- Çözünürlük/ölçek: GoogleMapsCompatible_Level9; yaklaşık 250 m/piksel ürün seviyesi. Yakınlaştırma sınırı 9'dur.
- Atıf: "Imagery provided by services from the Global Imagery Browse Services (GIBS), operated by the NASA/GSFC Earth Science Data and Information System (ESDIS) with funding provided by NASA/HQ."
- Bu katman geniş alanlı günlük gözlem bağlamı sağlar; yüksek çözünürlüklü ticari uydu görüntüsü, anlık görüntü veya afet hasar doğrulaması değildir.
- Resmî dokümantasyon: https://nasa-gibs.github.io/gibs-api-docs/access-basics/ ve https://nasa-gibs.github.io/gibs-api-docs/access-advanced-topics/


### Tarih seçilebilir uydu görüntüsü

- ANKA arayüzünde kullanıcı, MODIS Terra True Color katmanı için tarih seçebilir.
- Seçim aralığı ürünün başlangıç tarihi olan 2000-02-24 ile arayüzün varsayılan son tarih sınırı (UTC bugün - 2 gün) arasındadır.
- İstek GIBS WMTS zaman boyutunu URL yolunda tarih ile kullanır. Seçilen her tarihte veri bulunacağı garanti edilmez; boş/eksik karo, o tarihte ürün verisinin bulunmaması veya servis erişim sorunu anlamına gelebilir.
- Zaman boyutu ve tarih biçimi NASA GIBS Access Basics belgesine göre uygulanır: https://nasa-gibs.github.io/gibs-api-docs/access-basics/


### Yan yana tarih karşılaştırması

- Ana panelde iki tarih, iki ayrı Cesium görüntü panelinde yan yana açılır.
- Sol panelin kamera hareketi sağ panele eşzamanlı aktarılır; karşılaştırma aynı coğrafi alanı ve ölçeği takip edecek şekilde tasarlanmıştır.
- Her panelin tarihi bağımsız değiştirilebilir. Görüntüler NASA GIBS MODIS Terra True Color katmanından alınır.
- Günlük görüntü bulunabilirliği garanti edilmez. Bu görünüm görsel karşılaştırma aracıdır; otomatik değişim tespiti, sınıflandırma veya afet hasar değerlendirmesi yapmaz.


### Coğrafi odak alanları

- Görüntü karşılaştırma araç çubuğu Türkiye geneli, yedi coğrafi bölge ve Sivas, İstanbul, İzmir, Hatay çevresi için hazır harita görünümü sunar.
- Bu alanlar yaklaşık görüntüleme dikdörtgenleridir; resmî il/bölge sınır poligonları veya idari alan istatistiği değildir.
- Odak seçimi iki tarih paneline aynı kamera alanını uygular. Bu işlem görüntü piksellerinden otomatik değişim, hasar veya risk sonucu üretmez.
