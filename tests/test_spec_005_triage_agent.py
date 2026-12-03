"""Dobles offline y verificaciones de la Fase 1 de H005."""

from __future__ import annotations

import json
import os
import re
import threading
import time
from contextlib import contextmanager
from dataclasses import FrozenInstanceError, dataclass, field
from datetime import datetime
from threading import Event
from time import sleep
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.adapters.inbound.api.app import create_app
from src.adapters.inbound.cli import app as cli_app
from src.adapters.inbound.mcp_server import build_tools
from src.adapters.outbound import factory
from src.adapters.outbound import langgraph_triage_agent as agent_module
from src.adapters.outbound import pgvector_semantic_store as store_module
from src.adapters.outbound.langgraph_triage_agent import (
    LangGraphTriageAgent, RuleBasedTriageClassifier,
)
from src.application.services import ValidationError
from src.application.dtos import IncidentCreatedResult
from src.application.services import IncidentService
from src.domain.models import Incident, SimilarIncidentMatch, TriageResult
from src.domain.triage_rules import classify_incident_report

VALID_DECISION: dict[str, Any] = {
    "severity": "P0",
    "component": "payments-gateway",
    "recommended_team": "Backend-Core",
    "symptom": "HTTP 502 en pasarela de pagos",
    "rationale": "Fallo persistente del proveedor de pagos.",
}


@dataclass
class FakeStructuredLlm:
    """Sustituto de un LLM con salida estructurada controlada."""

    parsed: Any = None
    raw: Any = None
    parsing_error: Any = None
    error: BaseException | None = None
    calls: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def with_decision(cls, decision: dict[str, Any] | None = None, **kwargs: Any) -> FakeStructuredLlm:
        return cls(parsed=dict(VALID_DECISION if decision is None else decision), raw={"model": "fake"}, **kwargs)

    def with_structured_output(self, schema, include_raw: bool = False):
        return _FakeStructuredOutput(self, schema, include_raw)


@dataclass
class _FakeStructuredOutput:
    llm: FakeStructuredLlm
    schema: Any
    include_raw: bool

    def invoke(self, messages: Any) -> dict[str, Any]:
        self.llm.calls.append({"schema": self.schema, "include_raw": self.include_raw, "messages": messages})
        if self.llm.error is not None:
            raise self.llm.error
        return {
            "parsed": self.llm.parsed,
            "raw": self.llm.raw,
            "parsing_error": self.llm.parsing_error,
        }


@dataclass
class FakeSemanticStore:
    """Almacén semántico en memoria para pruebas de recuperación y timeout."""

    matches: list[SimilarIncidentMatch] = field(default_factory=list)
    error: BaseException | None = None
    block_event: Event | None = None
    delay_seconds: float = 0.0
    respect_limit: bool = False
    search_started: Event = field(default_factory=Event)
    calls: list[dict[str, Any]] = field(default_factory=list)
    indexed: list[tuple[Any, ...]] = field(default_factory=list)

    def index_incident(self, *args: Any, **kwargs: Any) -> None:
        self.indexed.append((args, kwargs))

    def search_similar(
        self,
        query_text: str,
        limit: int = 5,
        only_open: bool = True,
        exclude_incident_id: str | None = None,
        min_similarity: float = 0.45,
    ) -> list[SimilarIncidentMatch]:
        self.calls.append(
            {
                "query_text": query_text,
                "limit": limit,
                "only_open": only_open,
                "exclude_incident_id": exclude_incident_id,
                "min_similarity": min_similarity,
            }
        )
        self.search_started.set()
        if self.block_event is not None:
            self.block_event.wait()
        if self.delay_seconds:
            sleep(self.delay_seconds)
        if self.error is not None:
            raise self.error

        matches = [match for match in self.matches if match.incident_id != exclude_incident_id]
        if only_open:
            matches = [match for match in matches if match.status != "RESOLVED"]
        matches = [match for match in matches if match.similarity_score >= min_similarity]
        if self.respect_limit:
            matches = matches[:limit]
        return list(matches)


class FakeIncidentRepository:
    """Repositorio en memoria para composición y paridad sin persistencia real."""

    def __init__(self) -> None:
        self.incidents: dict[str, Incident] = {}

    def save_incident(self, incident: Incident) -> bool:
        if incident.incident_id in self.incidents:
            return False
        self.incidents[incident.incident_id] = incident
        return True

    def get_incident(self, incident_id: str) -> Incident:
        return self.incidents[incident_id]

    def list_active_incidents(self, component: str | None = None):
        return [
            incident
            for incident in self.incidents.values()
            if incident.status != "RESOLVED" and (component is None or incident.component == component)
        ]

    def find_open_duplicates(
        self,
        component: str,
        duplicate_group_key: str | None = None,
        exclude_incident_id: str | None = None,
    ):
        return [
            incident
            for incident in self.incidents.values()
            if incident.status != "RESOLVED"
            and incident.component == component
            and (duplicate_group_key is None or incident.duplicate_group_key == duplicate_group_key)
            and incident.incident_id != exclude_incident_id
        ]

    def supports_persistent_writes(self) -> bool:
        return True

    def check_health(self) -> bool:
        return True


