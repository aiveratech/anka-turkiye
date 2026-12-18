# Testing with a real MOD35_L2 granule

The normal MODIS unit tests use synthetic HDF4 handles. They validate parsing and
error handling, but they do **not** prove compatibility with a real satellite file.

An opt-in integration test is provided at
`data-sources/modis/tests/test_real_modis_hdf4.py`. It opens a real file through
`pyhdf`, runs the complete MOD35_L2-to-GeoJSON conversion, and checks the
resulting native-swath metadata, feature count, coordinate ranges, and Cloud_Mask
byte values.

## Run locally

1. Obtain a genuine Terra MODIS `MOD35_L2` HDF4 granule from NASA LAADS.
2. Install the optional HDF4 dependency. The `pyhdf` Python package may also
   require the operating system's HDF4 development/runtime libraries.
3. From the repository root, set the file path and run:

```bash
python -m pip install -e "data-sources/modis[hdf4]"
export ANKA_MODIS_TEST_FILE="/absolute/path/to/MOD35_L2.AYYYYDDD.HHMM.061....hdf"
PYTHONPATH="data-sources/modis" python -m unittest discover \
  -s data-sources/modis/tests -p "test_real_modis_hdf4.py" -v
```

The test is skipped when `ANKA_MODIS_TEST_FILE` is not set, so ordinary CI does
not pretend to have tested real satellite data. If the variable is set to a
missing, corrupt, incompatible, or non-MOD35_L2 file, the test fails.

## Scope and limitations

- The converter samples the center 1-km pixel in each native 5-km geolocation cell.
- Output coordinates are longitude/latitude in OGC:CRS84 order.
- Output is an irregular collection of sample points, not a regular raster.
- No reprojection, interpolation, GIBS alignment, or independent scientific
  validation of raw Cloud_Mask values is performed.
- A passing run validates file readability and conversion structure; it does
  not by itself validate cloud-class interpretation or geographic accuracy
  against an independently trusted reference.


## Ingest converted GeoJSON into ANKA

After converting a genuine MOD35_L2 granule with `convert_mod35.py`, send the
resulting GeoJSON FeatureCollection to the API:

```bash
curl -X POST "$ANKA_API_URL/sources/modis/mod35-l2/ingest" \
  -H "Content-Type: application/json" \
  --data-binary @granule.geojson
```

The ingestion endpoint validates the MOD35_L2 product metadata, native 5-km
swath declaration, acquisition timestamp, point coordinates, and raw byte-0
range. It accepts at most 5,000 features per request. Larger granules must be
split into independently valid FeatureCollections while retaining the same
granule identity and original swath row/column indices.

Each observation is keyed by
`nasa-modis-mod35-l2 + granule_id + swath_row + swath_column`, so retrying a
request updates the same source records instead of creating duplicates.
Observations remain `unverified`; the endpoint does not classify cloud
conditions, infer impacts, or independently validate scientific meaning.

The API persists records in PostGIS when configured. Without a configured
database it uses the in-memory prototype store, which is not durable across
process restarts. This endpoint ingests converted files supplied by the caller;
it does not download granules from NASA.
