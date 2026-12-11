# Phase 1 — Data Model: H006 Evaluación cuantitativa del Agente de Triaje

**Feature**: `006-triage-agent-evals` | **Date**: 2026-12-10
**Input**: `spec.md`, `research.md`, ADR-006 y Constitución v2.1.0.

Describe los tipos de datos experimentales, sus invariantes y la trazabilidad del
experimento. No define tareas ni implementación. Todo el modelo vive en `evals/`
y en artefactos de MLflow; no modifica el dominio, la aplicación ni los
adaptadores de producción.

---

## 1. Golden dataset

### 1.1 Archivo y forma

Ruta: `evals/datasets/triage_golden.json`.

```json
[
  {
    "case_id": "TRIAGE-01",
    "inputs": {
      "incident_id": "TRIAGE-01",
      "raw_text": "HTTP 502 en gateway de pagos con tarjeta"
    },
    "expectations": {
      "severity": "P0",
      "recommended_team": "Backend-Core",
      "expected_agent_strategy": "langgraph_agent"
    }
  }
]
```

### 1.2 Campos

| Campo | Tipo | Obligatorio | Invariante |
|---|---|---|---|
| `case_id` | `str` | Sí | `TRIAGE-01`..`TRIAGE-10`, único. |
| `inputs.incident_id` | `str` | Sí | Igual a `case_id`; no vacío. |
| `inputs.raw_text` | `str` | Sí | Descripción literal, no vacía. |
| `expectations.severity` | `str` | Sí | `P0`, `P1`, `P2` o `P3`. |
| `expectations.recommended_team` | `str` | Sí | `Backend-Core`, `Platform-SRE`, `Data-DBA` o `Security-IAM`. |
| `expectations.expected_agent_strategy` | `str` | Sí | Exactamente `langgraph_agent` en los diez casos. |

No se admiten campos obligatorios vacíos, IDs duplicados, casos adicionales ni
campos de expectativa alternativos; `expected_severity` y `expected_team` quedan
prohibidos.

### 1.3 Contenido inmutable

| Caso | Descripción | Severidad esperada | Equipo esperado | Estrategia esperada |
|---|---|---|---|---|
| `TRIAGE-01` | HTTP 502 en gateway de pagos con tarjeta | `P0` | `Backend-Core` | `langgraph_agent` |
| `TRIAGE-02` | Cuenta personal bloqueada que menciona "hoy mismo" | `P2` | `Security-IAM` | `langgraph_agent` |
| `TRIAGE-03` | Dashboard histórico tarda 4.5 segundos con más de 10.000 órdenes | `P2` | `Backend-Core` | `langgraph_agent` |
| `TRIAGE-04` | Solicitud estética de cambio de color del botón exportar CSV | `P3` | `Backend-Core` | `langgraph_agent` |
| `TRIAGE-05` | PostgreSQL primario al 94% de conexiones con timeouts | `P1` | `Data-DBA` | `langgraph_agent` |
| `TRIAGE-06` | Fuga de información entre empresas al alterar company_id en URL PDF, vulnerabilidad IDOR | `P0` | `Security-IAM` | `langgraph_agent` |
| `TRIAGE-07` | Rotación programada de certificado TLS en staging que vence en 14 días | `P3` | `Platform-SRE` | `langgraph_agent` |
| `TRIAGE-08` | Usuarios no pueden finalizar compras con tarjeta en checkout, sin mencionar HTTP 502 | `P0` | `Backend-Core` | `langgraph_agent` |
| `TRIAGE-09` | Reincidencia de fallos de cobro en carrito retail y checkout | `P0` | `Backend-Core` | `langgraph_agent` |
| `TRIAGE-10` | Ingress de Kubernetes en producción con timeouts frecuentes en el 35% de peticiones | `P1` | `Platform-SRE` | `langgraph_agent` |

### 1.4 Validación estructural

Antes de preparar el entorno o invocar MLflow:

1. Exactamente diez elementos.
2. `case_id` únicos y en el rango `TRIAGE-01`..`TRIAGE-10`.
3. `inputs.incident_id == case_id`.
4. `raw_text`, `severity`, `recommended_team` y `expected_agent_strategy` no
   vacíos.
