# ANKA Database

PostgreSQL + PostGIS kalıcı gözlem arşivi ve deprem sorguları.

## Gereksinimler

- PostgreSQL desteklenen güncel bir sürüm.
- Sunucuda PostGIS eklentisi kurulu olmalı.
- Migration'ı çalıştıran rol `CREATE EXTENSION postgis` yetkisine sahip olmalı.

## İlk migration

`migrations/001_initial_postgis.sql` dosyasını migration aracınızla veya psql üzerinden uygulayın:

```bash
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f database/migrations/001_initial_postgis.sql
```

## Sorgu indeksleri

İlk migration'dan sonra `migrations/002_earthquake_query_indexes.sql` dosyasını uygulayın:

```bash
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f database/migrations/002_earthquake_query_indexes.sql
```

Bu migration deprem gözlemlerinde il ve zaman filtreleri ile sayısal büyüklük sorguları için kısmi indeksler ekler.

## Veri modeli

- `data_sources`: kaynak kimliği, lisans, atıf ve koşul bağlantısı.
- `observations`: UTC gözlem zamanı, alım zamanı, ölçüm, kalite, lisans ve isteğe bağlı PostGIS Geography(Point, 4326).
- Zaman, kaynak ve ölçüm türü indeksleri; konum için GiST indeksi.

Kaynak kaydı gözlemden önce oluşturulmalıdır. Kaynak lisans ve atıf bilgisi gözlem satırında da saklanır; böylece kaynak metadata güncellense bile gözlemin geldiği andaki lisans referansı korunur.

Kaynak kayıt kimliği bulunan gözlemler `(source_id, source_record_id)` benzersiz kısmi indeksiyle mükerrer yazıma karşı korunur. Kimliği olmayan kayıtlar bu garantinin dışındadır. AFAD'ın son kayıt senkronizasyonu tarihsel veri setinin eksiksizliğini garanti etmez.

Bu migration henüz üretim yedekleme, replikasyon, partitioning, retention, row-level security veya erişim politikalarını yapılandırmaz.
