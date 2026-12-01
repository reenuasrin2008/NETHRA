"""Artifact-backed read-only toolkit with mtime JSON caching and strict per-agent scoping."""

from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Iterable

from dra.geo.routing import load_road_graph


def normalize_id(raw: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", raw.strip().lower()).strip("_")


def normalize_resource(raw: str) -> str:
    norm = normalize_id(raw)
    aliases = {
        "helicopters": "helicopter",
        "chopper": "helicopter",
        "choppers": "helicopter",
        "boats": "boat",
        "rescue_teams": "rescue_team",
        "medical_units": "medical_unit",
        "supply_trucks": "supply_truck",
    }
    if norm in aliases:
        return aliases[norm]
    if norm.endswith("s") and not norm.endswith("ss") and len(norm) > 2:
        return norm[:-1]
    return norm


class ScopedToolkit:
    """Least-privilege proxy restricting each specialized agent to only its allowlisted tools."""

    def __init__(self, toolkit: "ArtifactToolkit", allowed: Iterable[str]) -> None:
        self._toolkit = toolkit
        self._allowed = frozenset(allowed)

    def __getattr__(self, name: str) -> Any:
        if name not in self._allowed:
            raise PermissionError(
                f"Agent is not allowed to call '{name}'. Permitted: {sorted(self._allowed)}"
            )
        return getattr(self._toolkit, name)


class ArtifactToolkit:
    """Read-only data access layer over committed /artifacts with mtime-aware caching."""

    def __init__(
        self,
        artifacts_dir: str | Path = "artifacts",
        resources_path: str | Path | None = None,
    ) -> None:
        self.artifacts_dir = Path(artifacts_dir)
        if resources_path is not None:
            self.resources_path = Path(resources_path)
        elif (self.artifacts_dir / "resources.json").exists():
            self.resources_path = self.artifacts_dir / "resources.json"
        else:
            self.resources_path = Path("data/resources.json")
        self._graph_cache: tuple[float, Any] | None = None
        self._json_cache: dict[Path, tuple[float, Any]] = {}

    def _read_json_cached(self, path: Path, default: Any) -> Any:
        if not path.exists():
            return copy.deepcopy(default)
        mtime = path.stat().st_mtime
        cached = self._json_cache.get(path)
        if cached is not None and cached[0] == mtime:
            return copy.deepcopy(cached[1])
        data = json.loads(path.read_text(encoding="utf-8"))
        self._json_cache[path] = (mtime, data)
        return copy.deepcopy(data)

    def scoped(self, allowed: Iterable[str]) -> ScopedToolkit:
        return ScopedToolkit(self, allowed)

    def get_detections(self) -> list[dict[str, Any]]:
        data = self._read_json_cached(self.artifacts_dir / "detections.json", [])
        return data if isinstance(data, list) else []

    def get_flood_mask(self) -> dict[str, Any]:
        return self._read_json_cached(
            self.artifacts_dir / "flood_mask.geojson",
            {"type": "FeatureCollection", "features": []},
        )

    def get_flood_stats(self) -> dict[str, Any]:
        return self._read_json_cached(
            self.artifacts_dir / "flood_stats.json",
            {
                "iou": 0.0,
                "precision": 0.0,
                "recall": 0.0,
                "f1": 0.0,
                "sar_area_km2": 0.0,
                "ndwi_area_km2": 0.0,
                "flooded_area_km2": 0.0,
                "flood_fraction": 0.0,
            },
        )

    def get_building_damage(self) -> list[dict[str, Any]]:
        zones = self.get_zones()
        return [
            {
                "zone_id": z["zone_id"],
                "name": z["name"],
                "damaged_buildings": int(z.get("damaged_buildings", 0)),
                "damage_severity": float(z.get("damage_severity", 0.0)),
            }
            for z in zones
        ]

    def get_road_network(self) -> Any:
        graph_path = self.artifacts_dir / "road_graph.json"
        if graph_path.exists():
            mtime = graph_path.stat().st_mtime
            if self._graph_cache is not None and self._graph_cache[0] == mtime:
                return self._graph_cache[1].copy()
            graph = load_road_graph(graph_path)
            self._graph_cache = (mtime, graph)
            return graph.copy()
        from dra.geo.routing import _SimpleGraph

        return _SimpleGraph()

    def get_accessibility(self, zone_id: str | None = None) -> dict[str, Any]:
        zones = self.get_zones()
        mapping = {
            z["zone_id"]: {
                "zone_id": z["zone_id"],
                "name": z["name"],
                "accessibility": float(z.get("accessibility", 0.0)),
                "nearest_facility_m": float(z.get("nearest_facility_m", 0.0)),
                "node_id": z.get("node_id"),
            }
            for z in zones
        }
        if zone_id is None:
            return mapping
        z = self.resolve_zone(zone_id)
        if z is None:
            return {}
        return mapping.get(z["zone_id"], {})

    def get_resources(self) -> dict[str, Any]:
        raw = self._read_json_cached(
            self.resources_path,
            {"metadata_source": "SYNTHETIC", "depots": [], "totals": {}},
        )
        totals: dict[str, int] = {}
        if isinstance(raw.get("totals"), dict) and raw["totals"]:
            totals = {str(k): int(v) for k, v in raw["totals"].items()}
        else:
            for d in raw.get("depots", []):
                for k, v in d.get("resources", {}).items():
                    totals[k] = totals.get(k, 0) + int(v)
        return {
            "metadata_source": raw.get("metadata_source", "SYNTHETIC"),
            "depots": raw.get("depots", []),
            "totals": totals,
        }

    def get_zones(self) -> list[dict[str, Any]]:
        data = self._read_json_cached(self.artifacts_dir / "zones.json", [])
        return data if isinstance(data, list) else []

    def resolve_zone(self, query: str) -> dict[str, Any] | None:
        zones = self.get_zones()
        q_norm = normalize_id(query)
        q_nums = re.findall(r"\d+", query)
        for z in zones:
            if q_norm in (normalize_id(z["zone_id"]), normalize_id(z["name"])):
                return copy.deepcopy(z)
        if q_nums:
            num = q_nums[-1]
            for z in zones:
                if num in re.findall(r"\d+", f"{z['zone_id']} {z['name']}"):
                    return copy.deepcopy(z)
        return None

    def get_run_id(self) -> str:
        manifest = self._read_json_cached(self.artifacts_dir / "run_manifest.json", {})
        return str(manifest.get("run_id") or "dra-local-run")

    def get_artifacts_hash(self) -> str:
        h = hashlib.sha256()
        for fname in ("zones.json", "plan.json", "flood_stats.json", "metrics.json", "road_graph.json"):
            p = self.artifacts_dir / fname
            if p.exists():
                h.update(fname.encode("utf-8"))
                h.update(p.read_bytes())
        return h.hexdigest()[:16]
