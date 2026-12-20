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

### Kalite maskesi sözleşmesi (analiz çekirdeği)

- `pixel-compare.js` haricî kalite maskelerini piksel bazında birleştirebilir; iki maskeden herhangi biri bir pikseli 0 olarak işaretlerse piksel analiz dışında kalır.
- Maske tanımları `no-data`, `cloud-shadow` ve `external-quality` olarak ayrıdır. `no-data` maskesi yalnızca eksik/verisiz pikselleri temsil eder; bulut/gölge tespiti olarak etiketlenemez.
- NASA GIBS belgelerinde `MODIS_Terra_Data_No_Data` maskesinin kullanım örneği vardır. Bu katman bulut maskesi değildir. NASA'nın MOD35_L2 ürünü ayrı bir Level-2 bulut maskesi ürünüdür; GIBS WMTS'de aynı adlı doğrudan görüntüleme katmanı olduğu bu sürümde doğrulanmamıştır.
- Mevcut kod maske kaynağından otomatik raster indirme, yeniden projeksiyon, piksel hizalama veya MOD35_L2 HDF çözümleme yapmaz. Birleştirme fonksiyonu yalnızca önceden aynı grid'e hizalanmış binary maskeler üzerinde çalışır.
- Kaynaklar: https://nasa-gibs.github.io/gibs-api-docs/python-usage/ ; https://modarch.gsfc.nasa.gov/data/dataprod/mod35.php ; https://nasa-gibs.github.io/gibs-api-docs/access-basics/

### MODIS Terra Cloud Mask (MOD35_L2) — doğrulanmış ürün bilgisi ve ilk ayrıştırıcı

- NASA MOD35_L2, Terra MODIS Level-2 bulut maskesi ürünüdür; 1 km ve nadir noktasında 250 m maskeler, kalite bilgileri ve gölge göstergesi içerir. Ürün HDF-EOS biçimindedir. Kaynak: https://modis.gsfc.nasa.gov/data/dataprod/mod35.php
- `Cloud_Mask` SDS ilk baytında bit 0 belirlenme bayrağı, bit 1–2 görüş alanı bulut güveni, bit 3 gündüz/gece, bit 4 sunglint, bit 5 kar/buz arka planı, bit 6–7 kara/su sınıfı bulunur. Kaynak: https://atmosphere-imager.gsfc.nasa.gov/products/cloud-mask/format-content
- `modis-cloud-mask.js` bu ilk baytın alanlarını çözümler ve önceden ayrıştırılmış piksellerden seçilen güven düzeyine göre binary açık-piksel maskesi oluşturur.
- Bu modül HDF-EOS dosyası indirme/okuma, `Cloud_Mask` SDS çıkarma, swath geolocation, yeniden projeksiyon veya GIBS görüntüleriyle piksel hizalama yapmaz. Ayrıca `Quality_Assurance` SDS içindeki 10 baytlık QA bit alanlarını henüz çözümlemez.
- MODIS bulut maskesinin kendi çözünürlüğü ve swath geometrisi, GIBS True Color karo grid'i ile doğrudan aynı değildir. Yeniden örnekleme/ortak grid kurulmadan maskeyi RGB piksellerine uygulamak geçerli kabul edilmez.
- QA bit alanları için Collection 6.1 QA Plan esas alınmalıdır: https://modis-images.gsfc.nasa.gov/_docs/QA_Plan_C61_Master_2017_03_15.pdf

### MODIS mask byte-array girişi ve hizalama kapısı

- `decodeCloudMaskBytes` fonksiyonu, önceden HDF-EOS/Cloud_Mask SDS içinden çıkarılmış byte dizisini açık byte offset, pixel stride ve pixel count ile çözümler.
- Bu giriş fonksiyonu HDF/HDF-EOS dosyası açmaz, SDS seçmez veya swath geolocation üretmez. Bayt dizisinin doğru SDS'den ve doğru ürün alanından çıkarılmış olması çağıranın sorumluluğundadır.
- `validateSwathAlignment` tarih, CRS, raster boyutu, bounding box ve çözünürlüğün birebir uyumunu zorunlu tutar. Uyumsuz swath ile GIBS görüntüsü maskeleme analizine alınmaz.
- MOD35_L2 swath geometrisi genellikle GIBS XYZ/WMTS karo grid'iyle aynı değildir. Bu nedenle bu sürümde gerçek MODIS maskesi GIBS RGB görüntüsüne otomatik uygulanmaz; ortak grid'e yeniden örnekleme ve geolocation dönüşümü sonraki entegrasyon işidir.

### HDF-EOS4 dosyasından gerçek Cloud_Mask SDS okuma

