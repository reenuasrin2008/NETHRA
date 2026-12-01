"""Vercel Serverless Python entrypoint exposing the FastAPI app."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from dra.api.main import create_app  # noqa: E402

app = create_app(
    artifacts_dir=ROOT / "artifacts",
    web_dist_dir=ROOT / "web" / "dist",
    resources_path=ROOT / "data" / "resources.json",
)
