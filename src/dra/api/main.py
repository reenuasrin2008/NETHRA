"""Security-hardened, modular FastAPI runtime for DRA-OPS."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from dra.agents.chat import ChatEngine
from dra.agents.orchestrator import Orchestrator
from dra.agents.tools import ArtifactToolkit
from dra.api.integrations import IntegrationManager
from dra.api.state import RuntimeState
from dra.api.video_service import VideoProcessingService, parse_byte_range
from dra.common.schemas import (
    ChatRequest,
    ChatResponse,
    HealthResponse,
    IntegrationUpdateRequest,
    VideoStatusResponse,
)

logger = logging.getLogger(__name__)
DEFAULT_SAFE_ORIGINS = ["http://127.0.0.1:8080", "http://localhost:8080", "http://127.0.0.1:5173", "http://localhost:5173"]


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def create_app(
    artifacts_dir: str | Path | None = None,
    web_dist_dir: str | Path | None = None,
    resources_path: str | Path | None = None,
) -> FastAPI:
    """Create and wire the FastAPI application with security headers and zero startup network calls."""
    art_dir = Path(artifacts_dir or os.getenv("DRA_ARTIFACTS_DIR", "artifacts"))
    dist_dir = Path(web_dist_dir or os.getenv("DRA_WEB_DIST_DIR", "web/dist"))
    toolkit = ArtifactToolkit(artifacts_dir=art_dir, resources_path=resources_path)
    chat_engine = ChatEngine(toolkit)
    integrations = IntegrationManager(env_path=Path(".env"))
    state = RuntimeState(artifacts_dir=art_dir, initial_detections_count=len(toolkit.get_detections()))
    video_service = VideoProcessingService(
        artifacts_dir=art_dir,
        toolkit=toolkit,
        state=state,
        on_agent_states=state.update_agent_states,
    )

    app = FastAPI(title="DRA-OPS Intelligence Platform", version="0.4.0")

    # Safe CORS policy: never combine wildcard "*" with allow_credentials=True
    raw_origins = os.getenv("ALLOWED_ORIGINS", "").strip()
    origins = [o.strip() for o in raw_origins.split(",") if o.strip()] if raw_origins else DEFAULT_SAFE_ORIGINS
    allow_creds = "*" not in origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=allow_creds,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept", "Range"],
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next: Any) -> Response:
        response: Response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "geolocation=(), camera=(), microphone=()")
        return response

    @app.get("/api/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            run_id=toolkit.get_run_id(),
            artifacts_hash=toolkit.get_artifacts_hash(),
        )

    @app.get("/api/manifest", tags=["system"])
    def get_manifest() -> dict[str, Any]:
        base = _read_json(
            art_dir / "run_manifest.json",
            {
                "run_id": toolkit.get_run_id(),
                "mode": "SYNTHETIC_DEMO",
                "provenance": {"real": [], "synthetic": ["flight_metadata", "resource_inventory"]},
            },
        )
        base["gemini_configured"] = bool(os.getenv("GEMINI_API_KEY", "").strip())
        base["maptiler_configured"] = bool(os.getenv("MAPTILER_API_KEY", "").strip())
        return base

    @app.get("/api/integrations", tags=["integrations"])
    def get_integrations() -> dict[str, Any]:
        return integrations.summary_dict()

    @app.post("/api/integrations", tags=["integrations"])
    def post_integrations(req: IntegrationUpdateRequest) -> dict[str, Any]:
        statuses = integrations.update_credentials(
            gemini_api_key=req.gemini_api_key,
            maptiler_api_key=req.maptiler_api_key,
        )
        serialized = [s.model_dump() for s in statuses]
        state.push_event("integrations", serialized)
        return {"offline_mode_ready": True, "integrations": serialized}

    @app.get("/api/tiles/{z}/{x}/{y}", tags=["geospatial"])
    def proxy_tile(z: int, x: int, y: int) -> Response:
        """Validated server-side tile proxy ensuring MAPTILER_API_KEY never leaks to browser JS."""
        if z < 0 or z > 20:
            raise HTTPException(status_code=400, detail="Tile zoom z must be in [0, 20].")
        max_tile = (1 << z) - 1
        if x < 0 or x > max_tile or y < 0 or y > max_tile:
            raise HTTPException(status_code=400, detail="Tile coordinates out of bounds for zoom level.")

        url = integrations.tile_upstream_url(z, x, y)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "DRA-OPS/0.4"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                return Response(
                    content=resp.read(),
                    media_type=resp.headers.get("Content-Type", "image/png"),
                    headers={"Cache-Control": "public, max-age=3600"},
                )
        except Exception as exc:
            logger.warning("Upstream tile fetch failed for %d/%d/%d: %s", z, x, y, exc)
            raise HTTPException(status_code=502, detail="Upstream map tile unavailable") from exc

    @app.get("/api/detections", tags=["perception"])
    def get_detections() -> list[dict[str, Any]]:
        return toolkit.get_detections()

    @app.get("/api/zones", tags=["geospatial"])
    def get_zones() -> list[dict[str, Any]]:
        return toolkit.get_zones()

    @app.get("/api/flood", tags=["satellite"])
    def get_flood() -> dict[str, Any]:
        return {"stats": toolkit.get_flood_stats(), "geojson": toolkit.get_flood_mask()}

    @app.get("/api/river", tags=["geospatial"])
    def get_river() -> dict[str, Any]:
        return _read_json(art_dir / "river.geojson", {"type": "FeatureCollection", "features": []})

    @app.get("/api/roads", tags=["geospatial"])
    def get_roads() -> dict[str, Any]:
        return _read_json(art_dir / "roads.geojson", {"type": "FeatureCollection", "features": []})

    @app.get("/api/facilities", tags=["geospatial"])
    def get_facilities() -> dict[str, Any]:
        return _read_json(art_dir / "facilities.geojson", {"type": "FeatureCollection", "features": []})

    @app.get("/api/routes", tags=["geospatial"])
    def get_routes() -> dict[str, Any]:
        return _read_json(art_dir / "routes.geojson", {"type": "FeatureCollection", "features": []})

    @app.get("/api/resources", tags=["planning"])
    def get_resources() -> dict[str, Any]:
        return toolkit.get_resources()

    @app.get("/api/plan", tags=["planning"])
    def get_plan() -> dict[str, Any]:
        return _read_json(art_dir / "plan.json", {"status": "UNAVAILABLE", "allocations": [], "routes": []})

    @app.get("/api/satellite", tags=["satellite"])
    def get_satellite() -> dict[str, Any]:
        stats = toolkit.get_flood_stats()
        return {
            "status": "COMPLETED" if stats else "NOT_RUN",
            "source": stats.get("source", "SYNTHETIC_DEMO"),
            "before_window": "2022-05-01 to 2022-05-20",
            "after_window": "2022-06-15 to 2022-06-30",
            "stats": stats,
            "images": {
                "before_sar": "/satellite/before_sar.png",
                "after_sar": "/satellite/after_sar.png",
                "flood_mask": "/satellite/flood_mask.png",
            },
        }

    @app.get("/api/agents/status", tags=["agents"])
    def get_agents_status() -> list[dict[str, Any]]:
        return state.get_agent_states()

    @app.post("/api/agents/run", tags=["agents"])
    def run_agents_now() -> dict[str, Any]:
        plan = Orchestrator(toolkit, on_state_change=state.update_agent_states).run()
        return {
            "status": plan.status,
            "allocations_count": len(plan.allocations),
            "routes_count": len(plan.routes),
            "agent_states": [s.model_dump() for s in plan.agent_states],
        }

    @app.get("/api/events", tags=["agents"])
    async def sse_events(request: Request) -> StreamingResponse:
        async def stream():
            last_id = 0
            yield f"data: {json.dumps(state.snapshot())}\n\n"
            for _ in range(120):
                if await request.is_disconnected():
                    break
                for ev in state.events_since(last_id):
                    last_id = ev["id"]
                    yield f"data: {json.dumps(ev)}\n\n"
                await asyncio.sleep(0.5)

        return StreamingResponse(stream(), media_type="text/event-stream")

    @app.get("/api/trace", tags=["agents"])
    def get_trace() -> list[dict[str, Any]]:
        trace_path = art_dir / "trace.jsonl"
        if not trace_path.exists():
            return []
        return [json.loads(line) for line in trace_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    @app.get("/api/metrics", tags=["metrics"])
    def get_metrics() -> dict[str, Any]:
        georef = _read_json(art_dir / "metrics.json", {})
        zones = toolkit.get_zones()
        plan = _read_json(art_dir / "plan.json", {"allocations": []})
        inv = toolkit.get_resources().get("totals", {})
        total_inv = sum(int(v) for v in inv.values())
        total_alloc = sum(int(a.get("quantity", 0)) for a in plan.get("allocations", []))
        v_status = state.get_video_status()
        return {
            **georef,
            "operational": {
                "frames_processed": v_status.frames_processed,
                "total_detections": len(toolkit.get_detections()),
                "flooded_area_km2": toolkit.get_flood_stats().get("flooded_area_km2", 0.0),
                "affected_zones": sum(1 for z in zones if float(z.get("flood_fraction", 0.0)) > 0.0),
                "processing_fps": v_status.processing_fps,
                "resource_utilization_pct": round((total_alloc / total_inv) * 100.0, 1) if total_inv > 0 else 0.0,
            },
        }

    @app.get("/api/benchmark", tags=["metrics"])
    def get_benchmark() -> dict[str, Any]:
        return _read_json(art_dir / "edge_benchmark.json", {"benchmarks": []})

    @app.get("/api/video/status", response_model=VideoStatusResponse, tags=["perception"])
    def get_video_status() -> VideoStatusResponse:
        return state.get_video_status()

    @app.post("/api/video/upload", response_model=VideoStatusResponse, tags=["perception"])
    async def upload_uav_video(file: UploadFile = File(...)) -> VideoStatusResponse:
        return video_service.accept_upload(file)

    @app.get("/api/video", tags=["perception"])
    def stream_video(request: Request) -> Response:
        video_path = art_dir / "annotated.mp4"
        if not video_path.exists():
            raise HTTPException(status_code=404, detail="No annotated video available yet.")

        file_size = video_path.stat().st_size
        range_header = request.headers.get("range")
        if not range_header:
            return FileResponse(
                video_path,
                media_type="video/mp4",
                headers={"Accept-Ranges": "bytes", "Content-Length": str(file_size)},
            )

        start, end = parse_byte_range(range_header, file_size)
        chunk_size = end - start + 1

        def iter_range():
            with video_path.open("rb") as fh:
                fh.seek(start)
                remaining = chunk_size
                while remaining > 0:
                    data = fh.read(min(65536, remaining))
                    if not data:
                        break
                    remaining -= len(data)
                    yield data

        return StreamingResponse(
            iter_range(),
            status_code=206,
            media_type="video/mp4",
            headers={
                "Content-Range": f"bytes {start}-{end}/{file_size}",
                "Accept-Ranges": "bytes",
                "Content-Length": str(chunk_size),
            },
        )

    @app.post("/api/chat", response_model=ChatResponse, tags=["agents"])
    def post_chat(req: ChatRequest) -> ChatResponse:
        return chat_engine.answer(req.query)

    @app.get("/api/export/geojson", tags=["exports"])
    def export_geojson() -> Response:
        p = art_dir / "detections.geojson"
        if not p.exists():
            return JSONResponse(
                content={"type": "FeatureCollection", "features": []},
                headers={"Content-Disposition": 'attachment; filename="detections.geojson"'},
            )
        return FileResponse(p, media_type="application/geo+json", filename="detections.geojson")

    @app.get("/api/export/csv", tags=["exports"])
    def export_csv() -> Response:
        p = art_dir / "detections.csv"
        if not p.exists():
            return Response(
                content="id,track_id,class_name,confidence,frame,timestamp,lat,lon\n",
                media_type="text/csv",
                headers={"Content-Disposition": 'attachment; filename="detections.csv"'},
            )
        return FileResponse(p, media_type="text/csv", filename="detections.csv")

    @app.get("/api/export/flood-report", tags=["exports"])
    def export_flood_report() -> Response:
        payload = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "flood_stats": toolkit.get_flood_stats(),
            "zones": toolkit.get_zones(),
        }
        return Response(
            content=json.dumps(payload, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="flood_assessment_report.json"'},
        )

    @app.get("/api/export/allocation-report", tags=["exports"])
    def export_allocation_report() -> Response:
        payload = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "resources": toolkit.get_resources(),
            "plan": _read_json(art_dir / "plan.json", {}),
        }
        return Response(
            content=json.dumps(payload, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="resource_allocation_report.json"'},
        )

    @app.get("/api/export/trace", tags=["exports"])
    def export_trace() -> Response:
        p = art_dir / "trace.jsonl"
        return Response(
            content=p.read_text(encoding="utf-8") if p.exists() else "",
            media_type="application/x-ndjson",
            headers={"Content-Disposition": 'attachment; filename="agent_trace.jsonl"'},
        )

    @app.get("/api/export/metrics", tags=["exports"])
    def export_metrics() -> Response:
        return Response(
            content=json.dumps(get_metrics(), indent=2),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="dra_metrics.json"'},
        )

    for mount_name, sub_dir in (("plots", art_dir / "plots"), ("satellite", art_dir / "satellite"), ("media", art_dir)):
        if sub_dir.exists():
            app.mount(f"/{mount_name}", StaticFiles(directory=str(sub_dir)), name=mount_name)

    if dist_dir.exists() and (dist_dir / "index.html").exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="web-assets")

        dist_root_resolved = dist_dir.resolve()

        @app.get("/{full_path:path}")
        def serve_spa(full_path: str) -> Response:
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API route not found")
            candidate = (dist_dir / full_path).resolve()
            if not candidate.is_relative_to(dist_root_resolved):
                raise HTTPException(status_code=403, detail="Forbidden path")
            if candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(dist_dir / "index.html")

    return app


app = create_app()