- `data-sources/modis/modis_hdf4.py` modülü, NASA MOD35_L2 HDF4 dosyasındaki `Cloud_Mask` SDS'ini `pyhdf` ile açar ve her pikselin altı baytlık kaydından ilk baytı çıkarır.
- HDF4 okuma bağımlılığı isteğe bağlıdır: `pip install -e "data-sources/modis[hdf4]"`.
- Modül dosyanın gerçekten mevcut olmasını, SDS'in üç boyutlu olmasını, ilk boyutun 6 olmasını ve piksel değerlerinin byte aralığında kalmasını doğrular.
- Çıktı açıkça `georeferenced: false` ve `alignment_status: not-aligned` olarak işaretlenir. Bunun nedeni MOD35_L2 Cloud_Mask'ın 1 km, Latitude/Longitude SDS'lerinin ise 5 km çözünürlükte olmasıdır. Geolocation/interpolation ve ortak harita grid'ine dönüştürme henüz bu adaptörde yapılmaz.
- `read_geolocation_5km` artık aynı HDF4 dosyasındaki `Latitude` ve `Longitude` SDS'lerini ayrı bir 5-km grid olarak okur; iki dizinin boyutlarını ve koordinat aralıklarını doğrular. Çıktı `aligned_to_cloud_mask: false` olarak kalır; 1-km Cloud_Mask piksellerine koordinat yayma, enterpolasyon veya yeniden projeksiyon yapmaz.
- NASA ürün dokümanına göre 35_L2 coğrafi koordinatları 5-km çözünürlüktedir ve her 5×5 km alanın merkez 1-km giriş pikselinden türetilir. Bu nedenle bu aşamada doğru yaklaşım koordinatları kendi grid'inde tutmak ve henüz GIBS/RGB ile piksel eşleştirmesi iddia etmemektir. Kaynak: https://atmosphere-imager.gsfc.nasa.gov/products/cloud-mask/grids-mapping
- `sample_cloud_mask_centers`, NASA'nın belirttiği her 5×5 1-km bloğun merkezindeki (1 tabanlı (3,3), Python'da [2][2]) Cloud_Mask byte-0 değerini seçer ve bunu aynı indeksli 5-km geolocation hücresiyle eşler. Boyut doğrulaması, along-swath yönünde tam 5 katı; across-swath yönünde ise 5 katına ek olarak 0–4 kuyruk pikseline izin verir. Son dört pikselin atılması NASA'nın 1354 adet 1-km across-swath pikseline karşı 270 adet 5-km koordinat noktası açıklamasıyla uyumludur.
- Bu işlem yalnızca merkez piksel örneklemesidir; ara piksel değerleri üretilmez, koordinatlar enterpole edilmez, swath projekte edilmez ve GIBS ile eşleştirilmez. Çıktıdaki `georeferenced: true` ifadesi yalnızca örneklenen piksellerin MODIS'in kendi 5-km Latitude/Longitude hücrelerine bağlandığını belirtir.
- Kaynaklar: https://atmosphere-imager.gsfc.nasa.gov/products/cloud-mask/grids-mapping ve https://atmosphere-imager.gsfc.nasa.gov/products/cloud-mask/format-content
- NASA ürün formatı: https://atmosphere-imager.gsfc.nasa.gov/products/cloud-mask/format-content
- HDF-EOS dosya yapısı ve SDS tanımları: https://ladsweb.modaps.eosdis.nasa.gov/filespec/MODIS/4/MOD35_L2.CDL.fs

- `build_geolocation_geojson`, merkez piksel örneklemesi ve 5-km Latitude/Longitude grid'i boyutları eşleştiğinde GeoJSON FeatureCollection üretir. Koordinat sırası GeoJSON standardına uygun olarak [boylam, enlem] şeklindedir. Her nokta kaynak dosya ve swath satır/sütun indeksini taşır.
- Bu GeoJSON, MODIS'in düzensiz swath örnek noktalarını gösterir; 5-km alan poligonları veya düzenli raster hücreleri değildir. Çıktı metadata'sı CRS84 koordinat kullanımını belirtir; yeniden projeksiyon ve NASA GIBS karo hizalaması yapılmış gibi sunulmaz.


### MOD35_L2 HDF4 → GeoJSON tek komut akışı

- `data-sources/modis/convert_mod35.py`, yerel bir Terra MODIS MOD35_L2 HDF4 granülünü tek komutla GeoJSON'a dönüştürür:
  `python data-sources/modis/convert_mod35.py INPUT.hdf OUTPUT.geojson`
- HDF4 desteği için önce `python -m pip install -e "data-sources/modis[hdf4]"` kurulmalıdır. Bu komut dosyayı indirmez; giriş HDF4 dosyası kullanıcının yerel makinesinde bulunmalıdır.
- İş akışı Cloud_Mask byte 0, 5-km Latitude/Longitude SDS'leri, 5×5 merkez piksel örneklemesi ve GeoJSON üretimini ardışık çalıştırır. Çıktı dosyası geçici dosyaya yazılır ve işlem başarılı olursa atomik olarak hedefe taşınır.
- GeoJSON metadata'sı ürün, sensör, kaynak dosya, örnekleme yöntemi, 5-km nadir çözünürlüğü, kuyruk piksel sayısı ve kalite uyarısını taşır. Ham byte değerleri bağımsız doğrulanmış bulut sınıfı veya afet tespiti değildir; GIBS hizalaması ve yeniden projeksiyon yapılmaz.
- Dönüştürme testi HDF4 API'sini taklit eden fixture kullanır; gerçek bir NASA HDF4 granülüyle uçtan uca doğrulama henüz yapılmamıştır.


## Su Gözlem kaynak değerlendirmesi

Aday hidroloji kaynaklarının erişim, güncellik, çözünürlük ve entegrasyon kabul kapıları için [Su Gözlem kaynak değerlendirmesine](water-watch-assessment.md) bakın. Bu belge canlı adaptör bulunduğu anlamına gelmez.
