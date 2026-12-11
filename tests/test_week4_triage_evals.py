"""Pruebas offline de H006: dataset, scorers, juez, evidencias y runner.

Ninguna prueba requiere Gemini, Internet, Docker, PostgreSQL real ni un
servidor MLflow activo. Todo se apoya en dobles de prueba y monkeypatch.
"""

import copy
import inspect
import json
import os
import re
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

import pytest
from mlflow.entities import Feedback

REPO_ROOT = Path(__file__).resolve().parents[1]
GOLDEN_PATH = REPO_ROOT / "evals" / "datasets" / "triage_golden.json"

REFERENCE_LABELS = [
    ("TRIAGE-01", "HTTP 502 en gateway de pagos con tarjeta", "P0", "Backend-Core"),
    ("TRIAGE-02", 'Cuenta personal bloqueada que menciona "hoy mismo"', "P2", "Security-IAM"),
    ("TRIAGE-03", "Dashboard histórico tarda 4.5 segundos con más de 10.000 órdenes", "P2", "Backend-Core"),
    ("TRIAGE-04", "Solicitud estética de cambio de color del botón exportar CSV", "P3", "Backend-Core"),
    ("TRIAGE-05", "PostgreSQL primario al 94% de conexiones con timeouts", "P1", "Data-DBA"),
    ("TRIAGE-06", "Fuga de información entre empresas al alterar company_id en URL PDF, vulnerabilidad IDOR", "P0", "Security-IAM"),
    ("TRIAGE-07", "Rotación programada de certificado TLS en staging que vence en 14 días", "P3", "Platform-SRE"),
    ("TRIAGE-08", "Usuarios no pueden finalizar compras con tarjeta en checkout, sin mencionar HTTP 502", "P0", "Backend-Core"),
    ("TRIAGE-09", "Reincidencia de fallos de cobro en carrito retail y checkout", "P0", "Backend-Core"),
    ("TRIAGE-10", "Ingress de Kubernetes en producción con timeouts frecuentes en el 35% de peticiones", "P1", "Platform-SRE"),
]
SEVERITIES = {"P0", "P1", "P2", "P3"}
TEAMS = {"Backend-Core", "Platform-SRE", "Data-DBA", "Security-IAM"}
EVAL_DSN = "postgresql://incidentops:super-secret@127.0.0.1:5433/incidentops_eval"


# ---------------------------------------------------------------------------
# Dobles compartidos
# ---------------------------------------------------------------------------


class FakeSemanticStore:
    """Almacén semántico en memoria; nunca usa red ni base de datos."""

    def __init__(self, matches=None, error=None):
        self.calls = []
        self.indexed = []
        self._matches = list(matches or [])
        self._error = error

    def index_incident(self, *args, **kwargs):
        self.indexed.append((args, kwargs))
        return None

    def search_similar(
        self, query_text, limit=5, only_open=True,
        exclude_incident_id=None, min_similarity=0.45,
    ):
        self.calls.append({
            "query_text": query_text,
            "limit": limit,
            "only_open": only_open,
            "exclude_incident_id": exclude_incident_id,
            "min_similarity": min_similarity,
        })
        if self._error is not None:
            raise self._error
        return self._matches


class FakeStructuredLlm:
    """LLM estructurado determinista; no contacta a ningún proveedor."""

    def __init__(self, decision=None, error=None):
        self.decision = decision
        self.error = error
        self.calls = []

    def with_structured_output(self, schema, include_raw=True):
        return self

    def invoke(self, messages):
        self.calls.append(messages)
        if self.error is not None:
            raise self.error
        return {"parsed": self.decision, "parsing_error": None}


class _FakeRun:
    def __init__(self, run_id):
        self.info = SimpleNamespace(run_id=run_id)


class _FakeRunContext:
    def __init__(self, run):
        self.run = run

    def __enter__(self):
        return self.run

    def __exit__(self, *exc_info):
        return False


class FakeMlflow:
    """Cliente MLflow mínimo en memoria; no arranca servidor."""

    def __init__(self, metrics=None, result_df=None, fail_tracking=False):
        self.metrics = dict(metrics or {})
        self.result_df = result_df
        self.fail_tracking = fail_tracking
        self.tracking_uri = None
        self.experiment = None
        self.runs = []
        self.params = []
        self.logged_metrics = []
        self.evaluations = []
        self.genai = SimpleNamespace(evaluate=self._evaluate)

    def set_tracking_uri(self, uri):
        if self.fail_tracking:
            raise RuntimeError("MLflow no disponible")
        self.tracking_uri = uri

    def set_experiment(self, name):
        self.experiment = name

    def start_run(self, run_name=None):
        run = _FakeRun(f"run-{run_name or len(self.runs)}")
        self.runs.append(run)
        return _FakeRunContext(run)

    def log_params(self, params):
        self.params.append(dict(params))

    def log_metrics(self, metrics, step=None):
        self.logged_metrics.append(dict(metrics))

    def _evaluate(self, data, predict_fn, scorers):
        self.evaluations.append({"data": data, "predict_fn": predict_fn, "scorers": list(scorers)})
        outputs = [predict_fn(**record["inputs"]) for record in data]
        return SimpleNamespace(metrics=dict(self.metrics), result_df=self.result_df, outputs=outputs)


def make_match(incident_id, score=0.9):
    from src.domain.models import SimilarIncidentMatch
    return SimilarIncidentMatch(
        incident_id=incident_id, title=f"Histórico {incident_id}",
        component="payments-gateway", status="OPEN",
        similarity_score=score, snippet=f"Snippet {incident_id}",
    )


