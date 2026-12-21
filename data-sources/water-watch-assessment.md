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

- MGM resmî sayfası gerçekleşen toplam yağışlar, havzalara göre alansal yağış, aylık/kümülatif yağış raporları, yağış değerlendirmeleri ve meteorolojik kuraklık analizlerini yayımlar.
- Havza yağış sayfası, istasyonlardan noktasal ölçümlerin CBS altında Kriging yöntemiyle alansal hesaplandığını açıklar.
- MGM'nin MEVBİS sistemi istasyon gözlemleri ve arşiv verilerine erişim sunar. Resmî sayfada yağış miktarı verilerinin istasyon türüne göre günlük erişim aralıkları açıklanır.
- Erişim modeli: Açık web ürünleri tarayıcı üzerinden görüntülenebilir. MEVBİS kullanıcı tabanlı erişim ve veri sunum/satış arayüzü olarak tanımlanmıştır. Kamuya açık, belgelenmiş ve kimlik bilgisi gerektirmeyen bir makine API'si doğrulanmadı.
- Durum: Açık raporlar ve haritalar kaynak adayıdır; ANKA'nın bunları otomatik ve sürdürülebilir biçimde alabileceği API/indirilebilir veri sözleşmesi ve yeniden kullanım koşulları henüz doğrulanmadı. Scraping veya belgelenmemiş uç nokta üretim entegrasyonunda kullanılmayacak.

Resmî belgeler:
- Bilgi edinme ve meteorolojik veri: https://mgm.gov.tr/site/bilgi-edinme.aspx?r=d
- Havzalara göre alansal yağış: https://www.mgm.gov.tr/Veridegerlendirme/havzalara-gore-yagis.aspx
- Yağış raporu: https://mgm.gov.tr/veridegerlendirme/yagis-raporu.aspx
- MEVBİS: https://mevbis.mgm.gov.tr

## 3. DSİ — baraj doluluk ve su istatistikleri

- Tarım ve Orman Bakanlığının resmî istatistik portalında “Su Kaynakları ve Tarımsal Sulama İstatistikleri 2024” altında iki indirilebilir tarihsel veri dosyası listelenir:
  - “4.7. Havza Bazında Baraj Doluluk Oranları, 2010–2024” (XLS).
  - “4.8. İl Bazında Baraj Doluluk Oranları, 2010–2024” (XLS).
- Aynı yayında yüzey suyu potansiyeli, yeraltısuyu potansiyeli, yeraltısuyu seviye gözlem kuyuları ve diğer su/sulama istatistikleri de listelenir.
- Tarım ve Orman Bakanlığının 23 Haziran 2026 tarihli duyurusu, DSİ'nin Türkiye genelindeki ve dört büyükşehirdeki barajların aktif doluluk oranlarını günlük paylaşacağını ve DSİ Yağış ve Baraj Doluluk Bilgi Sistemi adresini belirtir: https://yagisbarajdoluluk.dsi.gov.tr
- Erişim sınırı: Tarihsel XLS dosyalarının resmî indirme bağlantıları doğrulandı. Günlük portalın varlığı ve kamuya yönelik yayın duyurusu doğrulandı; ancak portalın makine tarafından kullanılabilir API/JSON/CSV uç noktası, teknik dokümantasyonu, otomatik erişim sınırları ve yeniden dağıtım koşulları henüz doğrulanmadı. Portalın varlığı tek başına API veya sınırsız otomatik kullanım izni anlamına gelmez.
- Sınırlama: Tarihsel 2010–2024 istatistikleri günlük canlı veri değildir. Baraj aktif doluluk oranı; rezervuar kotu, debi veya göl/akarsu yüzey alanıyla aynı ölçüm değildir.
- Durum: DSİ kaynakları tamamen beklemede değildir. Resmî tarihsel XLS veri adayları bulundu; günlük portal duyuruldu. Gerçek dosya içerikleri ve otomatik portal erişimi ayrıca test edilmelidir. Canlı ANKA adaptörü henüz yoktur.

