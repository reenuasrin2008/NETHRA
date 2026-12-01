"""Stage 4: Multi-temporal satellite flood mapping (SAR, NDWI, Agreement, Exposure)."""

from dra.satellite.agreement import (
    compute_agreement_metrics,
    merge_flood_masks,
    run_offline_flood_mapping,
    save_flood_artifacts,
)
from dra.satellite.exposure import (
    DEFAULT_PEOPLE_PER_BUILDING,
    compute_building_proxy_exposure,
    estimate_zone_exposure,
)
from dra.satellite.ndwi import compute_ndwi, detect_ndwi_flood, run_ndwi_flood_detection
from dra.satellite.sar import (
    detect_sar_flood,
    lee_speckle_filter,
    linear_to_db,
    mask_to_geojson,
    median_speckle_filter,
    morphological_cleanup,
    otsu_threshold,
    run_sar_flood_detection,
    write_geotiff_mask,
)

__all__ = [
    "DEFAULT_PEOPLE_PER_BUILDING",
    "compute_agreement_metrics",
    "compute_building_proxy_exposure",
    "compute_ndwi",
    "detect_ndwi_flood",
    "detect_sar_flood",
    "estimate_zone_exposure",
    "lee_speckle_filter",
    "linear_to_db",
    "mask_to_geojson",
    "median_speckle_filter",
    "merge_flood_masks",
    "morphological_cleanup",
    "otsu_threshold",
    "run_ndwi_flood_detection",
    "run_offline_flood_mapping",
    "run_sar_flood_detection",
    "save_flood_artifacts",
    "write_geotiff_mask",
]
