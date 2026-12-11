# Implementation Plan: H006 — Evaluación cuantitativa del Agente de Triaje

**Branch**: `006-triage-agent-evals` | **Date**: 2026-12-10
**Spec**: `specs/006-triage-agent-evals/spec.md`
**ADR**: `docs/adr/006-plataforma-evaluacion-agentes-mlflow.md`
**Constitución**: `.specify/memory/constitution.md` v2.1.0

**Input**: Feature specification from `specs/006-triage-agent-evals/spec.md`
(FR-001..FR-024, SC-001..SC-012, BDD-006-01..07, A-006-01..04).

---

## Summary

Comparar cuantitativamente el baseline determinista
`RuleBasedTriageClassifier(strategy="heuristic")` y el agente real
`LangGraphTriageAgent` sobre un golden dataset inmutable de diez casos, usando el
experimento local `incidentops-triage-evals` y las corridas
`triage_rules_baseline` y `triage_langgraph_agent`.

La evaluación combina tres scorers deterministas
(`severity_exact_match`, `team_exact_match`, `domain_contract_and_strategy`) que
consumen `expectations.severity`, `expectations.recommended_team` y
`expectations.expected_agent_strategy`, y un juez LLM
(`triage_rationale_quality`) construido con `make_judge` y `gemini:/<modelo>`. El juez evalúa solo el reporte original y las evidencias
históricas efectivamente referenciadas; no recibe expectativas. La modalidad
`--skip-judge` ejecuta solo los scorers deterministas y reporta la calidad como
N/D, nunca cero.

Todo el código nuevo vive en `evals/` y `tests/`; no se modifica `src/`, no se
alteran las expectativas, no se insertan los casos evaluados en el corpus y no se
usa la base operativa. La infraestructura experimental se limita a `db-eval` y
`mlflow` bajo el perfil `eval`. Ver `research.md` para las decisiones y
alternativas.

**Estado**: planificación, tareas y auditoría de consistencia completadas; la
remediación documental aprobada está aplicada. Pendiente de aprobación humana
para implementar; no se ha ejecutado código, experimento ni verificación
experimental. No se declaran métricas ni resultados.

---

## Technical Context

**Language/Version**: Python >=3.10 gestionado con `uv`.

**Primary Dependencies**: `mlflow>=3.14,<4` (cliente instalado 3.18.1; servidor
3.18.0), `langgraph`, `langchain-google-genai`, `pgvector`, `psycopg[binary]`,
`numpy`, `pytest`, `ruff`. Sin dependencias nuevas.

**Storage**: PostgreSQL experimental `db-eval` en `127.0.0.1:5433`, base
`incidentops_eval`, accedida exclusivamente mediante `EVAL_DATABASE_URL`. MLflow
local con backend SQLite en volumen propio. La base operativa `db` no se usa. No
hay migraciones ni cambios de esquema.

**Testing**: pytest offline con dobles del agente, del proveedor, del juez y del
almacén; sin Gemini, Internet, Docker ni servidor MLflow activo. Ruff verifica las
fronteras TID251.

**Target Platform**: servicio backend Python en Linux/contenedor; desarrollo
local en Windows con PowerShell.

**Project Type**: aplicación single-project con arquitectura hexagonal y paquete
experimental `evals/` aislado.

**Performance Goals**: sin objetivo numérico nuevo. La corrida real depende de la
latencia y cuota del proveedor. Se limitan los trabajadores de MLflow a uno por
defecto (`MLFLOW_GENAI_EVAL_MAX_WORKERS=1`,
`MLFLOW_GENAI_EVAL_MAX_SCORER_WORKERS=1`) para reducir ráfagas de cuota; no es un
requisito de corrección.

**Constraints**:

- No modificar dominio, aplicación, adaptadores de entrada, SLA, estados,
  persistencia, duplicados ni `TriageResult`.
- El baseline usa el contrato real `RuleBasedTriageClassifier(strategy="heuristic")`;
  no se introduce `heuristic_baseline` ni se traduce la estrategia nativa.
- El golden dataset tiene exactamente diez casos inmutables; no se ajustan las
  expectativas después de observar resultados.
- Ambos clasificadores reciben las mismas diez entradas sin expectativas; las
  expectativas se usan solo en los scorers.
- El juez no recibe expectativas en su rúbrica.
- `domain_contract_and_strategy` exige `expectations.expected_agent_strategy ==
  "langgraph_agent"` y `strategy == expectations.expected_agent_strategy`;
  `heuristic` y `heuristic_fallback` son negativos, sin implicar clasificación
  incorrecta.
