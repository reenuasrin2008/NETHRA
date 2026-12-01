"""Pure-runtime road routing (GDAL-free) using NetworkX with pure-Python Dijkstra fallback."""

from __future__ import annotations

import heapq
import json
import math
from pathlib import Path
from typing import Any

from dra.common.schemas import RouteRecord

try:
    import networkx as nx

    HAS_NETWORKX = True
except ImportError:
    nx = None
    HAS_NETWORKX = False


class _SimpleGraph:
    """Minimal NetworkX-compatible undirected graph fallback when networkx is unavailable."""

    def __init__(self) -> None:
        self._nodes: dict[str, dict[str, Any]] = {}
        self._adj: dict[str, dict[str, dict[str, Any]]] = {}

    def add_node(self, node_id: str, **attrs: Any) -> None:
        self._nodes[node_id] = dict(attrs)
        self._adj.setdefault(node_id, {})

    def add_edge(self, u: str, v: str, **attrs: Any) -> None:
        self._adj.setdefault(u, {})[v] = dict(attrs)
        self._adj.setdefault(v, {})[u] = dict(attrs)

    @property
    def nodes(self) -> dict[str, dict[str, Any]]:
        return self._nodes

    def edges(self, data: bool = False) -> list[Any]:
        seen: set[tuple[str, str]] = set()
        out: list[Any] = []
        for u, nbrs in self._adj.items():
            for v, attrs in nbrs.items():
                key = (u, v) if u <= v else (v, u)
                if key in seen:
                    continue
                seen.add(key)
                out.append((u, v, attrs) if data else (u, v))
        return out

    def neighbors(self, u: str) -> list[str]:
        return list(self._adj.get(u, {}).keys())

    def get_edge_data(self, u: str, v: str) -> dict[str, Any] | None:
        return self._adj.get(u, {}).get(v)

    def copy(self) -> "_SimpleGraph":
        g = _SimpleGraph()
        for nid, attrs in self._nodes.items():
            g.add_node(nid, **attrs)
        for u, v, attrs in self.edges(data=True):
            g.add_edge(u, v, **attrs)
        return g


