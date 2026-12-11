"""Observadores experimentales de evidencias; no modifican producción ni el LLM."""

from dataclasses import dataclass, field

from src.domain.models import SimilarIncidentMatch


class IsolationError(RuntimeError):
    """Violación explícita de aislamiento experimental."""


@dataclass(frozen=True)
class RetrievalRecord:
    """Grabación de una recuperación semántica de una generación concreta."""

    case_id: str
    generation: int
    query_text: str
    limit: int
    only_open: bool
    min_similarity: float
    exclude_incident_id: str
    matches: list[SimilarIncidentMatch] = field(default_factory=list)
    outcome: str = "ok"
    error_category: str | None = None


class RecordingSemanticStore:
    """Envuelve un almacén real y graba solo evidencias de la generación activa."""

    def __init__(self, delegate):
        self._delegate = delegate
        self._generation: dict[str, int] = {}
        self._records: dict[str, RetrievalRecord] = {}

    def index_incident(self, *args, **kwargs):
        return self._delegate.index_incident(*args, **kwargs)

    def begin_case(self, case_id: str) -> None:
        if not isinstance(case_id, str) or not case_id.strip():
            raise IsolationError("begin_case requiere un case_id no vacío.")
        self._generation[case_id] = self._generation.get(case_id, 0) + 1
        self._records.pop(case_id, None)

    def search_similar(
        self, query_text, limit=5, only_open=True,
        exclude_incident_id=None, min_similarity=0.45,
    ):
        if not isinstance(exclude_incident_id, str) or not exclude_incident_id.strip():
            raise IsolationError("search_similar requiere exclude_incident_id no vacío.")
        case_id = exclude_incident_id
        token = self._generation.setdefault(case_id, 0)
        try:
            matches = self._delegate.search_similar(
                query_text, limit=limit, only_open=only_open,
                exclude_incident_id=exclude_incident_id, min_similarity=min_similarity,
            )
        except Exception as error:
            if self._generation.get(case_id) == token:
                self._records[case_id] = RetrievalRecord(
                    case_id=case_id, generation=token, query_text=query_text,
                    limit=limit, only_open=only_open, min_similarity=min_similarity,
                    exclude_incident_id=exclude_incident_id, matches=[],
                    outcome="error", error_category=type(error).__name__,
                )
            raise
        if self._generation.get(case_id) != token:
            return matches
        for match in matches or ():
            if getattr(match, "incident_id", None) == case_id:
                self._records[case_id] = RetrievalRecord(
                    case_id=case_id, generation=token, query_text=query_text,
                    limit=limit, only_open=only_open, min_similarity=min_similarity,
                    exclude_incident_id=exclude_incident_id, matches=[],
                    outcome="error", error_category="self_reference",
                )
                raise IsolationError(
                    f"La recuperación de {case_id} devolvió el propio incidente evaluado.",
                )
        self._records[case_id] = RetrievalRecord(
            case_id=case_id, generation=token, query_text=query_text,
            limit=limit, only_open=only_open, min_similarity=min_similarity,
            exclude_incident_id=exclude_incident_id, matches=list(matches or ()),
            outcome="ok",
        )
        return matches

    def evidence_for(self, case_id: str) -> list[SimilarIncidentMatch]:
        record = self._records.get(case_id)
        if record is None or record.outcome != "ok":
            return []
        return list(record.matches)

    def record_for(self, case_id: str) -> RetrievalRecord | None:
        return self._records.get(case_id)


def _retrieval_status(record: RetrievalRecord | None) -> str:
    if record is None:
        return "unknown"
    if record.outcome == "error":
        return "error"
    if not record.matches:
        return "empty"
    return "ok"


@dataclass(frozen=True)
class EvidenceBundle:
    """Evidencia resuelta para una predicción concreta, sin búsquedas extra."""

    case_id: str
    historical_evidence: list[SimilarIncidentMatch]
    evidence_status: str
    retrieval_status: str
    prediction_status: str

    @classmethod
    def for_baseline(cls, case_id: str) -> "EvidenceBundle":
        return cls(case_id, [], "not_applicable", "not_called", "baseline")

    @classmethod
    def build(
        cls, store: RecordingSemanticStore, case_id: str,
        similar_incident_ids, strategy: str,
    ) -> "EvidenceBundle":
        ids = tuple(similar_incident_ids or ())
        if strategy == "heuristic":
            return cls.for_baseline(case_id)
        record = store.record_for(case_id)
        retrieval_status = _retrieval_status(record)
        if strategy == "heuristic_fallback":
            return cls(case_id, [], "none", retrieval_status, "fallback_unobserved")
        by_id = {}
        if record is not None and record.outcome == "ok":
            by_id = {match.incident_id: match for match in record.matches}
        resolved = [by_id[incident_id] for incident_id in ids if incident_id in by_id]
        unique_ids = set(ids)
        if not ids:
            evidence_status = "none"
        elif {incident_id for incident_id in ids if incident_id in by_id} == unique_ids:
            evidence_status = "complete"
        else:
            evidence_status = "unresolved"
        return cls(case_id, resolved, evidence_status, retrieval_status, "agent_ok")
