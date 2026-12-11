"""Modelos de contrato experimentales de H006; nunca forman parte de producción."""

from dataclasses import asdict, dataclass, field, replace
from typing import Literal, get_args

EvidenceStatus = Literal["complete", "none", "not_applicable", "unresolved"]
RetrievalStatus = Literal["ok", "empty", "error", "not_called", "unknown"]
PredictionStatus = Literal["baseline", "agent_ok", "fallback_unobserved"]
JudgeStatus = Literal[
    "evaluated", "provider_error", "quota", "timeout", "unavailable", "skipped",
]

EVIDENCE_STATUSES = frozenset(get_args(EvidenceStatus))
RETRIEVAL_STATUSES = frozenset(get_args(RetrievalStatus))
PREDICTION_STATUSES = frozenset(get_args(PredictionStatus))
JUDGE_STATUSES = frozenset(get_args(JudgeStatus))

SEVERITY_VALUES = frozenset({"P0", "P1", "P2", "P3"})
TEAM_VALUES = frozenset({"Backend-Core", "Platform-SRE", "Data-DBA", "Security-IAM"})
AGENT_STRATEGY = "langgraph_agent"
JUDGE_RUBRIC_VERSION = "h006-v1"


@dataclass(frozen=True)
class GoldenCase:
    """Caso inmutable del golden dataset con entradas y expectativas separadas."""

    case_id: str
    incident_id: str
    raw_text: str
    severity: str
    recommended_team: str
    expected_agent_strategy: str = AGENT_STRATEGY

    def to_dict(self) -> dict:
        return {
            "case_id": self.case_id,
            "inputs": {"incident_id": self.incident_id, "raw_text": self.raw_text},
            "expectations": {
                "severity": self.severity,
                "recommended_team": self.recommended_team,
                "expected_agent_strategy": self.expected_agent_strategy,
            },
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "GoldenCase":
        inputs = payload["inputs"]
        expectations = payload["expectations"]
        return cls(
            case_id=payload["case_id"],
            incident_id=inputs["incident_id"],
            raw_text=inputs["raw_text"],
            severity=expectations["severity"],
            recommended_team=expectations["recommended_team"],
            expected_agent_strategy=expectations["expected_agent_strategy"],
        )


def _evidence_to_dict(evidence) -> dict:
    if isinstance(evidence, dict):
        return dict(evidence)
    return asdict(evidence)


@dataclass
class TriagePrediction:
    """Salida experimental de una predicción de triaje y su evidencia."""

    incident_id: str
    severity: str
    component: str
    recommended_team: str
    rationale: str
    consistency_ratio: float = 1.0
    duplicate_group_key: str = ""
    strategy: str = "heuristic"
    similar_incident_ids: list[str] = field(default_factory=list)
    historical_evidence: list[dict] = field(default_factory=list)
    evidence_status: str = "not_applicable"
    retrieval_status: str = "not_called"
    prediction_status: str = "baseline"

    @classmethod
    def from_result(cls, result) -> "TriagePrediction":
        return cls(
            incident_id=result.incident_id,
            severity=result.severity,
            component=result.component,
            recommended_team=result.recommended_team,
            rationale=result.rationale,
            consistency_ratio=getattr(result, "consistency_ratio", 1.0),
            duplicate_group_key=getattr(result, "duplicate_group_key", ""),
            strategy=getattr(result, "strategy", "heuristic"),
            similar_incident_ids=list(getattr(result, "similar_incident_ids", ()) or ()),
        )

    def with_bundle(self, bundle) -> "TriagePrediction":
        return replace(
            self,
            historical_evidence=[_evidence_to_dict(item) for item in bundle.historical_evidence],
            evidence_status=bundle.evidence_status,
            retrieval_status=bundle.retrieval_status,
            prediction_status=bundle.prediction_status,
        )

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class JudgeVerdict:
    """Veredicto del juez con estado explícito; los errores no son ``no``."""

    case_id: str
    value: str | None
    rationale: str = ""
    status: str = "evaluated"
    error: str | None = None
    judge_model: str = ""
    judge_uri: str = ""
    judge_rubric_version: str = JUDGE_RUBRIC_VERSION

    def __post_init__(self) -> None:
        if self.status not in JUDGE_STATUSES:
            raise ValueError(f"Estado de juez inválido: {self.status!r}.")
        if self.status == "evaluated":
            if self.value not in {"yes", "no"}:
                raise ValueError("Un veredicto evaluado requiere 'yes' o 'no'.")
        elif self.value is not None:
            raise ValueError("Un estado no evaluado no puede convertirse en veredicto.")

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class MetricAggregate:
    """Agregado explícito; ``value=None`` significa N/D, nunca cero."""

    name: str
    numerator: int
    denominator: int
    value: float | None
    coverage: float
    status: str
    source: str = "explicit"

    def to_dict(self) -> dict:
        return asdict(self)


def aggregate_judge_verdicts(
    verdicts, total_cases: int = 10, skip_judge: bool = False,
) -> MetricAggregate:
    """Calcula ``yes/(yes+no)`` con deduplicación por caso y errores excluidos."""

    name = "triage_rationale_quality/mean"
    if skip_judge:
        return MetricAggregate(name, 0, 0, None, 0.0, "skipped", "explicit")

    unique: dict[str, JudgeVerdict] = {}
    for verdict in verdicts:
        if verdict.status == "evaluated" and verdict.value in {"yes", "no"}:
            unique.setdefault(verdict.case_id, verdict)

    positives = sum(1 for verdict in unique.values() if verdict.value == "yes")
    valid = len(unique)
    value = positives / valid if valid else None
    coverage = valid / total_cases if total_cases else 0.0
    if valid == 0:
        status = "unavailable"
    elif valid < total_cases:
        status = "partial"
    else:
        status = "evaluated"
    return MetricAggregate(name, positives, valid, value, coverage, status, "explicit")


@dataclass
class RunMetadata:
    """Trazabilidad de una corrida; solo datos sanitizados."""

    experiment_name: str
    run_name: str
    run_id: str
    dataset_sha256: str
    case_count: int
    seed_ids: list[str] = field(default_factory=list)
    baseline_strategy: str = "heuristic"
    agent_strategy_contract: str = AGENT_STRATEGY
    agent_model: str = "unknown"
    embedding_model: str = "unknown"
    judge_enabled: bool = False
    judge_model: str = "disabled"
    judge_uri: str = "disabled"
    judge_rubric_version: str = JUDGE_RUBRIC_VERSION
    judge_same_as_agent: bool = False
    eval_db_host: str = ""
    eval_db_port: int = 5433
    eval_db_name: str = ""
    skip_judge: bool = False

    def params(self) -> dict:
        return {
            "experiment_name": self.experiment_name,
            "run_name": self.run_name,
            "run_id": self.run_id,
            "dataset_sha256": self.dataset_sha256,
            "case_count": self.case_count,
            "seed_ids": ",".join(self.seed_ids),
            "baseline_strategy": self.baseline_strategy,
            "agent_strategy_contract": self.agent_strategy_contract,
            "agent_model": self.agent_model,
            "embedding_model": self.embedding_model,
            "judge_enabled": self.judge_enabled,
            "judge_model": self.judge_model,
            "judge_uri": self.judge_uri,
            "judge_rubric_version": self.judge_rubric_version,
            "judge_same_as_agent": self.judge_same_as_agent,
            "eval_db_host": self.eval_db_host,
            "eval_db_port": self.eval_db_port,
            "eval_db_name": self.eval_db_name,
            "skip_judge": self.skip_judge,
        }

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class HumanCalibrationRecord:
    """Registro de calibración; la plantilla deja vacíos los campos humanos."""

    run_id: str
    run_name: str
    judge_model: str
    judge_uri: str
    judge_rubric_version: str
    case_id: str
    judge_verdict: str | None = None
    human_verdict: str = ""
    human_notes: str = ""
    reviewer: str = ""
    reviewed_at: str = ""
    blind_to_judge: bool = True

    def to_dict(self) -> dict:
        return asdict(self)