class StubClassifier:
    """Clasificador controlado para el runner; opcionalmente recupera contexto."""

    def __init__(self, store=None, strategy="langgraph_agent", severity="P0",
                 team="Backend-Core", ids=("INC-1001",)):
        self.store = store
        self.strategy = strategy
        self.severity = severity
        self.team = team
        self.ids = tuple(ids)

    def classify(self, incident_id, raw_text):
        if self.store is not None:
            self.store.search_similar(
                raw_text, limit=3, only_open=False,
                exclude_incident_id=incident_id, min_similarity=0.45,
            )
        from src.domain.models import TriageResult
        return TriageResult(
            incident_id=incident_id,
            severity=self.severity,
            component="payments-gateway",
            rationale="Justificación coherente con el reporte observado.",
            recommended_team=self.team,
            strategy=self.strategy,
            similar_incident_ids=self.ids if self.strategy == "langgraph_agent" else (),
        )


def fake_eval_environment():
    from evals.seed_corpus import CANONICAL_IDS
    delegate = FakeSemanticStore(matches=[make_match("INC-1001"), make_match("INC-1003", 0.7)])
    return SimpleNamespace(semantic_store=delegate, seeded_ids=list(CANONICAL_IDS))


# ---------------------------------------------------------------------------
# Constructores compartidos (alineados con data-model.md)
# ---------------------------------------------------------------------------


def build_golden_case(case_id="TRIAGE-01", raw_text="HTTP 502 en gateway de pagos con tarjeta",
                      severity="P0", team="Backend-Core", strategy="langgraph_agent"):
    from evals.models import GoldenCase
    return GoldenCase(
        case_id=case_id, incident_id=case_id, raw_text=raw_text,
        severity=severity, recommended_team=team,
        expected_agent_strategy=strategy,
    )


def build_prediction(**overrides):
    from evals.models import TriagePrediction
    values = {
        "incident_id": "TRIAGE-01", "severity": "P0",
        "component": "payments-gateway", "recommended_team": "Backend-Core",
        "rationale": "Coherente.", "strategy": "langgraph_agent",
        "similar_incident_ids": ["INC-1001"],
    }
    values.update(overrides)
    return TriagePrediction(**values)


def build_judge_verdict(**overrides):
    from evals.models import JudgeVerdict
    values = {
        "case_id": "TRIAGE-01", "value": "yes", "rationale": "Coherente.",
        "status": "evaluated", "judge_model": "gemini-2.5-flash",
        "judge_uri": "gemini:/gemini-2.5-flash",
    }
    values.update(overrides)
    return JudgeVerdict(**values)


def build_run_metadata(**overrides):
    from evals.models import RunMetadata
    values = {
        "experiment_name": "incidentops-triage-evals",
        "run_name": "triage_rules_baseline", "run_id": "run-1",
        "dataset_sha256": "abc123", "case_count": 10,
        "seed_ids": ["INC-1001", "INC-1002"], "eval_db_port": 5433,
    }
    values.update(overrides)
    return RunMetadata(**values)


def build_calibration_record(**overrides):
    from evals.models import HumanCalibrationRecord
    values = {
        "run_id": "run-1", "run_name": "triage_langgraph_agent",
        "judge_model": "gemini-2.5-flash", "judge_uri": "gemini:/gemini-2.5-flash",
        "judge_rubric_version": "h006-v1", "case_id": "TRIAGE-01",
        "judge_verdict": "yes", "human_verdict": "",
    }
    values.update(overrides)
    return HumanCalibrationRecord(**values)


# ---------------------------------------------------------------------------
# Fase 1 — Arnés
# ---------------------------------------------------------------------------


def test_harness_smoke():
    store = FakeSemanticStore(matches=[make_match("INC-1001")])
    assert store.search_similar("texto", exclude_incident_id="TRIAGE-01")[0].incident_id == "INC-1001"
    assert store.calls[0]["exclude_incident_id"] == "TRIAGE-01"
    llm = FakeStructuredLlm(decision={"severity": "P0"})
    assert llm.invoke([])["parsed"] == {"severity": "P0"}
    mlflow = FakeMlflow(metrics={"x/mean": 1.0})
    assert mlflow.genai.evaluate(data=[], predict_fn=lambda **kwargs: {}, scorers=[]).metrics == {"x/mean": 1.0}


def test_offline_guard():
    assert not os.getenv("GEMINI_API_KEY")
    assert not os.getenv("GOOGLE_API_KEY")
    store = FakeSemanticStore(matches=[])
    assert store.search_similar("x", exclude_incident_id="TRIAGE-01") == []
    assert store.indexed == []
    assert FakeMlflow().tracking_uri is None


# ---------------------------------------------------------------------------
# Fase 2 — Constructores compartidos
# ---------------------------------------------------------------------------


def test_shared_builders_align_with_data_model():
    case = build_golden_case()
    payload = case.to_dict()
    assert payload["case_id"] == payload["inputs"]["incident_id"] == "TRIAGE-01"
    assert payload["expectations"] == {
        "severity": "P0", "recommended_team": "Backend-Core",
        "expected_agent_strategy": "langgraph_agent",
    }
    prediction = build_prediction()
    assert prediction.to_dict()["severity"] == "P0"
    assert prediction.to_dict()["strategy"] == "langgraph_agent"
    verdict = build_judge_verdict()
    assert verdict.value == "yes" and verdict.status == "evaluated"
    metadata = build_run_metadata()
    assert metadata.run_id == "run-1" and metadata.dataset_sha256 == "abc123"
    record = build_calibration_record()
    assert record.run_id == "run-1" and record.human_verdict == ""


# ---------------------------------------------------------------------------
# US1 — Golden dataset
# ---------------------------------------------------------------------------


def test_bdd_006_01_golden_dataset_structure_and_coverage():
    from evals.run_triage_eval import load_triage_dataset

    cases = load_triage_dataset(GOLDEN_PATH)
    assert len(cases) == 10
    ids = [case["case_id"] for case in cases]
    assert ids == [label[0] for label in REFERENCE_LABELS]
    assert len(set(ids)) == 10
    assert {case["expectations"]["severity"] for case in cases} == SEVERITIES
    assert {case["expectations"]["recommended_team"] for case in cases} == TEAMS
    for case in cases:
        assert set(case) == {"case_id", "inputs", "expectations"}
        assert set(case["inputs"]) == {"incident_id", "raw_text"}
        assert set(case["expectations"]) == {
            "severity", "recommended_team", "expected_agent_strategy",
        }
        assert case["inputs"]["incident_id"] == case["case_id"]
        assert case["inputs"]["raw_text"].strip()
        assert case["expectations"]["expected_agent_strategy"] == "langgraph_agent"


