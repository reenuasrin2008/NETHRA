"""Pinhole camera intrinsics, radial/tangential undistortion, and pixel-to-ray projection."""

from __future__ import annotations

import numpy as np

from dra.common.schemas import BBox, CameraIntrinsics


def intrinsics_matrix(intrinsics: CameraIntrinsics) -> np.ndarray:
    """Return 3x3 pinhole camera matrix K = [[fx, 0, cx], [0, fy, cy], [0, 0, 1]]."""
    return np.array(
        [
            [intrinsics.fx, 0.0, intrinsics.cx],
            [0.0, intrinsics.fy, intrinsics.cy],
            [0.0, 0.0, 1.0],
        ],
        dtype=np.float64,
    )


def undistort_pixel(
    u: float,
    v: float,
    intrinsics: CameraIntrinsics,
    iterations: int = 5,
) -> tuple[float, float]:
    """Iteratively remove Brown-Conrady radial (k1, k2) and tangential (p1, p2) distortion."""
    x_d = (u - intrinsics.cx) / intrinsics.fx
    y_d = (v - intrinsics.cy) / intrinsics.fy

    if (
        intrinsics.k1 == 0.0
        and intrinsics.k2 == 0.0
        and intrinsics.p1 == 0.0
        and intrinsics.p2 == 0.0
    ):
        return float(u), float(v)

    x, y = x_d, y_d
    for _ in range(iterations):
        r2 = x * x + y * y
        radial = 1.0 + intrinsics.k1 * r2 + intrinsics.k2 * (r2 * r2)
        dx = 2.0 * intrinsics.p1 * x * y + intrinsics.p2 * (r2 + 2.0 * x * x)
        dy = intrinsics.p1 * (r2 + 2.0 * y * y) + 2.0 * intrinsics.p2 * x * y
        x = (x_d - dx) / radial
        y = (y_d - dy) / radial

    u_undist = x * intrinsics.fx + intrinsics.cx
    v_undist = y * intrinsics.fy + intrinsics.cy
    return float(u_undist), float(v_undist)


def pixel_to_camera_ray(u: float, v: float, intrinsics: CameraIntrinsics) -> np.ndarray:
    """Undistort pixel (u, v) and return unit ray in camera frame (x right, y down, z forward)."""
    u_u, v_u = undistort_pixel(u, v, intrinsics)
    k_inv = np.linalg.inv(intrinsics_matrix(intrinsics))
    ray = k_inv @ np.array([u_u, v_u, 1.0], dtype=np.float64)
    norm = float(np.linalg.norm(ray))
    return ray / norm


def detection_pixel_anchor(bbox: BBox, class_name: str) -> tuple[float, float]:
    """Return ground-contact pixel anchor: bottom-centre for person/vehicle, centre for building."""
    cx = 0.5 * (bbox.x1 + bbox.x2)
    if class_name.strip().lower() == "building":
        cy = 0.5 * (bbox.y1 + bbox.y2)
    else:
        cy = float(bbox.y2)
    return float(cx), float(cy)
