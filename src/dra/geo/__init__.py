"""Stage 5: Road network blocking, GDAL-free routing, and sector/zone aggregation."""

from dra.geo.roads import build_and_export_road_network, load_fallback_features
from dra.geo.routing import find_nearest_node, find_safest_route, load_road_graph, validate_route_edges
from dra.geo.zones import build_zones_and_facilities

__all__ = [
    "build_and_export_road_network",
    "build_zones_and_facilities",
    "find_nearest_node",
    "find_safest_route",
    "load_fallback_features",
    "load_road_graph",
    "validate_route_edges",
]
