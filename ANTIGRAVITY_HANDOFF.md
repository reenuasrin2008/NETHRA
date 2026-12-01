# Antigravity Handoff & Quick-Run Guide (DRA-OPS)

This folder is a complete, Docker-free, Vercel-ready **DRA-OPS Flood Emergency Response Platform** with a 9-page operational dashboard (`Command Overview`, `Live GIS Map`, `UAV Video & Vision`, `Priority & Resources`, `7-Agent Monitor`, `Satellite & Flood`, `Verified Terminal`, `Metrics & Exports`, `API Setup & Keys`).

## 1. Run Locally (Rebuilds the New Dashboard!)
> **Important:** You MUST run `npm install && npm run build` inside `web/` so `web/dist/` reflects this new 9-page dashboard (if you see an old 4-tab screen, you are serving an old `web/dist/` folder!).

```bash
# 1. Python 3.11 runtime environment
python3.11 -m venv .venv-runtime
source .venv-runtime/bin/activate
pip install -r requirements-runtime.txt
pip install --no-deps -e .

# 2. Build the React + MapLibre 9-page dashboard (Node 20)
cd web && npm install && npm run build && cd ..

# 3. Verify all 17 backend tests pass
pytest

# 4. Launch the full platform on http://127.0.0.1:8080
uvicorn dra.api.main:app --host 0.0.0.0 --port 8080
```

## 2. Add Your API Keys (Never Hardcode in Frontend JS)
Copy `.env.example` to `.env` (or open **API Setup & Keys** in the left sidebar of the running app):
```env
GEMINI_API_KEY=your_gemini_key_here
MAPTILER_API_KEY=your_maptiler_key_here
```
- `GEMINI_API_KEY` activates Verifier-gated natural-language explanations in the **Verified Terminal**.
- `MAPTILER_API_KEY` is proxied strictly server-side via `/api/tiles/{z}/{x}/{y}` (never exposed in browser JS).
- Without keys, the platform runs in **Deterministic Offline Mode**.

## 3. Deploy to Vercel (After Pushing to GitHub)
1. Push this entire folder (including `artifacts/`, `web/public/media/annotated.mp4`, `web/public/plots/`, `web/public/satellite/`, `api/index.py`, `vercel.json`, `requirements.txt`) to GitHub.
2. Import the repo in Vercel — `vercel.json` builds `web/` to `web/dist` and deploys `api/index.py`.
3. Add `GEMINI_API_KEY` and optional `MAPTILER_API_KEY` in **Vercel -> Project Settings -> Environment Variables**.
