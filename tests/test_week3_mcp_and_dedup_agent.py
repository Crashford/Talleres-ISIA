"""Regresión y aceptación Semana 3: sin Gemini ni Docker."""
import asyncio
import json
import math
from xml.etree import ElementTree
from contextlib import contextmanager
from pathlib import Path

import pytest

from src.adapters.inbound.mcp_server import build_tools, create_mcp_server
from src.adapters.outbound.langgraph_duplicate_detector import (
    HeuristicDuplicateDetector, LangGraphDuplicateDetector, Verification,
)
from src.application.services import IncidentService, ValidationError
from src.domain.models import SimilarIncidentMatch


class MemoryRepository:
    def __init__(self):
        self.items = {}

    def save_incident(self, incident):
        if incident.incident_id in self.items:
            return False
        self.items[incident.incident_id] = incident
        return True

    def supports_persistent_writes(self):
        return True

    def get_incident(self, incident_id):
        return self.items.get(incident_id)

    def check_health(self):
        return True

    def list_active_incidents(self, component_filter=None):
        return [item for item in self.items.values()
                if item.status in ("OPEN", "IN_PROGRESS")
                and (component_filter is None or item.component == component_filter)]

    def find_open_duplicates(self, duplicate_group_key, incident_id):
        return sorted(item.incident_id for item in self.items.values()
                      if item.incident_id != incident_id
                      and item.status in ("OPEN", "IN_PROGRESS", "ESCALATION_REQUIRED")
                      and item.duplicate_group_key == duplicate_group_key)


class MemorySemanticStore:
    def __init__(self):
        self.items = {}
        self.fail_search = False
        self.fail_index = False

    @staticmethod
    def vector(text):
        text = text.lower()
        return (float(any(word in text for word in ("pago", "tarjeta", "compras", "checkout"))),
                float("redis" in text), float("certificado" in text))

    @classmethod
    def cosine(cls, a, b):
        x, y = cls.vector(a), cls.vector(b)
        denominator = math.sqrt(sum(i*i for i in x) * sum(i*i for i in y))
        return sum(i*j for i, j in zip(x, y)) / denominator if denominator else 0.0

    def index_incident(self, incident_id, title, raw_text, component, status):
        if self.fail_index:
            raise RuntimeError("simulated quota")
        self.items[incident_id] = (title, raw_text, component, status)

    def search_similar(self, query_text, limit=5, only_open=True,
                       exclude_incident_id=None, min_similarity=0.45):
        if self.fail_search:
            raise RuntimeError("simulated network")
        matches = []
        for ident, (title, raw, component, status) in self.items.items():
            if ident == exclude_incident_id or (only_open and status == "RESOLVED"):
                continue
            score = self.cosine(query_text, f"{title} {raw}")
            if score >= min_similarity:
                matches.append(SimilarIncidentMatch(ident, title, component, status, score, raw))
        return sorted(matches, key=lambda item: (-item.similarity_score, item.incident_id))[:limit]


class FakeVerifier:
    def __init__(self, ids=(), fail=False):
        self.ids, self.fail, self.calls = list(ids), fail, 0

    def invoke(self, messages):
        self.calls += 1
        assert ElementTree.fromstring(messages[1][1]).find("candidates") is not None
        if self.fail:
            raise TimeoutError("simulated")
        return Verification(duplicate_ids=self.ids, rationale="deterministic test")


@pytest.fixture
def setup_agent():
    repo = MemoryRepository()

    @contextmanager
    def factory():
        yield repo

    store = MemorySemanticStore()
    verifier = FakeVerifier()
    agent = LangGraphDuplicateDetector(store, HeuristicDuplicateDetector(factory), verifier)
    return repo, store, verifier, agent, IncidentService(factory, store, agent), factory


PAYMENT = "URGENTE: El gateway de pagos devuelve HTTP 502 Bad Gateway en cobros con tarjeta."
PARAPHRASE = "Los clientes reportan que no pueden completar compras con tarjeta en la tienda web desde hace 10 minutos."