def test_golden_dataset_reference_labels_are_immutable():
    from evals.run_triage_eval import load_triage_dataset

    cases = {case["case_id"]: case for case in load_triage_dataset(GOLDEN_PATH)}
    for case_id, text, severity, team in REFERENCE_LABELS:
        case = cases[case_id]
        assert case["inputs"]["raw_text"] == text
        assert case["expectations"]["severity"] == severity
        assert case["expectations"]["recommended_team"] == team
        assert case["expectations"]["expected_agent_strategy"] == "langgraph_agent"


def _valid_cases():
    from evals.run_triage_eval import load_triage_dataset
    return copy.deepcopy(load_triage_dataset(GOLDEN_PATH))


def _invalid_variants():
    variants = {}

    nine = _valid_cases()
    nine.pop()
    variants["nine_cases"] = nine

    extra = _valid_cases()
    extra.append(copy.deepcopy(extra[0]))
    extra[-1]["case_id"] = "TRIAGE-11"
    extra[-1]["inputs"]["incident_id"] = "TRIAGE-11"
    variants["extra_case"] = extra

    duplicate = _valid_cases()
    duplicate[1]["case_id"] = duplicate[0]["case_id"]
    duplicate[1]["inputs"]["incident_id"] = duplicate[0]["case_id"]
    variants["duplicate_ids"] = duplicate

    empty_text = _valid_cases()
    empty_text[0]["inputs"]["raw_text"] = "   "
    variants["empty_raw_text"] = empty_text

    empty_severity = _valid_cases()
    empty_severity[0]["expectations"]["severity"] = ""
    variants["empty_severity"] = empty_severity

    bad_severity = _valid_cases()
    bad_severity[0]["expectations"]["severity"] = "P9"
    variants["invalid_severity"] = bad_severity

    bad_team = _valid_cases()
    bad_team[0]["expectations"]["recommended_team"] = "Equipo-X"
    variants["invalid_team"] = bad_team

    bad_strategy = _valid_cases()
    bad_strategy[0]["expectations"]["expected_agent_strategy"] = "heuristic"
    variants["invalid_strategy"] = bad_strategy

    variant_severity = _valid_cases()
    variant_severity[0]["expectations"]["expected_severity"] = "P0"
    variants["expected_severity_variant"] = variant_severity

    variant_team = _valid_cases()
    variant_team[0]["expectations"]["expected_team"] = "Backend-Core"
    variants["expected_team_variant"] = variant_team

    incomplete = _valid_cases()
    for case in incomplete:
        case["expectations"]["severity"] = "P0"
    variants["incomplete_coverage"] = incomplete

    mismatched = _valid_cases()
    mismatched[0]["inputs"]["incident_id"] = "TRIAGE-99"
    variants["incident_id_mismatch"] = mismatched

    unexpected_case_key = _valid_cases()
    unexpected_case_key[0]["notes"] = "extra"
    variants["unexpected_case_key"] = unexpected_case_key

    unexpected_input_key = _valid_cases()
    unexpected_input_key[0]["inputs"]["title"] = "extra"
    variants["unexpected_input_key"] = unexpected_input_key

    wrong_type = _valid_cases()
    wrong_type[0]["expectations"]["severity"] = 0
    variants["wrong_type"] = wrong_type

    return variants


INVALID_VARIANTS = (
    "nine_cases", "extra_case", "duplicate_ids", "empty_raw_text",
    "empty_severity", "invalid_severity", "invalid_team", "invalid_strategy",
    "expected_severity_variant", "expected_team_variant", "incomplete_coverage",
    "incident_id_mismatch", "unexpected_case_key", "unexpected_input_key",
    "wrong_type",
)


@pytest.mark.parametrize("variant", INVALID_VARIANTS)
def test_golden_dataset_rejects_invalid_variants(variant):
    from evals.run_triage_eval import validate_triage_dataset

    with pytest.raises(ValueError):
        validate_triage_dataset(_invalid_variants()[variant])


# ---------------------------------------------------------------------------
# US2 — Exactitud funcional
# ---------------------------------------------------------------------------


def test_bdd_006_02_severity_and_team_exact_match():
    from evals.scorers import triage_scorers

    correct = triage_scorers.severity_exact_match(
        outputs={"severity": "P0"}, expectations={"severity": "P0"},
    )
    assert isinstance(correct, Feedback) and correct.value == "yes" and correct.rationale

    one_level_off = triage_scorers.severity_exact_match(
        outputs={"severity": "P1"}, expectations={"severity": "P0"},
    )
    assert one_level_off.value == "no" and one_level_off.rationale

    missing = triage_scorers.severity_exact_match(outputs={}, expectations={"severity": "P0"})
    wrong_type = triage_scorers.severity_exact_match(
        outputs={"severity": 0}, expectations={"severity": "P0"},
    )
    assert missing.value == "no" and wrong_type.value == "no"

    team_ok = triage_scorers.team_exact_match(
        outputs={"recommended_team": "Backend-Core"},
        expectations={"recommended_team": "Backend-Core"},
    )
    team_bad = triage_scorers.team_exact_match(
        outputs={"recommended_team": "Data-DBA"},
        expectations={"recommended_team": "Backend-Core"},
    )
    assert team_ok.value == "yes" and team_bad.value == "no"


# ---------------------------------------------------------------------------
# US3 — Contrato y estrategia
# ---------------------------------------------------------------------------