Resmî belgeler:
- Su Kaynakları ve Tarımsal Sulama İstatistikleri 2024: https://istatistik.tarimorman.gov.tr/Sayfa/Detay/2185
- DSİ günlük baraj doluluk sistemi duyurusu: https://www.tarimorman.gov.tr/Haber/7124/Dsi-Barajlarin-Aktif-Doluluk-Oranlarini-Gunluk-Paylasacak
- DSİ günlük portal: https://yagisbarajdoluluk.dsi.gov.tr/goruntule

## Entegrasyon sırası ve kabul kapıları

1. DSİ 4.7 ve 4.8 XLS dosyalarını indir; başlıkları, dönemleri, birimleri, coğrafi anahtarları, eksik değerleri ve gerçek sayısal kayıtları doğrula.
2. DSİ günlük portalın tarayıcıda kullandığı veri isteklerini incele. Belgelenmemiş bir uç nokta bulunursa teknik bulgu olarak kaydet; resmî API veya kullanım izni gibi sunma.
3. MGM açık yağış/kuraklık ürünlerinin gerçek veri biçimini (HTML, PDF, XLS/CSV, harita servisi) ve otomatik indirilebilirliğini ayrı ayrı doğrula.
4. Copernicus Water Bodies için CDSE/Sentinel Hub erişim yolunu, koleksiyon kimliğini, örnek bir Türkiye alanı indirmesini ve veri atfını doğrula.
5. Raster/veri kayıtlarını kaynak tarihi, üretim tarihi, çözünürlük, CRS, kalite katmanı ve kaynak URI'siyle sakla; aylık ürünleri anlık ölçüm gibi gösterme.
6. API sözleşmesi, PostGIS şeması, kaynak atfı, güncellik kontrolleri ve başarısızlık testleri tamamlanmadan hiçbir kaynak canlı olarak işaretlenmeyecek.

## Kaynak güvenliği ve kullanıcı arayüzü

- Eksik veri, sıfır su veya sıfır yağış olarak yorumlanmayacak.
- Aylık uydu su yüzeyi sınıflaması, istasyon ölçümü veya baraj doluluk oranı olarak etiketlenmeyecek.
- Her ölçümde kaynak, ölçüm/ürün tarihi, erişim zamanı, mekânsal çözünürlük, kalite durumu ve veri kapsamı gösterilecek.
- Bu değerlendirme bir kaynak incelemesidir; henüz canlı veri entegrasyonu değildir.


## 4. Üçüncü taraf derlenmiş veri — yalnızca çapraz kontrol

Araştırmada iki bağımsız üçüncü taraf veri yayını tespit edildi:

- dolulukorani.com, il ve baraj bazında JSON/CSV uç noktaları, ölçüm zamanı ve veri tazeliği alanları sunduğunu; veriyi resmî su idarelerinden derlediğini ve CC BY 4.0 atfı kullandığını beyan ediyor. Aynı dokümantasyon, bazı DSİ yıllık arşiv tablolarının CC BY 4.0 kapsamında olmadığını ve ticari kullanım için DSİ yazılı izninin gerektiğini ayrıca belirtiyor.
- suharitasi.com, DSİ/EPİAŞ/NASA/SYGM kaynaklarını birleştiren açık JSON/CSV veri setleri sunduğunu beyan ediyor. Sayfa, bazı verilerin hesaplanmış/üretilmiş olduğunu ve resmî sınıflandırma veya ölçüm olmadığını belirtiyor.

Bu siteler DSİ veya MGM'nin resmî servisi değildir. Bu incelemede API uç noktalarının canlı yanıtı, veri örneklerinin satır bazında kaynağı, lisans zinciri ve ticari yeniden kullanım koşulları bağımsız olarak doğrulanmadı. Bu nedenle:
- Bu kaynaklardan gelen veri ANKA'da resmî DSİ/MGM verisi olarak etiketlenmeyecek.
- Canlı üretim entegrasyonu veya karar destek girdisi olarak kullanılmayacak.
- Yalnızca ileride örnek veri karşılaştırması ve çapraz kontrol için aday olarak tutulacak.
- Her veri satırında asıl yayımlayıcı kurum, üçüncü taraf derleyici, ölçüm tarihi ve lisans ayrı alanlarda doğrulanmadan kabul edilmeyecek.