def load_road_graph(path: str | Path) -> Any:
    """Load GDAL-free road_graph.json into a NetworkX Graph (or fallback graph)."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    g = nx.Graph() if HAS_NETWORKX else _SimpleGraph()
    for node in raw.get("nodes", []):
        g.add_node(str(node["id"]), lon=float(node["lon"]), lat=float(node["lat"]))
    for edge in raw.get("edges", []):
        g.add_edge(
            str(edge["u"]),
            str(edge["v"]),
            edge_id=str(edge["edge_id"]),
            name=str(edge.get("name", "")),
            length_m=float(edge["length_m"]),
            blocked=bool(edge.get("blocked", False)),
            flood_penalized=bool(edge.get("flood_penalized", False)),
            coordinates=list(edge.get("coordinates", [])),
        )
    return g


def _haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def find_nearest_node(graph: Any, lon: float, lat: float) -> str | None:
    best_id: str | None = None
    best_dist = float("inf")
    items = graph.nodes(data=True) if HAS_NETWORKX else graph.nodes.items()
    for nid, attrs in items:
        d = _haversine_m(lon, lat, float(attrs["lon"]), float(attrs["lat"]))
        if d < best_dist:
            best_dist = d
            best_id = str(nid)
    return best_id


def _shortest_path_dijkstra(graph: Any, source: str, target: str, flood_penalty: float) -> list[str] | None:
    pq: list[tuple[float, str]] = [(0.0, source)]
    dist: dict[str, float] = {source: 0.0}
    prev: dict[str, str] = {}
    while pq:
        d, u = heapq.heappop(pq)
        if u == target:
            path = [u]
            while u in prev:
                u = prev[u]
                path.append(u)
            return list(reversed(path))
        if d > dist.get(u, float("inf")):
            continue
        for v in graph.neighbors(u):
            edata = graph.get_edge_data(u, v) or {}
            if edata.get("blocked", False):
                continue
            w = float(edata.get("length_m", 1.0)) * (flood_penalty if edata.get("flood_penalized", False) else 1.0)
            nd = d + w
            if nd < dist.get(v, float("inf")):
                dist[v] = nd
                prev[v] = u
                heapq.heappush(pq, (nd, v))
    return None


def find_safest_route(
    graph: Any,
    depot_node: str,
    target_node: str,
    *,
    depot_id: str = "",
    zone_id: str = "",
    route_id: str = "",
    speed_kmh: float = 30.0,
    flood_penalty: float = 2.5,
) -> RouteRecord | None:
    """Compute shortest path excluding all blocked edges and penalizing partially flooded edges."""
    if HAS_NETWORKX:
        safe = nx.Graph()
        for nid, attrs in graph.nodes(data=True):
            safe.add_node(nid, **attrs)
        for u, v, attrs in graph.edges(data=True):
            if attrs.get("blocked", False):
                continue
            cost = float(attrs.get("length_m", 1.0)) * (flood_penalty if attrs.get("flood_penalized", False) else 1.0)
            safe.add_edge(u, v, **attrs, weight=cost)
        if depot_node not in safe or target_node not in safe:
            return None
        try:
            node_path = nx.shortest_path(safe, source=depot_node, target=target_node, weight="weight")
        except nx.NetworkXNoPath:
            return None
    else:
        node_path = _shortest_path_dijkstra(graph, depot_node, target_node, flood_penalty)
        if node_path is None:
            return None

    if len(node_path) == 1:
        u_node = graph.nodes[node_path[0]]
        pt = [float(u_node["lon"]), float(u_node["lat"])]
        return RouteRecord(
            route_id=route_id or f"route_{depot_id}_{zone_id}",
            depot_id=depot_id,
            zone_id=zone_id,
            edge_ids=["LOCAL_DEPOT"],
            coordinates=[pt, pt],
            length_m=0.0,
            eta_min=0.5,
            flood_penalized=False,
            has_blocked_edge=False,
        )

    edge_ids: list[str] = []
    coords: list[list[float]] = []
    total_len_m = 0.0
    any_penalized = False
    for i in range(len(node_path) - 1):
        u, v = node_path[i], node_path[i + 1]
        edata = graph.get_edge_data(u, v) or {}
        edge_ids.append(str(edata.get("edge_id", f"{u}_{v}")))
        total_len_m += float(edata.get("length_m", 0.0))
        if edata.get("flood_penalized", False):
            any_penalized = True
        u_node = graph.nodes[u]
        v_node = graph.nodes[v]
        if not coords:
            coords.append([float(u_node["lon"]), float(u_node["lat"])])
        coords.append([float(v_node["lon"]), float(v_node["lat"])])

    effective_speed = speed_kmh * (0.65 if any_penalized else 1.0)
    eta_min = (total_len_m / 1000.0) / max(effective_speed, 1.0) * 60.0

    return RouteRecord(
        route_id=route_id or f"route_{depot_id}_{zone_id}",
        depot_id=depot_id,
        zone_id=zone_id,
        edge_ids=edge_ids,
        coordinates=coords,
        length_m=round(total_len_m, 2),
        eta_min=round(eta_min, 2),
        flood_penalized=any_penalized,
        has_blocked_edge=False,
    )


def validate_route_edges(graph: Any, edge_ids: list[str]) -> tuple[bool, list[str]]:
    """Verify every edge_id exists in graph and NONE are marked blocked."""
    edge_lookup: dict[str, dict[str, Any]] = {}
    for _, _, attrs in graph.edges(data=True):
        edge_lookup[str(attrs.get("edge_id", ""))] = attrs

    if not edge_ids:
        return False, ["empty_route"]

    invalid: list[str] = []
    for eid in edge_ids:
        if eid == "LOCAL_DEPOT":
            continue
        attrs = edge_lookup.get(eid)
        if attrs is None:
            invalid.append(f"missing:{eid}")
        elif attrs.get("blocked", False):
            invalid.append(f"blocked:{eid}")
    return len(invalid) == 0, invalid
