# Data Acquisition & Provenance Guide

| Asset | Path | Source Type | Notes |
| --- | --- | --- | --- |
| Drone video clip | `data/raw/drone.mp4` | **REAL** | Place a 30–90 s VisDrone or RescueNet MP4 clip here |
| Sentinel-1 GRD VV & Sentinel-2 L2A | `data/cache/sentinel/*.tif` | **REAL** | Fetched via `make fetch-data` (Planetary Computer) or Copernicus Browser |
| OSM roads & facilities | `data/cache/osm_roads.graphml` | **REAL** | Cached via OSMnx; offline fallback in `data/fallback/osm_fallback.geojson` |
| Population raster | `data/raw/worldpop_ind.tif` | **REAL** | Optional WorldPop India 100 m GeoTIFF; falls back to `OSM_BUILDING_PROXY` |
| UAV flight metadata | `artifacts/flight_metadata.json` | **SYNTHETIC** | Seeded (42) lawn-mower trajectory anchored on Guwahati AOI |
| Resource inventory | `data/resources.json` | **SYNTHETIC** | 2 Guwahati depots (`helicopter: 0` for Verifier refusal test) |

## Manual Copernicus Browser Fallback (Sentinel-1 / Sentinel-2)
1. Open Copernicus Data Space Browser and set AOI bbox `[91.68, 26.10, 91.79, 26.19]` (Guwahati, Assam).
2. Export Sentinel-1 IW GRD VV before (`2022-05-01`..`2022-05-20`) -> `data/cache/sentinel/s1_before_vv.tif` and after (`2022-06-15`..`2022-06-30`) -> `data/cache/sentinel/s1_after_vv.tif`.
3. Export Sentinel-2 L2A B03 (Green) and B08 (NIR) after-flood (<25% cloud) -> `data/cache/sentinel/s2_after_b03.tif` and `data/cache/sentinel/s2_after_b08.tif`.