def test_bdd_006_03_domain_contract_and_strategy():
    from evals.scorers import triage_scorers

    def evaluate(strategy, severity="P0", team="Backend-Core", expected="langgraph_agent"):
        return triage_scorers.domain_contract_and_strategy(
            outputs={"severity": severity, "recommended_team": team, "strategy": strategy},
            expectations={"expected_agent_strategy": expected},
        )

    assert evaluate("langgraph_agent").value == "yes"
    for strategy in ("heuristic", "heuristic_fallback"):
        result = evaluate(strategy)
        assert result.value == "no"
        assert "no implica una clasificación incorrecta" in result.rationale

    assert evaluate("langgraph_agent", expected="heuristic").value == "no"
    assert evaluate("langgraph_agent", severity="PX").value == "no"
    assert evaluate("langgraph_agent", team="Equipo-X").value == "no"
    assert evaluate("otra", expected="langgraph_agent").value == "no"

    missing = triage_scorers.domain_contract_and_strategy(
        outputs={}, expectations={"expected_agent_strategy": "langgraph_agent"},
    )
    assert missing.value == "no"
    wrong_type = triage_scorers.domain_contract_and_strategy(
        outputs={"severity": 0, "recommended_team": [], "strategy": "langgraph_agent"},
        expectations={"expected_agent_strategy": "langgraph_agent"},
    )
    assert wrong_type.value == "no"


# ---------------------------------------------------------------------------
# US4 — Juez y observadores
# ---------------------------------------------------------------------------


def test_bdd_006_04_judge_configuration_without_network(monkeypatch):
    from evals.scorers import triage_scorers

    captured = {}
    sentinel = object()

    def fake_judge(**kwargs):
        captured.update(kwargs)
        return sentinel

    monkeypatch.setattr(triage_scorers, "make_judge", fake_judge)
    monkeypatch.setenv("GEMINI_MODEL", "gemini-agent-model")
    monkeypatch.setenv("GEMINI_JUDGE_MODEL", "gemini-judge-model")

    assert triage_scorers.build_triage_rationale_judge("gemini-judge-x") is sentinel
    assert captured["name"] == "triage_rationale_quality"
    assert captured["model"] == "gemini:/gemini-judge-x"
    assert captured["feedback_value_type"] == Literal["yes", "no"]
    assert captured["generate_rationale_first"] is True
    assert "{{ inputs }}" in captured["instructions"]
    assert "{{ outputs }}" in captured["instructions"]
    assert "{{ expectations }}" not in captured["instructions"]

    triage_scorers.build_triage_rationale_judge()
    assert captured["model"] == "gemini:/gemini-judge-model"

    monkeypatch.delenv("GEMINI_JUDGE_MODEL")
    triage_scorers.build_triage_rationale_judge()
    assert captured["model"] == "gemini:/gemini-2.5-flash"


def test_bdd_006_05_skip_judge_uses_only_deterministic(monkeypatch):
    from evals.scorers import triage_scorers

    calls = []
    sentinel = object()

    def fake_judge(**kwargs):
        calls.append(kwargs)
        return sentinel

    monkeypatch.setattr(triage_scorers, "make_judge", fake_judge)

    deterministic = triage_scorers.build_triage_scorers(skip_judge=True)
    assert deterministic == [
        triage_scorers.severity_exact_match,
        triage_scorers.team_exact_match,
        triage_scorers.domain_contract_and_strategy,
    ]
    assert calls == []

    with_judge = triage_scorers.build_triage_scorers(skip_judge=False)
    assert len(with_judge) == 4 and with_judge[-1] is sentinel and len(calls) == 1


def test_bdd_006_07_judge_uses_referenced_evidence():
    from evals.models import TriagePrediction
    from evals.observers import EvidenceBundle, RecordingSemanticStore

    def bundle_for(ids, matches, strategy="langgraph_agent"):
        store = RecordingSemanticStore(FakeSemanticStore(matches=matches))
        store.begin_case("TRIAGE-01")
        store.search_similar("reporte", exclude_incident_id="TRIAGE-01")
        return EvidenceBundle.build(store, "TRIAGE-01", ids, strategy)

    complete = bundle_for(("INC-1001", "INC-1003"), [make_match("INC-1001"), make_match("INC-1003")])
    assert complete.evidence_status == "complete"
    assert [item.incident_id for item in complete.historical_evidence] == ["INC-1001", "INC-1003"]

    none = bundle_for((), [make_match("INC-1001")])
    assert none.evidence_status == "none" and none.historical_evidence == []

    unresolved = bundle_for(("INC-1001", "INC-9999"), [make_match("INC-1001")])
    assert unresolved.evidence_status == "unresolved"
    assert [item.incident_id for item in unresolved.historical_evidence] == ["INC-1001"]

    baseline = EvidenceBundle.for_baseline("TRIAGE-01")
    assert baseline.evidence_status == "not_applicable"
    assert baseline.retrieval_status == "not_called"
    assert baseline.prediction_status == "baseline"

    prediction = TriagePrediction(
        incident_id="TRIAGE-01", severity="P0", component="payments-gateway",
        recommended_team="Backend-Core", rationale="Coherente.",
        strategy="langgraph_agent", similar_incident_ids=["INC-1001", "INC-1003"],
    ).with_bundle(complete)
    received = {}

    def fake_judge(inputs, outputs):
        received["inputs"] = inputs
        received["outputs"] = outputs

    fake_judge(inputs={"incident_id": "TRIAGE-01", "raw_text": "reporte"}, outputs=prediction.to_dict())
    assert "expectations" not in received["outputs"]
    assert [item["incident_id"] for item in received["outputs"]["historical_evidence"]] == [
        "INC-1001", "INC-1003",
    ]


def _store_for(mapping):
    from evals.observers import RecordingSemanticStore

    class MappingDelegate:
        def __init__(self):
            self.calls = []
            self.indexed = []

        def index_incident(self, *args, **kwargs):
            self.indexed.append((args, kwargs))

        def search_similar(self, query_text, limit=5, only_open=True,
                           exclude_incident_id=None, min_similarity=0.45):
            self.calls.append((query_text, limit, only_open, exclude_incident_id, min_similarity))
            return mapping.get(query_text, [])

    return RecordingSemanticStore(MappingDelegate()), MappingDelegate