İnceleme bağlantıları:
- https://www.dolulukorani.com/veri
- https://suharitasi.com/en/data/

## 5. DSİ günlük portalına erişim denemesi

- Resmî Bakanlık duyurusu DSİ günlük portalının kamuya açıklandığını ve günlük baraj aktif doluluk verisi yayımlanacağını doğruluyor.
- Bu inceleme oturumunda portal sayfası web erişim aracında açılamadı; çalışma ortamından yapılan HTTPS isteği de DNS çözümleme hatasıyla sonuçlandı.
- Bu iki hata, DSİ portalının kapalı olduğunu veya veri uç noktası bulunmadığını kanıtlamaz. Dolayısıyla henüz portalın HTML/JavaScript dosyaları veya tarayıcı ağ istekleri incelenemedi.
- Sonuç: Portalın veri API'si tespit edilmedi; “API yok” sonucu çıkarılmadı. Yeniden deneme için farklı ağ/normal tarayıcı üzerinden sayfa ve Network kayıtları gerekir.


## 6. Copernicus — göl ve nehir su seviyesi (yeni aday)

CLMS ürün kataloğunda, aylık su yüzeyi rasterından ayrı olarak iki küresel vektör ürün listeleniyor:

- Göl su seviyesi: `wl-lakes_global_vector_daily_v2`, 1992–günümüz.
- Nehir su seviyesi: `wl-rivers_global_vector_daily_v2`, 2002–günümüz.
- Ölçüm: Radar altimetreleriyle su yüzeyinin jeoide göre yüksekliği; vektör biçiminde, uydu geçişlerine bağlı gözlemler.
- Güncellik: CLMS ürün sayfası göl ürünü için gözlemden sonra 4 gün içinde erişilebilirliği belirtiyor.
- Erişim: CDSE katalog dokümantasyonu OData, STAC, S3 ve ilgili katalog araçlarını listeliyor.

Önemli sınırlamalar:
- Bu veri baraj doluluk yüzdesi, hacim, işletme kotu veya DSİ ölçümü değildir.
- Radar altimetreleri yalnızca uydu yer izlerinin altından geçen hedefleri ölçer; her göl/baraj her geçişte ölçülmez.
- Ölçüm kalitesi su kütlesinin boyutuna, topoğrafyaya ve çevredeki yansıtıcı hedeflere bağlıdır.
- Türkiye'deki göl/baraj istasyonlarının kapsaması ve gerçek kayıt sıklığı henüz örnek STAC/GeoJSON kayıtlarıyla doğrulanmadı.

Durum: Resmî ürün tanımı, dönem, ölçüm türü ve katalog erişim kanalları doğrulandı; ANKA'dan Türkiye AOI için gerçek veri sorgusu/indirmesi ve istasyon eşlemesi henüz yapılmadı. Bu nedenle canlı entegrasyon sayılmaz.

Resmî kaynaklar:
- Göl su seviyesi ürün sayfası: https://land.copernicus.eu/en/products/water-bodies/water-level-lakes-near-real-time-v2.0
- CDSE CLMS veri kataloğu: https://documentation.dataspace.copernicus.eu/Data/CopernicusServices/CLMS.html
- STAC API dokümantasyonu: https://documentation.dataspace.copernicus.eu/APIs/STAC.html
- WEkEO ürün tanımı: https://data.wekeo.copernicus.eu/data?dataset=EO%3ACLMS%3ADAT%3AWL_LAKES_DAILY_V2&view=dataset


## 7. CDSE STAC API geçişi — 21.12.2026

CDSE, yeni SFEOS STAC kataloğunu `https://stac.opensearch.dataspace.copernicus.eu/v1` adresinde kullanıma açtı. Eski `https://stac.dataspace.copernicus.eu/v1` kataloğuyla paralel çalışıyor; resmî 9 Aralık 2026 duyurusuna göre 12 Ocak 2027'de yeni katalog ana STAC adresine yönlendirilecek ve eski uç noktanın yerini alacak.

