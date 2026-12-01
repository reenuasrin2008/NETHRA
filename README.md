# DRA — Agentic AI Disaster Assessment & Emergency Response System (Vercel-Ready, No Docker)

Built for **PromptWars x TechSpark (ISRO Disaster Management Support Programme)** using a **Docker-free**, precompute-then-serve architecture ready for **Vercel** (Python Serverless Functions + Vite React SPA + static CDN video streaming).

## Deploy to Vercel (3 Steps)
1. Push this unzipped folder to a GitHub repo (or install the Vercel CLI: `npm i -g vercel`).
2. Import the repo in Vercel (or run `vercel --prod` from the project root). `vercel.json` automatically builds `web/` to `web/dist` and deploys `api/index.py` with the lightweight `requirements.txt` (zero torch/GDAL).
3. *(Optional API keys)* In **Vercel -> Project Settings -> Environment Variables**, add:
   - `GEMINI_API_KEY`: enables Verifier-gated natural-language paraphrasing in the `QUERY` terminal (works 100% offline/deterministic without a key).
   - `VITE_MAPTILER_KEY`: enables high-resolution MapTiler satellite tiles on the `RASTER` toggle (falls back to free OpenStreetMap tiles when omitted).

## Honest Provenance & Replacing Starter Data with Real Data
- The project ships with **honestly labelled `SYNTHETIC_DEMO` starter artifacts** (`artifacts/` and `web/public/media/annotated.mp4`) so every map layer, video sync, zone priority breakdown, agent trace, Verifier refusal, and Monte Carlo plot works immediately on Vercel. The top bar displays `SYNTHETIC DEMO BUNDLE` while starter artifacts are active.
- To switch to **real** YOLO + Sentinel-1/2 data, run the offline pipeline locally, copy `artifacts/annotated.mp4` to `web/public/media/annotated.mp4` and `artifacts/plots/*.png` to `web/public/plots/`, and redeploy:
```bash
make setup-pipeline
make fetch-data
# Place your real VisDrone/RescueNet clip at data/raw/drone.mp4
make pipeline
cp artifacts/annotated.mp4 web/public/media/annotated.mp4
cp artifacts/plots/*.png web/public/plots/
vercel --prod
```

## Local Development (No Docker)
```bash
make setup-runtime
make build-web
make test
make api
```

## Post-Deploy Smoke Test
```bash
bash scripts/smoke_test.sh https://<your-project>.vercel.app
```
