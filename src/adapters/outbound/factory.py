"""Composición de persistencia; la aplicación desconoce SQLite, PostgreSQL y DATABASE_URL."""

import logging
import os
from contextlib import contextmanager
from collections.abc import Iterator
from functools import partial

from src.adapters.outbound.langgraph_duplicate_detector import (
    HeuristicDuplicateDetector, LangGraphDuplicateDetector,
)
from src.adapters.outbound.langgraph_triage_agent import (
    TRIAGE_LLM_TIMEOUT_SECONDS, TRIAGE_RETRIEVAL_TIMEOUT_SECONDS,
    LangGraphTriageAgent, RuleBasedTriageClassifier,
)
from src.adapters.outbound.sqlite_repository import SQLiteIncidentRepository
from src.adapters.outbound.observability import configure_mlflow_tracing
from src.application.ports import IncidentRepositoryPort

SQLITE_PREFIX = "sqlite:///"
POSTGRES_PREFIX = "postgresql://"
PgVectorIncidentSemanticStore = None


@contextmanager
def repository_factory(database_url: str | None = None) -> Iterator[IncidentRepositoryPort]:
    url = database_url if database_url is not None else os.environ.get("DATABASE_URL", "sqlite:///:memory:")

    if url.startswith(SQLITE_PREFIX):
        path = url[len(SQLITE_PREFIX):]
        if not path:
            raise ValueError("DATABASE_URL debe indicar una ruta SQLite válida.")
        with SQLiteIncidentRepository(path) as repo:
            yield repo
        return

    if url.startswith(POSTGRES_PREFIX):
        from src.adapters.outbound.postgres_repository import PostgresIncidentRepository

        with PostgresIncidentRepository(url) as repo:
            yield repo
        return

    raise ValueError("DATABASE_URL debe usar sqlite:///... o postgresql://...")


create_repository = repository_factory


def _env_float(name: str, default: float) -> float:
    try:
        value = float(os.getenv(name, ""))
    except ValueError:
        return default
    return value if value > 0 else default


def _semantic_store_type():
    global PgVectorIncidentSemanticStore
    if PgVectorIncidentSemanticStore is None:
        from src.adapters.outbound.pgvector_semantic_store import (
            PgVectorIncidentSemanticStore as default_store,
        )

        PgVectorIncidentSemanticStore = default_store
    return PgVectorIncidentSemanticStore


def _classifier(store=None):
    if not os.getenv("GEMINI_API_KEY"):
        return RuleBasedTriageClassifier(strategy="heuristic_fallback")
    return LangGraphTriageAgent(
        semantic_store=store,
        fallback=RuleBasedTriageClassifier(strategy="heuristic_fallback"),
        retrieval_timeout_seconds=_env_float(
            "TRIAGE_RETRIEVAL_TIMEOUT_SECONDS", TRIAGE_RETRIEVAL_TIMEOUT_SECONDS,
        ),
        llm_timeout_seconds=_env_float(
            "TRIAGE_LLM_TIMEOUT_SECONDS", TRIAGE_LLM_TIMEOUT_SECONDS,
        ),
    )


def create_incident_service(repo_factory=None):
    """Compone el servicio, manteniendo inyección de repositorios para pruebas."""
    configure_mlflow_tracing()
    from src.application.services import IncidentService

    if repo_factory is not None and repo_factory is not repository_factory:
        return IncidentService(
            repo_factory, triage_classifier=_classifier(store=None),
        )

    url = os.getenv("DATABASE_URL") or "sqlite:///:memory:"
    factory = partial(repository_factory, url)
    fallback = HeuristicDuplicateDetector(factory)
    store = None
    detector = fallback
    if url.startswith(POSTGRES_PREFIX) and os.getenv("GEMINI_API_KEY"):
        try:
            store = _semantic_store_type()(url)
            detector = LangGraphDuplicateDetector(store, fallback)
        except Exception as error:
            logging.getLogger(__name__).warning("IA no disponible: %s", type(error).__name__)
            store = None
            detector = fallback
    return IncidentService(
        factory, store, detector, _classifier(store=store),
    )
