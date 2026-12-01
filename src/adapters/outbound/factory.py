"""Composición de persistencia; la aplicación desconoce SQLite, PostgreSQL y DATABASE_URL."""

import os
from contextlib import contextmanager
from collections.abc import Iterator

from src.adapters.outbound.sqlite_repository import SQLiteIncidentRepository
from src.application.ports import IncidentRepositoryPort

SQLITE_PREFIX = "sqlite:///"
POSTGRES_PREFIX = "postgresql://"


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


def create_incident_service(repo_factory=None):
    """Compone el servicio, manteniendo inyección de repositorios para pruebas."""
    import logging
    from functools import partial

    from src.application.services import IncidentService
    from src.adapters.outbound.langgraph_duplicate_detector import (
        HeuristicDuplicateDetector, LangGraphDuplicateDetector,
    )

    if repo_factory is not None and repo_factory is not repository_factory:
        return IncidentService(repo_factory)
    url = os.getenv("DATABASE_URL") or "sqlite:///:memory:"
    factory = partial(repository_factory, url)
    fallback = HeuristicDuplicateDetector(factory)
    if url.startswith(POSTGRES_PREFIX) and os.getenv("GEMINI_API_KEY"):
        try:
            from src.adapters.outbound.pgvector_semantic_store import PgVectorIncidentSemanticStore

            store = PgVectorIncidentSemanticStore(url)
            return IncidentService(factory, store, LangGraphDuplicateDetector(store, fallback))
        except Exception as error:
            logging.getLogger(__name__).warning("IA no disponible: %s", type(error).__name__)
    return IncidentService(factory, duplicate_detector=fallback)