def test_recording_semantic_store_delegates_exactly():
    from evals.observers import RecordingSemanticStore

    delegate = FakeSemanticStore(matches=[make_match("INC-1001")])
    store = RecordingSemanticStore(delegate)
    store.begin_case("TRIAGE-01")
    result = store.search_similar(
        "texto", limit=3, only_open=False,
        exclude_incident_id="TRIAGE-01", min_similarity=0.45,
    )
    assert result is delegate._matches
    assert delegate.calls == [{
        "query_text": "texto", "limit": 3, "only_open": False,
        "exclude_incident_id": "TRIAGE-01", "min_similarity": 0.45,
    }]
    assert store.record_for("TRIAGE-01").generation == 1
    assert [item.incident_id for item in store.evidence_for("TRIAGE-01")] == ["INC-1001"]


def test_recording_semantic_store_propagates_exceptions():
    from evals.observers import RecordingSemanticStore

    error = RuntimeError("fallo de recuperación")
    store = RecordingSemanticStore(FakeSemanticStore(error=error))
    store.begin_case("TRIAGE-01")
    with pytest.raises(RuntimeError) as captured:
        store.search_similar("texto", exclude_incident_id="TRIAGE-01")
    assert captured.value is error
    record = store.record_for("TRIAGE-01")
    assert record.outcome == "error" and record.error_category == "RuntimeError"


def test_recording_semantic_store_rejects_self_reference():
    from evals.observers import IsolationError, RecordingSemanticStore

    delegate = FakeSemanticStore(matches=[make_match("TRIAGE-01")])
    store = RecordingSemanticStore(delegate)
    store.begin_case("TRIAGE-01")
    with pytest.raises(IsolationError):
        store.search_similar("texto", exclude_incident_id="TRIAGE-01")


def test_recording_semantic_store_isolates_late_retrievals():
    from evals.observers import RecordingSemanticStore

    started = threading.Event()
    release = threading.Event()

    class LateDelegate:
        def __init__(self):
            self.calls = 0

        def search_similar(self, query_text, limit=5, only_open=True,
                           exclude_incident_id=None, min_similarity=0.45):
            self.calls += 1
            if self.calls == 1:
                started.set()
                release.wait(5)
                return [make_match("INC-1001")]
            return [make_match("INC-1009")]

    store = RecordingSemanticStore(LateDelegate())
    store.begin_case("TRIAGE-01")
    holder = {}
    thread = threading.Thread(
        target=lambda: holder.setdefault(
            "late", store.search_similar("q1", exclude_incident_id="TRIAGE-01"),
        ),
    )
    thread.start()
    assert started.wait(5)
    store.begin_case("TRIAGE-01")
    release.set()
    thread.join(5)
    assert holder["late"][0].incident_id == "INC-1001"
    assert store.evidence_for("TRIAGE-01") == []
    assert store.record_for("TRIAGE-01") is None

    store.search_similar("q2", exclude_incident_id="TRIAGE-01")
    assert [item.incident_id for item in store.evidence_for("TRIAGE-01")] == ["INC-1009"]
    assert store.record_for("TRIAGE-01").query_text == "q2"


def test_recording_semantic_store_no_secondary_search_and_sequential_isolation():
    store, delegate_type = _store_for({
        "qa": [make_match("INC-1001")],
        "qb": [make_match("INC-1009")],
    })
    store.begin_case("TRIAGE-01")
    store.search_similar("qa", exclude_incident_id="TRIAGE-01")
    store.begin_case("TRIAGE-02")
    store.search_similar("qb", exclude_incident_id="TRIAGE-02")
    delegate = store._delegate
    assert len(delegate.calls) == 2
    assert [item.incident_id for item in store.evidence_for("TRIAGE-01")] == ["INC-1001"]
    assert [item.incident_id for item in store.evidence_for("TRIAGE-02")] == ["INC-1009"]
    store.evidence_for("TRIAGE-01")
    store.record_for("TRIAGE-02")
    assert len(delegate.calls) == 2
    assert delegate.indexed == []


def test_evidence_bundle_excludes_unreferenced_candidates():
    from evals.observers import EvidenceBundle, RecordingSemanticStore

    store = RecordingSemanticStore(FakeSemanticStore(matches=[
        make_match("INC-1001"), make_match("INC-1002"), make_match("INC-1003"),
    ]))
    store.begin_case("TRIAGE-01")
    store.search_similar("reporte", exclude_incident_id="TRIAGE-01")
    bundle = EvidenceBundle.build(store, "TRIAGE-01", ("INC-1001",), "langgraph_agent")
    assert bundle.evidence_status == "complete"
    assert [item.incident_id for item in bundle.historical_evidence] == ["INC-1001"]


def test_judge_statuses_distinct_from_fallback_and_errors():
    from evals.models import JUDGE_STATUSES, PREDICTION_STATUSES, JudgeVerdict
    from evals.scorers.triage_scorers import classify_judge_error

    for status in ("provider_error", "quota", "timeout", "unavailable", "skipped"):
        verdict = JudgeVerdict(case_id="TRIAGE-01", value=None, status=status)
        assert verdict.value is None
    with pytest.raises(ValueError):
        JudgeVerdict(case_id="TRIAGE-01", value="no", status="provider_error")
    assert "fallback_unobserved" in PREDICTION_STATUSES
    assert "fallback_unobserved" not in JUDGE_STATUSES

    assert classify_judge_error(RuntimeError("429 quota exceeded")) == "quota"
    assert classify_judge_error(RuntimeError("deadline timeout")) == "timeout"
    assert classify_judge_error(RuntimeError("service unavailable")) == "unavailable"
    assert classify_judge_error(RuntimeError("boom")) == "provider_error"


# ---------------------------------------------------------------------------
# US5 — Runner, comparación y agregación
# ---------------------------------------------------------------------------


