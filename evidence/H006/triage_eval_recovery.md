# H006 — Recuperación de la primera evaluación real

## Defecto comprobado

El runner extraía los veredictos únicamente de `result.result_df`. En MLflow 3.18.1 los assessments del juez se persisten en `trace.info.assessments` como `Feedback` LLM_JUDGE; el `result_df` real no contenía las columnas del juez. Por eso cada caso quedó con `judge: {}`, la calidad se registró como `null` y la cobertura como `0.0`, aunque las diez trazas sí contenían un veredicto válido.

Además, la API instalada de `mlflow.search_traces` no acepta `experiment_id` como argumento; el patrón compatible es `locations=[experiment_id]` junto con `run_id` y `return_type="list"`.

## Corridas originales

| Corrida | Run ID | Estado | Trazas | Casos únicos |
| --- | --- | --- | --- | --- |
| triage_rules_baseline | c5d3f469d29249769d792b5608454a81 | FINISHED | 10 | 10 |
| triage_langgraph_agent | 6b443828f711419cb9832813a17d08d9 | FINISHED | 10 | 10 |

## Métricas recuperadas

| Métrica | Baseline histórica | Baseline recuperada | Agente histórica | Agente recuperada |
| --- | --- | --- | --- | --- |
| severity_exact_match/mean | 0.7 | 0.7 | 0.7 | 0.7 |
| team_exact_match/mean | 0.8 | 0.8 | 0.9 | 0.9 |
| domain_contract_and_strategy/mean | 0.0 | 0.0 | 0.7 | 0.7 |
| triage_rationale_quality/mean | no registrada | 0.9000 | no registrada | 0.8000 |
| triage_rationale_quality/coverage | 0.0 | 1.0000 | 0.0 | 1.0000 |

Veredictos válidos recuperados: baseline 10/10; agente 10/10. La fórmula aplicada es `yes / (yes + no)`, excluyendo errores y resultados ausentes de la calidad pero no de la cobertura.

## Asociación y deduplicación

Cada assessment se asoció a un caso mediante el `incident_id` del payload persistido en la traza, aceptando solo `TRIAGE-01`..`TRIAGE-10`. Las trazas internas sin caso y los duplicados se excluyeron; se conservó un veredicto por caso, priorizando el evaluado y, entre duplicados, el más reciente. La disponibilidad diferida se cubrió con reintentos de lectura, sin invocar Gemini ni generar embeddings.

## Procedimiento de reconciliación propuesto (pendiente de aprobación)

No se modificaron métricas, trazas ni corridas históricas. Se propone:

1. Revisar este informe y el archivo restringido de veredictos.
2. Si se aprueba, crear una corrida de recuperación `triage_judge_recovery` que referencie los dos run IDs originales y registre `triage_rationale_quality/mean` y su cobertura recuperadas.
3. Mantener las métricas históricas intactas y anotar en `EVALS_LOG.md` que la cobertura `0.0` original fue un defecto de extracción, sustituido por la corrida de recuperación.
4. No borrar ni sobrescribir trazas, assessments o corridas.

## Limitaciones

- Tres trazas del agente terminaron con error 429 y no persistieron la predicción final; la salida de fallback se reconstruyó con el clasificador determinista y se contrastó con las assessments persistidas de severidad, equipo y estrategia.
- El juez y el agente usan el mismo modelo, por lo que existe riesgo de autopreferencia.
- La recuperación fue de solo lectura: no se ejecutaron Gemini, embeddings, reseed ni las corridas de evaluación.