- Yeni API tabanı: `https://stac.opensearch.dataspace.copernicus.eu/v1`
- Yeni tarayıcı: `https://browser.stac.opensearch.dataspace.copernicus.eu/`
- Eski katalogdaki STAC öğelerinin yeni katalogda aynı olduğu, esas farkın SFEOS altyapısı ve sorgu yetenekleri olduğu CDSE duyurusunda belirtiliyor.
- Yeni API için Türkiye AOI sorgusu bu çalışma ortamında henüz başarılı olmadı; koleksiyon URL'sini web erişim aracıyla açma denemesi internal error verdi. Bu nedenle kayıt sayısı, istasyonlar ve alan şeması hâlâ doğrulanmış değil.
- Bir sonraki doğrulama: yeni API'de `wl-lakes_global_vector_daily_v2` ve `wl-rivers_global_vector_daily_v2` koleksiyonlarını sorgulamak; Türkiye bbox ile dönen gerçek Item kayıtlarının `geometry`, `datetime`, `properties` ve `assets` alanlarını incelemek.

Resmî geçiş duyurusu: https://dataspace.copernicus.eu/news/2026-12-9-replacement-current-stac-catalogue-api-sfeos-stac-api
Resmî STAC tarayıcısı: https://browser.stac.opensearch.dataspace.copernicus.eu/


## 8. Copernicus sanal istasyon envanteri ve ürün şeması — 21.12.2026

- CLMS teknik kütüphanesinde “List of virtual stations – Lake and River Water Level version 2.0” başlıklı resmî envanter dosyası ve ayrı bir “List of locations – Lake Water Level version 2” kaynağı listeleniyor.
- Envanter sayfasının indirme bağlantısı doğrulandı: https://land.copernicus.eu/en/technical-library/list-of-virtual-station-identifiers-near-real-time-water-level-lakes-and-rivers-v2.0/@@download/file
- Bu çalışma ortamında dosyanın ikili içeriği indirilemedi. Bu nedenle Türkiye'ye ait istasyon sayısı, istasyon adları veya koordinatları çıkarılmadı; ülke kapsamı doğrulanmış sayılmıyor.
- CLMS Ürün Kullanım Kılavuzu v2.2, su seviyesi ürün dosyalarının GeoJSON olduğunu; ürünün `properties`, `geometry` ve `data` bölümleri içerdiğini açıklıyor. Göl kayıtlarında `country` alanı ülke adlarını, `Basin` havza adını, `geometry` ise ölçüm konumunu tanımlamak için kullanılabiliyor.
- Nehir sanal istasyonları sabit uydu yer izi/kesişim konumlarıdır; her uydu çevriminde bir gözlem hedeflenir. Kılavuz, ölçümün kalite süzgecinden geçtiğini ve yeterli sayıda yüksek frekanslı ölçüm olmadığında yükseklik ortalaması üretilmediğini belirtiyor.
- Ürün ölçümü jeoide göre su yüzeyi yüksekliğidir. Bu değer tek başına baraj doluluk yüzdesi, hacim veya işletme kotu olarak yorumlanmayacak.

Kaynaklar:
- CLMS sanal istasyon envanteri: https://land.copernicus.eu/en/technical-library/list-of-virtual-station-identifiers-near-real-time-water-level-lakes-and-rivers-v2.0
- CLMS göl/nehir su seviyesi ürün sayfası ve teknik doküman listesi: https://land.copernicus.eu/en/products/water-bodies/water-level-lakes-near-real-time-v2.0
- Ürün Kullanım Kılavuzu v2.2, GeoJSON ve alan açıklamaları: https://land.copernicus.eu/en/technical-library/product-user-manual-near-real-time-water-level-lakes-and-rivers-v2.2/@@download/file

Sonraki kabul adımı: resmî istasyon envanteri veya STAC Item dosyası indirilebilir hale geldiğinde Türkiye koordinatlarını ve göl/nehir adlarını gerçek kayıtlarla eşleştir; en az bir Türkiye kaydının tarih, yükseklik, kalite ve geometri alanlarını doğrula. Bu adım tamamlanana kadar Copernicus su seviyesi kaynağı aday olarak kalır, canlı veri olarak gösterilmez.