def _runner_kwargs(fake_mlflow, agent_strategy="langgraph_agent", **overrides):
    from evals.seed_corpus import CANONICAL_IDS
    from src.adapters.outbound.langgraph_triage_agent import RuleBasedTriageClassifier

    environment = fake_eval_environment()
    fake_mlflow.environment = environment
    snapshot = {
        "incidents": list(CANONICAL_IDS),
        "incident_embeddings": list(CANONICAL_IDS),
    }
    kwargs = {
        "prepare_environment": lambda: environment,
        "baseline_classifier": RuleBasedTriageClassifier(strategy="heuristic"),
        "agent_factory": lambda store: StubClassifier(
            store, strategy=agent_strategy,
            severity="P0", team="Backend-Core", ids=("INC-1001", "INC-1003"),
        ),
        "mlflow_client": fake_mlflow,
        "isolation_snapshot": snapshot,
    }
    kwargs.update(overrides)
    return kwargs


def test_bdd_006_06_same_inputs_corpus_isolation():
    from evals.run_triage_eval import run_triage_eval

    fake_mlflow = FakeMlflow()
    summary = run_triage_eval(**_runner_kwargs(fake_mlflow))

    assert set(summary) == {"triage_rules_baseline", "triage_langgraph_agent"}
    assert fake_mlflow.experiment == "incidentops-triage-evals"
    assert [run.info.run_id for run in fake_mlflow.runs] == [
        summary["triage_rules_baseline"]["run_id"],
        summary["triage_langgraph_agent"]["run_id"],
    ]
    assert len(fake_mlflow.evaluations) == 2
    first, second = fake_mlflow.evaluations
    assert first["data"] is second["data"]
    for record in first["data"]:
        assert set(record) == {"inputs", "expectations"}
        assert set(record["inputs"]) == {"incident_id", "raw_text"}
        assert record["inputs"]["incident_id"].startswith("TRIAGE-")

    assert summary["triage_rules_baseline"]["dataset_sha256"] == summary["triage_langgraph_agent"]["dataset_sha256"]
    assert len(summary["triage_rules_baseline"]["seed_ids"]) == 8
    assert summary["triage_rules_baseline"]["seed_ids"] == summary["triage_langgraph_agent"]["seed_ids"]

    baseline_cases = summary["triage_rules_baseline"]["cases"]
    agent_cases = summary["triage_langgraph_agent"]["cases"]
    assert len(baseline_cases) == len(agent_cases) == 10
    assert len({row["case_id"] for row in baseline_cases}) == 10
    for row in baseline_cases:
        assert row["prediction"]["strategy"] == "heuristic"
        assert row["prediction_status"] == "baseline"
    for row in agent_cases:
        assert row["prediction"]["strategy"] == "langgraph_agent"
        assert row["prediction_status"] == "agent_ok"
        assert row["evidence_status"] == "complete"

    assert summary["triage_rules_baseline"]["metrics"]["domain_contract_and_strategy/mean"] == 0.0
    assert summary["triage_langgraph_agent"]["metrics"]["domain_contract_and_strategy/mean"] == 1.0
    assert summary["triage_langgraph_agent"]["metrics"]["triage_rationale_quality/mean"] is None

    semantic_store = fake_mlflow.environment.semantic_store
    assert semantic_store.indexed == []
    exclusions = [call["exclude_incident_id"] for call in semantic_store.calls]
    assert exclusions
    assert all(case_id.startswith("TRIAGE-") for case_id in exclusions)
    assert summary["triage_langgraph_agent"]["isolation"]["ok"] is True


def test_bdd_006_07_runner_evidence_integration():
    from evals.observers import RecordingSemanticStore
    from evals.run_triage_eval import build_predict_fn
    from src.adapters.outbound.langgraph_triage_agent import LangGraphTriageAgent, TriageDecision

    mapping = {
        "reporte uno": [make_match("INC-1001")],
        "reporte dos": [make_match("INC-1009")],
    }
    delegate, _ = _store_for(mapping)
    store = RecordingSemanticStore(delegate._delegate)
    llm = FakeStructuredLlm(TriageDecision(
        severity="P0", component="payments-gateway", recommended_team="Backend-Core",
        symptom="pago caído", rationale="Coherente con el reporte.",
    ))
    agent = LangGraphTriageAgent(semantic_store=store, llm=llm)
    predict_fn = build_predict_fn(agent, store)
    assert list(inspect.signature(predict_fn).parameters) == ["incident_id", "raw_text"]

    first = predict_fn("TRIAGE-01", "reporte uno")
    second = predict_fn("TRIAGE-02", "reporte dos")
    assert [item["incident_id"] for item in first["historical_evidence"]] == ["INC-1001"]
    assert [item["incident_id"] for item in second["historical_evidence"]] == ["INC-1009"]
    assert first["evidence_status"] == second["evidence_status"] == "complete"
    assert first["incident_id"] == "TRIAGE-01" and second["incident_id"] == "TRIAGE-02"
    with pytest.raises(TypeError):
        predict_fn("TRIAGE-03", "reporte", expectations={})


def test_bdd_006_05_skip_judge_runner_integration(monkeypatch):
    from evals.scorers import triage_scorers
    from evals.run_triage_eval import run_triage_eval

    calls = []

    def forbidden_judge(**kwargs):
        calls.append(kwargs)
        raise AssertionError("El juez no debe construirse con --skip-judge")

    monkeypatch.setattr(triage_scorers, "make_judge", forbidden_judge)
    fake_mlflow = FakeMlflow()
    summary = run_triage_eval(skip_judge=True, **_runner_kwargs(fake_mlflow))

    assert calls == []
    assert len(fake_mlflow.evaluations[0]["scorers"]) == 3
    for run in summary.values():
        assert run["judge"]["status"] == "skipped"
        assert run["judge"]["value"] is None
        assert run["judge"]["coverage"] == 0.0
        assert run["metrics"]["triage_rationale_quality/mean"] is None
        assert run["metrics"]["triage_rationale_quality/coverage"] == 0.0


