"""Vectorized Monte Carlo georeferencing error evaluation, noise sweep, and sensitivity tornado."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from dra.common.config import MonteCarloScenarioConfig
from dra.common.schemas import CameraIntrinsics, GeorefMetrics, GeorefScenarioMetrics
from dra.georef.groundtruth_check import run_groundtruth_math_check

DEFAULT_SCENARIOS: dict[str, MonteCarloScenarioConfig] = {
    "consumer_gnss": MonteCarloScenarioConfig(
        gnss_horiz_sigma_m=2.0,
        gnss_vert_sigma_m=3.5,
        attitude_sigma_deg=0.5,
        gimbal_sigma_deg=0.3,
        dem_sigma_m=2.0,
        focal_sigma_px=5.0,
        pixel_sigma_px=2.0,
        time_sync_sigma_s=0.05,
    ),
    "rtk": MonteCarloScenarioConfig(
        gnss_horiz_sigma_m=0.05,
        gnss_vert_sigma_m=0.10,
        attitude_sigma_deg=0.2,
        gimbal_sigma_deg=0.1,
        dem_sigma_m=0.5,
        focal_sigma_px=2.0,
        pixel_sigma_px=1.0,
        time_sync_sigma_s=0.01,
    ),
    "degraded": MonteCarloScenarioConfig(
        gnss_horiz_sigma_m=5.0,
        gnss_vert_sigma_m=8.0,
        attitude_sigma_deg=1.5,
        gimbal_sigma_deg=0.8,
        dem_sigma_m=5.0,
        focal_sigma_px=10.0,
        pixel_sigma_px=4.0,
        time_sync_sigma_s=0.15,
    ),
}


def _vectorized_project_ned(
    u: np.ndarray,
    v: np.ndarray,
    fx: np.ndarray,
    fy: np.ndarray,
    cx: float,
    cy: float,
    yaw_deg: np.ndarray,
    pitch_deg: np.ndarray,
    roll_deg: np.ndarray,
    g_pitch_deg: np.ndarray,
    g_roll_deg: np.ndarray,
    alt_agl: np.ndarray,
    north_offset: np.ndarray,
    east_offset: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Vectorized pinhole -> gimbal -> body -> NED flat-ground intersection."""
    x_c = (u - cx) / fx
    y_c = (v - cy) / fy
    z_c = np.ones_like(x_c)
    inv_norm = 1.0 / np.sqrt(x_c * x_c + y_c * y_c + z_c * z_c)
    x_c *= inv_norm
    y_c *= inv_norm
    z_c *= inv_norm

    # R_gimbal_cam: (x_g, y_g, z_g) = (z_c, x_c, y_c)
    xg, yg, zg = z_c, x_c, y_c

    # Gimbal roll & pitch (g_yaw=0)
    gr = np.deg2rad(g_roll_deg)
    gp = np.deg2rad(g_pitch_deg)
    cgr, sgr = np.cos(gr), np.sin(gr)
    cgp, sgp = np.cos(gp), np.sin(gp)

    yg1 = cgr * yg - sgr * zg
    zg1 = sgr * yg + cgr * zg
    xg1 = xg

    xb = cgp * xg1 + sgp * zg1
    yb = yg1
    zb = -sgp * xg1 + cgp * zg1

    # Body ZYX (yaw, pitch, roll)
    br = np.deg2rad(roll_deg)
    bp = np.deg2rad(pitch_deg)
    by = np.deg2rad(yaw_deg)
    cbr, sbr = np.cos(br), np.sin(br)
    cbp, sbp = np.cos(bp), np.sin(bp)
    cby, sby = np.cos(by), np.sin(by)

    yb1 = cbr * yb - sbr * zb
    zb1 = sbr * yb + cbr * zb
    xb1 = xb

    xb2 = cbp * xb1 + sbp * zb1
    yb2 = yb1
    zb2 = -sbp * xb1 + cbp * zb1

    dn = cby * xb2 - sby * yb2
    de = sby * xb2 + cby * yb2
    dd = np.maximum(zb2, 1e-6)

    t = alt_agl / dd
    return north_offset + t * dn, east_offset + t * de


