"""Práctica guiada Semana 4: pruebas sin Docker, Gemini ni servidor MLflow."""

import json
from collections import Counter
from types import SimpleNamespace

import pytest
from mlflow.entities import Feedback

from evals import seed_corpus
from evals.inspect_eval import render_experiment_markdown, trace_to_case
from evals.run_dedup_eval import DATASET_PATH, build_predict_fn, load_dedup_dataset
from evals.scorers import dedup_scorers
from src.domain.models import DuplicateDetectionResult


DSN = "postgresql://incidentops:incidentops@127.0.0.1:5433/incidentops_eval"


def test_load_seed_corpus():
    rows = seed_corpus.load_seed_corpus()
    assert len(rows) == 8
    assert [row.incident.incident_id for row in rows] == list(seed_corpus.CANONICAL_IDS)
    assert all(row.incident.status == "OPEN" and row.raw_text for row in rows)
    assert rows[0].incident.duplicate_group_key == "payments-gateway:http-502-outage"
    assert rows[2].incident.duplicate_group_key == "reporting-api:slow-large-dataset-over-3s"


def test_seed_with_memory_doubles():
    saved, indexed = [], []
    repo = SimpleNamespace(save_incident=lambda incident: saved.append(incident.incident_id) or True)
    store = SimpleNamespace(index_incident=lambda incident_id, *args: indexed.append(incident_id))
    ids = seed_corpus.seed_eval_corpus(repo, store)
    assert ids == saved == indexed == list(seed_corpus.CANONICAL_IDS)


def test_valid_eval_url(monkeypatch):
    monkeypatch.setenv("EVAL_DATABASE_URL", DSN)
    assert seed_corpus.resolve_eval_database_url() == DSN


@pytest.mark.parametrize("dsn", [
    "", "sqlite:///:memory:", "postgresql://localhost:5432/incidentops",
    "postgresql://localhost:5433/incidentops", "postgresql://localhost:5432/incidentops_eval",
    "postgresql://localhost:5433/incidentops_eval?dbname=incidentops",
])
def test_reject_unsafe_eval_url(monkeypatch, dsn):
    monkeypatch.setenv("EVAL_DATABASE_URL", dsn)
    with pytest.raises(ValueError):
        seed_corpus.resolve_eval_database_url()


def test_reject_same_database_alias(monkeypatch):
    monkeypatch.setenv("EVAL_DATABASE_URL", DSN)
    monkeypatch.setenv("DATABASE_URL", "postgresql://other@localhost:5433/incidentops_eval")
    with pytest.raises(ValueError):
        seed_corpus.resolve_eval_database_url()


def test_reset_guards_before_connect(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("No debe conectarse a PostgreSQL operativo")
    monkeypatch.setattr(seed_corpus.psycopg, "connect", forbidden)
    with pytest.raises(ValueError):
        seed_corpus.reset_eval_tables("postgresql://localhost:5432/incidentops")


def test_golden_dataset_balance_and_schema():
    cases = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    assert len(cases) == 8
    assert len({case["case_id"] for case in cases}) == 8
    assert Counter(case["category"] for case in cases) == {
        "duplicado_lexico": 2, "duplicado_parafraseado": 2,
        "trampa_falso_positivo": 2, "incidente_unico": 2,
    }
    for case in cases:
        assert set(case) == {"case_id", "category", "inputs", "expectations"}
        assert set(case["inputs"]) == {"incident_id", "title", "raw_text", "duplicate_group_key"}
        exp = case["expectations"]
        assert set(exp) == {"is_duplicate", "duplicate_of", "expected_agent_strategy", "notes"}
        assert exp["is_duplicate"] == bool(exp["duplicate_of"])
        assert set(exp["duplicate_of"]) <= set(seed_corpus.CANONICAL_IDS)
    assert {case["inputs"]["incident_id"] for case in cases}.isdisjoint(seed_corpus.CANONICAL_IDS)
    assert len(load_dedup_dataset()) == 8


@pytest.mark.parametrize("actual,expected,verdict", [
    ([ "INC-1001", "INC-1003"], ["INC-1003", "INC-1001"], "yes"),
    (["INC-1001"], ["INC-1003"], "no"),
    ([], [], "yes"),
    ([], ["INC-1001"], "no"),
])
def test_exact_scorer(actual, expected, verdict):
    result = dedup_scorers.duplicate_decision_exact(
        outputs={"is_duplicate": bool(actual), "duplicate_of": actual},
        expectations={"is_duplicate": bool(expected), "duplicate_of": expected},
    )
    assert isinstance(result, Feedback)
    assert result.value == verdict and result.rationale


@pytest.mark.parametrize("actual,expected,verdict", [
    ("semantic_short_circuit", "semantic_short_circuit", "yes"),
    ("langgraph_semantic_agent", "langgraph_semantic_agent", "yes"),
    ("heuristic_fallback", "langgraph_semantic_agent", "no"),
    ("langgraph_semantic_agent", "semantic_short_circuit", "no"),
])
def test_strategy_scorer(actual, expected, verdict):
    result = dedup_scorers.short_circuit_strategy(
        outputs={"strategy": actual}, expectations={"expected_agent_strategy": expected},
    )
    assert isinstance(result, Feedback) and result.value == verdict


def test_judge_configuration_without_network(monkeypatch):
    captured = {}
    sentinel = object()

    def fake_judge(**kwargs):
        captured.update(kwargs)
        return sentinel

    monkeypatch.setattr(dedup_scorers, "make_judge", fake_judge)
    assert dedup_scorers.build_dedup_rationale_judge("gemini-2.5-flash") is sentinel
    assert captured["model"] == "gemini:/gemini-2.5-flash"
    assert captured["generate_rationale_first"] is True
    assert all("{{ " + name + " }}" in captured["instructions"] for name in ("inputs", "outputs", "expectations"))


def test_predict_fn_preserves_native_strategy():
    detector = SimpleNamespace(detect_open_duplicates=lambda *args: DuplicateDetectionResult(
        True, ["INC-1001"], "semantic_llm_verified", "Mismo fallo", ["INC-1001"],
    ))
    result = build_predict_fn(detector)(incident_id="INC-1006", title="Pago",
                                       raw_text="HTTP 502", duplicate_group_key="x")
    assert result["strategy"] == "langgraph_semantic_agent"
    assert result["native_strategy"] == "semantic_llm_verified"


def test_render_experiment_markdown():
    trace = SimpleNamespace(
        data=SimpleNamespace(request='{"incident_id":"INC-1006"}',
                             response='{"rationale":"Mismo fallo","is_duplicate":true}'),
        info=SimpleNamespace(trace_id="tr-test", assessments=[
            Feedback(name="duplicate_decision_exact", value="yes", rationale="IDs correctos"),
        ]),
    )
    report = render_experiment_markdown("incidentops-dedup-evals", [{
        "name": "dedup_langgraph_agent", "run_id": "run-test",
        "metrics": {"duplicate_decision_exact/mean": 1.0},
        "cases": [trace_to_case(trace)],
    }])
    for expected in ("duplicate_decision_exact/mean", "1.0000", "INC-1006",
                     "Mismo fallo", "IDs correctos", "yes"):
        assert expected in report
