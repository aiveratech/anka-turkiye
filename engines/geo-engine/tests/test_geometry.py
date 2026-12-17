import unittest

from anka_geo import BoundingBox, Coordinate, haversine_distance_m


class CoordinateTests(unittest.TestCase):
    def test_geojson_uses_longitude_latitude_order(self):
        self.assertEqual(Coordinate(35.0, 39.0).as_geojson(), [35.0, 39.0])

    def test_rejects_out_of_range_and_non_finite_coordinates(self):
        for longitude, latitude in ((181, 0), (0, 91), (float("nan"), 0)):
            with self.subTest(longitude=longitude, latitude=latitude):
                with self.assertRaises(ValueError):
                    Coordinate(longitude, latitude)

    def test_bbox_contains_regular_and_antimeridian_points(self):
        regular = BoundingBox(25, 35, 45, 43)
        self.assertTrue(regular.contains(Coordinate(35, 39)))
        self.assertFalse(regular.contains(Coordinate(10, 39)))

        crossing = BoundingBox(170, -20, -170, 20)
        self.assertTrue(crossing.contains(Coordinate(179, 0)))
        self.assertTrue(crossing.contains(Coordinate(-179, 0)))
        self.assertFalse(crossing.contains(Coordinate(0, 0)))

    def test_rejects_inverted_latitude_bounds(self):
        with self.assertRaises(ValueError):
            BoundingBox(0, 20, 10, 10)

    def test_haversine_distance_is_symmetric_and_zero_at_same_point(self):
        sivas = Coordinate(37.0179, 39.7477)
        ankara = Coordinate(32.8597, 39.9334)
        self.assertEqual(haversine_distance_m(sivas, sivas), 0)
        self.assertAlmostEqual(
            haversine_distance_m(sivas, ankara),
            haversine_distance_m(ankara, sivas),
            places=6,
        )
        self.assertGreater(haversine_distance_m(sivas, ankara), 300_000)


if __name__ == "__main__":
    unittest.main()
