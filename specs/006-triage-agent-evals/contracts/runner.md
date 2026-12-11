# Contrato del runner experimental — H006

**Feature**: `006-triage-agent-evals`
**Módulo**: `evals/run_triage_eval.py`

---

## 1. Interfaz

```sh
uv run --env-file .env python -m evals.run_triage_eval
uv run --env-file .env python -m evals.run_triage_eval --skip-judge
```

Opcional:

```sh
uv run --env-file .env python -m evals.inspect_eval \
  --experiment incidentops-triage-evals \
  --output evals/triage_report.md
```

## 2. Variables de entorno

| Variable | Uso |
|---|---|
| `EVAL_DATABASE_URL` | Obligatoria para la corrida real; PostgreSQL local aislado en 5433 y base `_eval`. |
| `GEMINI_API_KEY` | Agente, embeddings y siembra del corpus; no se registra. |
| `GEMINI_MODEL` | Modelo del agente; por defecto `gemini-3.5-flash-lite`. |
| `GEMINI_EMBEDDING_MODEL` | Modelo de embeddings; por defecto `gemini-embedding-001`. |
| `GEMINI_JUDGE_MODEL` | Modelo del juez; por defecto `gemini-2.5-flash`. |
| `MLFLOW_TRACKING_URI` | Servidor local; por defecto `http://localhost:5000`. |

No se usa `DATABASE_URL` operativa. No se registran claves, contraseñas ni DSNs
completos.

## 3. Constantes contractuales

| Constante | Valor |
|---|---|
| Experimento | `incidentops-triage-evals` |
| Corrida baseline | `triage_rules_baseline` |
| Corrida agente | `triage_langgraph_agent` |
| Dataset | `evals/datasets/triage_golden.json` |
| Casos | 10 |
| Corpus canónico | 8 IDs de `prepare_eval_environment()` |

## 4. Flujo

1. Cargar y validar el golden dataset; abortar si falla.
2. Configurar MLflow y el experimento.
3. Ejecutar secuencialmente (`MLFLOW_GENAI_EVAL_MAX_WORKERS=1`,
   `MLFLOW_GENAI_EVAL_MAX_SCORER_WORKERS=1`) para aislar evidencias y reducir
   ráfagas de cuota.
4. Ejecutar `prepare_eval_environment()` una sola vez.
5. Construir las dos corridas:
   - baseline `RuleBasedTriageClassifier(strategy="heuristic")`;
   - agente `LangGraphTriageAgent` con el almacén real envuelto por
     `RecordingSemanticStore` y `EvidenceBundle`, sin envolver el LLM.
6. Ejecutar `mlflow.genai.evaluate()` con el mismo dataset y los mismos scorers
   para ambas corridas.
7. Registrar parámetros, métricas, artefacto por caso y resumen.

## 5. Entradas y expectativas

- Ambas corridas reciben las mismas diez entradas.
- El `predict_fn` tiene firma `(incident_id: str, raw_text: str) -> dict`.
- MLflow le pasa solo `inputs`; las expectativas no se pasan al clasificador.
- Las expectativas se usan únicamente por los scorers.
- El juez no recibe expectativas en su rúbrica.

## 6. Aislamiento experimental

- Solo `EVAL_DATABASE_URL`; nunca `DATABASE_URL` operativa.
- `prepare_eval_environment()` se ejecuta una vez; no se reinicia entre corridas.
- No se insertan los casos `TRIAGE-*` en `incidents` ni en
  `incident_embeddings`.
- El baseline no usa almacén semántico.
- El agente usa el almacén real con `limit=3`, `only_open=False`,
  `exclude_incident_id=incident_id`, `min_similarity=0.45`.
- El observador verifica `exclude_incident_id == case_id` y que ninguna referencia
  devuelta tenga el mismo ID.
- Al finalizar, verificar que el corpus sigue teniendo los ocho IDs canónicos y
  que no aparecen IDs `TRIAGE-*` en las tablas experimentales.
- Si `db-eval`, MLflow o el proveedor no están disponibles, la corrida falla de
  forma explícita; no se sustituyen por datos operativos ni se inventan
  resultados.

## 7. Scorers

| Scorer | Condición |
|---|---|
| `severity_exact_match` | Siempre. |
| `team_exact_match` | Siempre. |
| `domain_contract_and_strategy` | Siempre. |
| `triage_rationale_quality` | Solo si el juez está habilitado. |

Con `--skip-judge` se ejecutan solo los tres deterministas.

## 8. Parámetros de corrida

Cada corrida registra como mínimo:

- `experiment_name`, `run_name`, `run_id`;
- `dataset_sha256`, `case_count=10`, `seed_ids`;
- `baseline_strategy=heuristic`;
- `agent_strategy_contract=langgraph_agent`;
- `agent_model`, `embedding_model`;
- `judge_enabled`, `judge_model`, `judge_uri`, `judge_rubric_version`;
- `judge_same_as_agent`;
- `eval_db_host`, `eval_db_port`, `eval_db_name`;
- `skip_judge`.

## 9. Métricas

- Deterministas: proporción de `yes` por caso y agregado `/mean`.
- Juez: `yes / (yes + no)`, excluyendo errores y ausentes; cobertura sobre 10.
- N/D si no hay casos válidos o con `--skip-judge`; nunca `0.0` por ausencia.
- Si MLflow no agrega el juez, el runner lo calcula desde `result.result_df` o
  las trazas, deduplicando por `case_id`.
- Se registra la fuente de agregación (`mlflow` o `explicit`).
- No se aplican umbrales mínimos de exactitud, calidad o mejora; los valores son
  empíricos.

## 10. Artefactos

Por corrida:

- métricas agregadas en MLflow;
- parámetros y etiquetas;
- artefacto JSON por caso con `case_id`, `inputs`, `expectations`, predicción,
  evidencias, estados, feedback determinista y veredicto del juez;
- resumen JSON con `run_id`, métricas, cobertura, conteos de error y estado.

Cada `case_id` aparece una vez por corrida. Las trazas internas de Gemini,
embeddings o LangGraph no crean filas ni evaluaciones adicionales.

## 11. Errores

| Condición | Comportamiento |
|---|---|
| Dataset inválido | Abortar antes de preparar entorno; sin métricas parciales. |
| `EVAL_DATABASE_URL` inválida | Abortar; no usar `DATABASE_URL`. |
| `db-eval`/MLflow no disponibles | Error explícito; sin resultados inventados. |
| Fallback del agente | Registrar `heuristic_fallback`; si la causa no está expuesta, usar `fallback_unobserved` y no inventarla. |
| Juez no disponible | Clasificar `provider_error`/`quota`/`timeout`/`unavailable`; calidad N/D; la corrida determinista sigue siendo válida. |
| `--skip-judge` | Omitir solo el juez; deterministas siguen. |

## 12. Criterios de aceptación

- Dos corridas comparables con nombres exactos sobre el mismo dataset.
- Mismas diez entradas sin expectativas en los clasificadores.
- Ocho canónicos intactos; ningún `TRIAGE-*` insertado.
- `exclude_incident_id` verificado en la recuperación.
- Métricas por caso y agregadas trazables.
- N/D correcto sin juez; sin `0.0` por ausencia.
- Sin cambios en `src/` ni en la base operativa.
