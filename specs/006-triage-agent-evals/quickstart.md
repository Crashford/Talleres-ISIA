# Quickstart — H006 Evaluación cuantitativa del Agente de Triaje

**Feature**: `006-triage-agent-evals` | **Date**: 2026-12-10

Guía de validación y ejecución del experimento. No contiene resultados: la
Feature 006 aún no se ha implementado ni ejecutado. Las pruebas automatizadas son
offline; las corridas reales requieren `db-eval`, MLflow y el proveedor Gemini.

---

## 0. Requisitos

```sh
uv sync
```

No se añaden dependencias: `mlflow>=3.14,<4` ya está declarado. Docker Desktop es
necesario solo para la infraestructura experimental real.

---

## 1. Verificación offline

```sh
uv run ruff check src/ evals/ tests/
uv run pytest -v
uv run pytest -v tests/test_week4_triage_evals.py
```

Se espera que las fronteras Ruff sigan limpias y que las regresiones de H001–H005
continúen verdes, junto con las pruebas nuevas de dataset, scorers, juez,
observadores y runner. No se declara que ya hayan pasado: deben verificarse tras
la implementación.

Las pruebas nuevas no requieren Gemini, Internet, Docker ni un servidor MLflow
activo; usan dobles y monkeypatch.

---

## 2. Infraestructura experimental aislada

Con Docker Desktop iniciado, desde la raíz:

```sh
docker compose --profile eval config -q
docker compose --profile eval up -d db-eval mlflow
docker compose --profile eval ps
```

Servicios:

| Servicio | Puerto | Uso |
|---|---|---|
| `db-eval` | `127.0.0.1:5433` | PostgreSQL experimental `incidentops_eval`. |
| `mlflow` | `127.0.0.1:5000` | Tracking local con SQLite en volumen propio. |
| `db` | `127.0.0.1:5432` | Operativa; **no** se usa en la evaluación. |

Verificar que `db-eval` y `mlflow` estén saludables antes de continuar.

---

## 3. Configuración local

Añadir al `.env` local, sin reemplazar valores operativos ni compartir secretos:

```dotenv
EVAL_DATABASE_URL=postgresql://incidentops:incidentops@127.0.0.1:5433/incidentops_eval
GEMINI_API_KEY=<clave-local>
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_EMBEDDING_MODEL=gemini-embedding-001
GEMINI_JUDGE_MODEL=gemini-2.5-flash
MLFLOW_TRACKING_URI=http://localhost:5000
```

Reglas:

- `EVAL_DATABASE_URL` debe apuntar a PostgreSQL local en 5433 y a una base
  terminada en `_eval`; las guardas de `prepare_eval_environment()` rechazan otra
  configuración.
- No se usa `DATABASE_URL` operativa.
- `GEMINI_JUDGE_MODEL` es independiente de `GEMINI_MODEL`.
- No se publican `.env`, claves ni DSNs con credenciales.

---

## 4. Sembrar el corpus canónico

```sh
uv run --env-file .env python -m evals.seed_corpus
```

Debe informar exactamente los ocho IDs canónicos:

```text
INC-1001, INC-1002, INC-1003, INC-1004, INC-1005, INC-1007, INC-1009, INC-1010
```

Esto solo toca `db-eval`. No se insertan los casos `TRIAGE-*`.

---

## 5. Ejecutar la comparación

Con juez:

```sh
uv run --env-file .env python -m evals.run_triage_eval
```

Sin juez:

```sh
uv run --env-file .env python -m evals.run_triage_eval --skip-judge
```

El runner debe registrar dos corridas sobre las mismas diez entradas:

| Experimento | Corrida | Predictor |
|---|---|---|
| `incidentops-triage-evals` | `triage_rules_baseline` | `RuleBasedTriageClassifier(strategy="heuristic")` |
| `incidentops-triage-evals` | `triage_langgraph_agent` | `LangGraphTriageAgent` real |

Métricas esperadas:

- `severity_exact_match/mean`
- `team_exact_match/mean`
- `domain_contract_and_strategy/mean`
- `triage_rationale_quality/mean` (solo con juez)
- `triage_rationale_quality/coverage` (con juez)

`--skip-judge` no invoca al juez; la calidad queda N/D/ausente, nunca `0.0`. El
agente y los embeddings pueden seguir requiriendo Gemini.

---

## 6. Inspeccionar resultados

Abrir `http://localhost:5000` o generar un informe:

```sh
uv run --env-file .env python -m evals.inspect_eval \
  --experiment incidentops-triage-evals \
  --output evals/triage_report.md
```

Comprobar:

- exactamente dos corridas comparables;
- mismas diez entradas;
- `triage_rules_baseline` con `strategy=heuristic`;
- `triage_langgraph_agent` con `langgraph_agent` o `heuristic_fallback`;
- métricas deterministas por caso y agregadas;
- modelo, URI, rúbrica y veredicto del juez por caso;
- cobertura del juez y estados de error;
- evidencias referenciadas en la justificación;
- N/D cuando no hay veredictos válidos o se usó `--skip-judge`.

No se publican resultados que no provengan de una corrida real y trazable.

---

## 7. Comprobaciones de aislamiento

Después de la corrida:

- el corpus sigue teniendo exactamente los ocho IDs canónicos;
- no hay IDs `TRIAGE-*` en `incidents` ni en `incident_embeddings`;
- cada llamada de recuperación usó el `exclude_incident_id` del caso;
- ninguna referencia devuelta repite el ID evaluado;
- la base operativa `db` y su volumen no cambiaron;
- no se modificó `src/`.

Si `db-eval`, MLflow o el proveedor no están disponibles, la corrida debe fallar
de forma explícita; no se sustituyen datos ni se inventan métricas.

---

## 8. Calibración Humano-vs-Juez

Sobre una corrida real identificada:

1. Exportar los diez casos `TRIAGE-01`..`TRIAGE-10` con reporte, severidad y
   equipo obtenidos, predicción, rationale y evidencias.
2. Ocultar el veredicto del juez al revisor.
3. Asignar `yes`/`no` y un comentario crítico por caso antes de ver el juez.
4. Unir por `case_id`; calcular matriz 2×2 (TP, TN, FP, FN), acuerdo simple y
   Kappa de Cohen opcional.
5. Registrar acuerdos y desacuerdos, modelo, URI, rúbrica y propuesta de mejora.
6. Guardar la evidencia en `evals/calibration/` sin secretos.

Si faltan veredictos válidos, no se declara un acuerdo definitivo sobre diez
casos; los errores o ausentes no se convierten en `no`. No se ajusta el golden
dataset ni se inventan veredictos para mejorar la concordancia.

`EVALS_LOG.md` se completa en el Reto 3 con la plantilla oficial: encabezado;
Sección 1 cuantitativa (deduplicación y triaje); Sección 2 calibración; Sección 3
análisis arquitectónico/metodológico; Sección 4 evidencia de verificación con
salidas completas de Ruff y pytest.

---

## 9. Diagnóstico

| Síntoma | Verificación |
|---|---|
| `EVAL_DATABASE_URL` rechazada | PostgreSQL local, puerto 5433, base `_eval`, sin parámetros, distinta de `DATABASE_URL`. |
| Falla la siembra | `GEMINI_API_KEY` presente; `db-eval` saludable; ocho canónicos disponibles. |
| `gemini-2.5-flash` no disponible | `.env` puede usar `gemini-3.5-flash-lite`; registrar el cambio y el riesgo de autopreferencia. |
| Cuota agotada | Ejecutar `--skip-judge`; los deterministas siguen siendo válidos. |
| Métrica del juez ausente | Es N/D si no hay veredictos válidos; no es cero. |
| `heuristic_fallback` | Registrar la degradación; si la causa no está expuesta, usar `fallback_unobserved`; no contarla como error de exactitud ni del juez. |
| Trazas duplicadas | El runner deduplica por `case_id`; verificar una fila por caso. |

---

## 10. Criterios de aceptación

- Dataset de exactamente diez casos, con cobertura completa y sin mutaciones.
- Scorers deterministas con nombres exactos y coincidencia exacta.
- `domain_contract_and_strategy` negativo para baseline, fallback y literales
  inválidos.
- Juez con `make_judge`, URI `gemini:/`, `Literal["yes","no"]` y
  `generate_rationale_first=True`.
- Juez sin expectativas y limitado a evidencias referenciadas.
- `--skip-judge` solo omite al juez; calidad N/D, nunca cero.
- Dos corridas comparables, mismo dataset, corpus intacto y sin inserciones.
- Pruebas offline y regresiones conservadas.
- Calibración humana con matriz de confusión y veredictos independientes.
- Sin resultados inventados ni secretos publicados.
