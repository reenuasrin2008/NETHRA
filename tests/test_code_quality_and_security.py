"""Code-quality, security, least-privilege scoping, range-parser, and structured chat tests."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from fastapi import HTTPException

from dra.agents.chat import ChatEngine
from dra.api.integrations import IntegrationManager
from dra.api.video_service import parse_byte_range
from tests.test_agents import REPO_ROOT, _seed_test_artifacts


class TestCodeQualityAndSecurity(unittest.TestCase):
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

    def test_zero_todo_or_fixme_in_src(self) -> None:
        src_root = REPO_ROOT / "src" / "dra"
        offenders: list[str] = []
        for py_file in src_root.rglob("*.py"):
            content = py_file.read_text(encoding="utf-8")
            for marker in ("TODO", "FIXME", "NotImplementedError"):
                if marker in content:
                    offenders.append(f"{py_file.name}:{marker}")
        self.assertEqual(offenders, [], f"Found unfinished markers: {offenders}")


if __name__ == "__main__":
    unittest.main()