class SpyIncidentRepository(FakeIncidentRepository):
    """Repositorio que registra altas y aperturas de contexto."""

    def __init__(self) -> None:
        super().__init__()
        self.save_calls = 0
        self.open_calls = 0

    def save_incident(self, incident: Incident) -> bool:
        self.save_calls += 1
        return super().save_incident(incident)


@contextmanager
def repository_factory_for(repository):
    if isinstance(repository, SpyIncidentRepository):
        repository.open_calls += 1
    yield repository


@dataclass
class SpyTriageClassifier:
    """Clasificador espía para verificar delegación y fallos controlados."""

    result: TriageResult | None = None
    error: BaseException | None = None
    calls: list[tuple[str, str]] = field(default_factory=list)

    def classify(self, incident_id: str, raw_text: str) -> TriageResult:
        self.calls.append((incident_id, raw_text))
        if self.error is not None:
            raise self.error
        return self.result or TriageResult(
            incident_id=incident_id,
            severity="P2",
            component="auth-identity",
            rationale="Resultado del clasificador espía.",
        )


class FakePsycopgConnection:
    """Conexión psycopg falsa que registra sentencias y transacciones."""

    def __init__(self, rows: list[Any] | None = None) -> None:
        self.rows = list(rows or [])
        self.statements: list[tuple[str, Any]] = []
        self.commits = 0
        self.rollbacks = 0
        self.closed = False

    def execute(self, sql: str, params: Any = None):
        self.statements.append((sql, params))
        return self

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return list(self.rows)

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1

    def close(self) -> None:
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback) -> bool:
        self.close()
        return False


@dataclass
class FakePsycopgConnect:
    """Sustituto invocable de ``psycopg.connect``."""

    connection: FakePsycopgConnection = field(default_factory=FakePsycopgConnection)
    calls: list[dict[str, Any]] = field(default_factory=list)

    def __call__(self, dsn: str, **kwargs: Any) -> FakePsycopgConnection:
        self.calls.append({"dsn": dsn, **kwargs})
        return self.connection


def test_phase1_agent_skeleton_is_importable() -> None:
    from src.adapters.outbound.langgraph_triage_agent import (
        LangGraphTriageAgent,
        RuleBasedTriageClassifier,
    )

    assert RuleBasedTriageClassifier.__name__ == "RuleBasedTriageClassifier"
    assert LangGraphTriageAgent.__name__ == "LangGraphTriageAgent"


def test_phase1_environment_isolation() -> None:
    from src.adapters.outbound import factory

    factory.create_incident_service()

    assert "GEMINI_API_KEY" not in os.environ
    assert "GOOGLE_API_KEY" not in os.environ
    assert os.environ["DATABASE_URL"].startswith("sqlite:///")


def test_phase1_cli_monkeypatch_returns_deterministic_service() -> None:
    from src.adapters.inbound import cli

    assert isinstance(cli.create_incident_service(), IncidentService)


def test_phase1_cli_service_override(cli_service_override) -> None:
    from src.adapters.inbound import cli

    service = IncidentService()
    cli_service_override(service)

    assert cli.create_incident_service() is service


@pytest.mark.real_cli_composition
def test_phase1_real_cli_composition_opts_out() -> None:
    from src.adapters.inbound import cli
    from src.adapters.outbound import factory

    assert cli.create_incident_service is factory.create_incident_service


def _incident_created_result() -> IncidentCreatedResult:
    return IncidentCreatedResult(
        "INC-BASE",
        "Titulo base",
        "payments-gateway",
        "P0",
        datetime(2026, 12, 3, 12, 0),
        "OPEN",
        None,
        "Backend-Core",
        "payments-gateway:http-502",
        "Justificacion base",
        1.0,
        False,
        [],
    )


class TestTriageResultContract:
    def test_defaults_are_additive(self) -> None:
        result = TriageResult("INC-1", "P0", "payments-gateway", "Rationale")

        assert result.strategy == "heuristic"
        assert result.similar_incident_ids == ()
        assert isinstance(result.similar_incident_ids, tuple)

    def test_preserves_existing_positional_constructor(self) -> None:
        result = TriageResult(
            "INC-2",
            "P1",
            "auth-identity",
            "Rationale existente",
            0.9,
            "Security-IAM",
            "auth-identity:account-lockout",
        )

        assert result.incident_id == "INC-2"
        assert result.severity == "P1"
        assert result.component == "auth-identity"
        assert result.rationale == "Rationale existente"
        assert result.consistency_ratio == 0.9
        assert result.recommended_team == "Security-IAM"
        assert result.duplicate_group_key == "auth-identity:account-lockout"
        assert result.strategy == "heuristic"
        assert result.similar_incident_ids == ()

    def test_is_frozen(self) -> None:
        result = TriageResult("INC-3", "P2", "public-api", "Rationale")

        with pytest.raises(FrozenInstanceError):
            result.strategy = "langgraph_agent"
        with pytest.raises(FrozenInstanceError):
            result.similar_incident_ids = ("INC-A",)

    def test_similar_ids_tuple_is_immutable(self) -> None:
        result = TriageResult(
            "INC-4",
            "P2",
            "public-api",
            "Rationale",
            strategy="langgraph_agent",
            similar_incident_ids=("INC-A", "INC-B"),
        )

        with pytest.raises(TypeError):
            result.similar_incident_ids[0] = "INC-X"

    @pytest.mark.parametrize("strategy", ["heuristic", "heuristic_fallback"])
    def test_heuristic_strategies_have_empty_references(self, strategy: str) -> None:
        result = TriageResult(
            "INC-5",
            "P3",
            "public-api",
            "Rationale",
            strategy=strategy,
        )

        assert result.strategy == strategy
        assert result.similar_incident_ids == ()

        with pytest.raises(ValueError):
            TriageResult(
                "INC-6",
                "P3",
                "public-api",
                "Rationale",
                strategy=strategy,
                similar_incident_ids=("INC-A",),
            )

    def test_accepts_three_distinct_agent_references(self) -> None:
        ids = ("INC-A", "INC-B", "INC-C")

        result = TriageResult(
            "INC-7",
            "P1",
            "payments-gateway",
            "Rationale",
            strategy="langgraph_agent",
            similar_incident_ids=ids,
        )

        assert result.similar_incident_ids == ids

    def test_rejects_more_than_three_references(self) -> None:
        with pytest.raises(ValueError):
            TriageResult(
                "INC-8",
                "P1",
                "payments-gateway",
                "Rationale",
                strategy="langgraph_agent",
                similar_incident_ids=("INC-A", "INC-B", "INC-C", "INC-D"),
            )

    def test_rejects_duplicate_references(self) -> None:
        with pytest.raises(ValueError):
            TriageResult(
                "INC-9",
                "P1",
                "payments-gateway",
                "Rationale",
                strategy="langgraph_agent",
                similar_incident_ids=("INC-A", "INC-A"),
            )


