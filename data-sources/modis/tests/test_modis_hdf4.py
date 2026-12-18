import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from modis_hdf4 import ModisHdfError, read_cloud_mask_byte0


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
        self.dataset = dataset
        self.closed = False

    def select(self, name):
        if name != "Cloud_Mask":
            raise KeyError(name)
        return self.dataset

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

    def test_rejects_missing_file(self):
        with self.assertRaisesRegex(ModisHdfError, "does not exist"):
            read_cloud_mask_byte0(self.path.with_name("missing-modis-file.hdf"))


if __name__ == "__main__":
    unittest.main()
