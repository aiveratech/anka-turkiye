# NASA LAADS MODIS acquisition

ANKA can discover Terra MODIS `MOD35_L2` Collection 6.1 granules through the
NASA LAADS API-V2 and download selected files with bounded retries and integrity
checks. The client does not contain credentials.

## Install

```bash
python -m pip install -e "data-sources/modis[hdf4]"
```

## Discover only

```bash
PYTHONPATH=data-sources/modis python data-sources/modis/laads_client.py \
  --start 2026-12-17 --end 2026-12-18 --max-results 5
```

The default area is a broad Turkey bounding box. The search is restricted to
product `MOD35_L2`, collection `61`, and the requested UTC date range.
Discovery is capped at 100 results per invocation.

## Download selected granules

Create a NASA LAADS download token in your own LAADS profile and provide it
through the environment. Never commit it or paste it into source files.

```bash
export ANKA_LAADS_TOKEN="your-token"
PYTHONPATH=data-sources/modis python data-sources/modis/laads_client.py \
  --start 2026-12-17 --end 2026-12-18 --max-results 2 \
  --download --output-dir data/modis/raw
```

The downloader limits each file to 1 GB by default, retries transient failures,
checks the downloaded size and advertised MD5 when present, and only renames a
complete verified temporary file into place. The CLI is intentionally bounded;
it does not crawl entire archive trees or run on a schedule.

## Convert and ingest

For a downloaded granule, run the existing converter:

```bash
PYTHONPATH=data-sources/modis python data-sources/modis/convert_mod35.py \
  data/modis/raw/MOD35_L2....hdf data/modis/processed/granule.geojson
```

The resulting GeoJSON can be submitted to the existing MODIS ingestion API.
The conversion remains native 5-km swath sample points; it does not reproject,
interpolate, align to GIBS, or scientifically classify raw Cloud_Mask byte values.
A real HDF4 validation still requires a genuine downloaded granule and the
opt-in test described in [modis-real-granule-testing.md](modis-real-granule-testing.md).

## Operational safeguards

- LAADS access token is read only from `ANKA_LAADS_TOKEN`.
- Discovery is bounded to a date interval, Turkey bounding box, and result cap.
- Downloads are one granule at a time with a byte ceiling and integrity checks.
- No automatic scheduler or unattended bulk archive download is enabled.

## One-granule end-to-end pipeline

The operator-invoked pipeline below performs at most one discovery result per run:
LAADS discovery → bounded HDF4 download → local HDF4/GeoJSON conversion →
source SHA-256 provenance → optional POST to the existing ANKA ingestion API.

```bash
export ANKA_LAADS_TOKEN="your-token"
PYTHONPATH=data-sources/modis python data-sources/modis/run_modis_pipeline.py \
  --start 2026-12-17 --end 2026-12-18 \
  --output-dir data/modis \
  --api-url https://your-anka-api.example
```

Omit `--api-url` to download and convert one granule without submitting it.
For local development, `--api-url http://localhost:8000` is also accepted.
The pipeline does not retry POST requests, schedule itself, or ingest more than
one granule per invocation. The backend's current MODIS endpoint records the
granule manifest and observations atomically, but its ingestion-run history is
not yet connected to this client workflow.

A successful synthetic/unit test is not evidence of a successful live NASA
download. Live operation still requires a valid LAADS token, a real granule,
working HDF4 dependencies, and an accessible ANKA API. The first real run
should be performed manually and its returned request ID and manifest checked.

**API capacity guard:** the current backend ingestion route accepts at most 10,000
features per granule. The pipeline checks this before sending any request and
fails safely when a converted swath exceeds the limit. This avoids partial or
misleading manifest writes; spatially bounded/partitioned granule ingestion is
a separate backend capability still to be implemented.

## Spatial subset semantics

The LAADS discovery request still uses a broad Turkey-region bounding box (W25–E45, S35–N43) to find candidate granules. Before upload, the pipeline now retains only native 5-km sample points inside the geoBoundaries Turkey ADM0 polygon. The pre-filter source feature count, post-filter feature count and boundary provenance are recorded in conversion metadata and each observation value. This ADM0 geometry is a 2021-source boundary and is not asserted to represent a legally authoritative current border. If the filtered subset still exceeds the API's 10,000-feature limit, upload is refused without sending a request.


### Türkiye ADM0 idari sınırıyla MODIS alt kümeleme

- Tek-granül pipeline artık geniş W25–E45/S35–N43 dikdörtgeni yerine geoBoundaries gbOpen Türkiye ADM0 sadeleştirilmiş GeoJSON geometrisini kullanır.
- Kaynak metaverisi `https://www.geoboundaries.org/api/current/gbOpen/TUR/ADM0/` adresinden alınır; geometri yalnızca HTTPS üzerinden `www.geoboundaries.org/data/snapshots/` altındaki snapshot URL'sinden indirilir.
- Geometri ve kaynak metaverisi `OUTPUT_DIR/cache/boundaries/` altında önbelleğe alınır. Önbellek geçersizse yeniden indirme denenir; kaynak alınamazsa pipeline güvenli biçimde durur ve dikdörtgen fallback uygulamaz.
- Nokta/poligon testi Polygon ve MultiPolygon geometrilerini, iç halkaları (delikleri) ve sınır üzerindeki noktaları ele alır. MODIS örnek noktaları özgün koordinatlarında kalır; yeniden projeksiyon veya enterpolasyon yapılmaz.
- Her GeoJSON ve manifest metaverisinde geoBoundaries sağlayıcısı, gbOpen sürüm türü, ADM0 seviyesi, sınır kimliği/yılı, kaynak ve lisans bilgisi ile snapshot URL'si saklanır.
- Mevcut Türkiye ADM0 metaverisi kaynak sınırını 2021 yılı olarak tanımlar ve Creative Commons Attribution-ShareAlike 2.0 lisansını bildirir. Yeniden dağıtım/ürün kullanımı öncesinde bu lisans ve kaynak atfı koşulları ayrıca incelenmelidir.
- Kaynak API'si ve geometri sağlayıcısı erişilemezse otomatik ingest yapılmaz. Bu katman idari sınır içinde kalma filtresidir; bilimsel bulut sınıflandırması veya afet tespiti değildir.
- Kaynak dokümantasyonu: https://www.geoboundaries.org/api


### Türkiye sınır önbelleği bütünlük ve güncellik kontrolü

- geoBoundaries ADM0 geometrisi yerel önbellekte SHA-256 özetiyle saklanır; her kullanımda içerik özeti yeniden hesaplanır.
- Önbellek zaman damgası UTC saat dilimi içermelidir ve önbellek yaşı en fazla 30 gündür. Hash uyuşmazlığı, bozuk JSON veya süresi geçmiş kayıt önbelleği geçersiz kılar ve güncel kaynak metaverisi/geometrisi yeniden istenir.
- Yenileme başarısız olursa pipeline eski/geçersiz geometriyle devam etmez; ingest durdurulur.
- SHA-256 burada önbellek bütünlüğünü ve dosyanın değişmediğini kontrol eder; geoBoundaries tarafından imzalanmış bir dijital imza veya sınırın hukuki doğruluğuna dair garanti değildir.
