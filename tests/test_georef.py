"""Stage 3 georeferencing tests: analytic nadir, 45-deg oblique, horizon reject, MC, and groundtruth."""

from __future__ import annotations

import math
import unittest

from dra.common.schemas import CameraIntrinsics, FlightMetadataRecord
from dra.georef.groundtruth_check import run_groundtruth_math_check
from dra.georef.montecarlo import run_monte_carlo_suite
from dra.georef.transform import AboveHorizonError, georeference_pixel


class TestGeoref(unittest.TestCase):
    def setUp(self) -> None:
        self.cam = CameraIntrinsics(width=1920, height=1080, fx=1000.0, fy=1000.0, cx=960.0, cy=540.0)

    def test_analytic_nadir(self) -> None:
        meta = FlightMetadataRecord(
            frame=0, timestamp=0.0, lat=26.1445, lon=91.7362, alt_agl=100.0,
            yaw=0.0, pitch=0.0, roll=0.0, gimbal_yaw=0.0, gimbal_pitch=-90.0, gimbal_roll=0.0,
        )
        res = georeference_pixel(960.0, 540.0, meta, self.cam)
        self.assertAlmostEqual(res["north_m"], 0.0, places=5)
        self.assertAlmostEqual(res["east_m"], 0.0, places=5)
        self.assertAlmostEqual(res["lat"], 26.1445, places=6)
        self.assertAlmostEqual(res["lon"], 91.7362, places=6)

    def test_analytic_45deg_oblique(self) -> None:
        meta = FlightMetadataRecord(
            frame=0, timestamp=0.0, lat=26.1445, lon=91.7362, alt_agl=100.0,
            yaw=0.0, pitch=0.0, roll=0.0, gimbal_yaw=0.0, gimbal_pitch=-45.0, gimbal_roll=0.0,
        )
        res = georeference_pixel(960.0, 540.0, meta, self.cam)
        self.assertAlmostEqual(res["north_m"], 100.0, places=4)
        self.assertAlmostEqual(res["east_m"], 0.0, places=4)
        self.assertAlmostEqual(res["slant_range_m"], 100.0 * math.sqrt(2.0), places=4)

    def test_above_horizon_rejected(self) -> None:
        meta = FlightMetadataRecord(
            frame=0, timestamp=0.0, lat=26.1445, lon=91.7362, alt_agl=100.0,
            yaw=0.0, pitch=0.0, roll=0.0, gimbal_yaw=0.0, gimbal_pitch=10.0, gimbal_roll=0.0,
        )
        with self.assertRaises(AboveHorizonError):
            georeference_pixel(960.0, 540.0, meta, self.cam)

    def test_forward_inverse_sanity_math_only(self) -> None:
        # Explicitly validates coordinate math only, NOT real-world accuracy.
        report = run_groundtruth_math_check(seed=42, pixel_noise_sigma_px=1.5)
        self.assertEqual(report["validation_scope"], "math_validation_only_not_real_world_accuracy")
        self.assertLess(report["zero_noise_max_error_m"], 1e-6)
        self.assertLess(report["noisy_mean_error_m"], 2.0)

    def test_monte_carlo_determinism_and_honest_status(self) -> None:
        m1, _ = run_monte_carlo_suite(n_samples=1000, seed=42)
        m2, _ = run_monte_carlo_suite(n_samples=1000, seed=42)
        self.assertEqual(m1.scenarios["consumer_gnss"].mean_error_m, m2.scenarios["consumer_gnss"].mean_error_m)
        self.assertEqual(m1.scenarios["rtk"].status, "PASS")
        self.assertGreater(m1.scenarios["degraded"].mean_error_m, m1.scenarios["rtk"].mean_error_m)
        self.assertIsNotNone(m1.failure_crossing_scale)


if __name__ == "__main__":
    unittest.main()
