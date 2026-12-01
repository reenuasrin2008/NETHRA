"""Sentinel-2 L2A NDWI flood detection."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from dra.satellite.sar import (
    HAS_RASTERIO,
    mask_to_geojson,
    morphological_cleanup,
    write_geotiff_mask,
)

if HAS_RASTERIO:
    import rasterio
else:
    rasterio = None


def compute_ndwi(green: np.ndarray, nir: np.ndarray, eps: float = 1e-6) -> np.ndarray:
    g = np.asarray(green, dtype=np.float32)
    n = np.asarray(nir, dtype=np.float32)
    if g.shape != n.shape:
        raise ValueError(f"Shape mismatch: {g.shape} vs {n.shape}")
    return np.clip((g - n) / (g + n + eps), -1.0, 1.0).astype(np.float32)


def detect_ndwi_flood(
    green: np.ndarray,
    nir: np.ndarray,
    *,
    threshold: float = 0.15,
    opening_iterations: int = 1,
    closing_iterations: int = 1,
) -> tuple[np.ndarray, np.ndarray]:
    ndwi = compute_ndwi(green, nir)
    mask = morphological_cleanup(ndwi > float(threshold), opening_iterations, closing_iterations)
    return mask, ndwi


def run_ndwi_flood_detection(
    green_path: str | Path,
    nir_path: str | Path,
    *,
    threshold: float = 0.15,
    output_tif: str | Path | None = None,
    output_geojson: str | Path | None = None,
) -> dict[str, Any]:
    if not HAS_RASTERIO:
        raise RuntimeError("rasterio is required to read Sentinel-2 GeoTIFF files.")
    with rasterio.open(green_path) as sg:
        green = sg.read(1).astype(np.float32)
        transform, crs = sg.transform, str(sg.crs or "EPSG:4326")
        bounds = (float(sg.bounds.left), float(sg.bounds.bottom), float(sg.bounds.right), float(sg.bounds.top))
    with rasterio.open(nir_path) as sn:
        nir = sn.read(1).astype(np.float32)

    mask, ndwi = detect_ndwi_flood(green, nir, threshold=threshold)
    if output_tif:
        write_geotiff_mask(mask, output_tif, transform=transform, crs=crs, bounds=bounds)
    geojson = mask_to_geojson(mask, bounds=bounds, transform=transform, properties={"source": "sentinel2_ndwi"})
    if output_geojson:
        Path(output_geojson).parent.mkdir(parents=True, exist_ok=True)
        Path(output_geojson).write_text(json.dumps(geojson, indent=2), encoding="utf-8")
    return {"mask": mask, "ndwi": ndwi, "bounds": bounds, "transform": transform, "crs": crs, "geojson": geojson}
