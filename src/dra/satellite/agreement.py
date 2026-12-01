"""SAR vs NDWI cross-sensor agreement metrics and flood artifact writer."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from dra.common.schemas import FloodStats
from dra.satellite.ndwi import run_ndwi_flood_detection
from dra.satellite.sar import DEFAULT_AOI_BOUNDS, mask_to_geojson, run_sar_flood_detection, write_geotiff_mask


def merge_flood_masks(sar_mask: np.ndarray, ndwi_mask: np.ndarray, mode: str = "union") -> np.ndarray:
    s = np.asarray(sar_mask, dtype=bool)
    n = np.asarray(ndwi_mask, dtype=bool)
    if s.shape != n.shape:
        raise ValueError(f"Mask shape mismatch: {s.shape} vs {n.shape}")
    if mode == "union":
        return np.logical_or(s, n)
    if mode == "intersection":
        return np.logical_and(s, n)
    raise ValueError(f"Unsupported merge mode: {mode}")


def compute_agreement_metrics(
    sar_mask: np.ndarray,
    ndwi_mask: np.ndarray,
    *,
    pixel_area_m2: float = 100.0,
    merge_mode: str = "union",
) -> FloodStats:
    s = np.asarray(sar_mask, dtype=bool)
    n = np.asarray(ndwi_mask, dtype=bool)
    if s.shape != n.shape:
        raise ValueError(f"Mask shape mismatch: {s.shape} vs {n.shape}")

    tp = int(np.sum(np.logical_and(s, n)))
    fp = int(np.sum(np.logical_and(s, ~n)))
    fn = int(np.sum(np.logical_and(~s, n)))
    union = int(np.sum(np.logical_or(s, n)))
    merged = merge_flood_masks(s, n, mode=merge_mode)

    iou = 1.0 if union == 0 else tp / float(union)
    precision = 1.0 if union == 0 else (tp / float(tp + fp) if (tp + fp) > 0 else 0.0)
    recall = 1.0 if union == 0 else (tp / float(tp + fn) if (tp + fn) > 0 else 0.0)
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    m2_to_km2 = 1e-6
    flood_frac = float(np.mean(merged)) if merged.size > 0 else 0.0

    return FloodStats(
        iou=round(iou, 6),
        precision=round(precision, 6),
        recall=round(recall, 6),
        f1=round(f1, 6),
        sar_area_km2=round(int(np.sum(s)) * pixel_area_m2 * m2_to_km2, 6),
        ndwi_area_km2=round(int(np.sum(n)) * pixel_area_m2 * m2_to_km2, 6),
        flooded_area_km2=round(int(np.sum(merged)) * pixel_area_m2 * m2_to_km2, 6),
        flood_fraction=round(flood_frac, 6),
        source="REAL_SENTINEL",
    )


def save_flood_artifacts(
    sar_mask: np.ndarray,
    ndwi_mask: np.ndarray,
    *,
    artifacts_dir: str | Path = "artifacts",
    bounds: tuple[float, float, float, float] = DEFAULT_AOI_BOUNDS,
    transform: Any | None = None,
    crs: str = "EPSG:4326",
    pixel_area_m2: float = 100.0,
) -> tuple[FloodStats, dict[str, Any]]:
    out = Path(artifacts_dir)
    out.mkdir(parents=True, exist_ok=True)
    stats = compute_agreement_metrics(sar_mask, ndwi_mask, pixel_area_m2=pixel_area_m2)
    merged = merge_flood_masks(sar_mask, ndwi_mask, mode="union")
    write_geotiff_mask(merged, out / "flood_mask.tif", transform=transform, crs=crs, bounds=bounds)
    geojson = mask_to_geojson(merged, bounds=bounds, transform=transform, properties={"source": "SAR_NDWI_UNION"})
    (out / "flood_mask.geojson").write_text(json.dumps(geojson, indent=2), encoding="utf-8")
    (out / "flood_stats.json").write_text(stats.model_dump_json(indent=2), encoding="utf-8")
    return stats, geojson


def run_offline_flood_mapping(
    sentinel_dir: str | Path = "data/cache/sentinel",
    artifacts_dir: str | Path = "artifacts",
    sar_threshold_db: float = -2.5,
    ndwi_threshold: float = 0.15,
) -> tuple[FloodStats, dict[str, Any]]:
    sdir = Path(sentinel_dir)
    req = [sdir / "s1_before_vv.tif", sdir / "s1_after_vv.tif", sdir / "s2_after_b03.tif", sdir / "s2_after_b08.tif"]
    missing = [str(p) for p in req if not p.exists()]
    if missing:
        raise FileNotFoundError(
            f"Missing Sentinel GeoTIFFs: {missing}. Run `make fetch-data` or download manually per data/README.md."
        )
    sar_res = run_sar_flood_detection(req[0], req[1], threshold_db=sar_threshold_db)
    ndwi_res = run_ndwi_flood_detection(req[2], req[3], threshold=ndwi_threshold)
    sar_mask = sar_res["mask"]
    ndwi_mask = ndwi_res["mask"]
    if sar_mask.shape != ndwi_mask.shape:
        # Resize NDWI mask to SAR grid shape using nearest-neighbor indexing
        r_idx = np.linspace(0, ndwi_mask.shape[0] - 1, sar_mask.shape[0]).astype(int)
        c_idx = np.linspace(0, ndwi_mask.shape[1] - 1, sar_mask.shape[1]).astype(int)
        ndwi_mask = ndwi_mask[np.ix_(r_idx, c_idx)]
    return save_flood_artifacts(
        sar_mask,
        ndwi_mask,
        artifacts_dir=artifacts_dir,
        bounds=sar_res["bounds"],
        transform=sar_res["transform"],
        crs=sar_res["crs"],
    )
