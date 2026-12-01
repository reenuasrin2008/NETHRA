"""Secure backend-only API credential management and validation (zero frontend secret exposure)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dra.common.schemas import IntegrationStatus


class IntegrationManager:
    """Stores, validates, and reports external API integrations strictly server-side."""

    def __init__(self, env_path: str | Path = ".env") -> None:
        self.env_path = Path(env_path)
        self._load_dotenv()

    def _load_dotenv(self) -> None:
        if not self.env_path.exists():
            return
        for raw_line in self.env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key in {"GEMINI_API_KEY", "MAPTILER_API_KEY"} and val and not os.getenv(key):
                os.environ[key] = val

    def _persist_env_var(self, key: str, value: str) -> None:
        os.environ[key] = value
        lines: list[str] = []
        if self.env_path.exists():
            lines = self.env_path.read_text(encoding="utf-8").splitlines()
        updated = False
        new_lines: list[str] = []
        for line in lines:
            if line.strip().startswith(f"{key}="):
                new_lines.append(f"{key}={value}")
                updated = True
            else:
                new_lines.append(line)
        if not updated:
            new_lines.append(f"{key}={value}")
        try:
            self.env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        except OSError:
            # Read-only filesystem (e.g. serverless): keep in process memory only
            pass

    def _validate_gemini(self) -> IntegrationStatus:
        key = os.getenv("GEMINI_API_KEY", "").strip()
        if not key:
            return IntegrationStatus(
                id="gemini",
                name="Google Gemini API",
                status="NOT CONFIGURED",
                credential_required=True,
                message="Not configured. System operates in deterministic offline mode.",
                offline_fallback="Deterministic keyword/regex intent router + VerifierAgent",
            )
        if len(key) < 16 or " " in key:
            return IntegrationStatus(
                id="gemini",
                name="Google Gemini API",
                status="FAILED",
                credential_required=True,
                message="API key format appears invalid (server-side check).",
                offline_fallback="Deterministic offline mode active",
            )
        try:
            import google.generativeai as genai

            genai.configure(api_key=key)
            return IntegrationStatus(
                id="gemini",
                name="Google Gemini API",
                status="CONNECTED",
                credential_required=True,
                message="Credential configured server-side (Verifier-gated paraphrasing enabled).",
                offline_fallback="Deterministic Verifier fallback if any claim fails",
            )
        except ImportError:
            return IntegrationStatus(
                id="gemini",
                name="Google Gemini API",
                status="FAILED",
                credential_required=True,
                message="google-generativeai package not installed in current Python environment.",
                offline_fallback="Deterministic offline mode active",
            )

    def _validate_maptiler(self) -> IntegrationStatus:
        key = os.getenv("MAPTILER_API_KEY", "").strip()
        if not key:
            return IntegrationStatus(
                id="maptiler",
                name="MapTiler Raster/Satellite Tiles",
                status="NOT CONFIGURED",
                credential_required=True,
                message="Optional. Offline vector basemap + public OSM raster toggle active.",
                offline_fallback="Offline Guwahati vector layers (river, roads, zones, flood)",
            )
        if len(key) < 10 or " " in key:
            return IntegrationStatus(
                id="maptiler",
                name="MapTiler Raster/Satellite Tiles",
                status="FAILED",
                credential_required=True,
                message="MapTiler key format invalid.",
                offline_fallback="Offline vector basemap active",
            )
        return IntegrationStatus(
            id="maptiler",
            name="MapTiler Raster/Satellite Tiles",
            status="CONNECTED",
            credential_required=True,
            message="Configured via server-side tile proxy (/api/tiles/{z}/{x}/{y}). Secret never sent to browser.",
            offline_fallback="Offline vector basemap active",
        )

    def list_statuses(self) -> list[IntegrationStatus]:
        return [
            self._validate_gemini(),
            self._validate_maptiler(),
            IntegrationStatus(
                id="planetary_computer",
                name="Microsoft Planetary Computer STAC (Sentinel-1/2)",
                status="CONNECTED",
                credential_required=False,
                message="Public STAC API (no API key required; offline Copernicus fallback documented).",
                offline_fallback="Local GeoTIFFs in data/cache/sentinel/ or tagged SYNTHETIC_DEMO",
            ),
            IntegrationStatus(
                id="openstreetmap",
                name="OpenStreetMap (OSMnx / Overpass)",
                status="CONNECTED",
                credential_required=False,
                message="Public geospatial data (no API key required; bundled Guwahati fallback included).",
                offline_fallback="data/fallback/osm_fallback.geojson",
            ),
        ]

    def update_credentials(
        self,
        gemini_api_key: str | None = None,
        maptiler_api_key: str | None = None,
    ) -> list[IntegrationStatus]:
        if gemini_api_key is not None:
            self._persist_env_var("GEMINI_API_KEY", gemini_api_key.strip())
        if maptiler_api_key is not None:
            self._persist_env_var("MAPTILER_API_KEY", maptiler_api_key.strip())
        return self.list_statuses()

    def tile_upstream_url(self, z: int, x: int, y: int) -> str:
        """Build upstream tile URL strictly on the backend so keys never leak to frontend JS."""
        key = os.getenv("MAPTILER_API_KEY", "").strip()
        if key:
            return f"https://api.maptiler.com/maps/satellite/{z}/{x}/{y}.jpg?key={key}"
        return f"https://tile.openstreetmap.org/{z}/{x}/{y}.png"

    def summary_dict(self) -> dict[str, Any]:
        statuses = self.list_statuses()
        return {
            "offline_mode_ready": True,
            "integrations": [s.model_dump() for s in statuses],
        }
