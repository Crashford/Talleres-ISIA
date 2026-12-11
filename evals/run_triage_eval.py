"""Comparación reproducible de triaje sobre infraestructura experimental aislada."""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
from urllib.parse import unquote, urlsplit

import mlflow
import psycopg

from evals.models import (
    AGENT_STRATEGY, JUDGE_RUBRIC_VERSION, SEVERITY_VALUES, TEAM_VALUES,
    HumanCalibrationRecord, JudgeVerdict, MetricAggregate, RunMetadata,
    TriagePrediction, aggregate_judge_verdicts,
)
from evals.observers import EvidenceBundle, IsolationError, RecordingSemanticStore
from evals.scorers.triage_scorers import (
    JUDGE_NAME, build_triage_scorers, classify_judge_error,
    domain_contract_and_strategy, judge_model_name, judge_uri,
    severity_exact_match, team_exact_match,
)
from evals.seed_corpus import (
    CANONICAL_IDS, prepare_eval_environment, resolve_eval_database_url,
)
from src.adapters.outbound.langgraph_triage_agent import (
    LangGraphTriageAgent, RuleBasedTriageClassifier,
)

DATASET_PATH = Path(__file__).resolve().parent / "datasets" / "triage_golden.json"
EXPERIMENT_NAME = "incidentops-triage-evals"
BASELINE_RUN_NAME = "triage_rules_baseline"
AGENT_RUN_NAME = "triage_langgraph_agent"
EXPECTED_CASE_IDS = frozenset(f"TRIAGE-{index:02d}" for index in range(1, 11))
DEFAULT_TRACKING_URI = "http://localhost:5000"


# ---------------------------------------------------------------------------
# Dataset
# ---------------------------------------------------------------------------


def dataset_sha256(path: str | Path = DATASET_PATH) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validate_triage_dataset(cases) -> list[dict]:
    """Valida estructura, cobertura, tipos y separación de expectativas."""

    if not isinstance(cases, list):
        raise ValueError("El golden dataset debe ser una lista.")
    if len(cases) != 10:
        raise ValueError("El golden dataset requiere exactamente diez casos.")
    seen_ids: set[str] = set()
    severities: set[str] = set()
    teams: set[str] = set()
    for case in cases:
        if not isinstance(case, dict) or set(case) != {"case_id", "inputs", "expectations"}:
            raise ValueError("Cada caso requiere case_id, inputs y expectations sin claves extra.")
        case_id = case["case_id"]
        if not isinstance(case_id, str) or not case_id.strip() or case_id not in EXPECTED_CASE_IDS:
            raise ValueError(f"case_id inválido: {case_id!r}.")
        if case_id in seen_ids:
            raise ValueError(f"case_id duplicado: {case_id}.")
        inputs = case["inputs"]
        expectations = case["expectations"]
        if not isinstance(inputs, dict) or set(inputs) != {"incident_id", "raw_text"}:
            raise ValueError("inputs solo admite incident_id y raw_text.")
        if not isinstance(expectations, dict) or set(expectations) != {
            "severity", "recommended_team", "expected_agent_strategy",
        }:
            raise ValueError("expectations solo admite severity, recommended_team y "
                             "expected_agent_strategy.")
        if inputs["incident_id"] != case_id:
            raise ValueError("inputs.incident_id debe coincidir con case_id.")
        if not isinstance(inputs["raw_text"], str) or not inputs["raw_text"].strip():
            raise ValueError("inputs.raw_text es obligatorio y no puede estar vacío.")
        severity = expectations["severity"]
        team = expectations["recommended_team"]
        strategy = expectations["expected_agent_strategy"]
        if not isinstance(severity, str) or severity not in SEVERITY_VALUES:
            raise ValueError(f"Severidad inválida: {severity!r}.")
        if not isinstance(team, str) or team not in TEAM_VALUES:
            raise ValueError(f"Equipo inválido: {team!r}.")
        if strategy != AGENT_STRATEGY:
            raise ValueError("expected_agent_strategy debe ser 'langgraph_agent'.")
        seen_ids.add(case_id)
        severities.add(severity)
        teams.add(team)
    if seen_ids != EXPECTED_CASE_IDS:
        raise ValueError("Los identificadores deben cubrir TRIAGE-01..TRIAGE-10.")
    if severities != SEVERITY_VALUES:
        raise ValueError("El dataset debe cubrir las cuatro severidades.")
    if teams != TEAM_VALUES:
        raise ValueError("El dataset debe cubrir los cuatro equipos.")
    return cases


def load_triage_dataset(path: str | Path = DATASET_PATH) -> list[dict]:
    cases = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_triage_dataset(cases)


