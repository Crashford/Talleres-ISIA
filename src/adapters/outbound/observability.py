"""Trazabilidad opt-in de adaptadores; sin dependencia en el núcleo."""

import logging
import os
from threading import Lock

logger = logging.getLogger(__name__)
_lock = Lock()
_autolog_configured = False


def is_mlflow_tracing_enabled():
    return os.getenv("MLFLOW_TRACING_ENABLED", "false").strip().lower() in {"true", "1", "yes", "on"}


def configure_mlflow_tracing(tracking_uri=None, experiment_name=None):
    """No toca MLflow cuando está desactivado; autolog se instala una vez."""
    global _autolog_configured
    if not is_mlflow_tracing_enabled():
        return
    try:
        import mlflow

        with _lock:
            if _autolog_configured and tracking_uri is None and experiment_name is None:
                return
            mlflow.set_tracking_uri(tracking_uri or os.getenv("MLFLOW_TRACKING_URI") or "http://localhost:5000")
            mlflow.set_experiment(experiment_name or os.getenv("MLFLOW_EXPERIMENT_NAME") or "incidentops-runtime")
            if not _autolog_configured:
                mlflow.langchain.autolog(log_traces=True, silent=True)
                _autolog_configured = True
    except Exception as error:
        logger.warning("No se pudo configurar tracing: %s", type(error).__name__)


def record_trace_attributes(attributes):
    """Adjunta atributos al span activo; una falla de observabilidad no altera decisiones."""
    if not is_mlflow_tracing_enabled():
        return
    try:
        import mlflow

        span = mlflow.get_current_active_span()
        if span is not None:
            span.set_attributes(attributes)
    except Exception as error:
        logger.warning("No se pudieron registrar atributos: %s", type(error).__name__)
