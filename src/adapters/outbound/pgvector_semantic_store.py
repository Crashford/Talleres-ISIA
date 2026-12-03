"""Almacenamiento semántico PostgreSQL; embeddings inyectables.

``connect_timeout=5`` solo acota el establecimiento de la conexión; no limita
embeddings, consultas ni el tiempo total de la operación.
"""
import os

import numpy as np
import psycopg
from pgvector.psycopg import register_vector

from src.domain.models import IncidentStatus, SimilarIncidentMatch

DIMENSIONS = 768


class PgVectorIncidentSemanticStore:
    def __init__(self, dsn: str, embeddings=None):
        self.dsn = dsn
        if embeddings is None:
            from langchain_google_genai import GoogleGenerativeAIEmbeddings

            embeddings = GoogleGenerativeAIEmbeddings(
                model=os.getenv("GEMINI_EMBEDDING_MODEL") or "gemini-embedding-001",
                google_api_key=os.environ["GEMINI_API_KEY"],
                output_dimensionality=DIMENSIONS,
            )
        self.embeddings = embeddings

    def _ensure_schema(self, conn):
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.commit()
        register_vector(conn)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS incident_embeddings (
                incident_id TEXT PRIMARY KEY, title TEXT NOT NULL,
                raw_text TEXT NOT NULL, component TEXT NOT NULL,
                status TEXT NOT NULL, embedding vector(768) NOT NULL
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS incident_embeddings_hnsw
            ON incident_embeddings USING hnsw (embedding vector_cosine_ops)
        """)
        conn.commit()

    @staticmethod
    def _vector(values):
        vector = np.asarray(values, dtype=np.float32)
        if vector.shape != (DIMENSIONS,) or not np.isfinite(vector).all() or not np.any(vector):
            raise ValueError("Embedding inválido: se requiere un vector finito no nulo de 768 dimensiones.")
        return vector

    def index_incident(
        self, incident_id: str, title: str, raw_text: str,
        component: str, status: IncidentStatus,
    ) -> None:
        vector = self._vector(self.embeddings.embed_documents(
            [f"{title}\n{raw_text}"], output_dimensionality=DIMENSIONS
        )[0])
        with psycopg.connect(self.dsn, connect_timeout=5) as conn:
            self._ensure_schema(conn)
            conn.execute("""
                INSERT INTO incident_embeddings
                    (incident_id, title, raw_text, component, status, embedding)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (incident_id) DO UPDATE SET title=EXCLUDED.title,
                    raw_text=EXCLUDED.raw_text, component=EXCLUDED.component,
                    status=EXCLUDED.status, embedding=EXCLUDED.embedding
            """, (incident_id, title, raw_text, component, status, vector))

    def search_similar(
        self, query_text: str, limit: int = 5, only_open: bool = True,
        exclude_incident_id: str | None = None, min_similarity: float = 0.45,
    ) -> list[SimilarIncidentMatch]:
        if not query_text.strip() or limit <= 0:
            raise ValueError("Consulta vacía o límite no positivo.")
        vector = self._vector(self.embeddings.embed_query(
            query_text, output_dimensionality=DIMENSIONS
        ))
        with psycopg.connect(self.dsn, connect_timeout=5) as conn:
            self._ensure_schema(conn)
            rows = conn.execute("""
                SELECT incident_id, title, component, status,
                       1 - (embedding <=> %s::vector) AS similarity_score,
                       left(raw_text, 1000) AS snippet
                FROM incident_embeddings
                WHERE (NOT %s OR status IN ('OPEN', 'IN_PROGRESS', 'ESCALATION_REQUIRED'))
                  AND incident_id IS DISTINCT FROM %s
                  AND 1 - (embedding <=> %s::vector) >= %s
                ORDER BY embedding <=> %s::vector
                LIMIT %s
            """, (vector, only_open, exclude_incident_id, vector, min_similarity, vector, limit)).fetchall()
        return [SimilarIncidentMatch(*row) for row in rows]