def test_lexical_baseline_via_mcp(setup_agent):
    *_, factory = setup_agent
    tools = build_tools(IncidentService(factory))
    samples = json.loads((Path(__file__).resolve().parents[1] / "data/sample_incidents.json").read_text(encoding="utf-8"))
    for sample in samples:
        tools["create_incident"](sample["id"], sample["raw_text"], sample["id"], sample["created_at"])
    assert tools["get_active_incidents_summary"]()["total_active"] == len(samples)
    literal = tools["create_incident"]("Error 502", PAYMENT, "INC-3101")
    paraphrase = tools["create_incident"]("Fallo checkout", PARAPHRASE, "INC-3102")
    assert {"INC-1001", "INC-1006"} <= set(literal["duplicate_of"])
    assert paraphrase["is_duplicate"] is False


def test_paraphrased_duplicate_and_mcp_search(setup_agent):
    _, _, verifier, _, service, _ = setup_agent
    tools = build_tools(service)
    assert len(tools) == 6
    registered = {tool.name for tool in asyncio.run(create_mcp_server(service).list_tools())}
    assert registered == {
        "triage_incident",
        "create_incident",
        "get_active_incidents_summary",
        "evaluate_incident_sla",
        "check_health",
        "search_similar_incidents",
    }
    first = tools["create_incident"]("Error 502 en pasarela de pagos", PAYMENT, "INC-3201")
    assert not first["is_duplicate"] and verifier.calls == 0
    assert isinstance(first["created_at"], str)
    verifier.ids = ["INC-3201", "INVENTED"]
    second = tools["create_incident"]("Fallo al finalizar compra en checkout", PARAPHRASE, "INC-3202")
    assert second["is_duplicate"] and second["duplicate_of"] == ["INC-3201"]
    assert verifier.calls == 1
    matches = tools["search_similar_incidents"]("no pasan los pagos con tarjeta en checkout")["matches"]
    assert {match["incident_id"] for match in matches} == {"INC-3201", "INC-3202"}
    assert tools["check_health"]()["status"] == "ok"


def test_semantic_false_positive_redis(setup_agent):
    _, store, verifier, agent, _, _ = setup_agent
    store.index_incident("REDIS-1", "Redis timeout", "Timeout del pool Redis", "redis", "OPEN")
    result = agent.detect_open_duplicates("REDIS-2", "Redis memoria", "Redis rechaza JWT por memoria llena", "")
    assert result.candidate_ids == ["REDIS-1"]
    assert result.strategy == "semantic_llm_verified" and not result.is_duplicate
    assert verifier.calls == 1


def test_short_circuit_without_llm(setup_agent):
    _, _, verifier, agent, _, _ = setup_agent
    result = agent.detect_open_duplicates("INC-X", "Certificado", "Certificado TLS vence", "")
    assert result.strategy == "semantic_short_circuit"
    assert result.duplicate_of == [] and verifier.calls == 0


@pytest.mark.parametrize("failure", ["llm", "store"])
def test_fallback_on_failure(setup_agent, failure):
    _, store, verifier, agent, service, _ = setup_agent
    first = service.create_incident("Error 502", PAYMENT, "INC-A")
    verifier.fail = failure == "llm"
    store.fail_search = failure == "store"
    result = agent.detect_open_duplicates("INC-B", "Error 502", PAYMENT, first.duplicate_group_key)
    assert result.strategy == "heuristic_fallback"
    assert result.duplicate_of == ["INC-A"]


def test_index_failure_preserves_incident(setup_agent, caplog):
    repo, store, _, _, service, _ = setup_agent
    store.fail_index = True
    assert service.create_incident("Error 502", PAYMENT, "INC-KEEP").incident_id == "INC-KEEP"
    assert repo.get_incident("INC-KEEP") is not None
    assert "Indexación semántica fallida" in caplog.text


@pytest.mark.parametrize("query,limit", [("", 5), ("Redis", 0)])
def test_search_validation(setup_agent, query, limit):
    *_, service, _ = setup_agent
    with pytest.raises(ValidationError):
        build_tools(service)["search_similar_incidents"](query, limit)


def test_search_without_store(setup_agent):
    *_, factory = setup_agent
    with pytest.raises(RuntimeError, match="no configurado"):
        build_tools(IncidentService(factory))["search_similar_incidents"]("Redis")
