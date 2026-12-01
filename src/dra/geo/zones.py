"""Sector/zone grid generation, exposure aggregation, facility proximity, and accessibility scoring."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from shapely.geometry import Point, box, mapping, shape
from shapely.ops import unary_union

from dra.common.schemas import DetectionRecord, ResourceInventory, ZoneRecord
from dra.geo.roads import _haversine_m, load_fallback_features
from dra.geo.routing import find_nearest_node, find_safest_route
from dra.satellite.exposure import estimate_zone_exposure


def build_zones_and_facilities(
    *,
    bbox: list[float],
    road_graph: Any,
    flood_geojson: dict[str, Any] | None,
    detections: list[DetectionRecord],
    inventory: ResourceInventory,
    fallback_geojson_path: str | Path = "data/fallback/osm_fallback.geojson",
    worldpop_path: str | Path | None = None,
    artifacts_dir: str | Path = "artifacts",
) -> list[ZoneRecord]:
    """Generate 6 named sectors (Sector 1..Sector 6) with exposure, damage, and accessibility."""
    out = Path(artifacts_dir)
    out.mkdir(parents=True, exist_ok=True)

    bundled = load_fallback_features(fallback_geojson_path)
    facilities = bundled["facilities"]
    building_geoms = [shape(f["geometry"]) for f in bundled["buildings"]]

    flood_polys = [shape(f["geometry"]) for f in (flood_geojson or {}).get("features", []) if f.get("geometry")]
    flood_union = unary_union(flood_polys) if flood_polys else None

    min_lon, min_lat, max_lon, max_lat = bbox
    cols, rows = 3, 2
    dlon = (max_lon - min_lon) / cols
    dlat = (max_lat - min_lat) / rows

    depot_nodes = [
        (d.depot_id, find_nearest_node(road_graph, d.lon, d.lat))
        for d in inventory.depots
    ]

    zones: list[ZoneRecord] = []
    zone_features: list[dict[str, Any]] = []
    sector_idx = 0

    for r in range(rows):
        for c in range(cols):
            sector_idx += 1
            z_id = f"sector_{sector_idx}"
            z_name = f"Sector {sector_idx}"
            poly = box(
                min_lon + c * dlon,
                min_lat + r * dlat,
                min_lon + (c + 1) * dlon,
                min_lat + (r + 1) * dlat,
            )
            centroid = poly.centroid

            # Flood fraction
            flood_frac = 0.0
            if flood_union is not None and not flood_union.is_empty and poly.area > 0:
                flood_frac = min(1.0, max(0.0, float(poly.intersection(flood_union).area / poly.area)))

            # Detections inside zone
            z_dets = []
            for det in detections:
                if det.lat is not None and det.lon is not None and poly.contains(Point(det.lon, det.lat)):
                    det.zone_id = z_id
                    z_dets.append(det)

            p_cnt = sum(1 for d in z_dets if d.class_name == "person")
            v_cnt = sum(1 for d in z_dets if d.class_name == "vehicle")
            b_cnt = sum(1 for d in z_dets if d.class_name == "building")

            exposed_pop, damaged_bldg, pop_source = estimate_zone_exposure(
                poly, flood_union, building_geoms, worldpop_path=worldpop_path
            )
            # Include detected persons if higher than building proxy
            if p_cnt > exposed_pop:
                exposed_pop = p_cnt

            buildings_in_zone = max(1, sum(1 for b in building_geoms if poly.intersects(b)))
            damage_severity = round(min(1.0, damaged_bldg / float(buildings_in_zone)), 4)

            # Nearest facility
            nearest_fac_m = 5000.0
            for fac in facilities:
                flon, flat = fac["geometry"]["coordinates"][:2]
                d_m = _haversine_m(centroid.x, centroid.y, flon, flat)
                if d_m < nearest_fac_m:
                    nearest_fac_m = d_m

            # Accessibility via safest unblocked route from nearest depot
            target_node = find_nearest_node(road_graph, centroid.x, centroid.y)
            best_route_len = None
            penalized_flag = False
            if target_node is not None:
                for did, dnode in depot_nodes:
                    if dnode is None:
                        continue
                    rt = find_safest_route(road_graph, dnode, target_node, depot_id=did, zone_id=z_id)
                    if rt is not None and (best_route_len is None or rt.length_m < best_route_len):
                        best_route_len = rt.length_m
                        penalized_flag = rt.flood_penalized

            if best_route_len is None:
                accessibility = 0.05
            else:
                dist_factor = max(0.15, 1.0 - (best_route_len / 15000.0))
                accessibility = round(dist_factor * (0.75 if penalized_flag else 1.0), 4)

            coords_ring = [[round(float(x), 6), round(float(y), 6)] for x, y in poly.exterior.coords]
            rec = ZoneRecord(
                zone_id=z_id,
                name=z_name,
                centroid_lat=round(float(centroid.y), 6),
                centroid_lon=round(float(centroid.x), 6),
                polygon=coords_ring,
                detections_count=len(z_dets),
                person_count=p_cnt,
                vehicle_count=v_cnt,
                building_count=b_cnt,
                flood_fraction=round(flood_frac, 4),
                exposed_population=exposed_pop,
                population_source=pop_source,
                damaged_buildings=damaged_bldg,
                damage_severity=damage_severity,
                accessibility=accessibility,
                nearest_facility_m=round(nearest_fac_m, 1),
                node_id=target_node,
            )
            zones.append(rec)
            zone_features.append(
                {
                    "type": "Feature",
                    "geometry": mapping(poly),
                    "properties": rec.model_dump(exclude={"polygon"}),
                }
            )

    (out / "zones.json").write_text(json.dumps([z.model_dump() for z in zones], indent=2), encoding="utf-8")
    (out / "zones.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": zone_features}, indent=2),
        encoding="utf-8",
    )

    # Export facilities + depots GeoJSON
    fac_features = list(facilities)
    for d in inventory.depots:
        fac_features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [d.lon, d.lat]},
                "properties": {
                    "facility_id": d.depot_id,
                    "name": d.name,
                    "kind": "depot",
                    "status": "ACTIVE",
                    "metadata_source": inventory.metadata_source,
                },
            }
        )
    (out / "facilities.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": fac_features}, indent=2),
        encoding="utf-8",
    )
    return zones