def to_eval_records(cases: list[dict]) -> list[dict]:
    """Separa entradas y expectativas para ``mlflow.genai.evaluate``."""

    return [
        {"inputs": dict(case["inputs"]), "expectations": dict(case["expectations"])}
        for case in cases
    ]


# ---------------------------------------------------------------------------
# Predictor y observación
# ---------------------------------------------------------------------------


def build_predict_fn(classifier, store: RecordingSemanticStore | None = None):
    """Construye un predictor que solo recibe incident_id y raw_text."""

    def predict_fn(incident_id, raw_text):
        if store is not None:
            store.begin_case(incident_id)
        result = classifier.classify(incident_id, raw_text)
        prediction = TriagePrediction.from_result(result)
        if store is None:
            bundle = EvidenceBundle.for_baseline(incident_id)
        else:
            bundle = EvidenceBundle.build(
                store, incident_id, result.similar_incident_ids, result.strategy,
            )
        return prediction.with_bundle(bundle).to_dict()

    return predict_fn


def _score_case(case: dict, outputs: dict):
    expectations = case["expectations"]
    return {
        "severity_exact_match": severity_exact_match(outputs=outputs, expectations=expectations),
        "team_exact_match": team_exact_match(outputs=outputs, expectations=expectations),
        "domain_contract_and_strategy": domain_contract_and_strategy(
            outputs=outputs, expectations=expectations,
        ),
    }


def _build_case_rows(cases: list[dict], collected: dict):
    rows = []
    feedback_by_name = {
        "severity_exact_match": [], "team_exact_match": [],
        "domain_contract_and_strategy": [],
    }
    for case in cases:
        case_id = case["case_id"]
        outputs = collected.get(case_id, {})
        feedback = _score_case(case, outputs)
        for name, result in feedback.items():
            feedback_by_name[name].append(result)
        rows.append({
            "case_id": case_id,
            "inputs": dict(case["inputs"]),
            "expectations": dict(case["expectations"]),
            "prediction": outputs,
            "historical_evidence": outputs.get("historical_evidence", []),
            "evidence_status": outputs.get("evidence_status"),
            "retrieval_status": outputs.get("retrieval_status"),
            "prediction_status": outputs.get("prediction_status"),
            "deterministic_feedback": {
                name: result.value for name, result in feedback.items()
            },
            "judge": {},
        })
    return rows, feedback_by_name


def _aggregate_deterministic(name, feedbacks, case_count, mlflow_metrics):
    metric_name = f"{name}/mean"
    if mlflow_metrics.get(metric_name) is not None:
        value = float(mlflow_metrics[metric_name])
        return MetricAggregate(
            metric_name, int(round(value * case_count)), case_count,
            value, 1.0 if case_count else 0.0, "evaluated", "mlflow",
        )
    positives = sum(1 for result in feedbacks if result.value == "yes")
    denominator = len(feedbacks)
    value = positives / denominator if denominator else None
    coverage = denominator / case_count if case_count else 0.0
    if denominator == 0:
        status = "unavailable"
    elif denominator < case_count:
        status = "partial"
    else:
        status = "evaluated"
    return MetricAggregate(
        metric_name, positives, denominator, value, coverage, status, "explicit",
    )


def _is_missing(value) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def _row_value(row, key):
    if key is None:
        return None
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return None


def _case_id_from_row(row, columns):
    if "case_id" in columns:
        value = _row_value(row, "case_id")
        if isinstance(value, str) and value.strip():
            return value
    for key in ("inputs", "outputs"):
        if key not in columns:
            continue
        value = _row_value(row, key)
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                value = {}
        if isinstance(value, dict):
            candidate = value.get("incident_id") or value.get("case_id")
            if isinstance(candidate, str) and candidate.strip():
                return candidate
    return None


def _find_column(columns, suffix):
    for column in columns:
        text = str(column)
        if text.startswith(JUDGE_NAME) and text.endswith(suffix):
            return column
    return None


def collect_judge_verdicts(result, judge_model: str | None = None) -> list[JudgeVerdict]:
    """Extrae un veredicto por caso desde ``result_df`` sin confiar en agregados."""

    frame = getattr(result, "result_df", None)
    if frame is None:
        return []
    columns = list(getattr(frame, "columns", []))
    value_column = _find_column(columns, "/value")
    error_column = _find_column(columns, "/error")
    rationale_column = _find_column(columns, "/rationale")
    verdicts = []
    for _, row in frame.iterrows():
        case_id = _case_id_from_row(row, columns)
        if not case_id:
            continue
        raw_value = _row_value(row, value_column)
        error = _row_value(row, error_column)
        rationale = _row_value(row, rationale_column)
        if isinstance(raw_value, str) and raw_value.casefold() in {"yes", "no"}:
            verdicts.append(JudgeVerdict(
                case_id=case_id, value=raw_value.casefold(),
                rationale=str(rationale or ""), status="evaluated",
                judge_model=judge_model_name(judge_model),
                judge_uri=judge_uri(judge_model),
            ))
        else:
            status = "unavailable" if _is_missing(error) else classify_judge_error(error)
            verdicts.append(JudgeVerdict(
                case_id=case_id, value=None, rationale=str(rationale or ""),
                status=status, error=None if _is_missing(error) else str(error),
                judge_model=judge_model_name(judge_model),
                judge_uri=judge_uri(judge_model),
            ))
    return verdicts