class TestRuleBasedTriageClassifierContract:
    @pytest.mark.parametrize("strategy", ["heuristic", "heuristic_fallback"])
    def test_valid_strategies_preserve_references_empty(self, strategy: str) -> None:
        classifier = RuleBasedTriageClassifier(strategy=strategy)

        result = classifier.classify("INC-RULE", "HTTP 502 en pasarela de pagos")

        assert result.strategy == strategy
        assert result.similar_incident_ids == ()

    def test_rejects_unknown_strategy(self) -> None:
        with pytest.raises(ValueError):
            RuleBasedTriageClassifier(strategy="langgraph_agent")

    @pytest.mark.parametrize("strategy", ["heuristic", "heuristic_fallback"])
    def test_matches_deterministic_engine(self, strategy: str) -> None:
        raw_text = "HTTP 502 Bad Gateway en pasarela de pagos"
        expected = classify_incident_report("INC-RULE", raw_text)

        result = RuleBasedTriageClassifier(strategy=strategy).classify("INC-RULE", raw_text)

        assert (
            result.severity,
            result.component,
            result.rationale,
            result.recommended_team,
            result.duplicate_group_key,
            result.consistency_ratio,
        ) == (
            expected.severity,
            expected.component,
            expected.rationale,
            expected.recommended_team,
            expected.duplicate_group_key,
            expected.consistency_ratio,
        )


class TestIncidentCreatedResultContract:
    def test_defaults_are_additive(self) -> None:
        result = _incident_created_result()

        assert result.triage_strategy == "heuristic"
        assert result.similar_incident_ids == []
        assert isinstance(result.similar_incident_ids, list)

    def test_default_list_is_independent_per_instance(self) -> None:
        first = _incident_created_result()
        second = _incident_created_result()

        first.similar_incident_ids.append("INC-A")

        assert first.similar_incident_ids == ["INC-A"]
        assert second.similar_incident_ids == []
        assert first.similar_incident_ids is not second.similar_incident_ids

    def test_preserves_existing_positional_constructor(self) -> None:
        result = _incident_created_result()

        assert result.incident_id == "INC-BASE"
        assert result.title == "Titulo base"
        assert result.component == "payments-gateway"
        assert result.severity == "P0"
        assert result.created_at == datetime(2026, 12, 3, 12, 0)
        assert result.status == "OPEN"
        assert result.resolved_at is None
        assert result.recommended_team == "Backend-Core"
        assert result.duplicate_group_key == "payments-gateway:http-502"
        assert result.rationale == "Justificacion base"
        assert result.consistency_ratio == 1.0
        assert result.is_duplicate is False
        assert result.duplicate_of == []


def _agent_service(
    llm: FakeStructuredLlm,
    store: FakeSemanticStore | None = None,
    repository: FakeIncidentRepository | None = None,
    retrieval_timeout: float = 0.05,
) -> IncidentService:
    agent = LangGraphTriageAgent(
        semantic_store=store,
        fallback=RuleBasedTriageClassifier(strategy="heuristic_fallback"),
        llm=llm,
        retrieval_timeout_seconds=retrieval_timeout,
        llm_timeout_seconds=0.05,
    )
    selected = repository or FakeIncidentRepository()
    return IncidentService(
        lambda: repository_factory_for(selected),
        triage_classifier=agent,
    )


class FakeAgentClass:
    """Sustituto de ``LangGraphTriageAgent`` para verificar la composición."""

    instances: list[FakeAgentClass] = []

    def __init__(self, semantic_store, **kwargs: Any) -> None:
        self.semantic_store = semantic_store
        self.kwargs = kwargs
        FakeAgentClass.instances.append(self)

    def classify(self, incident_id: str, raw_text: str) -> TriageResult:
        return TriageResult(
            incident_id,
            "P1",
            "payments-gateway",
            "Clasificación agéntica simulada.",
            recommended_team="Backend-Core",
            duplicate_group_key="payments-gateway:simulated",
            strategy="langgraph_agent",
        )


