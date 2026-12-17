import unittest

from anka_geo import GeoJSONValidationError, validate_geometry


class GeoJSONTests(unittest.TestCase):
    def test_valid_point(self):
        geometry = {"type": "Point", "coordinates": [35.0, 39.0]}
        self.assertEqual(validate_geometry(geometry), geometry)

    def test_valid_polygon_with_closed_ring(self):
        geometry = {
            "type": "Polygon",
            "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]],
        }
        self.assertEqual(validate_geometry(geometry), geometry)

    def test_rejects_unclosed_polygon_ring(self):
        geometry = {
            "type": "Polygon",
            "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1]]],
        }
        with self.assertRaises(GeoJSONValidationError):
            validate_geometry(geometry)

    def test_rejects_line_with_one_position(self):
        with self.assertRaises(GeoJSONValidationError):
            validate_geometry({"type": "LineString", "coordinates": [[0, 0]]})

    def test_rejects_unknown_geometry_type(self):
        with self.assertRaises(GeoJSONValidationError):
            validate_geometry({"type": "GeometryCollection", "geometries": []})

    def test_rejects_invalid_coordinate_range(self):
        with self.assertRaises(GeoJSONValidationError):
            validate_geometry({"type": "Point", "coordinates": [200, 0]})


if __name__ == "__main__":
    unittest.main()
