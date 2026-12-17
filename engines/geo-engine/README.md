# ANKA Geo Engine

Bağımsız ANKA coğrafi çekirdeğinin ilk Python paketi.

## İçerik

- WGS84 koordinat doğrulama (GeoJSON sırası: boylam, enlem).
- Antimeridyen geçişini destekleyen bounding box.
- Haversine büyük daire mesafesi (metre).
- GeoJSON Point, MultiPoint, LineString, MultiLineString, Polygon ve MultiPolygon doğrulaması.
- Harici bağımlılık yok; Python 3.11+.

## Geliştirme ve test

Paket kökünde:

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

## Kapsam notları

Bu ilk sürüm yalnızca geometrik biçim ve koordinat aralıklarını doğrular; topolojik geçerlilik, projeksiyon dönüşümü, geodesic alan hesabı ve idari sınır verisi henüz dahil değildir. Z koordinatı varsa korunur, ancak çekirdek yatay WGS84 koordinatlarını doğrular. Üretim kullanımından önce daha geniş GeoJSON fixture seti ve property-based testler eklenecektir.