def simulate_scenario(
    scenario_name: str,
    cfg: MonteCarloScenarioConfig,
    n_samples: int = 10000,
    seed: int = 42,
    intrinsics: CameraIntrinsics | None = None,
    alt_agl_m: float = 100.0,
    gimbal_pitch_deg: float = -70.0,
    u_px: float = 1120.0,
    v_px: float = 640.0,
    ground_speed_mps: float = 8.0,
    target_m: float = 10.0,
) -> tuple[GeorefScenarioMetrics, np.ndarray, np.ndarray, np.ndarray]:
    """Run vectorized Monte Carlo error simulation for one sensor-noise scenario."""
    cam = intrinsics or CameraIntrinsics()
    rng = np.random.default_rng(seed)

    # True (zero-noise) ground position
    n_true, e_true = _vectorized_project_ned(
        np.array([u_px]),
        np.array([v_px]),
        np.array([cam.fx]),
        np.array([cam.fy]),
        cam.cx,
        cam.cy,
        np.array([0.0]),
        np.array([0.0]),
        np.array([0.0]),
        np.array([gimbal_pitch_deg]),
        np.array([0.0]),
        np.array([alt_agl_m]),
        np.array([0.0]),
        np.array([0.0]),
    )

    gnss_n = rng.normal(0.0, cfg.gnss_horiz_sigma_m / math.sqrt(2.0), n_samples)
    gnss_e = rng.normal(0.0, cfg.gnss_horiz_sigma_m / math.sqrt(2.0), n_samples)
    time_sync_n = rng.normal(0.0, cfg.time_sync_sigma_s, n_samples) * ground_speed_mps
    alt_noisy = np.maximum(
        5.0,
        alt_agl_m
        + rng.normal(0.0, cfg.gnss_vert_sigma_m, n_samples)
        + rng.normal(0.0, cfg.dem_sigma_m, n_samples),
    )

    yaw_n = rng.normal(0.0, cfg.attitude_sigma_deg, n_samples)
    pitch_n = rng.normal(0.0, cfg.attitude_sigma_deg, n_samples)
    roll_n = rng.normal(0.0, cfg.attitude_sigma_deg, n_samples)
    gp_n = gimbal_pitch_deg + rng.normal(0.0, cfg.gimbal_sigma_deg, n_samples)
    gr_n = rng.normal(0.0, cfg.gimbal_sigma_deg, n_samples)

    fx_n = np.maximum(100.0, cam.fx + rng.normal(0.0, cfg.focal_sigma_px, n_samples))
    fy_n = np.maximum(100.0, cam.fy + rng.normal(0.0, cfg.focal_sigma_px, n_samples))
    u_n = u_px + rng.normal(0.0, cfg.pixel_sigma_px, n_samples)
    v_n = v_px + rng.normal(0.0, cfg.pixel_sigma_px, n_samples)

    n_est, e_est = _vectorized_project_ned(
        u_n,
        v_n,
        fx_n,
        fy_n,
        cam.cx,
        cam.cy,
        yaw_n,
        pitch_n,
        roll_n,
        gp_n,
        gr_n,
        alt_noisy,
        gnss_n + time_sync_n,
        gnss_e,
    )

    dn = n_est - float(n_true[0])
    de = e_est - float(e_true[0])
    radial_err = np.sqrt(dn * dn + de * de)

    mean_err = float(np.mean(radial_err))
    median_err = float(np.median(radial_err))
    rmse = float(np.sqrt(np.mean(radial_err * radial_err)))
    cep50 = float(np.percentile(radial_err, 50))
    cep90 = float(np.percentile(radial_err, 90))
    status = "PASS" if mean_err <= target_m else "FAIL"

    metrics = GeorefScenarioMetrics(
        scenario=scenario_name,
        n_samples=n_samples,
        mean_error_m=round(mean_err, 4),
        median_error_m=round(median_err, 4),
        rmse_m=round(rmse, 4),
        cep50_m=round(cep50, 4),
        cep90_m=round(cep90, 4),
        target_m=target_m,
        status=status,
    )
    return metrics, radial_err, dn, de