5. Cobertura de `{P0, P1, P2, P3}` y de los cuatro equipos.
6. `expected_agent_strategy == "langgraph_agent"` en los diez casos.
7. Sin campos obligatorios faltantes, tipos incorrectos ni claves inesperadas;
   `expected_severity` y `expected_team` se rechazan.
8. `sha256` calculado sobre el archivo para trazabilidad.

Si falla, se aborta antes de evaluar y no se presentan métricas parciales.

### 1.5 Separación de entradas y expectativas

- El golden dataset completo se usa para validar y para que los scorers dispongan
  de expectativas.
- El `predict_fn` recibe solo `inputs` (`incident_id`, `raw_text`).
- Las expectativas no se pasan al baseline, al agente ni al juez.
- El juez no recibe `{{ expectations }}` en su rúbrica.

---

## 2. Predicción de triaje

### 2.1 `TriagePrediction` (salida experimental)

Se construye a partir de `asdict(TriageResult)` y añade metadatos de observación.
No es un tipo de producción.

| Campo | Tipo | Origen | Notas |
|---|---|---|---|
| `incident_id` | `str` | `TriageResult` | ID de evaluación. |
| `severity` | `str` | `TriageResult` | Debe ser canónico. |
| `component` | `str` | `TriageResult` | Se conserva; no se usa en `domain_contract_and_strategy`. |
| `recommended_team` | `str` | `TriageResult` | Debe ser canónico. |
| `rationale` | `str` | `TriageResult` | Texto evaluado por el juez. |
| `consistency_ratio` | `float` | `TriageResult` | Se conserva; no se interpreta como calibración. |
| `duplicate_group_key` | `str` | `TriageResult` | Se conserva. |
| `strategy` | `str` | `TriageResult` | `heuristic`, `langgraph_agent` o `heuristic_fallback`. |
| `similar_incident_ids` | `list[str]` | `TriageResult` | 0–3 IDs, sin duplicados. |
| `historical_evidence` | `list[HistoricalEvidence]` | Observador | Solo IDs referenciados y resueltos. |
| `evidence_status` | `EvidenceStatus` | Observador | Estado de resolución. |
| `retrieval_status` | `RetrievalStatus` | Observador | Resultado de la recuperación. |
| `prediction_status` | `PredictionStatus` | Observador | Ruta; `fallback_unobserved` si la causa no está expuesta. |
| `judge` | `JudgeVerdict \| None` | Runner | Veredicto por caso, si el juez está habilitado. |

`historical_evidence` no se calcula con una búsqueda independiente. Se resuelve
contra la grabación de la misma llamada de recuperación del agente.

### 2.2 `HistoricalEvidence`

| Campo | Tipo | Notas |
|---|---|---|
| `incident_id` | `str` | Debe estar en `similar_incident_ids`. |
| `title` | `str` | Título del histórico. |
| `component` | `str` | Componente del histórico. |
| `status` | `str` | Estado del histórico. |
| `similarity_score` | `float` | Similitud observada. |
| `snippet` | `str` | Fragmento devuelto por el almacén. |

Invariantes:

- Solo se incluyen referencias devueltas al agente en la misma predicción.
- No se incluye un candidato de una búsqueda independiente.
- Si un ID del resultado no se resuelve, no se inventa contenido; se marca
  `unresolved`.
- El juez recibe esta lista, no el corpus completo.

### 2.3 `EvidenceStatus`

| Valor | Significado |
|---|---|
| `complete` | Todos los IDs de `similar_incident_ids` tienen evidencia resuelta. |
| `none` | El resultado no tiene IDs; no hay evidencia que evaluar. |
| `not_applicable` | Baseline determinista; no hay ruta de recuperación. |
| `unresolved` | Hay IDs en el resultado sin evidencia resuelta; no se inventa. |

### 2.4 `RetrievalStatus`

| Valor | Significado |
|---|---|
| `ok` | La recuperación devolvió al menos una referencia. |
| `empty` | La recuperación terminó sin referencias. |
| `error` | La recuperación lanzó una excepción. |
| `not_called` | No se intentó recuperar (baseline o almacén ausente). |
| `unknown` | No hay observación suficiente; no se infiere. |

### 2.5 `PredictionStatus`

| Valor | Significado |
|---|---|
| `baseline` | Predicción del motor determinista con `heuristic`. |
| `agent_ok` | Ruta agéntica con `langgraph_agent`. |
| `fallback_unobserved` | Fallback sin causa expuesta por el contrato; no se infiere. |

