#!/usr/bin/env python3
"""Fetch real Sentinel-1/2 imagery via Microsoft Planetary Computer and OSM via OSMnx."""

from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dra.common.config import DemoConfig, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("dra.fetch_data")


def _clip_remote_asset(href: str, bbox: list[float], out_path: Path) -> dict[str, Any]:
    import rasterio
    from rasterio.warp import transform_bounds
    from rasterio.windows import Window, from_bounds

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(href) as src:
        sb = transform_bounds("EPSG:4326", src.crs, *bbox)
        win = from_bounds(*sb, transform=src.transform).intersection(Window(0, 0, src.width, src.height))
        data = src.read(1, window=win)
        profile = src.profile.copy()
        profile.update(
            driver="GTiff",
            height=int(data.shape[0]),
            width=int(data.shape[1]),
            count=1,
            transform=src.window_transform(win),
            compress="deflate",
        )
        with rasterio.open(out_path, "w", **profile) as dst:
            dst.write(data, 1)
    return {"path": str(out_path), "shape": [int(data.shape[0]), int(data.shape[1])]}


def fetch_sentinel(cfg: DemoConfig) -> dict[str, Any]:
    try:
        import planetary_computer
        from pystac_client import Client
    except ImportError as exc:
        return {"status": "missing_dependencies", "error": str(exc)}

    out_dir = Path(cfg.data_paths.cache_dir) / "sentinel"
    out_dir.mkdir(parents=True, exist_ok=True)
    catalog = Client.open(cfg.satellite.stac_api_url, modifier=planetary_computer.sign_inplace)
    windows = {
        "before": f"{cfg.satellite.before_start}/{cfg.satellite.before_end}",
        "after": f"{cfg.satellite.after_start}/{cfg.satellite.after_end}",
    }
    report: dict[str, Any] = {"status": "ok", "scenes": {}, "errors": []}

    for label, dr in windows.items():
        try:
            items = list(catalog.search(collections=[cfg.satellite.sentinel1_collection], bbox=cfg.aoi.bbox, datetime=dr, max_items=3).items())
            if items and ("vv" in items[0].assets or "VV" in items[0].assets):
                asset = items[0].assets.get("vv") or items[0].assets.get("VV")
                report["scenes"][f"s1_{label}"] = _clip_remote_asset(asset.href, cfg.aoi.bbox, out_dir / f"s1_{label}_vv.tif")
        except Exception as exc:
            report["errors"].append(f"s1_{label}: {exc}")

        try:
            items = sorted(
                list(catalog.search(collections=[cfg.satellite.sentinel2_collection], bbox=cfg.aoi.bbox, datetime=dr, query={"eo:cloud_cover": {"lt": cfg.satellite.max_cloud_cover}}, max_items=5).items()),
                key=lambda x: x.properties.get("eo:cloud_cover", 100.0),
            )
            if items:
                for bkey, suffix in (("B03", "b03"), ("B08", "b08")):
                    if bkey in items[0].assets:
                        report["scenes"][f"s2_{label}_{suffix}"] = _clip_remote_asset(
                            items[0].assets[bkey].href, cfg.aoi.bbox, out_dir / f"s2_{label}_{suffix}.tif"
                        )
        except Exception as exc:
            report["errors"].append(f"s2_{label}: {exc}")

    return report


def fetch_osm(cfg: DemoConfig) -> dict[str, Any]:
    try:
        import osmnx as ox
    except ImportError as exc:
        return {"status": "missing_dependencies", "error": str(exc)}

    west, south, east, north = cfg.aoi.bbox
    graph_path = Path(cfg.data_paths.osm_graph_path)
    graph_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        g = ox.graph_from_bbox(bbox=(north, south, east, west), network_type="drive", simplify=True)
        ox.save_graphml(g, filepath=graph_path)
        return {"status": "ok", "nodes": g.number_of_nodes(), "edges": g.number_of_edges()}
    except Exception as exc:
        return {"status": "fallback_required", "error": str(exc), "fallback": cfg.data_paths.fallback_osm_path}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch real Sentinel-1/2 and OSM data.")
    parser.add_argument("--config", default="configs/demo.yaml")
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    manifest = {
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
        "sentinel": fetch_sentinel(cfg),
        "osm": fetch_osm(cfg),
        "drone_video_exists": Path(cfg.perception.drone_video_path).exists(),
    }
    out = Path(cfg.data_paths.cache_dir) / "fetch_manifest.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    logger.info("Fetch manifest written to %s", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
