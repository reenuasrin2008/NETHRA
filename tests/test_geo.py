"""Stage 5 geo spatial reasoning tests: fallback OSM graph, flood blocking, and detour routing."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dra.geo.roads import build_and_export_road_network
from dra.geo.routing import find_nearest_node, find_safest_route, load_road_graph, validate_route_edges

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestGeo(unittest.TestCase):
    def test_blocked_edge_detour_and_validator(self) -> None:
        # Flood polygon covering the central embankment edge r_m1_m2 and r_c_nm
        flood_geojson = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"source": "test"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [91.705, 26.135],
                                [91.745, 26.135],
                                [91.745, 26.165],
                                [91.705, 26.165],
                                [91.705, 26.135],
                            ]
                        ],
                    },
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            build_and_export_road_network(
                flood_geojson=flood_geojson,
                fallback_geojson_path=REPO_ROOT / "data/fallback/osm_fallback.geojson",
                artifacts_dir=tmp,
            )
            graph = load_road_graph(Path(tmp) / "road_graph.json")
            blocked_ids = {d["edge_id"] for _, _, d in graph.edges(data=True) if d.get("blocked")}
            self.assertGreater(len(blocked_ids), 0)

            start = find_nearest_node(graph, 91.6950, 26.1800)
            goal = find_nearest_node(graph, 91.7750, 26.1150)
            assert start is not None and goal is not None
            route = find_safest_route(graph, start, goal, depot_id="depot_north", zone_id="sector_3")
            self.assertIsNotNone(route)
            assert route is not None
            self.assertFalse(route.has_blocked_edge)
            self.assertTrue(set(route.edge_ids).isdisjoint(blocked_ids))

            ok, bad = validate_route_edges(graph, route.edge_ids)
            self.assertTrue(ok)
            self.assertEqual(bad, [])

            # Injecting a blocked edge must be rejected
            bad_route = route.edge_ids + [next(iter(blocked_ids))]
            ok_bad, reasons = validate_route_edges(graph, bad_route)
            self.assertFalse(ok_bad)
            self.assertTrue(any(r.startswith("blocked:") for r in reasons))


if __name__ == "__main__":
    unittest.main()