- `triage_rationale_quality/mean = yes / (yes + no)`, excluyendo errores y
  ausentes; cobertura sobre 10; N/D si no hay veredictos o con `--skip-judge`.
- Solo `EVAL_DATABASE_URL`; `db-eval` aislado; no inserción de `TRIAGE-*` en el
  corpus; mismo estado experimental para ambas corridas.
- El juez usa solo reporte original y evidencias referenciadas; la limitación de
  `similar_incident_ids` se trata dentro de `evals/`.
- La observación usa `RecordingSemanticStore` y `EvidenceBundle`; no se envuelve
  el LLM. El runner ejecuta secuencialmente cuando sea necesario para aislar
  evidencias por predicción.
- Si el agente degrada sin exponer la causa, se registra `fallback_unobserved`;
  no se inventan cuotas, credenciales, timeouts ni contratos inválidos.
- No registrar claves, contraseñas ni DSNs completos.
- No publicar resultados que no provengan de una corrida real y trazable.
- No se establecen umbrales de exactitud, calidad o mejora.

**Scale/Scope**: 10 casos, 2 corridas, 4 familias de métricas, 8 incidentes
canónicos reutilizados, 1 dataset nuevo, 1 runner, 1 módulo de scorers/juez, 1
módulo de observación experimental y 1 archivo de pruebas. Sin cambios en
producción.

---

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Pre-diseño (antes de Fase 0)

| Principio | Verificación | Veredicto |
|---|---|---|
| I. Dominio determinista y respaldo | El dominio no se toca; el baseline usa `classify_incident_report`; la evaluación no altera reglas. | PASS |
| II. Hexagonal estricta | `evals/` consume adaptadores de salida; `src/` no importa `evals` ni `mlflow`; TID251 se conserva. | PASS |
| III. SLA y estados | Sin cambios en SLA, estados ni persistencia. | PASS |
| IV. Paridad y aceptación verificable | BDD-006-01..07 con pruebas offline; no se tocan REST/CLI/MCP. | PASS |
| V. Calidad y simplicidad | Python/uv, sin ORM, sin dependencias nuevas, Ruff/pytest. | PASS |
| VI. Persistencia dual | Sin cambios de esquema ni de adaptadores; la evaluación usa `db-eval`. | PASS |
| VII. Despliegue reproducible | Se reutiliza el perfil `eval` existente; no se altera `db` ni `api`. | PASS |
| VIII. Triaje agéntico con respaldo | El agente real conserva su fallback; la evaluación lo observa y registra, no lo corrige. | PASS |
| IX. Evaluación sistemática y calibración | Código en `evals/`; `db-eval`/`mlflow` aislados; deterministas + juez; juez parametrizable; pruebas offline; calibración humana; métricas reales; separación exactitud/contrato/calidad. | PASS |

**Resultado**: sin violaciones; no se requiere Complexity Tracking.

### Post-diseño (después de Fase 1)

| Principio | Verificación en artefactos | Veredicto |
|---|---|---|
| I | `research.md` D-02 y `data-model.md` §1: baseline real, sin cambios de dominio. | PASS |
| II | `contracts/runner.md` §6 y `contracts/evidence-trace.md`: observadores solo en `evals/`; `src/` intacto. | PASS |
| III | `data-model.md` §9: sin cambios de SLA, estados ni persistencia. | PASS |
| IV | `quickstart.md` §1 y `plan.md` §BDD: pruebas offline y trazabilidad BDD. | PASS |
| V | `research.md` §Dependencias: sin paquetes nuevos; Ruff/pytest. | PASS |
| VI | `contracts/golden-dataset.md` §6 y `contracts/runner.md` §6: `db-eval` aislado. | PASS |
| VII | `quickstart.md` §2: perfil `eval` existente, sin cambios en `db`/`api`. | PASS |
| VIII | `research.md` D-05 y `contracts/evidence-trace.md` §4: fallback observado y registrado. | PASS |
| IX | `research.md` D-04/D-07/D-09, `contracts/scorers.md` y `contracts/human-calibration.md`: juez, N/D, calibración y métricas. | PASS |

**Resultado**: el diseño cumple la Constitución v2.1.0; sin desviaciones ni
excepciones. No se declara cumplimiento de pruebas ni resultados porque la
implementación aún no se ha ejecutado.

---

## Project Structure

### Documentation (this feature)

