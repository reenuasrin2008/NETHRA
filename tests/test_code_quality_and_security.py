"""Comprehensive evaluation tests covering Code Quality, Security, Efficiency, Testing, and Accessibility."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from fastapi import HTTPException
from fastapi.testclient import TestClient

from dra.agents.chat import ChatEngine
from dra.api.integrations import IntegrationManager
from dra.api.main import create_app
from dra.api.video_service import parse_byte_range
from dra.georef.transform import _get_aeqd_transformer, ned_to_wgs84
from tests.test_agents import REPO_ROOT, _seed_test_artifacts


class TestEvaluationParameters(unittest.TestCase):
    # 01: Code Quality
    def test_zero_todo_or_fixme_in_src(self) -> None:
        src_root = REPO_ROOT / "src" / "dra"
        offenders: list[str] = []
        for py_file in src_root.rglob("*.py"):
            content = py_file.read_text(encoding="utf-8")
            for marker in ("TODO", "FIXME", "NotImplementedError"):
                if marker in content:
                    offenders.append(f"{py_file.name}:{marker}")
        self.assertEqual(offenders, [], f"Found unfinished markers: {offenders}")

    # 02: Security
    def test_scoped_toolkit_enforces_least_privilege(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            toolkit = _seed_test_artifacts(Path(tmp))
            scoped = toolkit.scoped(["get_detections"])
            self.assertIsInstance(scoped.get_detections(), list)
            with self.assertRaises(PermissionError):
                scoped.get_resources()

    def test_integration_manager_never_leaks_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mgr = IntegrationManager(env_path=Path(tmp) / ".env")
            secret_token = "AIzaSyTEST_SUPER_SECRET_KEY_1234567890"
            prev = os.environ.get("GEMINI_API_KEY")
            try:
                statuses = mgr.update_credentials(gemini_api_key=secret_token)
                serialized = str([s.model_dump() for s in statuses])
                self.assertNotIn(secret_token, serialized)
            finally:
                if prev is None:
                    os.environ.pop("GEMINI_API_KEY", None)
                else:
                    os.environ["GEMINI_API_KEY"] = prev

    def test_security_headers_and_input_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            art_dir = Path(tmp)
            _seed_test_artifacts(art_dir)
            app = create_app(artifacts_dir=art_dir, resources_path=REPO_ROOT / "data/resources.json")
            client = TestClient(app)

            r_health = client.get("/api/health")
            self.assertEqual(r_health.headers.get("x-content-type-options"), "nosniff")
            self.assertEqual(r_health.headers.get("x-frame-options"), "DENY")
            self.assertEqual(r_health.headers.get("referrer-policy"), "strict-origin-when-cross-origin")

            # SSRF / out-of-bounds tile zoom rejected
            self.assertEqual(client.get("/api/tiles/99/0/0").status_code, 400)
            self.assertEqual(client.get("/api/tiles/2/99/0").status_code, 400)

            # Oversized query rejected by Pydantic max_length=500
            self.assertEqual(client.post("/api/chat", json={"query": "x" * 600}).status_code, 422)

            # Disallowed upload file extension rejected
            r_up = client.post("/api/video/upload", files={"file": ("malware.exe", b"MZ", "application/octet-stream")})
            self.assertEqual(r_up.status_code, 400)

    def test_parse_byte_range_edge_cases(self) -> None:
        self.assertEqual(parse_byte_range("bytes=0-9", 100), (0, 9))
        self.assertEqual(parse_byte_range("bytes=50-", 100), (50, 99))
        self.assertEqual(parse_byte_range("bytes=-10", 100), (90, 99))
        with self.assertRaises(HTTPException) as ctx416:
            parse_byte_range("bytes=200-250", 100)
        self.assertEqual(ctx416.exception.status_code, 416)
        with self.assertRaises(HTTPException) as ctx400:
            parse_byte_range("items=0-5", 100)
        self.assertEqual(ctx400.exception.status_code, 400)

    # 03: Efficiency
    def test_transformer_lru_cache_and_toolkit_mtime_cache(self) -> None:
        _get_aeqd_transformer.cache_clear()
        ned_to_wgs84(10.0, 20.0, 26.1445, 91.7362)
        ned_to_wgs84(15.0, 25.0, 26.1445, 91.7362)
        info = _get_aeqd_transformer.cache_info()
        self.assertGreaterEqual(info.hits, 1)

        with tempfile.TemporaryDirectory() as tmp:
            toolkit = _seed_test_artifacts(Path(tmp))
            z1 = toolkit.get_zones()
            z2 = toolkit.get_zones()
            self.assertEqual(z1, z2)
            self.assertGreater(len(toolkit._json_cache), 0)

    # 05: Accessibility
    def test_frontend_accessibility_markers_present(self) -> None:
        css = (REPO_ROOT / "web/src/styles/console.css").read_text(encoding="utf-8")
        self.assertIn(":focus-visible", css)
        self.assertIn(".skip-link", css)
        self.assertIn("prefers-reduced-motion", css)

        tsx_all = "\n".join(p.read_text(encoding="utf-8") for p in (REPO_ROOT / "web/src").rglob("*.tsx"))
        self.assertIn("aria-current", tsx_all)
        self.assertIn("aria-live", tsx_all)
        self.assertIn("aria-pressed", tsx_all)
        self.assertIn("skip-link", tsx_all)

    # 06: Problem Statement Alignment
    def test_chat_sector_plan_and_priority_queries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            toolkit = _seed_test_artifacts(Path(tmp))
            engine = ChatEngine(toolkit)
            r_prio = engine.answer("Explain why Sector 2 has the highest priority")
            self.assertEqual(r_prio.status, "VERIFIED")
            self.assertEqual(r_prio.parsed_intent, "zone_priority_explanation")
            self.assertIn("Sector 2", r_prio.answer)

            r_roads = engine.answer("Show affected roads")
            self.assertEqual(r_roads.status, "VERIFIED")
            self.assertEqual(r_roads.parsed_intent, "road_accessibility_query")


if __name__ == "__main__":
    unittest.main()
