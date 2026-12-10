# Semana 4 — Práctica guiada: evaluación sistemática de duplicados

## Alcance y decisiones

Base: cierre de Semana 3 (2150211). Se añade exclusivamente el entorno experimental
de la guía; no se modifica la lógica de producción. Los tres Ruff de fronteras
prohíben MLflow y evals. No se anticipan ADR-006, Spec Kit ni evals de triaje.

- db-eval usa puerto 5433, base incidentops_eval y volumen propio. MLflow 3.18
  usa 5000 y SQLite en volumen propio; ambos se publican solo en loopback y
  únicamente se activan con el perfil eval. db y api permanecen intactos.
- La guarda de la siembra exige PostgreSQL local en 5433, sufijo _eval, sin
  parámetros DSN, y bloquea equivalencias con DATABASE_URL. Solo trunca tablas
  públicas conocidas; no utiliza CASCADE. Ejecutar únicamente contra db-eval.
- Los títulos del corpus son etiquetas descriptivas; las claves y metadatos
  provienen del clasificador determinista existente, no del LLM evaluado.
  Las fechas originales sin zona horaria se interpretan como Colombia UTC-5.
- Se preservan los ocho casos y expectativas del golden dataset, sin ajustar
  expectativas después de observar resultados. Los tres casos nuevos se
  redactaron a partir de los escenarios de la guía.
- La estrategia de producción de Semana 3 se llama semantic_llm_verified; la
  guía usa langgraph_semantic_agent. El predictor registra native_strategy y
  traduce exclusivamente ese alias a strategy; no transforma fallback ni
  cortocircuito. El baseline usa heuristic_fallback como contrato histórico:
  short_circuit_strategy mide adherencia a la ruta agéntica, no exactitud del
  baseline; un no en ese scorer es esperado para la heurística.
- El juez evalúa groundedness con rúbrica y modelo separado. Las métricas son
  empíricas: no se presupone que el agente sea mejor en todos los casos.
- Se limita la concurrencia por defecto para reducir ráfagas de cuota.
- --skip-judge omite solamente el juez; los embeddings y el detector agéntico
  siguen requiriendo Gemini. Los reportes temporales no se versionan.

## Reproducción en Windows (PowerShell)

Desde la raíz, con Docker Desktop iniciado:

    uv lock
    uv sync --locked
    uv run ruff check src/ evals/ tests/
    uv run pytest -v
    docker compose --profile eval config -q
    docker compose --profile eval up -d db-eval mlflow
    docker compose --profile eval ps

Añadir a .env local (no reemplazar los valores de Semana 3 ni compartir la clave):

    EVAL_DATABASE_URL=postgresql://incidentops:incidentops@127.0.0.1:5433/incidentops_eval
    GEMINI_JUDGE_MODEL=gemini-2.5-flash
    MLFLOW_TRACKING_URI=http://localhost:5000

Ajustar credenciales de db-eval a POSTGRES_USER/POSTGRES_PASSWORD locales si
se personalizaron; comprobar en AI Studio que los modelos estén habilitados.
Luego:

    uv run --env-file .env python -m evals.seed_corpus
    uv run --env-file .env python -m evals.run_dedup_eval
    uv run --env-file .env python -m evals.inspect_eval --experiment incidentops-dedup-evals --output evals/dedup_report.md

Si hay cuota insuficiente del juez, ejecutar primero:

    uv run --env-file .env python -m evals.run_dedup_eval --skip-judge

Inspeccionar http://localhost:5000 y comparar las corridas
dedup_heuristic_baseline y dedup_langgraph_agent por
duplicate_decision_exact/mean, short_circuit_strategy/mean y
dedup_rationale_groundedness/mean. Revisar cada caso, en especial INC-1008,
INC-3202, INC-3203, INC-4101, INC-4102 e INC-4103; valorar críticamente el juez.
N/D significa métrica ausente, no cero. No publicar reportes con secretos.

## Estado de verificación

Código propuesto sobre el repositorio. No hay acceso a Docker, red de paquetes
ni credenciales Gemini desde el entorno de edición. Pendientes: resolver y
versionar uv.lock con uv lock, ejecutar Ruff y pytest, validar servicios,
sembrar corpus y registrar las dos corridas reales. No se afirman métricas,
pruebas aprobadas ni resultados empíricos sin ejecución. El cierre de Semana 3
se mantiene intacto en main hasta verificar esta rama.