```text
specs/006-triage-agent-evals/
├── plan.md              # Este archivo (/speckit.plan)
├── research.md          # Fase 0 (/speckit.plan)
├── data-model.md        # Fase 1 (/speckit.plan)
├── quickstart.md        # Fase 1 (/speckit.plan)
├── contracts/           # Fase 1 (/speckit.plan)
│   ├── golden-dataset.md
│   ├── scorers.md
│   ├── runner.md
│   ├── evidence-trace.md
│   └── human-calibration.md
├── checklists/
│   └── requirements.md  # Existe (16/16)
├── spec.md              # Especificación auditada y remediada
└── tasks.md             # Fase 2 (/speckit.tasks — generado y auditado)
```

### Source Code (repository root)

```text
evals/
├── datasets/
│   └── triage_golden.json          # NUEVO: 10 casos inmutables
├── scorers/
│   └── triage_scorers.py           # NUEVO: deterministas + juez
├── observers.py                    # NUEVO: RecordingSemanticStore/EvidenceBundle
├── run_triage_eval.py              # NUEVO: runner de las 2 corridas
├── seed_corpus.py                  # REUTILIZADO sin cambios
└── inspect_eval.py                 # REUTILIZADO para el informe

tests/
└── test_week4_triage_evals.py   # NUEVO: pruebas offline

src/                                # SIN CAMBIOS
```

**Structure Decision**: se conserva el proyecto único y su layout hexagonal. Todo
el código nuevo de evaluación vive en `evals/`; las pruebas nuevas en `tests/`.
No se crean módulos en `src/` ni se modifica `TriageResult`, el agente, el
baseline, la fábrica, la persistencia o los adaptadores de entrada. Se reutilizan
`prepare_eval_environment()`, los ocho canónicos y `evals/inspect_eval.py`.

---

## Phase 0 — Research (completado)

Salida: `research.md`. Decisiones D-01..D-09 y alternativas descartadas:

- dataset de diez casos y validación estructural;
- baseline real y estrategia nativa `heuristic`;
- scorers deterministas exactos y contrato/estrategia;
- juez parametrizable, sin expectativas y con errores diferenciados;
- observación de evidencias por decoradores experimentales;
- reutilización del corpus y aislamiento;
- runner, trazabilidad y agregación del juez;
- pruebas offline;
- calibración Humano-vs-Juez.

No quedan incógnitas que bloqueen el diseño.

---

## Phase 1 — Design & Contracts (completado)

- `data-model.md`: golden dataset, predicción, evidencias, estados, métricas,
  corrida y calibración.
- `contracts/golden-dataset.md`: forma, validación, inmutabilidad y separación de
  expectativas.
- `contracts/scorers.md`: nombres, semántica exacta, juez, N/D y `--skip-judge`.
- `contracts/runner.md`: CLI, entorno, composición, aislamiento, parámetros,
  métricas y artefactos.
- `contracts/evidence-trace.md`: observadores, aislamiento por caso/generación,
  exclusión y alcance del juez.
- `contracts/human-calibration.md`: registro, cegamiento, matriz de confusión y
  evidencia.
- `quickstart.md`: validación offline, infraestructura, corrida, inspección y
  calibración.
- Constitution Check posterior: PASS.

---

## Phase 2 — Tasks (documentado)

`tasks.md` fue generado por `/speckit.tasks` y auditado con `/speckit.analyze`;
la remediación documental aprobada está aplicada. Las tareas permanecen `[ ]` y
`T041`–`T045` siguen pendientes de ejecución experimental real. La implementación
no forma parte de `/speckit.plan` ni de esta remediación.

---

## BDD Traceability (pruebas futuras)

| Escenario | Cobertura planificada |
|---|---|
| BDD-006-01 | Validación estructural de diez casos, IDs únicos, cobertura de severidades/equipos y ausencia de duplicados. |
| BDD-006-02 | `severity_exact_match` y `team_exact_match` con predicción correcta e incorrecta, sin puntuación parcial. |
| BDD-006-03 | `domain_contract_and_strategy` con `expectations.expected_agent_strategy`, agente válido, baseline `heuristic`, fallback y literales inválidos. |
| BDD-006-04 | Construcción del juez con `make_judge`, URI `gemini:/`, `Literal["yes","no"]`, `generate_rationale_first=True` y modelo independiente, sin red. |
| BDD-006-05 | `--skip-judge`: solo deterministas, sin invocar al juez, calidad N/D/ausente y cobertura cero. |
| BDD-006-06 | Runner con dos corridas, mismo dataset, mismos ocho canónicos, sin inserción, exclusión verificada y métricas trazables. |
| BDD-006-07 | Prueba unitaria del juez con evidencias referenciadas e integración offline en el runner: `build_predict_fn` entrega al juez solo reporte y evidencias de cada predicción, sin contaminación ni candidatos independientes. |

