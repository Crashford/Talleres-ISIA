"""Corpus canónico y preparación exclusiva de PostgreSQL de evaluación."""

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from functools import partial
from pathlib import Path
from urllib.parse import unquote, urlsplit
from collections.abc import Callable

import psycopg

from src.adapters.outbound.factory import create_repository
from src.adapters.outbound.pgvector_semantic_store import PgVectorIncidentSemanticStore
from src.application.ports import IncidentRepositoryPort, IncidentSemanticSearchPort
from src.domain.models import Incident
from src.domain.triage_rules import classify_incident_report

SAMPLE_PATH = Path(__file__).resolve().parents[1] / "data" / "sample_incidents.json"
CANONICAL_IDS = (
    "INC-1001", "INC-1002", "INC-1003", "INC-1004",
    "INC-1005", "INC-1007", "INC-1009", "INC-1010",
)
TITLES = {
    "INC-1001": "Error HTTP 502 en gateway de pagos",
    "INC-1002": "Cuenta personal bloqueada",
    "INC-1003": "Dashboard histórico lento con muchos registros",
    "INC-1004": "Cambio cosmético del botón CSV",
    "INC-1005": "Saturación del pool PostgreSQL",
    "INC-1007": "Exposición de facturas entre organizaciones",
    "INC-1009": "Exportación mensual Excel lenta",
    "INC-1010": "Rotación de certificado TLS de staging",
}


def _validate_eval_dsn(dsn: str) -> str:
    if not dsn or not dsn.strip():
        raise ValueError("EVAL_DATABASE_URL es obligatoria.")
    try:
        parsed = urlsplit(dsn)
        database = unquote(parsed.path.removeprefix("/"))
        port = parsed.port
    except ValueError:
        raise ValueError("EVAL_DATABASE_URL no es válida.") from None
    if (
        parsed.scheme != "postgresql" or parsed.hostname not in {"localhost", "127.0.0.1"}
        or port != 5433 or not database.endswith("_eval") or "/" in database
        or parsed.query or parsed.fragment
    ):
        raise ValueError("Se requiere PostgreSQL local aislado en puerto 5433 y BD terminada en _eval, sin parámetros.")
    operational = os.getenv("DATABASE_URL", "").strip()
    if operational:
        try:
            other = urlsplit(operational)
            same_local_database = (
                other.scheme in {"postgres", "postgresql"}
                and other.hostname in {"localhost", "127.0.0.1", "db-eval"}
                and (other.port or 5432) == port
                and unquote(other.path.removeprefix("/")) == database
            )
        except ValueError:
            raise ValueError("DATABASE_URL no es válida; se cancela el reset.") from None
        if dsn == operational or same_local_database:
            raise ValueError("La BD de evaluación coincide con DATABASE_URL.")
    return dsn


def resolve_eval_database_url() -> str:
    return _validate_eval_dsn(os.getenv("EVAL_DATABASE_URL", "").strip())


def reset_eval_tables(eval_dsn: str) -> None:
    """Revalida el destino antes de cualquier operación destructiva."""
    dsn = _validate_eval_dsn(eval_dsn)
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        actual_db = conn.execute("SELECT current_database()").fetchone()[0]
        if actual_db != unquote(urlsplit(dsn).path.removeprefix("/")):
            raise ValueError("La base conectada no corresponde al destino de evaluación.")
        tables = []
        for table in ("public.incident_embeddings", "public.incidents"):
            if conn.execute("SELECT to_regclass(%s)", (table,)).fetchone()[0] is not None:
                tables.append(table)
        if tables:
            # Los identificadores provienen exclusivamente de la lista fija anterior.
            conn.execute("TRUNCATE TABLE " + ", ".join(tables))


@dataclass(frozen=True)
class SeedRecord:
    incident: Incident
    raw_text: str


def load_seed_corpus(sample_path: str | Path = SAMPLE_PATH) -> list[SeedRecord]:
    rows = json.loads(Path(sample_path).read_text(encoding="utf-8"))
    selected = {}
    for row in rows:
        if row["id"] in CANONICAL_IDS:
            if row["id"] in selected:
                raise ValueError("ID canónico repetido en las muestras.")
            selected[row["id"]] = row
    if set(selected) != set(CANONICAL_IDS):
        raise ValueError("El archivo no contiene los ocho incidentes canónicos.")
    records = []
    for incident_id in CANONICAL_IDS:
        row = selected[incident_id]
        raw = row["raw_text"]
        triage = classify_incident_report(incident_id, raw)
        created_at = datetime.fromisoformat(row["created_at"])
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone(timedelta(hours=-5)))
        records.append(SeedRecord(Incident(
            incident_id=incident_id, title=TITLES[incident_id],
            component=triage.component, severity=triage.severity,
            status="OPEN", created_at=created_at,
            recommended_team=triage.recommended_team,
            duplicate_group_key=triage.duplicate_group_key,
        ), raw))
    return records


def seed_eval_corpus(
    repository: IncidentRepositoryPort,
    semantic_store: IncidentSemanticSearchPort | None = None,
    sample_path: str | Path = SAMPLE_PATH,
) -> list[str]:
    indexed = []
    for record in load_seed_corpus(sample_path):
        incident = record.incident
        if not repository.save_incident(incident):
            raise RuntimeError(f"No se pudo guardar {incident.incident_id}; reinicia la siembra.")
        if semantic_store is not None:
            semantic_store.index_incident(
                incident.incident_id, incident.title, record.raw_text,
                incident.component, incident.status,
            )
        indexed.append(incident.incident_id)
    return indexed


@dataclass(frozen=True)
class PreparedEvalEnvironment:
    repository_factory: Callable
    semantic_store: IncidentSemanticSearchPort
    seeded_ids: list[str]


def prepare_eval_environment() -> PreparedEvalEnvironment:
    dsn = resolve_eval_database_url()
    if not os.getenv("GEMINI_API_KEY", "").strip():
        raise ValueError("GEMINI_API_KEY es necesaria para indexar el corpus.")
    store = PgVectorIncidentSemanticStore(dsn=dsn)
    reset_eval_tables(dsn)
    factory = partial(create_repository, dsn)
    with factory() as repository:
        ids = seed_eval_corpus(repository, store)
    return PreparedEvalEnvironment(factory, store, ids)


def main() -> None:
    environment = prepare_eval_environment()
    print("Incidentes indexados exclusivamente en db-eval:")
    print("\n".join(environment.seeded_ids))


if __name__ == "__main__":
    main()
