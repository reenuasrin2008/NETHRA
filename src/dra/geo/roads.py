"""Road graph ingestion (OSMnx cache or bundled GeoJSON fallback), flood blocking, and GDAL-free export."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from shapely.geometry import LineString, mapping, shape
from shapely.ops import unary_union


def _haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def _line_length_m(coords: list[list[float]]) -> float:
    total = 0.0
    for i in range(len(coords) - 1):
        total += _haversine_m(coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1])
    return total


def _node_key(lon: float, lat: float) -> str:
    return f"n_{lon:.4f}_{lat:.4f}"


def load_fallback_features(fallback_geojson_path: str | Path) -> dict[str, list[dict[str, Any]]]:
    """Load bundled roads, facilities, and buildings from osm_fallback.geojson."""
    raw = json.loads(Path(fallback_geojson_path).read_text(encoding="utf-8"))
    roads, facilities, buildings = [], [], []
    for feat in raw.get("features", []):
        props = feat.get("properties") or {}
        kind = props.get("feature_type", "")
        if kind == "road":
            roads.append(feat)
        elif kind == "facility":
            facilities.append(feat)
        elif kind == "building":
            buildings.append(feat)
    return {"roads": roads, "facilities": facilities, "buildings": buildings}


def build_and_export_road_network(
    flood_geojson: dict[str, Any] | None = None,
    *,
    osm_graph_path: str | Path | None = None,
    fallback_geojson_path: str | Path = "data/fallback/osm_fallback.geojson",
    artifacts_dir: str | Path = "artifacts",
    blocked_overlap_threshold: float = 0.35,
) -> dict[str, Any]:
    """Build road graph, flag blocked/penalized edges against flood polygons, and export GDAL-free JSON + GeoJSON."""
    out = Path(artifacts_dir)
    out.mkdir(parents=True, exist_ok=True)

    flood_polys = []
    if flood_geojson:
        for feat in flood_geojson.get("features", []):
            geom = feat.get("geometry")
            if geom:
                flood_polys.append(shape(geom))
    flood_union = unary_union(flood_polys) if flood_polys else None

    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    road_features_out: list[dict[str, Any]] = []

    used_osm = False
    if osm_graph_path and Path(osm_graph_path).exists():
        try:
            import osmnx as ox

            g = ox.load_graphml(osm_graph_path)
            for nid, data in g.nodes(data=True):
                nodes[str(nid)] = {"id": str(nid), "lon": float(data["x"]), "lat": float(data["y"])}
            for idx, (u, v, data) in enumerate(g.edges(data=True), start=1):
                u_s, v_s = str(u), str(v)
                geom = data.get("geometry")
                if geom is not None:
                    coords = [[float(x), float(y)] for x, y in geom.coords]
                    line = geom
                else:
                    coords = [[nodes[u_s]["lon"], nodes[u_s]["lat"]], [nodes[v_s]["lon"], nodes[v_s]["lat"]]]
                    line = LineString(coords)
                length_m = float(data.get("length") or _line_length_m(coords))
                edge_id = f"e_{idx:05d}"
                blocked, penalized, overlap = _classify_edge(line, flood_union, blocked_overlap_threshold)
                edges.append(
                    {
                        "edge_id": edge_id,
                        "u": u_s,
                        "v": v_s,
                        "name": str(data.get("name", f"Road {idx}")),
                        "length_m": round(length_m, 2),
                        "blocked": blocked,
                        "flood_penalized": penalized,
                        "flood_overlap": round(overlap, 4),
                        "coordinates": coords,
                    }
                )
                road_features_out.append(
                    {
                        "type": "Feature",
                        "geometry": mapping(line),
                        "properties": {
                            "edge_id": edge_id,
                            "name": str(data.get("name", f"Road {idx}")),
                            "length_m": round(length_m, 2),
                            "blocked": blocked,
                            "flood_penalized": penalized,
                            "status": "blocked" if blocked else ("penalized" if penalized else "open"),
                        },
                    }
                )
            used_osm = True
        except Exception:
            used_osm = False

    if not used_osm:
        bundled = load_fallback_features(fallback_geojson_path)
        for idx, feat in enumerate(bundled["roads"], start=1):
            props = feat.get("properties") or {}
            coords = [[float(c[0]), float(c[1])] for c in feat["geometry"]["coordinates"]]
            line = LineString(coords)
            u_id = _node_key(coords[0][0], coords[0][1])
            v_id = _node_key(coords[-1][0], coords[-1][1])
            nodes[u_id] = {"id": u_id, "lon": coords[0][0], "lat": coords[0][1]}
            nodes[v_id] = {"id": v_id, "lon": coords[-1][0], "lat": coords[-1][1]}
            edge_id = str(props.get("edge_id") or f"road_{idx:03d}")
            length_m = round(_line_length_m(coords), 2)
            blocked, penalized, overlap = _classify_edge(line, flood_union, blocked_overlap_threshold)
            edges.append(
                {
                    "edge_id": edge_id,
                    "u": u_id,
                    "v": v_id,
                    "name": str(props.get("name") or f"Assam Corridor {idx}"),
                    "length_m": length_m,
                    "blocked": blocked,
                    "flood_penalized": penalized,
                    "flood_overlap": round(overlap, 4),
                    "coordinates": coords,
                }
            )
            road_features_out.append(
                {
                    "type": "Feature",
                    "geometry": mapping(line),
                    "properties": {
                        "edge_id": edge_id,
                        "name": str(props.get("name") or f"Assam Corridor {idx}"),
                        "length_m": length_m,
                        "blocked": blocked,
                        "flood_penalized": penalized,
                        "status": "blocked" if blocked else ("penalized" if penalized else "open"),
                    },
                }
            )

    graph_payload = {
        "source": "osmnx_cache" if used_osm else "bundled_osm_fallback",
        "nodes": list(nodes.values()),
        "edges": edges,
    }
    (out / "road_graph.json").write_text(json.dumps(graph_payload, indent=2), encoding="utf-8")
    (out / "roads.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": road_features_out}, indent=2),
        encoding="utf-8",
    )
    return graph_payload


def _classify_edge(line: LineString, flood_union: Any, blocked_threshold: float) -> tuple[bool, bool, float]:
    if flood_union is None or flood_union.is_empty or line.length <= 0.0:
        return False, False, 0.0
    if not line.intersects(flood_union):
        return False, False, 0.0
    inter = line.intersection(flood_union)
    overlap = float(inter.length / line.length) if line.length > 0 else 0.0
    if overlap >= blocked_threshold:
        return True, False, overlap
    if overlap > 0.0:
        return False, True, overlap
    return False, False, 0.0
