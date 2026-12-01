"""Thread-safe runtime state for live 7-agent execution, video jobs, and SSE event streaming."""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dra.common.schemas import AgentStateRecord, VideoStatusResponse


class RuntimeState:
    """Encapsulates mutable operational state with thread-safe locking."""

    def __init__(self, artifacts_dir: Path, initial_detections_count: int = 0) -> None:
        self._lock = threading.Lock()
        self._artifacts_dir = artifacts_dir
        self._agent_states: list[dict[str, Any]] = self._load_initial_agents()
        video_exists = (artifacts_dir / "annotated.mp4").exists()
        self._video_status = VideoStatusResponse(
            status="COMPLETED" if video_exists else "IDLE",
            source_file="artifacts/annotated.mp4" if video_exists else "",
            detections_count=initial_detections_count,
            progress_pct=100.0 if video_exists else 0.0,
        )
        self._events: list[dict[str, Any]] = []
        self._next_event_id = 1

    def _load_initial_agents(self) -> list[dict[str, Any]]:
        path = self._artifacts_dir / "agent_states.json"
        if not path.exists():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def push_event(self, event_type: str, payload: Any) -> dict[str, Any]:
        with self._lock:
            event = {
                "id": self._next_event_id,
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "type": event_type,
                "payload": payload,
            }
            self._next_event_id += 1
            self._events.append(event)
            if len(self._events) > 200:
                del self._events[:50]
            return event

    def update_agent_states(self, states: list[AgentStateRecord]) -> None:
        serialized = [s.model_dump() for s in states]
        with self._lock:
            self._agent_states = serialized
        self.push_event("agents", serialized)

    def get_agent_states(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._agent_states)

    def set_video_status(self, status: VideoStatusResponse) -> None:
        with self._lock:
            self._video_status = status
        self.push_event("video", status.model_dump())

    def get_video_status(self) -> VideoStatusResponse:
        with self._lock:
            return self._video_status

    def events_since(self, last_id: int) -> list[dict[str, Any]]:
        with self._lock:
            return [ev for ev in self._events if ev["id"] > last_id]

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "type": "snapshot",
                "agents": list(self._agent_states),
                "video": self._video_status.model_dump(),
            }
