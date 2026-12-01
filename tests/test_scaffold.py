"""Stage 1 scaffold tests: config, schemas, and synthetic resources inventory."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from dra.common.config import load_config
from dra.common.schemas import ResourceInventory

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestScaffold(unittest.TestCase):
    def test_load_demo_config(self) -> None:
        cfg = load_config(REPO_ROOT / "configs/demo.yaml")
        self.assertEqual(cfg.project.package, "dra")
        self.assertEqual(len(cfg.aoi.bbox), 4)
        self.assertAlmostEqual(
            cfg.priority_weights.exposed_population
            + cfg.priority_weights.damage_severity
            + cfg.priority_weights.flood_fraction
            + cfg.priority_weights.inaccessibility,
            1.0,
            places=5,
        )

    def test_resources_inventory_synthetic_and_zero_helicopters(self) -> None:
        raw = json.loads((REPO_ROOT / "data/resources.json").read_text(encoding="utf-8"))
        inv = ResourceInventory.model_validate(raw)
        self.assertEqual(inv.metadata_source, "SYNTHETIC")
        self.assertEqual(inv.totals.get("helicopter", 0), 0)
        self.assertGreater(inv.totals.get("rescue_team", 0), 0)
        self.assertGreater(inv.totals.get("boat", 0), 0)


if __name__ == "__main__":
    unittest.main()
