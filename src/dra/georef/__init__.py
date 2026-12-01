"""Stage 3: Georeferencing math core, Monte Carlo analysis, ground-truth check, and plots."""

from dra.georef.camera import detection_pixel_anchor, intrinsics_matrix, pixel_to_camera_ray, undistort_pixel
from dra.georef.groundtruth_check import run_groundtruth_math_check
from dra.georef.montecarlo import run_monte_carlo_suite
from dra.georef.synth_meta import generate_synthetic_flight_metadata
from dra.georef.transform import (
    AboveHorizonError,
    R_body_gimbal,
    R_gimbal_cam,
    R_ned_body,
    georeference_pixel,
    ned_to_wgs84,
)

__all__ = [
    "AboveHorizonError",
    "R_body_gimbal",
    "R_gimbal_cam",
    "R_ned_body",
    "detection_pixel_anchor",
    "generate_synthetic_flight_metadata",
    "georeference_pixel",
    "intrinsics_matrix",
    "ned_to_wgs84",
    "pixel_to_camera_ray",
    "run_groundtruth_math_check",
    "run_monte_carlo_suite",
    "undistort_pixel",
]
