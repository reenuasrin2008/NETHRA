# Security Architecture & Vulnerability Mitigations (DRA-OPS)

1. **Zero Secret Exposure**: External API keys (`GEMINI_API_KEY`, `MAPTILER_API_KEY`) are loaded strictly from backend environment variables / `.env` via `src/dra/api/integrations.py` and are never returned in API responses, logs, or frontend bundles.
2. **Server-Side Tile Proxy & SSRF Bounds**: MapTiler satellite tiles are proxied through `GET /api/tiles/{z}/{x}/{y}` with strict integer bounds (`0 <= z <= 20`, `0 <= x,y < 2^z`).
3. **Upload Validation**: `POST /api/video/upload` strips directory prefixes (`Path.name`), enforces an explicit allowlist of video extensions (`.mp4`, `.mov`, `.avi`, `.mkv`), and caps upload size at 200 MB.
4. **HTTP Security Headers & Safe CORS**: Every HTTP response sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Permissions-Policy`. CORS never combines wildcard `*` with `allow_credentials=True`.
5. **Path-Traversal Guard**: Static SPA resolution verifies `candidate.resolve().is_relative_to(dist_dir.resolve())` before serving any file.
6. **Least-Privilege Agent Scoping**: Every AI agent accesses data exclusively through `ScopedToolkit`, raising `PermissionError` on any unauthorized tool invocation.
7. **Input Validation**: All API payloads use strict Pydantic schemas (`ChatRequest.query` bounded to 1–500 characters; HTTP `Range` headers parsed and validated with `400`/`416` responses).
