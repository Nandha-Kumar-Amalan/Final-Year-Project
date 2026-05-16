from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DetectionEvent(BaseModel):
    animal: str = Field(..., examples=["elephant"])
    confidence: float = Field(..., ge=0.0, le=1.0)
    lat: float | None = Field(default=None, description="Estimated animal latitude")
    lon: float | None = Field(default=None, description="Estimated animal longitude")
    camera_lat: float | None = None
    camera_lon: float | None = None
    distance_m: float | None = Field(default=None, ge=0)
    bearing_deg: float | None = Field(default=None, ge=0, le=360)
    device_id: str = Field(..., examples=["laptop-cam-01"])
    image_path: str | None = None
    raw_label: str | None = None
    meta: dict[str, Any] | None = None


class StoredEvent(DetectionEvent):
    id: int
    ts: str


class IngestResponse(BaseModel):
    ok: bool
    event_id: int


class HealthResponse(BaseModel):
    status: str
    service: str
    ts: str


def utc_now_iso() -> str:
    # Local timezone-aware timestamp for operational UI readability.
    return datetime.now().astimezone().isoformat()
