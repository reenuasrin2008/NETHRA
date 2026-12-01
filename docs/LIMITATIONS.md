# Honest Limitations & Scope Boundaries

1. **Synthetic Flight Metadata**: Public UAV disaster datasets (VisDrone, RescueNet) do not include synchronized per-frame GNSS, IMU attitude, or gimbal telemetry. Flight trajectories in `src/dra/georef/synth_meta.py` are seeded synthetic telemetry (`metadata_source="SYNTHETIC"`), anchored over the real Guwahati flood AOI for geographic consistency.
2. **Ground-Truth Math Check Scope**: `src/dra/georef/groundtruth_check.py` validates mathematical consistency of the forward/inverse projection equations only (`math_validation_only_not_real_world_accuracy`), not physical field survey accuracy.
3. **Standard COCO YOLO Building Class**: Pretrained COCO weights (`yolov8n.pt`) detect `person` and `vehicle` classes; detecting `building` requires supplying RescueNet/VisDrone-finetuned weights in `configs/demo.yaml`.
4. **Population Proxy Fallback**: When `data/raw/worldpop_ind.tif` is not downloaded, exposure falls back to `OSM_BUILDING_PROXY` (`4.5` residents per flooded building footprint) and labels every zone record with `population_source="OSM_BUILDING_PROXY"`.
5. **Synthetic Resource Inventory**: Depot locations and unit counts in `data/resources.json` are synthetic (`metadata_source="SYNTHETIC"`).
