import sys
import hashlib
import tempfile
import json
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from modis_hdf4 import ModisHdfError, read_cloud_mask_byte0, read_geolocation_5km, sample_cloud_mask_centers, build_geolocation_geojson, convert_hdf4_to_geojson, parse_modis_granule_identity, decode_cloud_mask_byte0


class FakeDataset:
    def __init__(self, dimensions=(6, 2, 3), values=None):
        self.dimensions = dimensions
        self.values = values or [
            [[1, 3, 5], [7, 9, 11]],
            [[0, 0, 0], [0, 0, 0]],
            [[0, 0, 0], [0, 0, 0]],
            [[0, 0, 0], [0, 0, 0]],
            [[0, 0, 0], [0, 0, 0]],
            [[0, 0, 0], [0, 0, 0]],
        ]

    def info(self):
        return ("Cloud_Mask", 3, self.dimensions, 1, 0)

    def get(self):
        return self.values


class FakeHandle:
    def __init__(self, dataset):
        self.datasets = dataset if isinstance(dataset, dict) else {"Cloud_Mask": dataset}
        self.closed = False

    def select(self, name):
        if name not in self.datasets:
            raise KeyError(name)
        return self.datasets[name]

    def end(self):
        self.closed = True


class ModisHdfReaderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.NamedTemporaryFile()
        self.path = Path(self.temp.name)

    def tearDown(self):
        self.temp.close()

    def run_reader(self, dataset):
        handle = FakeHandle(dataset)
        sd_module = types.ModuleType("pyhdf.SD")
        sd_module.SD = lambda path, mode: handle
        sd_module.SDC = types.SimpleNamespace(READ=1)
        package = types.ModuleType("pyhdf")
        package.__path__ = []
        with patch.dict(sys.modules, {"pyhdf": package, "pyhdf.SD": sd_module}):
            result = read_cloud_mask_byte0(self.path)
        self.assertTrue(handle.closed)
        return result

    def test_decodes_mod35_byte0_flags_and_gates_undetermined_pixels(self):
        decoded = decode_cloud_mask_byte0(245)
        self.assertEqual(decoded["status"], "determined")
        self.assertEqual(decoded["cloudiness"], "probably_clear")
        self.assertEqual(decoded["day_night"], "night")
        self.assertFalse(decoded["sunglint"])
        self.assertFalse(decoded["snow_ice_background"])
        self.assertEqual(decoded["surface_type"], "land")
        undetermined = decode_cloud_mask_byte0(254)
        self.assertEqual(undetermined["status"], "not_determined")
        self.assertIsNone(undetermined["cloudiness_code"])
        self.assertIsNone(undetermined["day_night"])
        self.assertIsNone(undetermined["surface_type"])

    def test_decoder_rejects_invalid_byte_values(self):
        for value in (True, -1, 256, 1.5):
            with self.subTest(value=value), self.assertRaises(ModisHdfError):
                decode_cloud_mask_byte0(value)

    def test_extracts_first_byte_without_claiming_georeferencing(self):
        result = self.run_reader(FakeDataset())
        self.assertEqual(result["byte0"], [[1, 3, 5], [7, 9, 11]])
        self.assertEqual(result["rows"], 2)
        self.assertEqual(result["columns"], 3)
        self.assertFalse(result["georeferenced"])
        self.assertEqual(result["alignment_status"], "not-aligned")

    def test_rejects_unexpected_sds_shape(self):
        with self.assertRaisesRegex(ModisHdfError, "three dimensions"):
            self.run_reader(FakeDataset(dimensions=(2, 3)))

    def test_rejects_non_byte_values(self):
        values = FakeDataset().values
        values[0][0][0] = 999
        with self.assertRaisesRegex(ModisHdfError, "outside byte range"):
            self.run_reader(FakeDataset(values=values))

    def test_rejects_fractional_and_boolean_cloud_mask_values(self):
        for invalid in (1.5, True):
            values = FakeDataset().values
            values[0][0][0] = invalid
            with self.subTest(value=invalid):
                with self.assertRaisesRegex(ModisHdfError, "values must be integers"):
                    self.run_reader(FakeDataset(values=values))

    def test_rejects_ragged_cloud_mask_rows(self):
        values = FakeDataset().values
        values[0][1].pop()
        with self.assertRaisesRegex(ModisHdfError, "does not match its declared dimensions"):
            self.run_reader(FakeDataset(values=values))

    def test_rejects_cloud_mask_data_shape_mismatch_and_closes_handle(self):
        dataset = FakeDataset(dimensions=(6, 2, 3), values=[[[1, 2, 3]] for _ in range(6)])
        handle = FakeHandle(dataset)
        sd_module = types.ModuleType("pyhdf.SD")
        sd_module.SD = lambda path, mode: handle
        sd_module.SDC = types.SimpleNamespace(READ=1)
        package = types.ModuleType("pyhdf")
        package.__path__ = []
        with patch.dict(sys.modules, {"pyhdf": package, "pyhdf.SD": sd_module}):
            with self.assertRaisesRegex(ModisHdfError, "does not match its declared dimensions"):
                read_cloud_mask_byte0(self.path)
        self.assertTrue(handle.closed)


    def test_reads_native_five_km_geolocation_without_alignment_claim(self):
        latitude = FakeDataset(dimensions=(2, 2), values=[[10.0, 11.0], [12.0, 13.0]])
        longitude = FakeDataset(dimensions=(2, 2), values=[[30.0, 31.0], [32.0, 33.0]])
        handle = FakeHandle({"Latitude": latitude, "Longitude": longitude})
        sd_module = types.ModuleType("pyhdf.SD")
        sd_module.SD = lambda path, mode: handle
        sd_module.SDC = types.SimpleNamespace(READ=1)
        package = types.ModuleType("pyhdf")
        package.__path__ = []
        with patch.dict(sys.modules, {"pyhdf": package, "pyhdf.SD": sd_module}):
            result = read_geolocation_5km(self.path)
        self.assertTrue(handle.closed)
        self.assertEqual(result["latitude"], [[10.0, 11.0], [12.0, 13.0]])
        self.assertEqual(result["longitude"], [[30.0, 31.0], [32.0, 33.0]])
        self.assertEqual(result["resolution_km_at_nadir"], 5)
        self.assertFalse(result["aligned_to_cloud_mask"])

    def test_rejects_geolocation_data_shape_mismatch(self):
        latitude = FakeDataset(dimensions=(2, 2), values=[[10.0, 11.0]])
        longitude = FakeDataset(dimensions=(2, 2), values=[[30.0, 31.0], [32.0, 33.0]])
        handle = FakeHandle({"Latitude": latitude, "Longitude": longitude})
        sd_module = types.ModuleType("pyhdf.SD")
        sd_module.SD = lambda path, mode: handle
        sd_module.SDC = types.SimpleNamespace(READ=1)
        package = types.ModuleType("pyhdf")
        package.__path__ = []
        with patch.dict(sys.modules, {"pyhdf": package, "pyhdf.SD": sd_module}):
            with self.assertRaisesRegex(ModisHdfError, "Latitude data does not match"):
                read_geolocation_5km(self.path)
        self.assertTrue(handle.closed)

    def test_rejects_mismatched_geolocation_shapes(self):
        latitude = FakeDataset(dimensions=(2, 2), values=[[10.0, 11.0], [12.0, 13.0]])
        longitude = FakeDataset(dimensions=(1, 2), values=[[30.0, 31.0]])
        handle = FakeHandle({"Latitude": latitude, "Longitude": longitude})
        sd_module = types.ModuleType("pyhdf.SD")
        sd_module.SD = lambda path, mode: handle
        sd_module.SDC = types.SimpleNamespace(READ=1)
        package = types.ModuleType("pyhdf")
        package.__path__ = []
        with patch.dict(sys.modules, {"pyhdf": package, "pyhdf.SD": sd_module}):
            with self.assertRaisesRegex(ModisHdfError, "dimensions do not match"):
                read_geolocation_5km(self.path)
        self.assertTrue(handle.closed)


    def test_samples_center_pixel_of_each_five_by_five_cell(self):
        grid = [[row * 10 + column for column in range(10)] for row in range(10)]
        result = sample_cloud_mask_centers(grid, 2, 2)
        self.assertEqual(result["byte0"], [[22, 27], [72, 77]])
        self.assertEqual(result["sampling"], "center-1km-pixel-3x3-per-5km-cell")
        self.assertTrue(result["georeferenced"])
        self.assertFalse(result["resampled"])
        self.assertFalse(result["reprojected"])

    def test_allows_four_trailing_across_swath_pixels(self):
        grid = [[0] * 14 for _ in range(5)]
        grid[2][2] = 12
        grid[2][7] = 34
        result = sample_cloud_mask_centers(grid, 1, 2)
        self.assertEqual(result["byte0"], [[12, 34]])
        self.assertEqual(result["trailing_across_swath_pixels_dropped"], 4)

    def test_rejects_invalid_grid_dimensions(self):
        with self.assertRaisesRegex(ModisHdfError, "along-swath"):
            sample_cloud_mask_centers([[0] * 5 for _ in range(4)], 1, 1)
        with self.assertRaisesRegex(ModisHdfError, "trailing-pixel"):
            sample_cloud_mask_centers([[0] * 10 for _ in range(5)], 1, 1)


    def test_builds_geojson_in_longitude_latitude_order(self):
        result = build_geolocation_geojson(
            [[12, 34]], [[40.5, 41.5]], [[29.5, 30.5]], "granule.hdf"
        )
        self.assertEqual(result["type"], "FeatureCollection")
        self.assertEqual(result["features"][0]["geometry"]["coordinates"], [29.5, 40.5])
        self.assertEqual(result["features"][1]["geometry"]["coordinates"], [30.5, 41.5])
        self.assertEqual(result["features"][0]["properties"]["cloud_mask_byte0"], 12)
        self.assertFalse(result["metadata"]["gibs_aligned"])
        self.assertEqual(result["metadata"]["feature_count"], 2)

    def test_geojson_rejects_fractional_or_boolean_cloud_mask_values(self):
        with self.assertRaisesRegex(ModisHdfError, "values must be integers"):
            build_geolocation_geojson([[1.5]], [[40.0]], [[30.0]])
        with self.assertRaisesRegex(ModisHdfError, "values must be integers"):
            build_geolocation_geojson([[True]], [[40.0]], [[30.0]])

    def test_geojson_rejects_non_numeric_and_non_finite_coordinates(self):
        with self.assertRaisesRegex(ModisHdfError, "coordinates must be numeric"):
            build_geolocation_geojson([[1]], [["north"]], [[30.0]])
        with self.assertRaisesRegex(ModisHdfError, "valid WGS84 range"):
            build_geolocation_geojson([[1]], [[float("nan")]], [[30.0]])

    def test_geojson_rejects_grid_shape_mismatch_and_bad_coordinates(self):
        with self.assertRaisesRegex(ModisHdfError, "dimensions must match"):
            build_geolocation_geojson([[1, 2]], [[40.0]], [[30.0, 31.0]])
        with self.assertRaisesRegex(ModisHdfError, "WGS84"):
            build_geolocation_geojson([[1]], [[95.0]], [[30.0]])


    def test_end_to_end_conversion_writes_geojson_and_metadata(self):
        class ConverterHandle:
            def __init__(self):
                self.closed = False
            def select(self, name):
                if name == "Cloud_Mask":
                    values = [[[0] * 10 for _ in range(10)] for _ in range(6)]
                    for row in range(10):
                        for column in range(10):
                            values[0][row][column] = row * 10 + column
                    return FakeDataset(dimensions=(6, 10, 10), values=values)
                if name == "Latitude":
                    return FakeDataset(dimensions=(2, 2), values=[[10.0, 11.0], [12.0, 13.0]])
                if name == "Longitude":
                    return FakeDataset(dimensions=(2, 2), values=[[30.0, 31.0], [32.0, 33.0]])
                raise KeyError(name)
            def end(self):
                self.closed = True
        handle = ConverterHandle()
        sd_module = types.ModuleType("pyhdf.SD")
        sd_module.SD = lambda path, mode: handle
        sd_module.SDC = types.SimpleNamespace(READ=1)
        package = types.ModuleType("pyhdf")
        package.__path__ = []
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "granule.hdf"
            output = Path(directory) / "out" / "granule.geojson"
            source.write_bytes(b"fake HDF4 test fixture")
            with patch.dict(sys.modules, {"pyhdf": package, "pyhdf.SD": sd_module}):
                result = convert_hdf4_to_geojson(source, output)
            self.assertTrue(handle.closed)
            self.assertTrue(output.is_file())
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(result["feature_count"], 4)
            self.assertEqual(payload["features"][0]["properties"]["cloud_mask_byte0"], 22)
            self.assertEqual(payload["metadata"]["product"], "MOD35_L2")
            self.assertEqual(payload["metadata"]["source_sha256"], hashlib.sha256(b"fake HDF4 test fixture").hexdigest())
            self.assertFalse(payload["metadata"]["gibs_aligned"])

    def test_conversion_rejects_source_as_output(self):
        with self.assertRaisesRegex(ModisHdfError, "differ from"):
            convert_hdf4_to_geojson(self.path, self.path)


    def test_parses_standard_modis_granule_date_time_and_identity(self):
        result = parse_modis_granule_identity("MOD35_L2.A2026362.1030.061.2026363000000.hdf")
        self.assertEqual(result["granule_id"], "MOD35_L2.A2026362.1030.061.2026363000000")
        self.assertEqual(result["acquisition_date"], "2026-12-28")
        self.assertEqual(result["acquisition_time_utc"], "10:30")

    def test_unknown_granule_filename_keeps_date_unknown(self):
        result = parse_modis_granule_identity("local-file.hdf")
        self.assertIsNone(result["acquisition_date"])
        self.assertEqual(result["granule_id"], "local-file")

    def test_rejects_invalid_day_of_year(self):
        with self.assertRaisesRegex(ModisHdfError, "day-of-year"):
            parse_modis_granule_identity("MOD35_L2.A2025366.1030.061.2025366000000.hdf")

    def test_rejects_invalid_granule_time(self):
        with self.assertRaisesRegex(ModisHdfError, "date/time"):
            parse_modis_granule_identity("MOD35_L2.A2025362.2560.061.2025362000000.hdf")


    def test_normalizes_hdf4_open_failure(self):
        sd_module = types.ModuleType("pyhdf.SD")
        def fail_open(path, mode):
            raise OSError("corrupt HDF4 header")
        sd_module.SD = fail_open
        sd_module.SDC = types.SimpleNamespace(READ=1)
        package = types.ModuleType("pyhdf")
        package.__path__ = []
        with patch.dict(sys.modules, {"pyhdf": package, "pyhdf.SD": sd_module}):
            with self.assertRaisesRegex(ModisHdfError, "Unable to open MODIS HDF4 file"):
                read_cloud_mask_byte0(self.path)

    def test_closes_hdf4_handle_when_dataset_read_fails(self):
        class BrokenDataset(FakeDataset):
            def get(self):
                raise OSError("truncated SDS")
        handle = FakeHandle(BrokenDataset())
        sd_module = types.ModuleType("pyhdf.SD")
        sd_module.SD = lambda path, mode: handle
        sd_module.SDC = types.SimpleNamespace(READ=1)
        package = types.ModuleType("pyhdf")
        package.__path__ = []
        with patch.dict(sys.modules, {"pyhdf": package, "pyhdf.SD": sd_module}):
            with self.assertRaisesRegex(OSError, "truncated SDS"):
                read_cloud_mask_byte0(self.path)
        self.assertTrue(handle.closed)

    def test_rejects_missing_file(self):
        with self.assertRaisesRegex(ModisHdfError, "does not exist"):
            read_cloud_mask_byte0(self.path.with_name("missing-modis-file.hdf"))


    def test_rejects_fractional_and_boolean_sampled_mask_values(self):
        for invalid in (1.5, True, -1, 256):
            grid = [[0] * 5 for _ in range(5)]
            grid[2][2] = invalid
            with self.subTest(value=invalid):
                with self.assertRaisesRegex(ModisHdfError, "Cloud_Mask"):
                    sample_cloud_mask_centers(grid, 1, 1)

    def test_accepts_leap_year_day_366(self):
        result = parse_modis_granule_identity(
            "MOD35_L2.A2024366.2350.061.2024367000000.hdf"
        )
        self.assertEqual(result["acquisition_date"], "2024-12-31")
        self.assertEqual(result["acquisition_time_utc"], "23:50")

    def test_rejects_day_366_in_non_leap_year(self):
        with self.assertRaisesRegex(ModisHdfError, "day-of-year"):
            parse_modis_granule_identity(
                "MOD35_L2.A2025366.1030.061.2025366000000.hdf"
            )


if __name__ == "__main__":
    unittest.main()
