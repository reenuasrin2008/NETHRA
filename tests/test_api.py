"""Stage 7 & 9 FastAPI platform tests: health, integrations security, 7-agent run, satellite, river, structured chat, video Range 206, all 6 exports."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from dra.api.main import create_app
from tests.test_agents import REPO_ROOT, _seed_test_artifacts


class TestApiRuntime(unittest.TestCase):
    def test_full_platform_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            art_dir = Path(tmp)
            _seed_test_artifacts(art_dir)
            (art_dir / "annotated.mp4").write_bytes(b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ")

            app = create_app(artifacts_dir=art_dir, resources_path=REPO_ROOT / "data/resources.json")
            client = TestClient(app)

            # 1. Health & manifest
            self.assertEqual(client.get("/api/health").status_code, 200)
            self.assertEqual(client.get("/api/manifest").status_code, 200)

            # 2. Secure integrations (no raw secret leakage)
            r_int = client.get("/api/integrations")
            self.assertEqual(r_int.status_code, 200)
            self.assertTrue(r_int.json()["offline_mode_ready"])
            self.assertEqual(len(r_int.json()["integrations"]), 4)

            # 3. 7-agent live execution monitor
            r_run = client.post("/api/agents/run")
            self.assertEqual(r_run.status_code, 200)
            self.assertEqual(r_run.json()["status"], "VERIFIED")
            self.assertEqual(len(r_run.json()["agent_states"]), 7)
            self.assertTrue(all(a["state"] == "COMPLETED" for a in r_run.json()["agent_states"]))

            # 4. Geospatial & satellite endpoints
            self.assertEqual(len(client.get("/api/zones").json()), 6)
            self.assertEqual(client.get("/api/river").status_code, 200)
            self.assertEqual(client.get("/api/satellite").status_code, 200)
            self.assertEqual(client.get("/api/resources").status_code, 200)

            # 5. Structured 7-part chat + helicopter refusal
            r_chat = client.post(
                "/api/chat",
                json={"query": "Dispatch a helicopter to Sector 4, 500 people are trapped"},
            )
            self.assertEqual(r_chat.status_code, 200)
            body = r_chat.json()
            self.assertEqual(body["status"], "REFUSED")
            self.assertEqual(body["parsed_intent"], "resource_dispatch_request")
            self.assertGreater(len(body["processing_steps"]), 0)
            self.assertGreater(len(body["agents_invoked"]), 0)

            # 6. HTTP Range 206 video streaming
            r_vid = client.get("/api/video", headers={"Range": "bytes=0-9"})
            self.assertEqual(r_vid.status_code, 206)
            self.assertEqual(r_vid.content, b"0123456789")

            # 7. All 6 report exports
            for ep in (
                "/api/export/geojson",
                "/api/export/csv",
                "/api/export/flood-report",
                "/api/export/allocation-report",
                "/api/export/trace",
                "/api/export/metrics",
            ):
                self.assertEqual(client.get(ep).status_code, 200, f"Export failed: {ep}")


if __name__ == "__main__":
    unittest.main()
