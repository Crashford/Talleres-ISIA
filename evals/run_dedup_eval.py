"""Comparación reproducible de detectores sobre un corpus aislado."""

import argparse
import hashlib
import json
import os
from dataclasses import asdict
from pathlib import Path

import mlflow

from evals.scorers.dedup_scorers import (
    build_dedup_rationale_judge, duplicate_decision_exact, short_circuit_strategy,
)
from evals.seed_corpus import prepare_eval_environment
from src.adapters.outbound.langgraph_duplicate_detector import (
    HeuristicDuplicateDetector, LangGraphDuplicateDetector,
)

DATASET_PATH = Path(__file__).resolve().parent / "datasets" / "dedup_golden.json"
EXPERIMENT_NAME = "incidentops-dedup-evals"


def load_dedup_dataset(path: str | Path = DATASET_PATH) -> list[dict]:
    cases = json.loads(Path(path).read_text(encoding="utf-8"))
    return [{"inputs": item["inputs"], "expectations": item["expectations"]} for item in cases]


def build_predict_fn(detector):
    def predict_fn(incident_id, title, raw_text, duplicate_group_key) -> dict:
        result = asdict(detector.detect_open_duplicates(
            incident_id, title, raw_text, duplicate_group_key,
        ))
        # La guía usa un nombre distinto al contrato histórico. Conservar ambos.
        result["native_strategy"] = result["strategy"]
        if result["strategy"] == "semantic_llm_verified":
            result["strategy"] = "langgraph_semantic_agent"
        return result

    return predict_fn


def run_dedup_eval(skip_judge: bool = False) -> dict:
    # Reducir ráfagas contra las cuotas gratuitas; se puede sobrescribir localmente.
    os.environ.setdefault("MLFLOW_GENAI_EVAL_MAX_WORKERS", "1")
    os.environ.setdefault("MLFLOW_GENAI_EVAL_MAX_SCORER_WORKERS", "1")
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI") or "http://localhost:5000")
    mlflow.set_experiment(EXPERIMENT_NAME)
    dataset = load_dedup_dataset()
    if len(dataset) != 8:
        raise ValueError("Se requieren exactamente ocho casos de evaluación.")
    environment = prepare_eval_environment()
    baseline = HeuristicDuplicateDetector(environment.repository_factory)
    agent = LangGraphDuplicateDetector(environment.semantic_store, baseline)
    scorers = [duplicate_decision_exact, short_circuit_strategy]
    judge_model = os.getenv("GEMINI_JUDGE_MODEL") or "gemini-2.5-flash"
    if not skip_judge:
        scorers.append(build_dedup_rationale_judge(judge_model))
    summary = {}
    for name, detector in (
        ("dedup_heuristic_baseline", baseline),
        ("dedup_langgraph_agent", agent),
    ):
        with mlflow.start_run(run_name=name) as run:
            mlflow.log_params({
                "detector": type(detector).__name__,
                "agent_model": os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite",
                "embedding_model": os.getenv("GEMINI_EMBEDDING_MODEL") or "gemini-embedding-001",
                "judge_model": "disabled" if skip_judge else judge_model,
                "dataset_sha256": hashlib.sha256(DATASET_PATH.read_bytes()).hexdigest(),
                "case_count": len(dataset),
                "seed_ids": ",".join(environment.seeded_ids),
                "strategy_alias": "semantic_llm_verified=langgraph_semantic_agent",
            })
            result = mlflow.genai.evaluate(
                data=dataset, predict_fn=build_predict_fn(detector), scorers=scorers,
            )
            summary[name] = {"run_id": run.info.run_id, "metrics": dict(result.metrics)}
    print(json.dumps(summary, ensure_ascii=False, indent=2, default=str))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-judge", action="store_true", help="Solo scorers deterministas.")
    run_dedup_eval(parser.parse_args().skip_judge)


if __name__ == "__main__":
    main()
