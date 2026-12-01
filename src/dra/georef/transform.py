"""Coordinate frame rotations, ray-ground intersection, and cached NED-to-WGS84 conversion."""

from __future__ import annotations

import logging
import math
from functools import lru_cache
from typing import Callable

import numpy as np
from pyproj import Transformer

from dra.common.schemas import CameraIntrinsics, FlightMetadataRecord
from dra.georef.camera import pixel_to_camera_ray

logger = logging.getLogger(__name__)


class AboveHorizonError(ValueError):
    """Raised when the projected camera ray points at or above the horizon (d_ned[2] <= 0)."""


def _rx(rad: float) -> np.ndarray:
    c, s = math.cos(rad), math.sin(rad)
    return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]], dtype=np.float64)


def _ry(rad: float) -> np.ndarray:
    c, s = math.cos(rad), math.sin(rad)
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]], dtype=np.float64)


def _rz(rad: float) -> np.ndarray:
    c, s = math.cos(rad), math.sin(rad)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)


def R_ned_body(yaw_deg: float, pitch_deg: float, roll_deg: float) -> np.ndarray:
    """Aerospace ZYX rotation matrix mapping body (Forward, Right, Down) -> NED (North, East, Down)."""
    return _rz(math.radians(yaw_deg)) @ _ry(math.radians(pitch_deg)) @ _rx(math.radians(roll_deg))


def R_body_gimbal(g_yaw_deg: float, g_pitch_deg: float, g_roll_deg: float) -> np.ndarray:
    """Rotation matrix mapping gimbal frame -> body frame (yaw, pitch, roll in degrees)."""
    return _rz(math.radians(g_yaw_deg)) @ _ry(math.radians(g_pitch_deg)) @ _rx(math.radians(g_roll_deg))


def R_gimbal_cam() -> np.ndarray:
    """Map camera frame (x right, y down, z forward) -> gimbal frame (x forward, y right, z down)."""
    return np.array(
        [
            [0.0, 0.0, 1.0],
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
        ],
        dtype=np.float64,
    )


@lru_cache(maxsize=64)
def _get_aeqd_transformer(origin_lat_rounded: float, origin_lon_rounded: float) -> Transformer:
    """Cache local Azimuthal Equidistant -> WGS84 pyproj transformers to avoid repeated PROJ init."""
    aeqd_proj = (
        f"+proj=aeqd +lat_0={origin_lat_rounded} +lon_0={origin_lon_rounded} "
        "+datum=WGS84 +units=m +no_defs"
    )
    return Transformer.from_crs(aeqd_proj, "EPSG:4326", always_xy=True)


def ned_to_wgs84(
    north_m: float,
    east_m: float,
    origin_lat: float,
    origin_lon: float,
) -> tuple[float, float]:
    """Convert local NED offset (north_m, east_m) to WGS84 (lat, lon) via cached local AEQD projection."""
    transformer = _get_aeqd_transformer(round(origin_lat, 6), round(origin_lon, 6))
    lon, lat = transformer.transform(east_m, north_m)
    return float(lat), float(lon)


def intersect_ray_ground(
    cam_pos_ned: np.ndarray,
    d_ned: np.ndarray,
    h_agl: float,
    dem_fn: Callable[[float, float], float] | None = None,
    max_iters: int = 12,
    tol_m: float = 0.05,
) -> tuple[np.ndarray, float]:
    """Intersect ray cam_pos_ned + t * d_ned with flat ground (z = h_agl) or DEM surface."""
    if float(d_ned[2]) <= 1e-9:
        logger.warning("Rejecting ray with d_ned[2]=%.6f (above or on horizon).", float(d_ned[2]))
        raise AboveHorizonError(
            f"Ray points above or parallel to horizon (d_ned[2]={float(d_ned[2]):.6f} <= 0)."
        )

    if dem_fn is None:
        t = (h_agl - float(cam_pos_ned[2])) / float(d_ned[2])
        if t <= 0.0:
            raise AboveHorizonError(f"Non-positive ray distance t={t:.4f}.")
        return cam_pos_ned + t * d_ned, float(t)

    t = (h_agl - float(cam_pos_ned[2])) / float(d_ned[2])
    for _ in range(max_iters):
        pt = cam_pos_ned + t * d_ned
        ground_z = h_agl - float(dem_fn(float(pt[0]), float(pt[1])))
        t_next = (ground_z - float(cam_pos_ned[2])) / float(d_ned[2])
        if abs(t_next - t) < tol_m:
            t = t_next
            break
        t = t_next
    if t <= 0.0:
        raise AboveHorizonError(f"DEM ray intersection produced non-positive t={t:.4f}.")
    return cam_pos_ned + t * d_ned, float(t)


def georeference_pixel(
    u: float,
    v: float,
    meta: FlightMetadataRecord,
    intrinsics: CameraIntrinsics,
    lever_arm_body_m: tuple[float, float, float] = (0.0, 0.0, 0.0),
    dem_fn: Callable[[float, float], float] | None = None,
) -> dict[str, float]:
    """Georeference pixel (u, v) to ground NED and WGS84 (lat, lon)."""
    d_cam = pixel_to_camera_ray(u, v, intrinsics)
    r_nb = R_ned_body(meta.yaw, meta.pitch, meta.roll)
    r_bg = R_body_gimbal(meta.gimbal_yaw, meta.gimbal_pitch, meta.gimbal_roll)
    d_ned = r_nb @ r_bg @ R_gimbal_cam() @ d_cam

    cam_pos_ned = r_nb @ np.asarray(lever_arm_body_m, dtype=np.float64)
    ground_ned, slant_range = intersect_ray_ground(cam_pos_ned, d_ned, meta.alt_agl, dem_fn=dem_fn)
    lat, lon = ned_to_wgs84(float(ground_ned[0]), float(ground_ned[1]), meta.lat, meta.lon)
    return {
        "lat": lat,
        "lon": lon,
        "north_m": float(ground_ned[0]),
        "east_m": float(ground_ned[1]),
        "down_m": float(ground_ned[2]),
        "slant_range_m": float(slant_range),
    }
