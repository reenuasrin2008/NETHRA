"""Independent forward-projection ground-truth check (validates math only, not real-world accuracy)."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from dra.common.schemas import CameraIntrinsics, FlightMetadataRecord
from dra.georef.transform import R_body_gimbal, R_gimbal_cam, R_ned_body, georeference_pixel


def _independent_forward_project(
    ground_ned: np.ndarray,
    alt_agl: float,
    yaw_deg: float,
    pitch_deg: float,
    roll_deg: float,
    g_pitch_deg: float,
    intrinsics: CameraIntrinsics,
) -> tuple[float, float]:
    """Separately implemented forward projection: NED ground point -> pixel (u, v)."""
    # Camera at (0, 0, 0) in NED, ground point at (N, E, alt_agl)
    v_ned = np.array([ground_ned[0], ground_ned[1], alt_agl], dtype=np.float64)
    r_ned_cam = R_ned_body(yaw_deg, pitch_deg, roll_deg) @ R_body_gimbal(0.0, g_pitch_deg, 0.0) @ R_gimbal_cam()
    v_cam = r_ned_cam.T @ v_ned
    if v_cam[2] <= 0.0:
        raise ValueError("Ground point lies behind camera optical center.")
    u = intrinsics.fx * (v_cam[0] / v_cam[2]) + intrinsics.cx
    v = intrinsics.fy * (v_cam[1] / v_cam[2]) + intrinsics.cy
    return float(u), float(v)


def run_groundtruth_math_check(
    seed: int = 42,
    pixel_noise_sigma_px: float = 1.5,
) -> dict[str, Any]:
    """Project known synthetic NED points forward, add pixel noise, georeference back."""
    rng = np.random.default_rng(seed)
    intrinsics = CameraIntrinsics()
    meta = FlightMetadataRecord(
        frame=0,
        timestamp=0.0,
        lat=26.1445,
        lon=91.7362,
        alt_agl=100.0,
        yaw=35.0,
        pitch=2.0,
        roll=-1.5,
        gimbal_yaw=0.0,
        gimbal_pitch=-70.0,
        gimbal_roll=0.0,
        ground_speed_mps=8.0,
        metadata_source="SYNTHETIC",
    )

    known_points = [
        np.array([25.0, 15.0]),
        np.array([40.0, 20.0]),
        np.array([15.0, 35.0]),
        np.array([30.0, 5.0]),
        np.array([50.0, 30.0]),
    ]

    zero_noise_errors: list[float] = []
    noisy_errors: list[float] = []

    for pt in known_points:
        u, v = _independent_forward_project(
            pt, meta.alt_agl, meta.yaw, meta.pitch, meta.roll, meta.gimbal_pitch, intrinsics
        )
        # Zero-noise round-trip (sanity check)
        res_clean = georeference_pixel(u, v, meta, intrinsics)
        err_clean = math.hypot(res_clean["north_m"] - pt[0], res_clean["east_m"] - pt[1])
        zero_noise_errors.append(err_clean)

        # Noisy round-trip
        u_n = u + float(rng.normal(0.0, pixel_noise_sigma_px))
        v_n = v + float(rng.normal(0.0, pixel_noise_sigma_px))
        res_noisy = georeference_pixel(u_n, v_n, meta, intrinsics)
        err_noisy = math.hypot(res_noisy["north_m"] - pt[0], res_noisy["east_m"] - pt[1])
        noisy_errors.append(err_noisy)

    return {
        "validation_scope": "math_validation_only_not_real_world_accuracy",
        "num_points": len(known_points),
        "pixel_noise_sigma_px": pixel_noise_sigma_px,
        "zero_noise_max_error_m": round(float(max(zero_noise_errors)), 9),
        "noisy_mean_error_m": round(float(np.mean(noisy_errors)), 4),
        "noisy_max_error_m": round(float(np.max(noisy_errors)), 4),
    }
