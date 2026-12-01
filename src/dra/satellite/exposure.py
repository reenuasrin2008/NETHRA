"""Population exposure overlay using WorldPop raster or documented OSM building-count proxy."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from shapely.geometry import shape

from dra.satellite.sar import HAS_RASTERIO

if HAS_RASTERIO:
    import rasterio
    from rasterio.mask import mask as rasterio_mask
else:
    rasterio = None
    rasterio_mask = None

DEFAULT_PEOPLE_PER_BUILDING = 4.5


def compute_building_proxy_exposure(
    buildings_in_flood: int,
    people_per_building: float = DEFAULT_PEOPLE_PER_BUILDING,
) -> tuple[int, str]:
    """Documented fallback proxy when WorldPop raster is not installed."""
    return int(round(max(0, buildings_in_flood) * people_per_building)), "OSM_BUILDING_PROXY"


def estimate_zone_exposure(
    zone_polygon: Any,
    flood_union: Any,
    building_geoms: list[Any],
    worldpop_path: str | Path | None = None,
) -> tuple[int, int, str]:
    """Estimate (exposed_population, damaged_buildings, population_source) for a zone."""
    buildings_in_zone = [b for b in building_geoms if zone_polygon.intersects(b)]
    flooded_buildings = [
        b for b in buildings_in_zone if flood_union is not None and not flood_union.is_empty and flood_union.intersects(b)
    ]
    damaged_count = len(flooded_buildings)

    if worldpop_path and Path(worldpop_path).exists() and HAS_RASTERIO:
        try:
            clipped_geom = zone_polygon.intersection(flood_union) if (flood_union is not None and not flood_union.is_empty) else None
            if clipped_geom is not None and not clipped_geom.is_empty:
                with rasterio.open(worldpop_path) as src:
                    out_image, _ = rasterio_mask(src, [clipped_geom.__geo_interface__], crop=True, filled=True)
                    data = out_image[0]
                    valid = data[data > 0]
                    pop = int(round(float(valid.sum()))) if valid.size > 0 else 0
                    return pop, damaged_count, "WORLDPOP_RASTER"
        except Exception:
            pass

    pop, source = compute_building_proxy_exposure(damaged_count)
    return pop, damaged_count, source