def run_monte_carlo_suite(
    n_samples: int = 10000,
    seed: int = 42,
    target_m: float = 10.0,
    scenarios: dict[str, MonteCarloScenarioConfig] | None = None,
    output_metrics_path: str | Path | None = None,
) -> tuple[GeorefMetrics, dict[str, dict[str, np.ndarray]]]:
    """Run all 3 scenarios, noise-scale sweep, sensitivity tornado, and ground-truth check."""
    scen_map = scenarios or DEFAULT_SCENARIOS
    scenario_results: dict[str, GeorefScenarioMetrics] = {}
    raw_samples: dict[str, dict[str, np.ndarray]] = {}

    for idx, (name, cfg) in enumerate(scen_map.items()):
        res, err, dn, de = simulate_scenario(
            name, cfg, n_samples=n_samples, seed=seed + idx, target_m=target_m
        )
        scenario_results[name] = res
        raw_samples[name] = {"radial_err": err, "dn": dn, "de": de}

    # Noise-scale sweep relative to consumer_gnss to find where mean error crosses 10 m
    base = scen_map["consumer_gnss"]
    sweep_scales = [0.25, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0]
    noise_sweep: list[dict[str, Any]] = []
    crossing_scale: float | None = None
    for s_idx, scale in enumerate(sweep_scales):
        scaled = MonteCarloScenarioConfig(
            gnss_horiz_sigma_m=base.gnss_horiz_sigma_m * scale,
            gnss_vert_sigma_m=base.gnss_vert_sigma_m * scale,
            attitude_sigma_deg=base.attitude_sigma_deg * scale,
            gimbal_sigma_deg=base.gimbal_sigma_deg * scale,
            dem_sigma_m=base.dem_sigma_m * scale,
            focal_sigma_px=base.focal_sigma_px * scale,
            pixel_sigma_px=base.pixel_sigma_px * scale,
            time_sync_sigma_s=base.time_sync_sigma_s * scale,
        )
        m, _, _, _ = simulate_scenario(
            f"sweep_{scale:.2f}x", scaled, n_samples=min(n_samples, 3000), seed=seed + 100 + s_idx, target_m=target_m
        )
        noise_sweep.append(
            {
                "noise_scale": scale,
                "gnss_horiz_sigma_m": round(scaled.gnss_horiz_sigma_m, 3),
                "attitude_sigma_deg": round(scaled.attitude_sigma_deg, 3),
                "mean_error_m": m.mean_error_m,
                "cep90_m": m.cep90_m,
                "status": m.status,
            }
        )
        if crossing_scale is None and m.mean_error_m > target_m:
            crossing_scale = scale

    # One-at-a-time sensitivity tornado on consumer_gnss
    zero_fields = {
        "gnss_horiz_sigma_m": 0.0,
        "gnss_vert_sigma_m": 0.0,
        "attitude_sigma_deg": 0.0,
        "gimbal_sigma_deg": 0.0,
        "dem_sigma_m": 0.0,
        "focal_sigma_px": 0.0,
        "pixel_sigma_px": 0.0,
        "time_sync_sigma_s": 0.0,
    }
    tornado: list[dict[str, Any]] = []
    for f_idx, field_name in enumerate(zero_fields):
        solo = dict(zero_fields)
        solo[field_name] = getattr(base, field_name)
        m_solo, _, _, _ = simulate_scenario(
            f"oat_{field_name}",
            MonteCarloScenarioConfig(**solo),
            n_samples=min(n_samples, 3000),
            seed=seed + 200 + f_idx,
            target_m=target_m,
        )
        tornado.append(
            {
                "source": field_name,
                "sigma": getattr(base, field_name),
                "mean_error_m": m_solo.mean_error_m,
                "cep90_m": m_solo.cep90_m,
            }
        )
    tornado.sort(key=lambda item: item["mean_error_m"], reverse=True)

    gt_check = run_groundtruth_math_check(seed=seed)

    metrics = GeorefMetrics(
        seed=seed,
        n_samples=n_samples,
        target_m=target_m,
        metadata_source="SYNTHETIC",
        scenarios=scenario_results,
        noise_sweep=noise_sweep,
        failure_crossing_scale=crossing_scale,
        sensitivity_tornado=tornado,
        groundtruth_math_check=gt_check,
    )

    if output_metrics_path is not None:
        out = Path(output_metrics_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(metrics.model_dump_json(indent=2), encoding="utf-8")

    return metrics, raw_samples
