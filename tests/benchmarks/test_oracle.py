"""Check the oracle's SQL and body shapes without PostGIS."""

import json
import unittest

from benchmarks.oracle import geojson, predicate


class Rows:
    def __init__(self, rows):
        self.rows, self.values = rows, None

    def execute(self, query, values):
        self.values = values
        return self

    def fetchall(self):
        return [(row,) for row in self.rows]


class OracleTest(unittest.TestCase):
    def test_predicate_binds_values_and_quotes_fields(self):
        area = {"type": "Point", "coordinates": [0, 0]}
        node = {
            "op": "and",
            "args": [
                {"op": "intersects", "geometry": area},
                {"op": "eq", "field": "kind", "value": "x"},
            ],
        }
        where, values = predicate(node)
        self.assertIn('"kind" = %s', where.as_string(None))
        self.assertIn("ST_Transform(ST_SetSRID(", where.as_string(None))
        self.assertEqual(values, [json.dumps(area), "x"])
        with self.assertRaises(ValueError):
            predicate({"op": "or", "args": []})

    def test_rust_page_reports_more_and_trims_the_probe_row(self):
        conn = Rows(['{"id":1}', '{"id":2}'])
        body = json.loads(geojson(conn, "rust", "geojson-page", "points", {"limit": 1}))
        self.assertEqual(body["features"], [{"id": 1}])
        self.assertEqual((body["numberReturned"], body["hasMore"]), (1, True))
        self.assertEqual(conn.values, [2, 0])

    def test_export_and_other_engines_are_plain_collections(self):
        body = json.loads(geojson(Rows(['{"id":1}']), "python", "export", "points", {}))
        self.assertEqual(body, {"type": "FeatureCollection", "features": [{"id": 1}]})


if __name__ == "__main__":
    unittest.main()
