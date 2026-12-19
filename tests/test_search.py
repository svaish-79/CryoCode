"""Unit tests for backend/search_index.py and Lambda GET /search (100% stdlib)."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

import lambda_api
from search_index import CorridorSearchIndex


def _sample_graph(bbox):
    return {
        "bbox": bbox,
        "landmarks": [
            {"id": "mg_road", "label": "MG Road", "lat": 12.9756, "lon": 77.6066},
            {"id": "cubbon", "label": "Cubbon Park", "lat": 12.9763, "lon": 77.5929},
        ],
        "edges": [
            {
                "name": "MG Road",
                "len_m": 1200.0,
                "highway": "primary",
                "geom": [[12.9755, 77.6060], [12.9757, 77.6070]],
            },
            {
                "name": ["Church Street", "Church St"],
                "len_m": 800.0,
                "highway": "pedestrian",
                "geom": [[12.9750, 77.6050], [12.9752, 77.6060]],
            },
            {
                "name": "St. Church Lane",
                "len_m": 200.0,
                "highway": "residential",
                "geom": [[12.9740, 77.6040]],
            },
            {
                "name": "Oldchurch Cross",
                "len_m": 150.0,
                "highway": "service",
                "geom": [[12.9730, 77.6030]],
            },
            {
                "name": "Church",
                "len_m": 100.0,
                "highway": "footway",
                "geom": [[12.9760, 77.6070]],
            },
        ],
    }


class TestCorridorSearchIndex(unittest.TestCase):
    def setUp(self) -> None:
        self.idx = CorridorSearchIndex(_sample_graph([12.95, 77.57, 13.00, 77.65]))

    def test_empty_query_returns_landmarks(self) -> None:
        res = self.idx.search_local("", limit=8)
        self.assertEqual([r["label"] for r in res], ["MG Road", "Cubbon Park"])
        self.assertTrue(all(r["kind"] == "landmark" for r in res))

    def test_ranking_order_and_dedup(self) -> None:
        mg_hits = self.idx.search_local("mg", limit=8)
        self.assertEqual([r["label"] for r in mg_hits], ["MG Road"])

        church_hits = self.idx.search_local("church", limit=8)
        self.assertEqual(
            [r["label"] for r in church_hits],
            ["Church", "Church Street", "St. Church Lane", "Oldchurch Cross"],
        )

    def test_bbox_normalization_both_orders(self) -> None:
        lat_lon = CorridorSearchIndex(_sample_graph([12.95, 77.57, 13.00, 77.65]))
        lon_lat = CorridorSearchIndex(_sample_graph([77.57, 12.95, 77.65, 13.00]))
        expected = (77.57, 12.95, 77.65, 13.00)
        self.assertEqual(lat_lon.bbox, expected)
        self.assertEqual(lon_lat.bbox, expected)

    def test_osm_guardrails(self) -> None:
        self.assertEqual(self.idx.search_osm_bounded("a"), ([], ""))
        no_bbox = CorridorSearchIndex({"landmarks": [], "edges": []})
        hits, note = no_bbox.search_osm_bounded("garuda")
        self.assertEqual(hits, [])
        self.assertIn("unavailable", note.lower())

    def test_baked_corridor_smoke(self) -> None:
        graph_path = ROOT / "data" / "corridors" / "blr-central.json.gz"
        if not graph_path.exists():
            self.skipTest("Baked corridor graph not present locally")
        real_idx = CorridorSearchIndex.from_gzip_path(graph_path)
        self.assertGreater(real_idx.landmark_count, 0)
        self.assertGreater(real_idx.street_count, 0)
        hits = real_idx.search_local("mg", limit=5)
        self.assertTrue(any("mg" in h["label"].lower() for h in hits))


class TestLambdaSearchHandler(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_cache = dict(lambda_api._SEARCH_CACHE)
        lambda_api._SEARCH_CACHE["blr-central"] = CorridorSearchIndex(
            _sample_graph([12.95, 77.57, 13.00, 77.65])
        )

    def tearDown(self) -> None:
        lambda_api._SEARCH_CACHE.clear()
        lambda_api._SEARCH_CACHE.update(self._orig_cache)

    def test_http_api_v2_query_string(self) -> None:
        resp = lambda_api.handler(
            {
                "rawPath": "/search",
                "requestContext": {"http": {"method": "GET"}},
                "queryStringParameters": {"q": "church", "limit": "2", "external": "0"},
            },
            None,
        )
        self.assertEqual(resp["statusCode"], 200)
        body = json.loads(resp["body"])
        self.assertEqual(body["query"], "church")
        self.assertEqual(len(body["results"]), 2)
        self.assertFalse(body["external_used"])
        self.assertEqual(body["corridor_stats"]["landmarks"], 2)

    def test_raw_query_string_fallback(self) -> None:
        resp = lambda_api.handler(
            {
                "rawPath": "/search",
                "requestContext": {"http": {"method": "GET"}},
                "rawQueryString": "q=mg&limit=badnum",
            },
            None,
        )
        self.assertEqual(resp["statusCode"], 200)
        body = json.loads(resp["body"])
        self.assertEqual([r["label"] for r in body["results"]], ["MG Road"])

    def test_unknown_corridor_returns_400(self) -> None:
        resp = lambda_api.handler(
            {
                "rawPath": "/search",
                "requestContext": {"http": {"method": "GET"}},
                "queryStringParameters": {"q": "mg", "corridor_id": "invalid-city"},
            },
            None,
        )
        self.assertEqual(resp["statusCode"], 400)


if __name__ == "__main__":
    unittest.main()