class FakeStoreClass:
    """Sustituto de ``PgVectorIncidentSemanticStore`` para la fábrica."""

    instances: list[FakeStoreClass] = []
    fail = False

    def __init__(self, dsn: str) -> None:
        if FakeStoreClass.fail:
            raise RuntimeError("store unavailable")
        self.dsn = dsn
        FakeStoreClass.instances.append(self)

    def index_incident(self, *args: Any, **kwargs: Any) -> None:
        pass

    def search_similar(self, *args: Any, **kwargs: Any) -> list[SimilarIncidentMatch]:
        return []


def _match(
    incident_id: str,
    score: float,
    status: str = "OPEN",
    component: str = "payments-gateway",
) -> SimilarIncidentMatch:
    return SimilarIncidentMatch(
        incident_id, f"Título {incident_id}", component, status, score, "fragmento",
    )


def _wait_for_retrieval_slot(timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if agent_module.RETRIEVAL_SEMAPHORE.acquire(blocking=False):
            agent_module.RETRIEVAL_SEMAPHORE.release()
            return True
        sleep(0.005)
    return False


def test_bdd_005_01_contextual_classification() -> None:
    raw_text = "No se completan los cobros con tarjeta en el checkout"
    llm = FakeStructuredLlm.with_decision(
        {
            "severity": "P0",
            "component": "payments-gateway",
            "recommended_team": "Backend-Core",
            "symptom": "payment-outage",
            "rationale": "El reporte describe una caída de cobros.",
        }
    )
    service = _agent_service(llm)

    direct = service.triage_incident("INC-PAR-1", raw_text)
    created = service.create_incident("Cobros caídos", raw_text, "INC-PAR-2")

    assert (direct.severity, direct.component, direct.recommended_team) == (
        "P0", "payments-gateway", "Backend-Core",
    )
    assert direct.strategy == "langgraph_agent"
    assert direct.similar_incident_ids == ()
    assert (created.severity, created.component, created.recommended_team) == (
        "P0", "payments-gateway", "Backend-Core",
    )
    assert created.triage_strategy == "langgraph_agent"
    assert created.similar_incident_ids == []


def test_agent_prompt_provides_canonical_vocabulary_to_provider() -> None:
    raw_text = "No se completan los cobros con tarjeta en el checkout"
    llm = FakeStructuredLlm.with_decision()
    _agent_service(llm).triage_incident("INC-VOCAB", raw_text)

    messages = llm.calls[0]["messages"]
    system_text = messages[0][1]
    canonical = (
        sorted(agent_module.SEVERITY_LEVELS)
        + sorted(agent_module.COMPONENT_TEAMS)
        + sorted(agent_module.TEAM_NAMES)
    )
    for value in canonical:
        assert value in system_text

    schema = agent_module.TriageDecision.model_json_schema()
    described = " ".join(
        str(field.get("description", "")) for field in schema["properties"].values()
    )
    for value in canonical:
        assert value in described


def test_factory_composes_fallback_without_credentials(monkeypatch) -> None:
    repository = FakeIncidentRepository()

    normal = factory.create_incident_service()
    custom = factory.create_incident_service(lambda: repository_factory_for(repository))

    for service in (normal, custom):
        assert isinstance(service._triage_classifier, RuleBasedTriageClassifier)
        assert service.triage_incident(
            "INC-NOKEY", "HTTP 502 Bad Gateway en pasarela de pagos"
        ).strategy == "heuristic_fallback"
    assert normal._duplicate_detector is not None
    assert custom._duplicate_detector is None


def test_direct_service_without_classifier_keeps_heuristic() -> None:
    repository = FakeIncidentRepository()
    service = IncidentService(lambda: repository_factory_for(repository))

    assert service.triage_incident(
        "INC-DIRECT", "HTTP 502 Bad Gateway en pasarela de pagos"
    ).strategy == "heuristic"


def test_factory_uses_agent_with_credentials_and_custom_repository(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(factory, "LangGraphTriageAgent", FakeAgentClass)
    FakeAgentClass.instances.clear()
    repository = FakeIncidentRepository()

    service = factory.create_incident_service(lambda: repository_factory_for(repository))

    assert len(FakeAgentClass.instances) == 1
    assert FakeAgentClass.instances[0].semantic_store is None
    assert service._duplicate_detector is None
    assert service.triage_incident(
        "INC-AGENT", "No se completan los cobros con tarjeta"
    ).strategy == "langgraph_agent"


INVALID_PROVIDER_OUTPUTS = [
    pytest.param({"parsed": None}, id="parsed-none"),
    pytest.param({"parsed": "not-a-decision"}, id="parsed-not-dict"),
    pytest.param(
        {"parsed": dict(VALID_DECISION), "parsing_error": ValueError("bad schema")},
        id="parsing-error",
    ),
    pytest.param({"error": RuntimeError("quota")}, id="provider-error"),
    pytest.param({"error": TimeoutError("generation timeout")}, id="provider-timeout"),
    pytest.param(
        {"parsed": {key: value for key, value in VALID_DECISION.items() if key != "rationale"}},
        id="missing-field",
    ),
    pytest.param(
        {"parsed": {**VALID_DECISION, "severity": 0}}, id="wrong-field-type",
    ),
    pytest.param(
        {"parsed": {**VALID_DECISION, "severity": "P9"}}, id="unknown-severity",
    ),
    pytest.param(
        {"parsed": {**VALID_DECISION, "component": "redis-cache"}}, id="unknown-component",
    ),
    pytest.param(
        {"parsed": {**VALID_DECISION, "recommended_team": "Unknown-Team"}},
        id="unknown-team",
    ),
    pytest.param(
        {"parsed": {**VALID_DECISION, "symptom": "   "}}, id="empty-symptom",
    ),
    pytest.param(
        {"parsed": {**VALID_DECISION, "rationale": ""}}, id="empty-rationale",
    ),
]


@pytest.mark.parametrize("llm_kwargs", INVALID_PROVIDER_OUTPUTS)
def test_bdd_005_03_fallback_on_provider_failure(llm_kwargs: dict[str, Any]) -> None:
    raw_text = "HTTP 502 Bad Gateway en pasarela de pagos"
    service = _agent_service(FakeStructuredLlm(**llm_kwargs))
    expected = classify_incident_report("INC-FB-1", raw_text)

    direct = service.triage_incident("INC-FB-1", raw_text)
    created = service.create_incident("Pagos caídos", raw_text, "INC-FB-2")

    assert direct.strategy == "heuristic_fallback"
    assert direct.similar_incident_ids == ()
    assert (
        direct.severity,
        direct.component,
        direct.recommended_team,
        direct.duplicate_group_key,
        direct.rationale,
        direct.consistency_ratio,
    ) == (
        expected.severity,
        expected.component,
        expected.recommended_team,
        expected.duplicate_group_key,
        expected.rationale,
        expected.consistency_ratio,
    )
    assert created.triage_strategy == "heuristic_fallback"
    assert created.similar_incident_ids == []
    assert (
        created.severity,
        created.component,
        created.recommended_team,
        created.duplicate_group_key,
        created.rationale,
        created.consistency_ratio,
    ) == (
        expected.severity,
        expected.component,
        expected.recommended_team,
        expected.duplicate_group_key,
        expected.rationale,
        expected.consistency_ratio,
    )


@pytest.mark.real_cli_composition
def test_bdd_005_03_without_credentials_uses_real_cli_factory(runner) -> None:
    from src.adapters.inbound.cli import app as cli_app

    raw_text = "HTTP 502 Bad Gateway en pasarela de pagos"
    triage = runner.invoke(cli_app, [
        "triage", "--incident-id", "INC-CLI-FB", "--raw-text", raw_text,
    ])
    create = runner.invoke(cli_app, [
        "create", "--title", "Pagos caídos", "--raw-text", raw_text,
        "--incident-id", "INC-CLI-FB-C",
    ])

    assert triage.exit_code == 0, triage.output
    triage_payload = json.loads(triage.output)
    assert triage_payload["strategy"] == "heuristic_fallback"
    assert triage_payload["similar_incident_ids"] == []
    assert create.exit_code == 0, create.output
    create_payload = json.loads(create.output)
    assert create_payload["triage_strategy"] == "heuristic_fallback"
    assert create_payload["similar_incident_ids"] == []


def test_bdd_005_02_historical_references() -> None:
    raw_text = "No se completan los cobros con tarjeta en el checkout"
    store = FakeSemanticStore(matches=[
        _match("INC-A", 0.91),
        _match("INC-B", 0.87, status="RESOLVED"),
        _match("INC-C", 0.80),
        _match("INC-A", 0.97),
        _match("INC-D", 0.75),
    ])
    service = _agent_service(FakeStructuredLlm.with_decision(), store=store)

    direct = service.triage_incident("INC-NEW", raw_text)
    created = service.create_incident("Cobros caídos", raw_text, "INC-NEW-2")

    assert direct.strategy == "langgraph_agent"
    assert direct.similar_incident_ids == ("INC-A", "INC-B", "INC-C")
    assert created.triage_strategy == "langgraph_agent"
    assert created.similar_incident_ids == ["INC-A", "INC-B", "INC-C"]
    assert store.calls[0] == {
        "query_text": raw_text,
        "limit": 3,
        "only_open": False,
        "exclude_incident_id": "INC-NEW",
        "min_similarity": 0.45,
    }


def test_retrieval_missing_empty_or_failed_keeps_agent_strategy() -> None:
    raw_text = "No se completan los cobros con tarjeta en el checkout"
    for store in (
        None,
        FakeSemanticStore(matches=[]),
        FakeSemanticStore(error=RuntimeError("network")),
    ):
        result = _agent_service(FakeStructuredLlm.with_decision(), store=store).triage_incident(
            "INC-NOHIST", raw_text,
        )
        assert result.strategy == "langgraph_agent"
        assert result.similar_incident_ids == ()


def test_retrieval_timeout_discards_late_result_and_releases_slot() -> None:
    raw_text = "No se completan los cobros con tarjeta en el checkout"
    blocked = FakeSemanticStore(matches=[_match("INC-LATE", 0.99)], block_event=Event())
    first = LangGraphTriageAgent(
        semantic_store=blocked,
        fallback=RuleBasedTriageClassifier("heuristic_fallback"),
        llm=FakeStructuredLlm.with_decision(),
        retrieval_timeout_seconds=0.01,
        llm_timeout_seconds=0.05,
    )

    timed_out = first.classify("INC-TIMEOUT", raw_text)

    assert timed_out.strategy == "langgraph_agent"
    assert timed_out.similar_incident_ids == ()
    assert blocked.search_started.is_set()
    blocked.block_event.set()
    assert _wait_for_retrieval_slot(), "el permiso del semáforo no se liberó tras el timeout"

    later_store = FakeSemanticStore(matches=[_match("INC-AFTER-HIST", 0.93)])
    later = LangGraphTriageAgent(
        semantic_store=later_store,
        fallback=RuleBasedTriageClassifier("heuristic_fallback"),
        llm=FakeStructuredLlm.with_decision(),
        retrieval_timeout_seconds=0.2,
        llm_timeout_seconds=0.05,
    )
    recovered = later.classify("INC-AFTER", raw_text)

    assert recovered.similar_incident_ids == ("INC-AFTER-HIST",)
    assert _wait_for_retrieval_slot()


def test_retrieval_semaphore_busy_skips_history_without_thread() -> None:
    raw_text = "No se completan los cobros con tarjeta en el checkout"
    store = FakeSemanticStore(matches=[_match("INC-BUSY", 0.95)])
    service = _agent_service(FakeStructuredLlm.with_decision(), store=store)
    baseline = {
        thread.ident for thread in threading.enumerate()
        if thread.name == "incidentops-triage-retrieval"
    }

    acquired = agent_module.RETRIEVAL_SEMAPHORE.acquire(blocking=False)
    assert acquired
    try:
        result = service.triage_incident("INC-BUSY", raw_text)
    finally:
        agent_module.RETRIEVAL_SEMAPHORE.release()

    assert result.strategy == "langgraph_agent"
    assert result.similar_incident_ids == ()
    assert store.calls == []
    active = {
        thread.ident for thread in threading.enumerate()
        if thread.name == "incidentops-triage-retrieval"
    }
    assert active == baseline


def test_retrieval_success_releases_slot_without_accumulating_threads() -> None:
    raw_text = "No se completan los cobros con tarjeta en el checkout"
    store = FakeSemanticStore(matches=[_match("INC-OK", 0.95)])
    service = _agent_service(FakeStructuredLlm.with_decision(), store=store)

    for index in range(5):
        result = service.triage_incident(f"INC-SEQ-{index}", raw_text)
        assert result.similar_incident_ids == ("INC-OK",)
        assert _wait_for_retrieval_slot()
    active = [
        thread for thread in threading.enumerate()
        if thread.name == "incidentops-triage-retrieval"
    ]
    assert active == []


def test_fallback_after_successful_retrieval_clears_references() -> None:
    raw_text = "No se completan los cobros con tarjeta en el checkout"
    store = FakeSemanticStore(matches=[_match("INC-HIST", 0.92)])
    service = _agent_service(FakeStructuredLlm(error=RuntimeError("quota")), store=store)

    result = service.triage_incident("INC-FB-HIST", raw_text)

    assert result.strategy == "heuristic_fallback"
    assert result.similar_incident_ids == ()
    assert store.calls == [{
        "query_text": raw_text,
        "limit": 3,
        "only_open": False,
        "exclude_incident_id": "INC-FB-HIST",
        "min_similarity": 0.45,
    }]


def test_factory_wires_store_only_for_postgres(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost/incidentops")
    monkeypatch.setattr(factory, "LangGraphTriageAgent", FakeAgentClass)
    monkeypatch.setattr(factory, "PgVectorIncidentSemanticStore", FakeStoreClass)
    FakeAgentClass.instances.clear()
    FakeStoreClass.instances.clear()
    FakeStoreClass.fail = False

    service = factory.create_incident_service()

    assert len(FakeStoreClass.instances) == 1
    assert FakeStoreClass.instances[0].dsn == "postgresql://user:pass@localhost/incidentops"
    assert len(FakeAgentClass.instances) == 1
    assert FakeAgentClass.instances[0].semantic_store is FakeStoreClass.instances[0]
    assert service._semantic_store is FakeStoreClass.instances[0]


def test_factory_keeps_agent_without_history_when_store_fails(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost/incidentops")
    monkeypatch.setattr(factory, "LangGraphTriageAgent", FakeAgentClass)
    monkeypatch.setattr(factory, "PgVectorIncidentSemanticStore", FakeStoreClass)
    FakeAgentClass.instances.clear()
    FakeStoreClass.instances.clear()
    FakeStoreClass.fail = True
    try:
        service = factory.create_incident_service()
    finally:
        FakeStoreClass.fail = False

    assert len(FakeAgentClass.instances) == 1
    assert FakeAgentClass.instances[0].semantic_store is None
    assert service._semantic_store is None
    assert service._duplicate_detector is not None


def test_pgvector_store_connects_with_timeout_offline(monkeypatch) -> None:
    class FakeEmbeddings:
        def embed_documents(self, texts: list[str], **kwargs: Any) -> list[list[float]]:
            return [[1.0] * 768 for _ in texts]

        def embed_query(self, text: str, **kwargs: Any) -> list[float]:
            return [1.0] * 768

    connection = FakePsycopgConnection(rows=[
        ("INC-HIST", "Histórico", "payments-gateway", "OPEN", 0.91, "fragmento"),
    ])
    connector = FakePsycopgConnect(connection=connection)
    monkeypatch.setattr(store_module.psycopg, "connect", connector)
    monkeypatch.setattr(store_module, "register_vector", lambda conn: None)
    store = store_module.PgVectorIncidentSemanticStore(
        "postgresql://user:pass@localhost/incidentops", embeddings=FakeEmbeddings(),
    )

    store.index_incident(
        "INC-NEW", "Nuevo", "No se completan los cobros", "payments-gateway", "OPEN",
    )
    matches = store.search_similar("cobros con tarjeta", limit=3, only_open=False)

    assert [item.incident_id for item in matches] == ["INC-HIST"]
    assert len(connector.calls) == 2
    assert all(call["dsn"] == "postgresql://user:pass@localhost/incidentops" for call in connector.calls)
    assert all(call["connect_timeout"] == 5 for call in connector.calls)


TRIAGE_INVALID_INPUTS = [
    pytest.param({"incident_id": "", "raw_text": "reporte válido"}, id="empty-id"),
    pytest.param({"incident_id": "   ", "raw_text": "reporte válido"}, id="blank-id"),
    pytest.param({"incident_id": "INC-X", "raw_text": ""}, id="empty-raw"),
    pytest.param({"incident_id": "INC-X", "raw_text": "   "}, id="blank-raw"),
]

CREATE_INVALID_INPUTS = [
    pytest.param({"title": "T", "raw_text": "", "incident_id": "INC-X"}, id="empty-raw"),
    pytest.param({"title": "T", "raw_text": "   ", "incident_id": "INC-X"}, id="blank-raw"),
    pytest.param({"title": "T", "raw_text": "válido", "incident_id": ""}, id="empty-id"),
    pytest.param({"title": "T", "raw_text": "válido", "incident_id": "   "}, id="blank-id"),
]


def _spy_service() -> tuple[IncidentService, SpyIncidentRepository, SpyTriageClassifier]:
    repository = SpyIncidentRepository()
    classifier = SpyTriageClassifier()
    service = IncidentService(
        lambda: repository_factory_for(repository),
        triage_classifier=classifier,
    )
    return service, repository, classifier


def test_bdd_005_04_early_validation(
    cli_service_override, runner,
) -> None:
    service, repository, classifier = _spy_service()
    cli_service_override(service)
    with TestClient(create_app(service_factory=lambda: service)) as client:
        for params in TRIAGE_INVALID_INPUTS:
            body = params.values[0]
            incident_id, raw_text = body["incident_id"], body["raw_text"]
            assert client.post("/api/v1/incidents/triage", json=body).status_code == 422
            cli = runner.invoke(
                cli_app, ["triage", "--incident-id", incident_id, "--raw-text", raw_text],
            )
            assert cli.exit_code == 1, cli.output
            with pytest.raises(ValidationError):
                build_tools(service)["triage_incident"](incident_id, raw_text)

        for params in CREATE_INVALID_INPUTS:
            body = params.values[0]
            title, raw_text = body["title"], body["raw_text"]
            incident_id = body["incident_id"]
            assert client.post("/api/v1/incidents", json=body).status_code == 422
            cli = runner.invoke(
                cli_app,
                [
                    "create", "--title", title, "--raw-text", raw_text,
                    "--incident-id", incident_id,
                ],
            )
            assert cli.exit_code == 1, cli.output
            with pytest.raises(ValidationError):
                build_tools(service)["create_incident"](title, raw_text, incident_id)

    assert classifier.calls == []
    assert repository.save_calls == 0
    assert repository.open_calls == 0


@pytest.mark.parametrize(
    "kwargs",
    [
        pytest.param({"title": "", "raw_text": "válido"}, id="empty-title"),
        pytest.param({"title": "T", "raw_text": ""}, id="empty-raw"),
        pytest.param({"title": "T", "raw_text": "válido", "status": "CLOSED"}, id="bad-status"),
        pytest.param(
            {"title": "T", "raw_text": "válido", "created_at": "not-a-date"}, id="bad-date",
        ),
        pytest.param(
            {"title": "T", "raw_text": "válido", "incident_id": ""}, id="empty-id",
        ),
    ],
)
def test_create_validation_precedes_repository(kwargs: dict[str, Any]) -> None:
    def exploding_factory():
        raise AssertionError("el repositorio no debe abrirse con entradas inválidas")

    classifier = SpyTriageClassifier()
    service = IncidentService(exploding_factory, triage_classifier=classifier)

    with pytest.raises(ValidationError):
        service.create_incident(**kwargs)
    assert classifier.calls == []


def test_create_generates_id_only_for_none() -> None:
    service, repository, classifier = _spy_service()

    created = service.create_incident("Título", "HTTP 502 en pagos")

    assert re.fullmatch(r"INC-[0-9A-F]{8}", created.incident_id)
    assert len(classifier.calls) == 1
    assert classifier.calls[0][0] == created.incident_id
    assert repository.save_calls == 1


@pytest.mark.parametrize("incident_id", ["", "   ", 123, object()])
def test_create_rejects_invalid_identifier_types(incident_id: Any) -> None:
    service, _, classifier = _spy_service()

    with pytest.raises(ValidationError):
        service.create_incident("Título", "reporte válido", incident_id)
    assert classifier.calls == []


CLASSIFICATION_FIELDS = (
    "severity", "component", "recommended_team", "duplicate_group_key",
)
TRIAGE_ONLY_FIELDS = {"strategy", "similar_incident_ids"}
CREATE_ONLY_FIELDS = {"triage_strategy", "similar_incident_ids"}


def _without_volatile(payload: dict[str, Any], *fields: str) -> dict[str, Any]:
    return {key: value for key, value in payload.items() if key not in fields}


def test_bdd_005_05_interface_parity(cli_service_override, runner) -> None:
    raw_text = "No se completan los cobros con tarjeta en el checkout"
    store = FakeSemanticStore(matches=[
        _match("INC-HIST-1", 0.94),
        _match("INC-HIST-2", 0.88, status="RESOLVED"),
    ])
    service = _agent_service(FakeStructuredLlm.with_decision(), store=store)
    cli_service_override(service)

    with TestClient(create_app(service_factory=lambda: service)) as client:
        rest_triage = client.post(
            "/api/v1/incidents/triage",
            json={"incident_id": "INC-REST-T", "raw_text": raw_text},
        )
        rest_create = client.post(
            "/api/v1/incidents",
            json={
                "title": "Cobros caídos", "raw_text": raw_text,
                "incident_id": "INC-REST-C",
            },
        )

    cli_triage = runner.invoke(cli_app, [
        "triage", "--incident-id", "INC-CLI-T", "--raw-text", raw_text,
    ])
    cli_create = runner.invoke(cli_app, [
        "create", "--title", "Cobros caídos", "--raw-text", raw_text,
        "--incident-id", "INC-CLI-C",
    ])
    tools = build_tools(service)
    mcp_triage = tools["triage_incident"]("INC-MCP-T", raw_text)
    mcp_create = tools["create_incident"]("Cobros caídos", raw_text, "INC-MCP-C")

    assert rest_triage.status_code == 200
    assert rest_create.status_code == 201
    assert cli_triage.exit_code == 0, cli_triage.output
    assert cli_create.exit_code == 0, cli_create.output

    triage_payloads = [
        rest_triage.json(), json.loads(cli_triage.output), mcp_triage,
    ]
    create_payloads = [
        rest_create.json(), json.loads(cli_create.output), mcp_create,
    ]
    expected_triage = {
        "severity": "P0",
        "component": "payments-gateway",
        "recommended_team": "Backend-Core",
        "duplicate_group_key": "payments-gateway:HTTP 502 en pasarela de pagos",
        "strategy": "langgraph_agent",
        "similar_incident_ids": ["INC-HIST-1", "INC-HIST-2"],
    }
    for payload in triage_payloads:
        assert {key: payload[key] for key in CLASSIFICATION_FIELDS} == {
            key: expected_triage[key] for key in CLASSIFICATION_FIELDS
        }
        assert payload["strategy"] == "langgraph_agent"
        assert payload["similar_incident_ids"] == ["INC-HIST-1", "INC-HIST-2"]
        assert "triage_strategy" not in payload
        assert "raw_text" not in payload

    expected_create = {
        "severity": "P0",
        "component": "payments-gateway",
        "recommended_team": "Backend-Core",
        "duplicate_group_key": "payments-gateway:HTTP 502 en pasarela de pagos",
        "triage_strategy": "langgraph_agent",
        "similar_incident_ids": ["INC-HIST-1", "INC-HIST-2"],
    }
    for payload in create_payloads:
        assert {key: payload[key] for key in CLASSIFICATION_FIELDS} == {
            key: expected_create[key] for key in CLASSIFICATION_FIELDS
        }
        assert payload["triage_strategy"] == "langgraph_agent"
        assert payload["similar_incident_ids"] == ["INC-HIST-1", "INC-HIST-2"]
        assert "strategy" not in payload
        assert "raw_text" not in payload

    assert len({payload["incident_id"] for payload in triage_payloads}) == 3
    assert len({payload["incident_id"] for payload in create_payloads}) == 3


def test_references_do_not_change_lifecycle_duplicates_or_persistence() -> None:
    raw_text = "No se completan los cobros con tarjeta en el checkout"
    repository = FakeIncidentRepository()
    store = FakeSemanticStore(matches=[_match("INC-HIST", 0.93)])
    service = _agent_service(
        FakeStructuredLlm.with_decision(), store=store, repository=repository,
    )

    created = service.create_incident("Cobros caídos", raw_text, "INC-LIFE")
    stored = repository.get_incident("INC-LIFE")
    sla = service.evaluate_incident_sla("INC-LIFE", created.created_at)

    assert created.is_duplicate is False
    assert created.duplicate_of == []
    assert created.status == "OPEN"
    assert stored.status == "OPEN"
    assert stored.severity == created.severity
    assert sla.incident_id == "INC-LIFE"
    assert sla.allowed_minutes > 0