def test_judge_aggregation_dedup_coverage():
    from evals.models import JudgeVerdict, aggregate_judge_verdicts

    verdicts = [JudgeVerdict(case_id=f"TRIAGE-0{i}", value="yes", status="evaluated") for i in range(1, 6)]
    verdicts += [JudgeVerdict(case_id=f"TRIAGE-0{i}", value="no", status="evaluated") for i in range(6, 8)]
    verdicts.append(JudgeVerdict(case_id="TRIAGE-01", value="yes", status="evaluated"))
    verdicts += [
        JudgeVerdict(case_id="TRIAGE-08", value=None, status="provider_error"),
        JudgeVerdict(case_id="TRIAGE-09", value=None, status="timeout"),
        JudgeVerdict(case_id="TRIAGE-10", value=None, status="unavailable"),
    ]
    aggregate = aggregate_judge_verdicts(verdicts, total_cases=10)
    assert aggregate.name == "triage_rationale_quality/mean"
    assert aggregate.numerator == 5
    assert aggregate.denominator == 7
    assert aggregate.value == pytest.approx(5 / 7)
    assert aggregate.coverage == pytest.approx(0.7)
    assert aggregate.status == "partial"

    only_errors = aggregate_judge_verdicts(
        [JudgeVerdict(case_id="TRIAGE-01", value=None, status="provider_error")],
        total_cases=10,
    )
    assert only_errors.value is None and only_errors.coverage == 0.0
    assert only_errors.status == "unavailable"

    skipped = aggregate_judge_verdicts([], total_cases=10, skip_judge=True)
    assert skipped.value is None and skipped.coverage == 0.0 and skipped.status == "skipped"


def test_run_metadata_and_calibration_template():
    from evals.models import JudgeVerdict
    from evals.run_triage_eval import build_calibration_template

    metadata = build_run_metadata(
        run_name="triage_langgraph_agent", run_id="run-real",
        eval_db_host="127.0.0.1", eval_db_name="incidentops_eval",
        judge_model="gemini-2.5-flash", judge_uri="gemini:/gemini-2.5-flash",
    )
    params = metadata.params()
    assert params["run_id"] == "run-real"
    assert params["eval_db_host"] == "127.0.0.1"
    assert "postgresql://" not in json.dumps(params)
    assert "super-secret" not in json.dumps(params)

    case_ids = [label[0] for label in REFERENCE_LABELS]
    template = build_calibration_template(metadata, case_ids)
    assert len(template) == 10
    for record in template:
        assert record.run_id == "run-real"
        assert record.run_name == "triage_langgraph_agent"
        assert record.judge_model == "gemini-2.5-flash"
        assert record.judge_uri == "gemini:/gemini-2.5-flash"
        assert record.judge_verdict is None
        assert record.human_verdict == ""
        assert record.blind_to_judge is True

    with_judge = build_calibration_template(
        metadata, case_ids,
        judge_verdicts=[JudgeVerdict(case_id="TRIAGE-01", value="yes", status="evaluated")],
    )
    assert with_judge[0].judge_verdict == "yes"
    assert all(record.human_verdict == "" for record in with_judge)


def test_isolation_post_checks_and_explicit_failures(monkeypatch):
    from evals.observers import IsolationError
    from evals.run_triage_eval import (
        run_triage_eval, sanitized_db_params, verify_isolation,
    )

    clean = {"incidents": list(fake_eval_environment().seeded_ids),
             "incident_embeddings": list(fake_eval_environment().seeded_ids)}
    report = verify_isolation(clean)
    assert report["ok"] is True

    contaminated = copy.deepcopy(clean)
    contaminated["incidents"].append("TRIAGE-01")
    with pytest.raises(IsolationError):
        verify_isolation(contaminated)

    missing = copy.deepcopy(clean)
    missing["incidents"] = missing["incidents"][:-1]
    with pytest.raises(IsolationError):
        verify_isolation(missing)

    coordinates = sanitized_db_params(EVAL_DSN)
    assert coordinates == {"host": "127.0.0.1", "port": 5433, "name": "incidentops_eval"}
    assert "super-secret" not in json.dumps(coordinates)

    source = (REPO_ROOT / "evals" / "run_triage_eval.py").read_text(encoding="utf-8")
    assert re.search(r"(?<!EVAL_)DATABASE_URL", source) is None

    def broken_environment():
        raise ValueError("db-eval no disponible")

    with pytest.raises(ValueError):
        run_triage_eval(**_runner_kwargs(FakeMlflow(), prepare_environment=broken_environment))

    with pytest.raises(RuntimeError):
        run_triage_eval(**_runner_kwargs(FakeMlflow(fail_tracking=True)))


def test_predict_fn_preserves_native_strategies_and_receives_only_inputs():
    from evals.run_triage_eval import build_predict_fn
    from src.adapters.outbound.langgraph_triage_agent import RuleBasedTriageClassifier

    baseline = build_predict_fn(RuleBasedTriageClassifier(strategy="heuristic"))
    assert list(inspect.signature(baseline).parameters) == ["incident_id", "raw_text"]
    baseline_output = baseline(incident_id="TRIAGE-01", raw_text="HTTP 502 en pagos")
    assert baseline_output["strategy"] == "heuristic"
    assert baseline_output["prediction_status"] == "baseline"
    assert baseline_output["evidence_status"] == "not_applicable"

    from evals.observers import RecordingSemanticStore
    fallback_store = RecordingSemanticStore(FakeSemanticStore(matches=[]))
    fallback = build_predict_fn(StubClassifier(fallback_store, strategy="heuristic_fallback", ids=()), fallback_store)
    fallback_output = fallback(incident_id="TRIAGE-01", raw_text="HTTP 502 en pagos")
    assert fallback_output["strategy"] == "heuristic_fallback"
    assert fallback_output["prediction_status"] == "fallback_unobserved"
    assert fallback_output["evidence_status"] == "none"

    with pytest.raises(TypeError):
        baseline(incident_id="TRIAGE-01", raw_text="x", expectations={})


# ---------------------------------------------------------------------------
# Regresión T043: los assessments del juez viven en las trazas persistidas
# ---------------------------------------------------------------------------


def _agent_request(case_id, raw_text="Reporte de prueba", references=None):
    payload = {
        "incident_id": case_id,
        "raw_text": raw_text,
        "references": list(references or []),
    }
    return json.dumps({
        "model": "gemini-3.5-flash-lite",
        "contents": [{"parts": [{"text": json.dumps(payload, ensure_ascii=False)}],
                      "role": "user"}],
    }, ensure_ascii=False)


