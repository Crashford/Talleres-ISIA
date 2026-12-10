"""Inspecciona corridas y trazas reales de MLflow; exportación Markdown."""

import argparse
import json
import os
from pathlib import Path

import mlflow
from mlflow.entities import Feedback

from evals.run_dedup_eval import EXPERIMENT_NAME


def _as_dict(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return {}
    return value if isinstance(value, dict) else {}


def _dump(value):
    return json.dumps(value, ensure_ascii=False, indent=2, default=str)


def _cell(value):
    return str(value).replace("|", r"\|").replace("\n", " ")


def trace_to_case(trace):
    inputs = _as_dict(trace.data.request)
    outputs = _as_dict(trace.data.response)
    if isinstance(inputs.get("inputs"), dict):
        inputs = inputs["inputs"]
    expectations = {}
    feedback = []
    for assessment in trace.info.assessments:
        if isinstance(assessment, Feedback) or getattr(assessment, "feedback", None) is not None:
            feedback.append({
                "name": assessment.name,
                "value": assessment.value,
                "rationale": assessment.rationale,
                "error": str(getattr(assessment, "error", None) or ""),
            })
        elif getattr(assessment, "expectation", None) is not None:
            expectations[assessment.name] = assessment.value
    return {
        "incident_id": inputs.get("incident_id", "(sin ID)"),
        "inputs": inputs, "outputs": outputs,
        "expectations": expectations, "feedback": feedback,
        "trace_id": trace.info.trace_id,
    }


def render_experiment_markdown(experiment_name: str, runs: list[dict]) -> str:
    lines = [f"# {experiment_name}", "", "## Métricas comparativas", ""]
    metrics = sorted({key for run in runs for key in run["metrics"] if key.endswith("/mean")})
    lines.append("| Métrica | " + " | ".join(_cell(run["name"]) for run in runs) + " |")
    lines.append("| --- | " + " | ".join("---" for _ in runs) + " |")
    for metric in metrics:
        values = [run["metrics"].get(metric) for run in runs]
        lines.append("| " + _cell(metric) + " | " + " | ".join(
            "N/D" if value is None else f"{value:.4f}" for value in values
        ) + " |")
    for run in runs:
        lines.extend(["", f"## {run['name']}", "", f"Run ID: {run['run_id']}",
                      f"Estado: {run.get('status', 'N/D')}",
                      f"Trazas: {len(run['cases'])}", ""])
        for case in sorted(run["cases"], key=lambda item: item["incident_id"]):
            lines.extend([
                f"### {case['incident_id']}", "", f"Trace ID: {case.get('trace_id', 'N/D')}", "",
                "Entrada:", "", "\x60\x60\x60json", _dump(case["inputs"]), "\x60\x60\x60", "",
                "Salida estructurada:", "", "\x60\x60\x60json", _dump(case["outputs"]), "\x60\x60\x60", "",
                "Justificación: " + str(case["outputs"].get("rationale", "N/D")), "",
                "Expectativas:", "", "\x60\x60\x60json", _dump(case["expectations"]), "\x60\x60\x60", "",
                "| Feedback | Valor | Justificación / error |", "| --- | --- | --- |",
            ])
            for item in case["feedback"]:
                lines.append("| " + " | ".join(_cell(value) for value in (
                    item["name"], item.get("value"), item.get("rationale") or item.get("error") or "",
                )) + " |")
            if not case["feedback"]:
                lines.append("| N/D | N/D | Sin feedback registrado |")
    if not runs:
        lines.append("\nNo se encontraron corridas.")
    return "\n".join(lines) + "\n"


def inspect_experiment(experiment_name: str, tracking_uri: str, run_name: str | None = None) -> str:
    mlflow.set_tracking_uri(tracking_uri)
    experiment = mlflow.get_experiment_by_name(experiment_name)
    if experiment is None:
        raise ValueError(f"Experimento inexistente: {experiment_name}")
    selected = {}
    for run in mlflow.search_runs(
        experiment_ids=[experiment.experiment_id], output_format="list",
        order_by=["attributes.start_time DESC"],
    ):
        name = run.info.run_name or run.data.tags.get("mlflow.runName", run.info.run_id)
        if (run_name and name != run_name) or name in selected:
            continue
        traces = mlflow.search_traces(
            locations=[experiment.experiment_id], run_id=run.info.run_id, return_type="list",
        )
        selected[name] = {
            "name": name, "run_id": run.info.run_id, "status": run.info.status,
            "metrics": dict(run.data.metrics), "cases": [trace_to_case(trace) for trace in traces],
        }
    return render_experiment_markdown(experiment_name, list(selected.values()))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment", default=EXPERIMENT_NAME)
    parser.add_argument("--run-name")
    parser.add_argument("--tracking-uri", default=os.getenv("MLFLOW_TRACKING_URI") or "http://localhost:5000")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = inspect_experiment(args.experiment, args.tracking_uri, args.run_name)
    if args.output:
        args.output.write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