Casos adicionales:

- errores del juez por proveedor, cuota, timeout y no disponible; fallback del
  agente como `fallback_unobserved` sin inferir la causa;
- evidencia `complete`, `none`, `not_applicable` y `unresolved`;
- hilos tardíos y reintentos sin mezclar casos; ejecución secuencial;
- agregación del juez y deduplicación por `case_id`;
- calibración humana con matriz de confusión y cegamiento.

---

## Implementation Outline (para tareas posteriores, no ejecutado aquí)

1. **Dataset**: crear `evals/datasets/triage_golden.json` con los diez casos
   literales de `spec.md`; añadir validación estructural y huella SHA256.
2. **Scorers**: implementar `severity_exact_match`, `team_exact_match` y
   `domain_contract_and_strategy` con `@scorer` y agregaciones `mean`; implementar
   `build_triage_rationale_judge` con la rúbrica sin expectativas.
3. **Observadores**: implementar `RecordingSemanticStore` y `EvidenceBundle` en
   `evals/`; delegar sin alterar argumentos, resultados, excepciones, orden ni
   límites; registrar evidencias por caso/generación con ejecución secuencial;
   verificar exclusión; distinguir errores del juez de `fallback_unobserved`; no
   envolver el LLM ni alterar el comportamiento real.
4. **Runner**: implementar `evals/run_triage_eval.py`; cargar/validar dataset;
   preparar entorno una vez; construir baseline y agente; ejecutar
   `mlflow.genai.evaluate()` con el mismo dataset y scorers; registrar
   parámetros, métricas y artefactos; agregar el juez de forma explícita;
   deduplicar por `case_id`.
5. **Aislamiento**: verificar corpus de ocho IDs, ausencia de `TRIAGE-*`,
   `exclude_incident_id`, mismo estado y no uso de `db` operativa; fallar de forma
   explícita si falta infraestructura.
6. **Pruebas**: crear `tests/test_week4_triage_evals.py` con dobles offline;
   cubrir BDD-006-01..07, errores, N/D, evidencias y calibración; conservar las
   191 pruebas y 10 subtests existentes.
7. **Calibración**: definir y poblar la evidencia Humano-vs-Juez solo tras una
   corrida real; no inventar veredictos ni ajustar expectativas.
8. **Verificación**: ejecutar `uv run ruff check src/ evals/ tests/` y
   `uv run pytest -v`; no declarar resultados antes de una corrida real.

---

## Risks & Mitigations

| Riesgo | Mitigación |
|---|---|
| Juez predeterminado no disponible | `.env` puede seleccionar `gemini-3.5-flash-lite`; errores ⇒ N/D, no cero. |
| Sesgo de autopreferencia | Preferir juez distinto; registrar `judge_same_as_agent`; documentar el riesgo. |
| Variabilidad del juez | Rúbrica versionada, veredicto por caso y calibración humana. |
| Evidencias no citadas | El observador registra lo recuperado; el juez se limita a IDs; limitación documentada. |
| Hilo tardío o reintento | Evidencia por `case_id` + generación; solo IDs del resultado final. |
| Concurrencia de casos | Clave `exclude_incident_id`, `begin_case`, ejecución secuencial y trabajadores MLflow limitados. |
| Causa de fallback no expuesta | Registrar `fallback_unobserved`; no inventar cuota, credenciales, timeout ni contrato inválido. |
| Agregación ausente del juez | Cálculo explícito desde `result_df`/trazas; deduplicación por caso. |
| Expectativas filtradas | Predictor con dos entradas; rúbrica sin `{{ expectations }}`; pruebas. |
| Contaminación del corpus | `prepare_eval_environment` una vez; no inserción; verificación posterior. |
| Uso accidental de `db` | Solo `EVAL_DATABASE_URL`; guardas existentes; no `DATABASE_URL`. |
| Secretos en artefactos | Registrar solo host/puerto/base y modelos; nunca claves ni DSN. |
| Resultados inventados | El plan no declara métricas; el runner solo publica corridas reales. |
| Frontera hexagonal | Código nuevo solo en `evals/` y `tests/`; Ruff TID251 conservado. |
| Regresión de hitos previos | No tocar `src/`; conservar 191 pruebas y 10 subtests. |

---

## Complexity Tracking

> Sin violaciones de la Constitución; no se registran excepciones.

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| — | — | — |