class _FakeAssessment:
    def __init__(self, name, value=None, rationale="", error=None,
                 create_time_ms=1000, source_id="gemini:/gemini-2.5-flash"):
        self.name = name
        self.value = value
        self.rationale = rationale
        self.error = error
        self.error_message = None
        self.create_time_ms = create_time_ms
        self.assessment_id = f"a-{name}-{create_time_ms}"
        self.valid = True
        self.expectation = None
        self.feedback = SimpleNamespace(value=value, error=error)
        source_type = "LLM_JUDGE" if name == "triage_rationale_quality" else "CODE"
        self.source = SimpleNamespace(source_type=source_type, source_id=source_id)


class _FakeTrace:
    def __init__(self, request, assessments, response=None, trace_id="tr-case",
                 status="OK", request_metadata=None):
        self.data = SimpleNamespace(
            request=request, response=response, intermediate_outputs={}, spans=[],
        )
        self.info = SimpleNamespace(
            assessments=assessments,
            request_metadata=request_metadata or {},
            tags={"mlflow.eval.requestId": trace_id},
            trace_id=trace_id,
            status=status,
        )


class _FakeTraceSearch:
    def __init__(self, batches):
        self.batches = [list(batch) for batch in batches]
        self.calls = []

    def __call__(self, **kwargs):
        self.calls.append(dict(kwargs))
        index = min(len(self.calls) - 1, len(self.batches) - 1)
        return list(self.batches[index])


def _judge_trace(case_id, value, create_time_ms=1000, error=None, internal=False):
    judge = _FakeAssessment(
        "triage_rationale_quality", value=value, create_time_ms=create_time_ms,
        rationale="Justificación del juez." if value else "",
        error=error,
    )
    request = _agent_request(case_id)
    if internal:
        request = json.dumps({"model": "gemini-3.5-flash-lite", "contents": []})
    return _FakeTrace(request, [judge], trace_id=f"tr-{case_id}")


def _regression_traces():
    values = {
        "TRIAGE-01": "yes", "TRIAGE-03": "yes", "TRIAGE-04": "yes",
        "TRIAGE-05": "yes", "TRIAGE-06": "yes", "TRIAGE-07": "yes",
        "TRIAGE-08": "yes", "TRIAGE-09": "yes", "TRIAGE-10": "no",
    }
    traces = [_judge_trace(case_id, value, create_time_ms=2000)
              for case_id, value in values.items()]
    traces.append(_judge_trace(
        "TRIAGE-02", None, create_time_ms=2000,
        error="429 RESOURCE_EXHAUSTED quota exceeded",
    ))
    traces.append(_judge_trace("TRIAGE-01", "no", create_time_ms=1000))
    traces.append(_judge_trace("TRIAGE-99", "yes", internal=True))
    return traces


def test_judge_extraction_recovers_persisted_trace_assessments():
    from evals.models import aggregate_judge_verdicts
    from evals.run_triage_eval import collect_judge_verdicts

    traces = _regression_traces()
    search = _FakeTraceSearch([traces[:2], traces])
    verdicts = collect_judge_verdicts(
        SimpleNamespace(result_df=None),
        experiment_id="2",
        run_id="run-agent",
        expected_case_ids={f"TRIAGE-{index:02d}" for index in range(1, 11)},
        search_traces=search,
        wait_attempts=3,
        wait_seconds=0,
    )

    by_case = {verdict.case_id: verdict for verdict in verdicts}
    assert len(verdicts) == 10
    assert set(by_case) == {f"TRIAGE-{index:02d}" for index in range(1, 11)}
    assert by_case["TRIAGE-01"].value == "yes"
    assert by_case["TRIAGE-10"].value == "no"
    assert by_case["TRIAGE-02"].status == "quota"
    assert by_case["TRIAGE-02"].value is None
    assert "TRIAGE-99" not in by_case

    aggregate = aggregate_judge_verdicts(verdicts, total_cases=10)
    assert aggregate.numerator == 8
    assert aggregate.denominator == 9
    assert aggregate.value == pytest.approx(8 / 9)
    assert aggregate.coverage == pytest.approx(0.9)

    assert len(search.calls) >= 2
    first = search.calls[0]
    assert first["experiment_id"] == "2"
    assert first["run_id"] == "run-agent"
    assert first["return_type"] == "list"


def test_judge_extraction_uses_traces_when_result_df_lacks_judge_columns():
    from evals.run_triage_eval import collect_judge_verdicts

    pytest.importorskip("pandas")
    import pandas as pd

    traces = _regression_traces()
    search = _FakeTraceSearch([traces])
    frame = pd.DataFrame([
        {"case_id": f"TRIAGE-{index:02d}", "outputs": {}} for index in range(1, 11)
    ])
    verdicts = collect_judge_verdicts(
        SimpleNamespace(result_df=frame),
        experiment_id="2",
        run_id="run-agent",
        expected_case_ids={f"TRIAGE-{index:02d}" for index in range(1, 11)},
        search_traces=search,
        wait_attempts=1,
        wait_seconds=0,
    )
    assert len(verdicts) == 10


def test_runner_recovers_judge_from_persisted_traces():
    from evals.run_triage_eval import run_triage_eval

    fake_mlflow = FakeMlflow()
    traces = _regression_traces()
    search = _FakeTraceSearch([traces])
    summary = run_triage_eval(**_runner_kwargs(
        fake_mlflow, experiment_id="2", trace_search=search,
    ))

    agent = summary["triage_langgraph_agent"]
    assert agent["metrics"]["triage_rationale_quality/mean"] == pytest.approx(8 / 9)
    assert agent["metrics"]["triage_rationale_quality/coverage"] == pytest.approx(0.9)
    assert len([row for row in agent["cases"] if row["judge"]]) == 10
    assert agent["judge"]["status"] == "partial"
    assert all(call["experiment_id"] == "2" for call in search.calls)
