# Requirement Traceability Matrix

| Requirement | Implementation File(s) | Command / Entrypoint | Artifact(s) | Automated Test |
| --- | --- | --- | --- | --- |
| Multimodal config & provenance schemas | `configs/demo.yaml`, `src/dra/common/schemas.py` | `make test` | `artifacts/run_manifest.json` | `tests/test_scaffold.py` |
| Real YOLO + ByteTrack & H.264 video | `src/dra/perception/detector.py` | `make pipeline` / `make pipeline-edge` | `artifacts/annotated.mp4`, `artifacts/detections_pixels.csv` | `tests/test_perception.py` |
| ONNX export & edge FPS/latency benchmark | `src/dra/perception/benchmark.py` | `python -m dra.perception.benchmark` | `artifacts/edge_benchmark.json` | `tests/test_perception.py` |
| Georeferencing math, MC (N=10,000), plots | `src/dra/georef/{camera,transform,montecarlo,groundtruth_check,plots,attach}.py` | `make pipeline` | `artifacts/metrics.json`, `artifacts/plots/*.png`, `artifacts/detections.geojson`, `artifacts/detections.csv` | `tests/test_georef.py` |
| Sentinel-1 SAR + Sentinel-2 NDWI & IoU | `src/dra/satellite/{sar,ndwi,agreement,exposure}.py`, `scripts/fetch_data.py` | `make fetch-data && make pipeline` | `artifacts/flood_mask.geojson`, `artifacts/flood_stats.json` | `tests/test_satellite.py` |
| Road graph, flood blocking, GDAL-free routing | `src/dra/geo/{roads,routing,zones}.py`, `data/fallback/osm_fallback.geojson` | `make pipeline` | `artifacts/road_graph.json`, `artifacts/roads.geojson`, `artifacts/zones.json` | `tests/test_geo.py` |
| 6-agent state machine & evidence-locked Verifier | `src/dra/agents/{tools,verifier,orchestrator,chat}.py` | `make pipeline` / `POST /api/chat` | `artifacts/plan.json`, `artifacts/routes.geojson`, `artifacts/trace.jsonl` | `tests/test_agents.py` |
| Lightweight FastAPI + HTTP Range 206 video | `src/dra/api/main.py` | `make api` | `/api/health`, `/api/video`, `/api/chat` | `tests/test_api.py` |
| GIS operations console & map<->video sync | `web/src/components/*.tsx`, `web/src/styles/console.css` | `make build-web` | `web/dist/` | `web/tests/smoke.spec.ts` |
| Native no-Docker deployment & smoke test | `Makefile`, `render.yaml`, `scripts/smoke_test.sh` | `make smoke` | Public URL | `scripts/smoke_test.sh` |
