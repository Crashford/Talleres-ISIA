"""Contratos de entrada y salida HTTP."""

from datetime import datetime

from pydantic import BaseModel, Field, StrictStr


class HealthResponse(BaseModel):
    status: str
    database: str


class TriageRequest(BaseModel):
    incident_id: StrictStr = Field(max_length=64)
    raw_text: StrictStr = Field(max_length=4000)


class TriageResponse(BaseModel):
    incident_id: str
    severity: str
    component: str
    rationale: str
    consistency_ratio: float
    recommended_team: str
    duplicate_group_key: str
    strategy: str
    similar_incident_ids: list[str]

class ActiveIncidentItem(BaseModel):
    incident_id: str
    title: str
    component: str
    severity: str
    status: str
    elapsed_minutes: int
    is_breached: bool
    requires_escalation: bool


class ActiveIncidentsSummaryResponse(BaseModel):
    total_active: int
    breached_count: int
    incidents: list[ActiveIncidentItem]


class CreateIncidentRequest(BaseModel):
    title: StrictStr = Field(max_length=200)
    raw_text: StrictStr = Field(max_length=4000)
    incident_id: str | None = Field(default=None, max_length=64)
    created_at: str | None = None
    status: str | None = None


class IncidentCreatedResponse(BaseModel):
    incident_id: str
    title: str
    component: str
    severity: str
    created_at: datetime
    status: str
    resolved_at: datetime | None
    recommended_team: str | None
    duplicate_group_key: str | None
    rationale: str
    consistency_ratio: float
    is_duplicate: bool
    duplicate_of: list[str]
    triage_strategy: str
    similar_incident_ids: list[str]


class SLAEvaluationResponse(BaseModel):
    incident_id: str
    reference_time: datetime
    elapsed_minutes: int
    allowed_minutes: int
    remaining_minutes: int
    is_breached: bool
    requires_escalation: bool
