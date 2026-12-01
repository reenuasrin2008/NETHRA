"""Sentinel-1 GRD VV before/after SAR flood detection."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
from scipy import ndimage
from shapely.geometry import box, mapping
from shapely.ops import unary_union

try:
    import rasterio
    from rasterio.features import shapes as rasterio_shapes
    from rasterio.transform import from_bounds

    HAS_RASTERIO = True
except ImportError:
    rasterio = None
    rasterio_shapes = None
    from_bounds = None
    HAS_RASTERIO = False

logger = logging.getLogger(__name__)
DEFAULT_AOI_BOUNDS: tuple[float, float, float, float] = (91.68, 26.10, 91.79, 26.19)


def median_speckle_filter(image: np.ndarray, size: int = 3) -> np.ndarray:
    return ndimage.median_filter(np.asarray(image, dtype=np.float32), size=size).astype(np.float32)


def lee_speckle_filter(image: np.ndarray, size: int = 3) -> np.ndarray:
    arr = np.asarray(image, dtype=np.float64)
    local_mean = ndimage.uniform_filter(arr, size=size, mode="reflect")
    local_sq_mean = ndimage.uniform_filter(arr * arr, size=size, mode="reflect")
    local_var = np.maximum(local_sq_mean - local_mean * local_mean, 0.0)
    overall_var = float(np.var(arr))
    if overall_var <= 1e-12:
        return arr.astype(np.float32)
    weights = local_var / (local_var + overall_var + 1e-12)
    return (local_mean + weights * (arr - local_mean)).astype(np.float32)


def linear_to_db(image: np.ndarray, eps: float = 1e-6) -> np.ndarray:
    return (10.0 * np.log10(np.maximum(np.asarray(image, dtype=np.float64), eps))).astype(np.float32)


def otsu_threshold(values: np.ndarray, nbins: int = 256) -> float:
    finite = np.asarray(values, dtype=np.float64)
    finite = finite[np.isfinite(finite)]
    if finite.size == 0:
        raise ValueError("Empty array for Otsu threshold.")
    vmin, vmax = float(np.min(finite)), float(np.max(finite))
    if np.isclose(vmin, vmax):
        return vmin
    hist, edges = np.histogram(finite, bins=nbins, range=(vmin, vmax))
    hist = hist.astype(np.float64)
    centers = 0.5 * (edges[:-1] + edges[1:])
    w1 = np.cumsum(hist)
    w2 = np.cumsum(hist[::-1])[::-1]
    m1 = np.cumsum(hist * centers) / np.maximum(w1, 1e-12)
    m2 = (np.cumsum((hist * centers)[::-1]) / np.maximum(w2[::-1], 1e-12))[::-1]
    between = w1[:-1] * w2[1:] * (m1[:-1] - m2[1:]) ** 2
    return float(centers[int(np.argmax(between))])


def morphological_cleanup(
    mask: np.ndarray,
    opening_iterations: int = 1,
    closing_iterations: int = 1,
    structure_size: int = 3,
) -> np.ndarray:
    cleaned = np.asarray(mask, dtype=bool).copy()
    struct = np.ones((structure_size, structure_size), dtype=bool)
    if opening_iterations > 0:
        cleaned = ndimage.binary_opening(cleaned, structure=struct, iterations=opening_iterations)
    if closing_iterations > 0:
        cleaned = ndimage.binary_closing(cleaned, structure=struct, iterations=closing_iterations)
    return cleaned.astype(bool)


def detect_sar_flood(
    before_vv: np.ndarray,
    after_vv: np.ndarray,
    *,
    speckle_method: str = "lee",
    speckle_size: int = 3,
    threshold_db: float | None = -2.5,
    use_otsu: bool = False,
    opening_iterations: int = 1,
    closing_iterations: int = 1,
    already_db: bool = False,
) -> tuple[np.ndarray, np.ndarray, float]:
    before_arr = np.asarray(before_vv, dtype=np.float32)
    after_arr = np.asarray(after_vv, dtype=np.float32)
    if before_arr.shape != after_arr.shape:
        raise ValueError(f"Shape mismatch: {before_arr.shape} vs {after_arr.shape}")

    if speckle_method == "lee":
        b_f = lee_speckle_filter(before_arr, size=speckle_size)
        a_f = lee_speckle_filter(after_arr, size=speckle_size)
    elif speckle_method == "median":
        b_f = median_speckle_filter(before_arr, size=speckle_size)
        a_f = median_speckle_filter(after_arr, size=speckle_size)
    else:
        b_f, a_f = before_arr, after_arr

    before_db = b_f if already_db else linear_to_db(b_f)
    after_db = a_f if already_db else linear_to_db(a_f)
    diff_db = (after_db - before_db).astype(np.float32)
    applied_thresh = otsu_threshold(diff_db) if (use_otsu or threshold_db is None) else float(threshold_db)
    mask = morphological_cleanup(diff_db < applied_thresh, opening_iterations, closing_iterations)
    return mask, diff_db, applied_thresh


def write_geotiff_mask(
    mask: np.ndarray,
    output_path: str | Path,
    *,
    transform: Any | None = None,
    crs: str = "EPSG:4326",
    bounds: tuple[float, float, float, float] = DEFAULT_AOI_BOUNDS,
) -> Path | None:
    if not HAS_RASTERIO:
        return None
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    data = np.asarray(mask, dtype=np.uint8)
    h, w = data.shape
    if transform is None:
        transform = from_bounds(*bounds, w, h)
    with rasterio.open(
        out, "w", driver="GTiff", height=h, width=w, count=1, dtype="uint8", crs=crs, transform=transform, nodata=0
    ) as dst:
        dst.write(data, 1)
    return out


def mask_to_geojson(
    mask: np.ndarray,
    *,
    bounds: tuple[float, float, float, float] = DEFAULT_AOI_BOUNDS,
    transform: Any | None = None,
    properties: dict[str, Any] | None = None,
) -> dict[str, Any]:
    binary = np.asarray(mask, dtype=np.uint8)
    base_props = dict(properties or {})
    features: list[dict[str, Any]] = []

    if HAS_RASTERIO and transform is not None:
        for idx, (geom_dict, val) in enumerate(rasterio_shapes(binary, mask=binary > 0, transform=transform), start=1):
            if int(val) == 1:
                features.append(
                    {"type": "Feature", "properties": {**base_props, "polygon_id": f"flood_{idx}"}, "geometry": geom_dict}
                )
    else:
        h, w = binary.shape
        if h > 0 and w > 0 and np.any(binary > 0):
            min_lon, min_lat, max_lon, max_lat = bounds
            dx = (max_lon - min_lon) / float(w)
            dy = (max_lat - min_lat) / float(h)
            labeled, n_feat = ndimage.label(binary > 0)
            for lbl in range(1, n_feat + 1):
                rows, cols = np.where(labeled == lbl)
                boxes = [
                    box(min_lon + c * dx, max_lat - (r + 1) * dy, min_lon + (c + 1) * dx, max_lat - r * dy)
                    for r, c in zip(rows.tolist(), cols.tolist())
                ]
                merged = unary_union(boxes)
                polys = [merged] if merged.geom_type == "Polygon" else list(getattr(merged, "geoms", []))
                for idx, poly in enumerate(polys, start=1):
                    features.append(
                        {
                            "type": "Feature",
                            "properties": {**base_props, "polygon_id": f"flood_{lbl}_{idx}"},
                            "geometry": mapping(poly),
                        }
                    )

    return {"type": "FeatureCollection", "features": features}


def run_sar_flood_detection(
    before_path: str | Path,
    after_path: str | Path,
    *,
    output_tif: str | Path | None = None,
    output_geojson: str | Path | None = None,
    threshold_db: float | None = -2.5,
) -> dict[str, Any]:
    if not HAS_RASTERIO:
        raise RuntimeError("rasterio is required to read Sentinel-1 GeoTIFF files.")
    with rasterio.open(before_path) as sb:
        before_vv = sb.read(1).astype(np.float32)
        transform, crs = sb.transform, str(sb.crs or "EPSG:4326")
        bounds = (float(sb.bounds.left), float(sb.bounds.bottom), float(sb.bounds.right), float(sb.bounds.top))
    with rasterio.open(after_path) as sa:
        after_vv = sa.read(1).astype(np.float32)

    mask, diff_db, applied_thresh = detect_sar_flood(before_vv, after_vv, threshold_db=threshold_db)
    if output_tif:
        write_geotiff_mask(mask, output_tif, transform=transform, crs=crs, bounds=bounds)
    geojson = mask_to_geojson(mask, bounds=bounds, transform=transform, properties={"source": "sentinel1_sar"})
    if output_geojson:
        Path(output_geojson).parent.mkdir(parents=True, exist_ok=True)
        Path(output_geojson).write_text(json.dumps(geojson, indent=2), encoding="utf-8")
    return {"mask": mask, "diff_db": diff_db, "threshold_db": applied_thresh, "bounds": bounds, "transform": transform, "crs": crs, "geojson": geojson}
