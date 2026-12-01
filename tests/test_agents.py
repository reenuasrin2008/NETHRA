"""Stage 6 required agent & Verifier tests: helicopter/500 refusal, over-allocation, blocked route, valid claim."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from dra.agents.chat import ChatEngine
from dra.agents.orchestrator import Orchestrator
from dra.agents.tools import ArtifactToolkit
from dra.agents.verifier import VerifierAgent
from dra.common.schemas import AllocationRecord, Claim, ResourceInventory, RouteRecord
from dra.geo.roads import build_and_export_road_network
from dra.geo.routing import load_road_graph
from dra.geo.zones import build_zones_and_facilities

REPO_ROOT = Path(__file__).resolve().parents[1]


def _seed_test_artifacts(art_dir: Path) -> ArtifactToolkit:
    flood_geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"source": "test"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[91.705, 26.135], [91.745, 26.135], [91.745, 26.165], [91.705, 26.165], [91.705, 26.135]]],
                },
            }
        ],
    }
    (art_dir / "flood_mask.geojson").write_text(json.dumps(flood_geojson), encoding="utf-8")
    (art_dir / "flood_stats.json").write_text(
        json.dumps({"iou": 0.81, "precision": 0.88, "recall": 0.91, "f1": 0.89, "sar_area_km2": 3.2, "ndwi_area_km2": 3.5, "flooded_area_km2": 3.8, "flood_fraction": 0.14}),
        encoding="utf-8",
    )
    (art_dir / "detections.json").write_text(json.dumps([]), encoding="utf-8")
    build_and_export_road_network(
        flood_geojson=flood_geojson,
        fallback_geojson_path=REPO_ROOT / "data/fallback/osm_fallback.geojson",
        artifacts_dir=art_dir,
    )
    graph = load_road_graph(art_dir / "road_graph.json")
    inv = ResourceInventory.model_validate_json((REPO_ROOT / "data/resources.json").read_text(encoding="utf-8"))
    build_zones_and_facilities(
        bbox=[91.68, 26.10, 91.79, 26.19],
        road_graph=graph,
        flood_geojson=flood_geojson,
        detections=[],
        inventory=inv,
        fallback_geojson_path=REPO_ROOT / "data/fallback/osm_fallback.geojson",
        artifacts_dir=art_dir,
    )
    toolkit = ArtifactToolkit(artifacts_dir=art_dir, resources_path=REPO_ROOT / "data/resources.json")
    Orchestrator(toolkit).run()
    return toolkit


class TestAgentsAndVerifier(unittest.TestCase):
    def test_helicopter_500_people_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            toolkit = _seed_test_artifacts(Path(tmp))
            resp = ChatEngine(toolkit).answer("Dispatch a helicopter to Sector 4, 500 people are trapped")
            self.assertEqual(resp.status, "REFUSED")
            self.assertIn("REFUSED", resp.answer)
            self.assertIn("helicopter", resp.answer.lower())
            self.assertIn("0", resp.answer)
            sector4 = toolkit.resolve_zone("Sector 4")
            assert sector4 is not None
            self.assertIn(str(sector4["exposed_population"]), resp.answer)

    def test_over_allocation_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            toolkit = _seed_test_artifacts(Path(tmp))
            verifier = VerifierAgent()
            bad_allocs = [
                AllocationRecord(
                    allocation_id="over_1",
                    zone_id="sector_1",
                    resource_type="rescue_team",
                    quantity=99,
                    depot_id="depot_north",
                )
            ]
            res = verifier.verify_claims([], toolkit, allocations=bad_allocs)
            self.assertEqual(res.status, "REFUSED")
            self.assertTrue(any("Over-allocation" in r for r in res.reasons))

    def test_blocked_edge_route_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            toolkit = _seed_test_artifacts(Path(tmp))
            graph = toolkit.get_road_network()
            blocked_edge = next(d["edge_id"] for _, _, d in graph.edges(data=True) if d.get("blocked"))
            bad_route = RouteRecord(
                route_id="bad_rt",
                depot_id="depot_north",
                zone_id="sector_4",
                edge_ids=[blocked_edge],
                coordinates=[[91.70, 26.15], [91.73, 26.15]],
                length_m=1000.0,
                eta_min=2.0,
                has_blocked_edge=False,
            )
            res = VerifierAgent().verify_claims([], toolkit, routes=[bad_route])
            self.assertEqual(res.status, "REFUSED")
            self.assertTrue(any("blocked" in r.lower() for r in res.reasons))

    def test_valid_claim_verified(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            toolkit = _seed_test_artifacts(Path(tmp))
            claim = Claim(
                claim_id="c_area",
                text="Flooded area is 3.8 km2",
                type="area",
                value=3.8,
                unit="km2",
                source_tool="get_flood_stats",
                source_ref="flooded_area_km2",
                tolerance=0.01,
            )
            res = VerifierAgent().verify_claims([claim], toolkit)
            self.assertEqual(res.status, "VERIFIED")
            self.assertEqual(res.claims_verified, 1)
            self.assertEqual(res.claims_total, 1)


if __name__ == "__main__":
    unittest.main()