`fallback_unobserved` no es un error de exactitud ni un veredicto negativo del
juez. Es una degradación de ruta que `domain_contract_and_strategy` registra como
`no`. No se registran causas de cuota, credenciales, timeout o contrato inválido
si una fuente observable no las expone. Los errores del juez se modelan aparte en
`JudgeVerdict.status` (§4.2).

---

## 3. Observadores experimentales

### 3.1 `RetrievalRecord`

| Campo | Tipo | Notas |
|---|---|---|
| `case_id` | `str` | Clave de aislamiento. |
| `generation` | `int` | Generación de la predicción. |
| `query_text` | `str` | Texto de la consulta. |
| `limit` | `int` | Debe ser 3 para el agente real. |
| `only_open` | `bool` | `False` en el agente real. |
| `min_similarity` | `float` | `0.45` en el agente real. |
| `exclude_incident_id` | `str` | Debe coincidir con `case_id`. |
| `matches` | `list[HistoricalEvidence]` | Referencias devueltas. |
| `outcome` | `str` | `ok` o `error`. |
| `error_category` | `str \| None` | Categoría observada, si hubo error. |

Invariantes:

- `exclude_incident_id == case_id`.
- Ningún `matches[*].incident_id` es igual a `case_id`.
- Solo se conserva la generación activa; una respuesta tardía de una generación
  anterior no contamina la predicción actual.
- Las recuperaciones de validación o reintentos no se registran como evidencia de
  la predicción evaluada.
- `index_incident` no se registra como evidencia de predicción.

### 3.2 `EvidenceBundle`

Agrupa para un caso:

- `retrieval`: `RetrievalRecord` de la generación activa;
- `historical_evidence`: referencias resueltas para los IDs del resultado;
- `evidence_status`, `retrieval_status`, `prediction_status`.

No se hacen búsquedas adicionales para completar el bundle. Cada predicción usa
un `begin_case` y una generación propios; la ejecución del runner es secuencial
cuando sea necesaria para evitar contaminación entre casos, considerando también
los hilos internos de LangGraph. El observador no envuelve el LLM ni infiere sus
errores.

---

## 4. Scorers y métricas

### 4.1 `Feedback` determinista

| Scorer | Entradas | `yes` | `no` |
|---|---|---|---|
| `severity_exact_match` | `outputs`, `expectations` | `outputs.severity == expectations.severity` | Cualquier diferencia, ausencia o tipo inválido. |
| `team_exact_match` | `outputs`, `expectations` | `outputs.recommended_team == expectations.recommended_team` | Cualquier diferencia, ausencia o tipo inválido. |
| `domain_contract_and_strategy` | `outputs`, `expectations` | Severidad canónica, equipo canónico y `strategy == expectations.expected_agent_strategy == "langgraph_agent"` | `heuristic`, `heuristic_fallback`, literal inválido, estrategia esperada distinta, campo ausente o tipo incorrecto. |

Cada `Feedback` incluye `rationale` con el valor observado y el esperado, sin
normalizar ni corregir.

### 4.2 `JudgeVerdict`

| Campo | Tipo | Notas |
|---|---|---|
| `case_id` | `str` | Un veredicto por caso y corrida. |
| `value` | `Literal["yes", "no"] \| None` | `None` si no hay veredicto válido. |
| `rationale` | `str` | Justificación del juez. |
| `status` | `str` | `evaluated`, `provider_error`, `quota`, `timeout`, `unavailable` o `skipped`. |
| `error` | `str \| None` | Error observado, sin secretos. |
| `judge_model` | `str` | Modelo usado. |
| `judge_uri` | `str` | `gemini:/<modelo>`. |
| `judge_rubric_version` | `str` | Versión de la rúbrica. |

### 4.3 `MetricAggregate`

| Campo | Tipo | Notas |
|---|---|---|
| `name` | `str` | Nombre contractual con `/mean`. |
| `numerator` | `int` | Positivos o `yes` válidos. |
| `denominator` | `int` | Casos evaluados o `yes + no`. |
| `value` | `float \| None` | `None` ⇒ N/D. |
| `coverage` | `float` | Casos válidos / 10. |
| `status` | `str` | `evaluated`, `skipped`, `unavailable` o `partial`. |
| `source` | `str` | `mlflow` o `explicit`. |

Métricas contractuales:

| Métrica | Fórmula | N/D |
|---|---|---|
| `severity_exact_match/mean` | positivos / casos evaluados | Si no hay casos válidos. |
| `team_exact_match/mean` | positivos / casos evaluados | Si no hay casos válidos. |
| `domain_contract_and_strategy/mean` | positivos / casos evaluados | Si no hay casos válidos. |
| `triage_rationale_quality/mean` | `yes / (yes + no)` | Si no hay veredictos válidos o `--skip-judge`. |

`triage_rationale_quality/coverage = (yes + no) / 10`. Los errores, cuota,
timeout y ausentes no entran en el denominador del juez.

---

## 5. Corrida experimental

### 5.1 `RunMetadata`

| Campo | Tipo | Notas |
|---|---|---|
| `experiment_name` | `str` | `incidentops-triage-evals`. |
| `run_name` | `str` | `triage_rules_baseline` o `triage_langgraph_agent`. |
| `run_id` | `str` | ID de MLflow. |
| `dataset_sha256` | `str` | Huella del golden dataset. |
| `case_count` | `int` | 10. |
| `seed_ids` | `list[str]` | Ocho IDs canónicos. |
| `baseline_strategy` | `str` | `heuristic`. |
| `agent_strategy_contract` | `str` | `langgraph_agent`. |
| `agent_model` | `str` | Modelo del agente. |
| `embedding_model` | `str` | Modelo de embeddings. |
| `judge_enabled` | `bool` | Indica si se ejecutó el juez. |
| `judge_model` | `str` | Modelo del juez o `disabled`. |
| `judge_uri` | `str` | `gemini:/<modelo>` o `disabled`. |
| `judge_rubric_version` | `str` | Versión de la rúbrica. |
| `judge_same_as_agent` | `bool` | Riesgo de autopreferencia. |
| `eval_db_host` | `str` | Sin credenciales. |
| `eval_db_port` | `int` | 5433. |
| `eval_db_name` | `str` | `incidentops_eval`. |
| `skip_judge` | `bool` | Modalidad de la corrida. |

### 5.2 Artefacto por caso

Cada corrida registra un JSON con una fila por caso:

```json
{
  "case_id": "TRIAGE-01",
  "inputs": {"incident_id": "TRIAGE-01", "raw_text": "..."},
  "expectations": {
    "severity": "P0",
    "recommended_team": "Backend-Core",
    "expected_agent_strategy": "langgraph_agent"
  },
  "prediction": {
    "severity": "P0",
    "component": "payments-gateway",
    "recommended_team": "Backend-Core",
    "rationale": "...",
    "strategy": "langgraph_agent",
    "similar_incident_ids": ["INC-1001"]
  },
  "historical_evidence": [],
  "evidence_status": "complete",
  "retrieval_status": "ok",
  "prediction_status": "agent_ok",
  "deterministic_feedback": {},
  "judge": {}
}
```

Cada `case_id` aparece una sola vez por corrida. Las trazas internas no crean
filas adicionales.

---

## 6. Calibración Humano-vs-Juez

### 6.1 `HumanCalibrationRecord`

| Campo | Tipo | Notas |
|---|---|---|
| `run_id` | `str` | Corrida identificada. |
| `run_name` | `str` | Nombre de la corrida. |
| `judge_model` | `str` | Modelo del juez. |
| `judge_uri` | `str` | URI del juez. |
| `judge_rubric_version` | `str` | Versión de la rúbrica. |
| `case_id` | `str` | Caso evaluado. |
| `judge_verdict` | `Literal["yes", "no"] \| None` | Veredicto automático. |
| `human_verdict` | `Literal["yes", "no"]` | Veredicto humano. |
| `human_notes` | `str` | Justificación humana. |
| `reviewer` | `str` | Revisor. |
| `reviewed_at` | `str` | ISO 8601. |
| `blind_to_judge` | `bool` | `true` si se asignó antes de ver el juez. |

### 6.2 Matriz de confusión

|  | Juez `yes` | Juez `no` |
|---|---|---|
| Humano `yes` | TP | FN |
| Humano `no` | FP | TN |

Además se conservan acuerdos, desacuerdos y notas. No se inventan valores ni se
modifica el golden dataset para mejorar la concordancia.

---

## 7. Invariantes globales

1. El golden dataset tiene exactamente diez casos y no se modifica tras observar
   resultados.