# ---------------------------------------------------------------------------
# Aislamiento y metadatos
# ---------------------------------------------------------------------------


def sanitized_db_params(dsn: str | None = None) -> dict:
    """Devuelve solo host, puerto y base; nunca usuario, clave ni DSN completo."""

    value = dsn if dsn is not None else os.getenv("EVAL_DATABASE_URL", "").strip()
    if not value:
        return {"host": "", "port": 5433, "name": ""}
    try:
        parsed = urlsplit(value)
        return {
            "host": parsed.hostname or "",
            "port": parsed.port or 5433,
            "name": unquote(parsed.path.removeprefix("/")),
        }
    except ValueError:
        return {"host": "", "port": 5433, "name": ""}


def verify_isolation(snapshot: dict, expected_seed_ids=None) -> dict:
    """Verifica corpus canónico intacto y ausencia de casos TRIAGE-*."""

    seeds = list(expected_seed_ids or CANONICAL_IDS)
    incidents = list(snapshot.get("incidents", []))
    embeddings = list(snapshot.get("incident_embeddings", []))
    all_ids = [str(item) for item in incidents] + [str(item) for item in embeddings]
    report = {
        "incidents": sorted(str(item) for item in incidents),
        "incident_embeddings": sorted(str(item) for item in embeddings),
        "seed_ids_match": set(incidents) == set(seeds),
        "no_triage_ids": not any(item.startswith("TRIAGE-") for item in all_ids),
    }
    report["ok"] = report["seed_ids_match"] and report["no_triage_ids"]
    if not report["seed_ids_match"]:
        raise IsolationError("El corpus experimental no conserva los ocho IDs canónicos.")
    if not report["no_triage_ids"]:
        raise IsolationError("Se detectaron identificadores TRIAGE-* en el corpus experimental.")
    return report


def collect_eval_snapshot(dsn: str | None = None) -> dict:
    """Lee el corpus experimentales desde ``db-eval``; no toca la base operativa."""

    target = dsn or resolve_eval_database_url()
    with psycopg.connect(target, connect_timeout=5) as connection:
        incidents = [
            row[0] for row in connection.execute(
                "SELECT incident_id FROM public.incidents",
            ).fetchall()
        ]
        embeddings = [
            row[0] for row in connection.execute(
                "SELECT incident_id FROM public.incident_embeddings",
            ).fetchall()
        ]
    return {"incidents": incidents, "incident_embeddings": embeddings}


def build_calibration_template(metadata: RunMetadata, case_ids, judge_verdicts=None):
    """Construye la plantilla de calibración sin inventar veredictos humanos."""

    verdict_by_case = {
        verdict.case_id: verdict for verdict in (judge_verdicts or [])
        if verdict.status == "evaluated" and verdict.value in {"yes", "no"}
    }
    records = []
    for case_id in case_ids:
        verdict = verdict_by_case.get(case_id)
        records.append(HumanCalibrationRecord(
            run_id=metadata.run_id,
            run_name=metadata.run_name,
            judge_model=metadata.judge_model,
            judge_uri=metadata.judge_uri,
            judge_rubric_version=metadata.judge_rubric_version,
            case_id=case_id,
            judge_verdict=verdict.value if verdict else None,
            human_verdict="",
            blind_to_judge=True,
        ))
    return records


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


