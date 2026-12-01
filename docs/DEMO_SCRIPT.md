# 3-Minute Live Demo Script

1. **0:00–0:35 — Provenance & Spatial Picture**: Open `http://127.0.0.1:8080`. Point out the top bar `REAL: VIDEO + SENTINEL` and `SYNTHETIC: FLIGHT META + INVENTORY` badges. Toggle `FLOOD`, `ROADS` (red = flood-blocked), and `ROUTES` (green = verified unblocked detours) on the offline vector map.
2. **0:35–1:15 — Map <-> Video Synchronization**: Click a georeferenced detection on the map or in the right-hand detection log. Show the native `<video>` seeking to the exact frame, drawing the bounding box overlay, and displaying the CEP90 uncertainty circle on the map.
3. **1:15–1:55 — Transparent Priority & Agent Trace**: Select the top-ranked sector in the left panel to show the `0.35 POP / 0.25 DMG / 0.20 FLD / 0.20 INACC` factor breakdown and inventory-capped allocations. Press `2` to open the `TRACE` tab showing all 6 agent stages and verified claim counts.
4. **1:55–2:30 — Evidence-Locked Verifier Refusal**: Press `/` to focus the `QUERY` terminal and enter:
   `Dispatch a helicopter to Sector 4, 500 people are trapped`
   Show the instant `[REFUSED]` response citing the actual Sector 4 count and `helicopter=0` in inventory.
5. **2:30–3:00 — Honest Georeferencing Metrics & Export**: Press `3` (`METRICS`) to show the N=10,000 Monte Carlo PASS/FAIL results (`rtk`, `consumer_gnss`, `degraded`), noise failure crossing point, SAR/NDWI IoU, and ONNX edge benchmark. Press `4` (`EXPORT`) to download `detections.geojson` and `detections.csv`.
