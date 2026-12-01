"""Seeded synthetic UAV flight metadata generator (explicitly tagged SYNTHETIC)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from dra.common.schemas import FlightMetadataRecord
from dra.georef.transform import ned_to_wgs84


def generate_synthetic_flight_metadata(
    num_frames: int,
    fps: float = 30.0,
    anchor_lat: float = 26.1445,
    anchor_lon: float = 91.7362,
    seed: int = 42,
    alt_min_m: float = 85.0,
    alt_max_m: float = 115.0,
    ground_speed_mps: float = 8.0,
) -> list[FlightMetadataRecord]:
    """Generate a smooth seeded lawn-mower UAV trajectory anchored on the flood AOI.

    All records are explicitly tagged metadata_source='SYNTHETIC'.
    """
    rng = np.random.default_rng(seed)
    records: list[FlightMetadataRecord] = []
    dt = 1.0 / max(fps, 1e-6)

    for idx in range(num_frames):
        t = idx * dt
        # Smooth lawn-mower / serpentine sweep inside the Guwahati floodplain AOI
        leg = int(t // 12.0)
        leg_t = t % 12.0
        direction = 1.0 if leg % 2 == 0 else -1.0
        north_m = (leg * 45.0) - 90.0
        east_m = direction * (leg_t * ground_speed_mps - 48.0)

        lat, lon = ned_to_wgs84(north_m, east_m, anchor_lat, anchor_lon)
        alt_agl = 0.5 * (alt_min_m + alt_max_m) + 0.5 * (alt_max_m - alt_min_m) * math.sin(0.15 * t)
        yaw = (90.0 if direction > 0 else 270.0) + float(rng.normal(0.0, 0.4))
        pitch = float(rng.normal(0.0, 0.35))
        roll = float(rng.normal(0.0, 0.35))
        gimbal_pitch = -75.0 + 10.0 * math.sin(0.1 * t) + float(rng.normal(0.0, 0.15))
        gimbal_pitch = max(-89.5, min(-60.0, gimbal_pitch))

        records.append(
            FlightMetadataRecord(
                frame=idx,
                timestamp=round(t, 6),
                lat=round(lat, 7),
                lon=round(lon, 7),
                alt_agl=round(alt_agl, 3),
                yaw=round(yaw % 360.0, 3),
                pitch=round(pitch, 3),
                roll=round(roll, 3),
                gimbal_yaw=0.0,
                gimbal_pitch=round(gimbal_pitch, 3),
                gimbal_roll=0.0,
                ground_speed_mps=ground_speed_mps,
                metadata_source="SYNTHETIC",
            )
        )
    return records


def save_flight_metadata(records: list[FlightMetadataRecord], path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps([r.model_dump() for r in records], indent=2), encoding="utf-8")
    return out
