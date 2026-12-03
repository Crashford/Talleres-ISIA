"""Puertos secundarios de IncidentOps."""

from typing import Protocol, runtime_checkable

from src.domain.models import (
    DuplicateDetectionResult, Incident, IncidentStatus, SimilarIncidentMatch,
    TriageResult,
)


@runtime_checkable
class IncidentRepositoryPort(Protocol):
    def save_incident(self, incident: Incident) -> bool: ...
    def supports_persistent_writes(self) -> bool: ...
    def get_incident(self, incident_id: str) -> Incident | None: ...
    def find_open_duplicates(self, duplicate_group_key: str, incident_id: str) -> list[str]: ...
    def list_active_incidents(self, component_filter: str | None = None) -> list[Incident]: ...
    def check_health(self) -> bool: ...


@runtime_checkable
class IncidentSemanticSearchPort(Protocol):
    def index_incident(
        self, incident_id: str, title: str, raw_text: str,
        component: str, status: IncidentStatus,
    ) -> None: ...

    def search_similar(
        self, query_text: str, limit: int = 5, only_open: bool = True,
        exclude_incident_id: str | None = None, min_similarity: float = 0.45,
    ) -> list[SimilarIncidentMatch]: ...


@runtime_checkable
class DuplicateDetectorPort(Protocol):
    def detect_open_duplicates(
        self, incident_id: str, title: str, raw_text: str, duplicate_group_key: str,
    ) -> DuplicateDetectionResult: ...


@runtime_checkable
class TriageClassifierPort(Protocol):
    def classify(self, incident_id: str, raw_text: str) -> TriageResult: ...
