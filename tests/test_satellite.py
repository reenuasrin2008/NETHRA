"""Stage 4 satellite flood mapping unit tests on deterministic NumPy arrays."""

from __future__ import annotations

import unittest

import numpy as np

from dra.satellite.agreement import compute_agreement_metrics
from dra.satellite.exposure import compute_building_proxy_exposure
from dra.satellite.ndwi import detect_ndwi_flood
from dra.satellite.sar import detect_sar_flood


class TestSatellite(unittest.TestCase):
    def test_sar_ndwi_detection_and_iou_agreement(self) -> None:
        before_vv = np.full((32, 32), 0.25, dtype=np.float32)
        after_vv = np.full((32, 32), 0.25, dtype=np.float32)
        after_vv[8:24, 8:24] = 0.02  # Strong backscatter drop -> water

        sar_mask, _, _ = detect_sar_flood(before_vv, after_vv, speckle_method="none", threshold_db=-3.0)

        green = np.full((32, 32), 0.10, dtype=np.float32)
        nir = np.full((32, 32), 0.35, dtype=np.float32)
        green[8:24, 10:26] = 0.40
        nir[8:24, 10:26] = 0.05  # High NDWI -> water

        ndwi_mask, _ = detect_ndwi_flood(green, nir, threshold=0.15)
        stats = compute_agreement_metrics(sar_mask, ndwi_mask, pixel_area_m2=100.0)

        self.assertGreater(stats.iou, 0.70)
        self.assertLess(stats.iou, 1.0)
        self.assertGreater(stats.flooded_area_km2, 0.0)

    def test_building_proxy_exposure(self) -> None:
        pop, src = compute_building_proxy_exposure(10)
        self.assertEqual(pop, 45)
        self.assertEqual(src, "OSM_BUILDING_PROXY")


if __name__ == "__main__":
    unittest.main()