def run_triage_eval(
    skip_judge: bool = False,
    *,
    dataset_path: str | Path = DATASET_PATH,
    prepare_environment=None,
    baseline_classifier=None,
    agent_factory=None,
    judge_model: str | None = None,
    mlflow_client=None,
    isolation_snapshot: dict | None = None,
    isolation_checker=None,
    judge_verdicts=None,
) -> dict:
    """Ejecuta las dos corridas comparables sobre el mismo dataset y corpus."""

    os.environ.setdefault("MLFLOW_GENAI_EVAL_MAX_WORKERS", "1")
    os.environ.setdefault("MLFLOW_GENAI_EVAL_MAX_SCORER_WORKERS", "1")
    cases = load_triage_dataset(dataset_path)
    digest = dataset_sha256(dataset_path)
    records = to_eval_records(cases)

    prepare = prepare_environment or prepare_eval_environment
    environment = prepare()
    seed_ids = list(getattr(environment, "seeded_ids", []) or [])

    client = mlflow_client or mlflow
    client.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI") or DEFAULT_TRACKING_URI)
    client.set_experiment(EXPERIMENT_NAME)

    baseline = baseline_classifier or RuleBasedTriageClassifier(strategy="heuristic")
    recording = RecordingSemanticStore(environment.semantic_store)
    if agent_factory is None:
        agent = LangGraphTriageAgent(
            semantic_store=recording,
            model=os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite",
        )
    else:
        agent = agent_factory(recording)

    scorers = build_triage_scorers(skip_judge=skip_judge, judge_model=judge_model)
    agent_model = os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite"
    embedding_model = os.getenv("GEMINI_EMBEDDING_MODEL") or "gemini-embedding-001"
    active_judge_model = "disabled" if skip_judge else judge_model_name(judge_model)
    active_judge_uri = "disabled" if skip_judge else judge_uri(judge_model)
    db_params = sanitized_db_params()

    summary = {}
    for run_name, classifier, store in (
        (BASELINE_RUN_NAME, baseline, None),
        (AGENT_RUN_NAME, agent, recording),
    ):
        collected: dict[str, dict] = {}
        inner_predict = build_predict_fn(classifier, store)

        def predict_fn(incident_id, raw_text, _inner=inner_predict, _collected=collected):
            output = _inner(incident_id, raw_text)
            _collected[incident_id] = output
            return output

        with client.start_run(run_name=run_name) as run:
            metadata = RunMetadata(
                experiment_name=EXPERIMENT_NAME, run_name=run_name,
                run_id=run.info.run_id, dataset_sha256=digest,
                case_count=len(cases), seed_ids=seed_ids,
                agent_model=agent_model, embedding_model=embedding_model,
                judge_enabled=not skip_judge, judge_model=active_judge_model,
                judge_uri=active_judge_uri,
                judge_rubric_version=JUDGE_RUBRIC_VERSION,
                judge_same_as_agent=(not skip_judge and active_judge_model == agent_model),
                eval_db_host=db_params["host"], eval_db_port=db_params["port"],
                eval_db_name=db_params["name"], skip_judge=skip_judge,
            )
            if hasattr(client, "log_params"):
                client.log_params(metadata.params())
            result = client.genai.evaluate(
                data=records, predict_fn=predict_fn, scorers=scorers,
            )
            mlflow_metrics = dict(getattr(result, "metrics", {}) or {})
            case_rows, feedback_by_name = _build_case_rows(cases, collected)

            metrics = {}
            aggregates = {}
            for name, feedbacks in feedback_by_name.items():
                aggregate = _aggregate_deterministic(
                    name, feedbacks, len(cases), mlflow_metrics,
                )
                aggregates[aggregate.name] = aggregate.to_dict()
                metrics[aggregate.name] = aggregate.value

            if judge_verdicts is not None:
                verdict_list = list(judge_verdicts)
            elif skip_judge:
                verdict_list = []
            else:
                verdict_list = collect_judge_verdicts(result, judge_model)

            judge_aggregate = aggregate_judge_verdicts(
                verdict_list, total_cases=len(cases), skip_judge=skip_judge,
            )
            metrics[judge_aggregate.name] = judge_aggregate.value
            metrics["triage_rationale_quality/coverage"] = judge_aggregate.coverage

            verdict_by_case = {verdict.case_id: verdict for verdict in verdict_list}
            for row in case_rows:
                verdict = verdict_by_case.get(row["case_id"])
                row["judge"] = verdict.to_dict() if verdict else {}

            if hasattr(client, "log_metrics"):
                client.log_metrics({
                    name: value for name, value in metrics.items() if value is not None
                })

            summary[run_name] = {
                "experiment_name": EXPERIMENT_NAME,
                "run_name": run_name,
                "run_id": metadata.run_id,
                "dataset_sha256": digest,
                "case_count": len(cases),
                "seed_ids": seed_ids,
                "metrics": metrics,
                "aggregates": aggregates,
                "judge": judge_aggregate.to_dict(),
                "cases": case_rows,
                "metadata": metadata.to_dict(),
                "status": "completed",
            }

    if isolation_snapshot is None:
        checker = isolation_checker or collect_eval_snapshot
        isolation_snapshot = checker()
    report = verify_isolation(isolation_snapshot, seed_ids or list(CANONICAL_IDS))
    for run in summary.values():
        run["isolation"] = report
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-judge", action="store_true",
        help="Ejecuta solo los scorers deterministas; la calidad queda N/D.",
    )
    args = parser.parse_args()
    summary = run_triage_eval(skip_judge=args.skip_judge)
    print(json.dumps(summary, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
