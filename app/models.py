"""API request/response models."""

from __future__ import annotations

from typing import Any, List, Literal, Optional

from pydantic import BaseModel, Field

from pipeline.schema import StoreEvent


class IngestRequest(BaseModel):
    events: List[StoreEvent] = Field(..., max_length=500)


class IngestError(BaseModel):
    index: int
    event_id: Optional[str] = None
    message: str


class IngestResponse(BaseModel):
    accepted: int
    duplicates: int
    rejected: int
    errors: List[IngestError]


class ZoneDwellMetric(BaseModel):
    zone_id: str
    avg_dwell_ms: float
    visit_count: int


class StoreMetrics(BaseModel):
    store_id: str
    unique_visitors: int
    conversion_rate: float
    purchases: int
    avg_dwell_by_zone: List[ZoneDwellMetric]
    queue_depth: int
    abandonment_rate: float


class FunnelStage(BaseModel):
    stage: str
    count: int
    drop_off_pct: float


class StoreFunnel(BaseModel):
    store_id: str
    stages: List[FunnelStage]
    total_sessions: int


class HeatmapZone(BaseModel):
    zone_id: str
    visit_frequency: int
    avg_dwell_ms: float
    intensity: int


class StoreHeatmap(BaseModel):
    store_id: str
    zones: List[HeatmapZone]
    data_confidence: Literal["HIGH", "LOW"]


class Anomaly(BaseModel):
    type: str
    severity: Literal["INFO", "WARN", "CRITICAL"]
    message: str
    suggested_action: str
    zone_id: Optional[str] = None


class StoreAnomalies(BaseModel):
    store_id: str
    anomalies: List[Anomaly]


class StoreHealth(BaseModel):
    status: Literal["ok", "degraded", "unavailable"]
    stores: List[dict[str, Any]]


class ErrorResponse(BaseModel):
    error: str
    trace_id: Optional[str] = None