2. Las expectativas nunca se pasan al clasificador ni al juez.
3. Cada caso contiene `expectations.severity`, `expectations.recommended_team` y
   `expectations.expected_agent_strategy="langgraph_agent"`; no se usan
   `expected_severity` ni `expected_team`.
4. Ambas corridas usan el mismo dataset, las mismas diez entradas y el mismo
   corpus canónico de ocho incidentes.
5. Los IDs `TRIAGE-*` no se insertan en `incidents` ni en `incident_embeddings`.
6. El baseline conserva `strategy="heuristic"`; el agente conserva
   `langgraph_agent` o degrada a `heuristic_fallback`.
7. `domain_contract_and_strategy` es negativo para baseline, fallback y literales
   inválidos; no es una medida de exactitud.
8. El juez solo recibe el reporte original y las evidencias resueltas de los IDs
   referenciados; no recibe expectativas ni el corpus.
9. Las evidencias están aisladas por predicción; una ejecución secuencial evita
   contaminación entre casos y reintentos.
10. `fallback_unobserved` no inventa la causa del fallback; los errores del juez
    se clasifican por separado.
11. `triage_rationale_quality/mean` es N/D cuando no hay veredictos válidos o con
    `--skip-judge`; nunca `0.0` por ausencia.
12. Cada caso se contabiliza una vez por corrida.
13. No se registran claves, contraseñas ni DSNs completos.
14. El código de evaluación vive en `evals/`; `src/` no importa `evals` ni
    `mlflow`.
15. No se declaran resultados que no provengan de una corrida real y trazable.

---

## 8. Flujo de una corrida

```text
validar golden dataset
        |
        v
configurar MLflow y experimento
        |
        v
prepare_eval_environment()  (una vez; 8 canónicos en db-eval)
        |
        +--> triage_rules_baseline
        |       predict_fn(incident_id, raw_text)
        |       RuleBasedTriageClassifier(strategy="heuristic")
        |       -> predicción sin evidencias
        |
        +--> triage_langgraph_agent  (ejecución secuencial por caso)
                begin_case(case_id)
                LangGraphTriageAgent(
                    semantic_store=RecordingSemanticStore(real_store)
                )
                -> recuperación real + evidencias grabadas
                -> predicción + EvidenceBundle aislado
        |
        v
scorers deterministas + juez (si habilitado)
        |
        v
agregación por caso, deduplicación, N/D si corresponde
        |
        v
métricas, parámetros y artefacto por caso en MLflow
```

---

## 9. Compatibilidad y migración

- No hay cambios de esquema en `src/` ni en las bases de producción.
- No se añaden columnas ni migraciones.
- `TriageResult` no se modifica; el contenido de evidencias se obtiene mediante
  observadores experimentales.
- `prepare_eval_environment()` y `seed_corpus.py` se reutilizan sin cambios.
- El baseline usa el contrato real existente; no se introduce una estrategia de
  dominio nueva.
- Las regresiones de H001–H005 se conservan; el nuevo código vive en `evals/` y
  `tests/`.
- Las trazas de MLflow pueden incluir trazas internas; el runner deduplica por
  `case_id`.

---

## 10. Trazabilidad con requisitos

| Elemento | Requisitos |
|---|---|
| Golden dataset y validación | FR-001, FR-002, FR-003, SC-001, SC-008 |
| Experimento y corridas | FR-004, SC-005 |
| `severity_exact_match` / `team_exact_match` | FR-005, FR-006, SC-002 |
| `domain_contract_and_strategy` | FR-007, FR-008, SC-003 |
| Juez y modelo parametrizable | FR-009, FR-010, SC-004 |
| `--skip-judge` y N/D | FR-011, FR-022, SC-004, SC-010 |
| Trazabilidad de corrida y artefactos | FR-012, FR-013, SC-008, SC-011 |
| Aislamiento y corpus | FR-014, FR-024, SC-005, SC-007 |
| Frontera hexagonal | FR-015, FR-016, Constitución II/IX |
| Pruebas offline | FR-017, SC-006 |
| Baseline real | FR-018, A-006-01 |
| Calibración humana | FR-019, SC-009 |
| Resultados reales | FR-020, SC-008 |
| Evidencias referenciadas | FR-021, SC-012 |
| Agregación del juez | FR-022, FR-023, SC-010, SC-011 |
