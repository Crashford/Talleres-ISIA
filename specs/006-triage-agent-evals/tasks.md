---
description: "Task list for H006 triage agent evaluations"
---

# Tasks: H006 — Evaluación cuantitativa del Agente de Triaje

**Input**: Design documents from `specs/006-triage-agent-evals/`
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `quickstart.md`, `contracts/`, `.specify/memory/constitution.md` v2.1.0, `docs/adr/006-plataforma-evaluacion-agentes-mlflow.md`.

**Tests**: TDD/BDD solicitado explícitamente. Las pruebas se escriben primero y deben fallar por ausencia de la funcionalidad antes de implementar. Todas las pruebas automatizadas son offline: sin Gemini, Docker, Internet, PostgreSQL real ni servidor MLflow activo.

**Organization**: Tareas agrupadas por historia de usuario para permitir implementación y validación independientes. Todo el código nuevo de evaluación vive en `evals/`; las pruebas nuevas en `tests/`. Ningún archivo de `src/` debe modificarse.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Puede ejecutarse en paralelo (archivo distinto, sin dependencia de una tarea incompleta).
- **[Story]**: `US1`..`US5`, solo en fases de historia de usuario.
- Cada tarea incluye ruta concreta, dependencia crítica y criterio verificable de terminación.
- Todas las tareas permanecen `[ ]` hasta su ejecución real.

## Path Conventions

- Proyecto único: `evals/`, `tests/`, `specs/006-triage-agent-evals/`.
- No se crean archivos en `src/`.
- La evidencia experimental real se reserva para el Reto 3.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Confirmar la línea base heredada y preparar el arnés de pruebas offline.

- [x] T001 Verificar la línea base heredada ejecutando `uv run ruff check src/ evals/ tests/` y `uv run pytest -v`; confirmar 191 pruebas y 10 subtests heredados y que `src/` no tiene cambios pendientes. **Depende de**: ninguna. **Done**: ambos comandos pasan; se registra el conteo heredado; `git diff --name-only -- src/` está vacío.
- [x] T002 Crear `tests/test_week4_triage_evals.py` con docstring, imports offline, dobles compartidos `FakeSemanticStore`, `FakeStructuredLlm` y `FakeMlflow`, y una prueba smoke mínima `test_harness_smoke` que no importe módulos `evals/` inexistentes ni realice llamadas externas. **Depende de**: T001. **Done**: `uv run pytest -q tests/test_week4_triage_evals.py` recolecta y ejecuta al menos una prueba satisfactoriamente (no se acepta el código de salida 5 de pytest).
- [x] T003 Añadir en `tests/test_week4_triage_evals.py` la prueba `test_offline_guard` que verifica ausencia de credenciales y que los dobles no usan red, Docker, PostgreSQL ni MLflow real. **Depende de**: T002. **Done**: la prueba pasa, se ejecuta al menos una prueba y no requiere servicios externos.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Construir los datos de prueba y helpers compartidos que bloquean todas las historias.

**⚠️ CRITICAL**: Ninguna historia puede comenzar hasta completar esta fase.

- [x] T004 Añadir en `tests/test_week4_triage_evals.py` constructores compartidos de `GoldenCase`, `TriagePrediction`, `JudgeVerdict`, `RunMetadata` y `HumanCalibrationRecord`, alineados con `data-model.md` §1.2 (`case_id`, `inputs.incident_id`, `inputs.raw_text`, `expectations.severity`, `expectations.recommended_team`, `expectations.expected_agent_strategy`), §2.1 (`TriagePrediction.severity`, `TriagePrediction.recommended_team`, `TriagePrediction.strategy`, `TriagePrediction.similar_incident_ids`), §4.2 (`JudgeVerdict.value`, `JudgeVerdict.status`), §5.1 (`RunMetadata.run_id`, `RunMetadata.dataset_sha256`, `RunMetadata.judge_model`) y §6.1 (`HumanCalibrationRecord.run_id`, `HumanCalibrationRecord.human_verdict`). **Depende de**: T003. **Done**: los helpers se importan y se usan en una prueba smoke offline.

**Checkpoint**: Arnés offline y datos de prueba listos.

---

## Phase 3: User Story 1 — Golden dataset confiable e inmutable (Priority: P1)

**Goal**: Disponer de exactamente diez casos `TRIAGE-01`..`TRIAGE-10`, validados estructuralmente y con etiquetas inmutables.

**Independent Test**: ejecutar las pruebas de estructura, etiquetas y rechazo de variantes; el dataset debe tener exactamente diez casos, cobertura de cuatro severidades y cuatro equipos, y ningún campo vacío.

### Tests for User Story 1 (TDD: escribir primero)

- [x] T005 [US1] Escribir `test_bdd_006_01_golden_dataset_structure_and_coverage` en `tests/test_week4_triage_evals.py`: exactamente diez casos, IDs únicos `TRIAGE-01`..`TRIAGE-10`, campos obligatorios no vacíos, `expectations.severity`, `expectations.recommended_team` y `expectations.expected_agent_strategy`, cobertura de `P0`..`P3` y de los cuatro equipos, sin casos adicionales ni duplicados. **Depende de**: T004. **Done**: la prueba falla porque `evals/datasets/triage_golden.json` o el validador aún no existen.
- [x] T006 [US1] Escribir `test_golden_dataset_reference_labels_are_immutable` en `tests/test_week4_triage_evals.py`: compara las diez descripciones, severidades, equipos y estrategias esperadas `langgraph_agent` con la tabla inmutable de `spec.md`. **Depende de**: T004. **Done**: falla mientras el dataset no exista o no coincida.
- [x] T007 [US1] Escribir `test_golden_dataset_rejects_invalid_variants` en `tests/test_week4_triage_evals.py`: rechaza nueve casos, IDs repetidos, campos vacíos, severidad/equipo/estrategia inválidos, variantes `expected_severity`/`expected_team`, cobertura incompleta y claves inesperadas. **Depende de**: T004. **Done**: falla por ausencia de validación.
- [x] T008 [US1] Crear `evals/datasets/triage_golden.json` con los diez casos literales de `spec.md`, respetando `data-model.md` §1.2 `Golden dataset.case_id`, `Golden dataset.inputs.incident_id`, `Golden dataset.inputs.raw_text`, `Golden dataset.expectations.severity`, `Golden dataset.expectations.recommended_team` y `Golden dataset.expectations.expected_agent_strategy="langgraph_agent"`; no alterar etiquetas. **Depende de**: T005, T006, T007. **Done**: el archivo contiene exactamente diez objetos, cada uno con las tres expectativas canónicas, y las etiquetas coinciden con la spec.
- [x] T009 [US1] Implementar `load_triage_dataset` y `validate_triage_dataset` en `evals/run_triage_eval.py`, incluyendo validación estructural, separación `inputs`/`expectations` y `sha256` del archivo; respetar los mismos campos de `data-model.md` §1.2. **Depende de**: T008. **Done**: las pruebas de estructura, etiquetas y variantes inválidas pasan sin servicios externos.
- [x] T010 [US1] Ejecutar `uv run pytest -v tests/test_week4_triage_evals.py -k "bdd_006_01 or golden_dataset_reference or golden_dataset_rejects"` y confirmar verde. **Depende de**: T009. **Done**: BDD-006-01 y las pruebas de inmutabilidad/rechazo pasan; no se modificó `src/`.

**Checkpoint**: US1 completa e independientemente verificable.

---

## Phase 4: User Story 2 — Exactitud funcional de severidad y equipo (Priority: P1)

**Goal**: Medir coincidencia exacta de severidad y equipo, sin puntuación parcial.

**Independent Test**: puntuar una predicción correcta y una incorrecta; solo la coincidencia exacta produce `yes`.

### Tests for User Story 2 (TDD: escribir primero)

- [x] T011 [US2] Escribir `test_bdd_006_02_severity_and_team_exact_match` en `tests/test_week4_triage_evals.py`: casos correctos e incorrectos, diferencia de un solo nivel, campo ausente y tipo incorrecto; verificar `Feedback.value` y `rationale`. **Depende de**: T010. **Done**: falla porque `evals/scorers/triage_scorers.py` aún no implementa los scorers.
- [x] T012 [US2] Implementar `severity_exact_match` y `team_exact_match` en `evals/scorers/triage_scorers.py` con `@scorer(aggregations=["mean"])` y `Feedback`; respetar `data-model.md` §4.1 y los campos `TriagePrediction.severity` y `TriagePrediction.recommended_team`. **Depende de**: T011. **Done**: coincidencia exacta ⇒ `yes`; cualquier diferencia/ausencia/tipo inválido ⇒ `no`; sin puntuación parcial.
- [x] T013 [US2] Ejecutar `uv run pytest -v tests/test_week4_triage_evals.py -k "bdd_006_02 or severity_exact or team_exact"` y confirmar verde. **Depende de**: T012. **Done**: BDD-006-02 pasa y las regresiones heredadas siguen verdes.

**Checkpoint**: US2 completa e independientemente verificable.

---

## Phase 5: User Story 3 — Contrato y estrategia de la ruta agéntica (Priority: P1)

**Goal**: Acreditar solo la ruta agéntica con literales canónicos y estrategia `langgraph_agent`; baseline y fallback obtienen negativo sin confundirse con exactitud.

**Independent Test**: evaluar agente válido, baseline `heuristic`, degradación `heuristic_fallback` y literales inválidos.

### Tests for User Story 3 (TDD: escribir primero)

- [x] T014 [US3] Escribir `test_bdd_006_03_domain_contract_and_strategy` en `tests/test_week4_triage_evals.py`: agente válido con `expectations.expected_agent_strategy="langgraph_agent"` ⇒ `yes`; baseline `heuristic` ⇒ `no`; fallback `heuristic_fallback` ⇒ `no`; estrategia esperada distinta, literales inválidos, campos ausentes o tipos incorrectos ⇒ `no`; el rationale debe aclarar que un `no` no implica clasificación incorrecta. **Depende de**: T013. **Done**: falla porque `domain_contract_and_strategy` aún no existe.
- [x] T015 [US3] Implementar `domain_contract_and_strategy` en `evals/scorers/triage_scorers.py` con `@scorer(aggregations=["mean"])` y firma `(outputs, expectations)`; validar los literales canónicos de `TriagePrediction.severity` y `TriagePrediction.recommended_team`, y exigir `expectations["expected_agent_strategy"] == "langgraph_agent"` y `TriagePrediction.strategy == expectations["expected_agent_strategy"]`, según `data-model.md` §4.1. **Depende de**: T014. **Done**: BDD-006-03 pasa; `heuristic` y `heuristic_fallback` son negativos; no se normalizan literales.
- [x] T016 [US3] Ejecutar `uv run pytest -v tests/test_week4_triage_evals.py -k "bdd_006_03 or domain_contract"` y confirmar verde. **Depende de**: T015. **Done**: BDD-006-03 y las regresiones siguen verdes.

**Checkpoint**: US3 completa e independientemente verificable.

---

## Phase 6: User Story 4 — Calidad de justificación, juez y evidencias referenciadas (Priority: P2)

**Goal**: Construir el juez parametrizable, omitirlo con `--skip-judge` y limitar su evaluación al reporte y a las evidencias efectivamente referenciadas.

**Independent Test**: construir el juez con dobles sin red; verificar URI, tipo de feedback, rationale-first y ausencia de expectativas; probar la modalidad sin juez y el alcance de evidencias.

### Tests for User Story 4 (TDD: escribir primero)

- [x] T017 [US4] Escribir `test_bdd_006_04_judge_configuration_without_network` en `tests/test_week4_triage_evals.py`: monkeypatchear `make_judge`, verificar `name`, `model="gemini:/<modelo>"`, `feedback_value_type=Literal["yes","no"]`, `generate_rationale_first=True`, modelo independiente y rúbrica con `{{ inputs }}`/`{{ outputs }}` sin `{{ expectations }}`. **Depende de**: T016. **Done**: falla porque el constructor del juez no existe; no se invoca red.
- [x] T018 [US4] Escribir `test_bdd_006_05_skip_judge_uses_only_deterministic` en `tests/test_week4_triage_evals.py`: `build_triage_scorers(skip_judge=True)` devuelve solo deterministas y no llama a `make_judge`; `skip_judge=False` incluye el juez. **Depende de**: T016. **Done**: falla por ausencia del helper de scorers.
- [x] T019 [US4] Escribir `test_bdd_006_07_judge_uses_referenced_evidence` en `tests/test_week4_triage_evals.py` de forma unitaria: construir `EvidenceBundle` y un juez doble directamente, sin runner ni `build_predict_fn`; el juez recibe solo reporte y `historical_evidence` resuelta de `similar_incident_ids`; no recibe expectativas, corpus ni candidatos de búsquedas independientes; cubrir `evidence_status` `complete`, `none`, `not_applicable` y `unresolved`. **Depende de**: T016. **Done**: falla solo por ausencia o comportamiento incorrecto de `EvidenceBundle`/adaptador del juez, no por dependencias del runner.
- [x] T020 [US4] Escribir en `tests/test_week4_triage_evals.py` pruebas unitarias de `RecordingSemanticStore` y `EvidenceBundle`, sin runner: delegación exacta de argumentos, resultados, excepciones, orden y límites; clave por `exclude_incident_id`, generación por caso, rechazo de referencia con el mismo ID, ausencia de segunda búsqueda, aislamiento por predicción con ejecución secuencial, y distinción entre errores del juez (`provider_error`, `quota`, `timeout`, `unavailable`, `skipped`) y `fallback_unobserved` del agente sin inferir causas. **Depende de**: T016. **Done**: fallan por ausencia de `evals/observers.py` o de los estados del juez, no por el runner.

### Implementation for User Story 4

- [x] T021 [P] [US4] Implementar `build_triage_rationale_judge`, `build_triage_scorers` y `domain_contract_and_strategy` en `evals/scorers/triage_scorers.py`, respetando `data-model.md` §4.1–§4.2 `JudgeVerdict.value`/`JudgeVerdict.status` y §4.3 `MetricAggregate.name`/`MetricAggregate.value`/`MetricAggregate.coverage`; validar `expectations.expected_agent_strategy` y no incluir expectativas en la rúbrica. **Depende de**: T017, T018, T019, T020. **Done**: pruebas unitarias BDD-006-04/05/07 y de contrato/estrategia pasan sin runner.
- [x] T022 [P] [US4] Implementar `RecordingSemanticStore` y `EvidenceBundle` en `evals/observers.py`, respetando `data-model.md` §3.1 (`RetrievalRecord.case_id`, `RetrievalRecord.generation`, `RetrievalRecord.exclude_incident_id`, `RetrievalRecord.matches`), §2.2 (`HistoricalEvidence.incident_id`, `HistoricalEvidence.title`, `HistoricalEvidence.component`, `HistoricalEvidence.status`, `HistoricalEvidence.similarity_score`, `HistoricalEvidence.snippet`) y §2.3–§2.5 (`EvidenceStatus`, `RetrievalStatus`, `PredictionStatus`). Delegar sin alterar argumentos, resultados, excepciones, orden ni límites; aislar por predicción con generación y ejecución secuencial; usar `fallback_unobserved` si la causa no está expuesta y no inferirla; distinguir errores del juez de errores internos del agente; no envolver el LLM. **Depende de**: T017, T018, T019, T020. **Done**: las pruebas unitarias de evidencias, aislamiento, delegación y errores pasan sin red ni runner.
- [x] T023 [US4] Ejecutar `uv run pytest -v tests/test_week4_triage_evals.py -k "bdd_006_04 or bdd_006_05 or bdd_006_07 or observer or evidence"` y confirmar verde sin importar el runner. **Depende de**: T021, T022. **Done**: BDD-006-04/05/07 en su nivel unitario y las pruebas de observación pasan; no se modificó `src/`.

**Checkpoint**: US4 completa e independientemente verificable.

---

## Phase 7: User Story 5 — Comparación aislada, runner y agregación reproducible (Priority: P2)

**Goal**: Ejecutar dos corridas comparables sobre el mismo dataset y corpus canónico, preservar estrategias nativas, agregar métricas sin duplicados y dejar una corrida identificable para calibración humana.

**Independent Test**: simular con dobles las dos corridas y comprobar nombres, dataset compartido, entradas sin expectativas, ocho canónicos, ausencia de inserciones, exclusión, métricas por caso/agregadas y N/D sin juez.

### Tests for User Story 5 (TDD: escribir primero)

- [x] T024 [US5] Escribir `test_bdd_006_06_same_inputs_corpus_isolation` y la prueba de integración offline `test_bdd_006_07_runner_evidence_integration` en `tests/test_week4_triage_evals.py`: mismo dataset para ambas corridas, `predict_fn` recibe solo `incident_id`/`raw_text`, baseline `heuristic`, agente `langgraph_agent`/`heuristic_fallback`, ocho canónicos, ningún `TRIAGE-*` insertado y `exclude_incident_id` verificado; además, verificar que `build_predict_fn` entrega al juez las evidencias correctas de cada predicción, sin contaminación entre casos ni recuperaciones de validación/reintentos. **Depende de**: T023. **Done**: falla por ausencia del runner o de la integración de `EvidenceBundle`, no por errores accidentales del arnés.
- [x] T025 [US5] Escribir `test_bdd_006_05_skip_judge_runner_integration` en `tests/test_week4_triage_evals.py`: el runner con `--skip-judge` no añade el juez, no invoca su modelo, ejecuta deterministas y deja `triage_rationale_quality/mean` ausente/N/D con cobertura `0`. **Depende de**: T023. **Done**: falla por ausencia del runner.
- [x] T026 [US5] Escribir `test_judge_aggregation_dedup_coverage` en `tests/test_week4_triage_evals.py`: `yes/(yes+no)`, exclusión de errores/ausentes, cobertura sobre 10, N/D sin válidos, un veredicto por `case_id` y no duplicación por trazas internas; los errores del juez no se convierten en `no` y `fallback_unobserved` no se confunde con error del juez. **Depende de**: T023. **Done**: falla por ausencia de agregación.
- [x] T027 [US5] Escribir `test_run_metadata_and_calibration_template` en `tests/test_week4_triage_evals.py`: `RunMetadata` registra `run_id`, `dataset_sha256`, `case_count`, `seed_ids`, modelos, rúbrica y coordenadas de `db-eval`; se puede generar una plantilla de `HumanCalibrationRecord` con campos humanos vacíos y sin inventar veredictos. **Depende de**: T023. **Done**: falla por ausencia de metadatos/plantilla.
- [x] T028 [US5] Escribir `test_isolation_post_checks_and_explicit_failures` en `tests/test_week4_triage_evals.py`: ocho canónicos intactos, cero `TRIAGE-*` en `incidents`/`incident_embeddings`, no uso de `DATABASE_URL`, fallo explícito si faltan `db-eval`/MLflow/proveedor y parámetros sin secretos. **Depende de**: T023. **Done**: falla por ausencia de verificaciones del runner.

### Implementation for User Story 5

- [x] T029 [US5] Implementar `build_predict_fn` y la adaptación dataset→MLflow en `evals/run_triage_eval.py`, preservando la estrategia nativa del baseline (`heuristic`) y la del agente (`langgraph_agent`/`heuristic_fallback`), e integrando `EvidenceBundle` con `begin_case` por predicción, ejecución secuencial controlada y evidencias aisladas; respetar `TriagePrediction.similar_incident_ids`, `TriagePrediction.historical_evidence`, `TriagePrediction.evidence_status`, `TriagePrediction.retrieval_status` y `TriagePrediction.prediction_status` de `data-model.md` §2.1–§2.5. **Depende de**: T024, T025, T026, T027, T028. **Done**: las pruebas del predictor, de estrategias y de integración `test_bdd_006_07_runner_evidence_integration` pasan.
- [x] T030 [US5] Implementar `run_triage_eval` en `evals/run_triage_eval.py`: experimento `incidentops-triage-evals`, corridas `triage_rules_baseline` y `triage_langgraph_agent`, preparación única con `prepare_eval_environment()`, mismo dataset, baseline/agente reales, scorers, `--skip-judge` y ejecución secuencial con `MLFLOW_GENAI_EVAL_MAX_WORKERS=1`/`MLFLOW_GENAI_EVAL_MAX_SCORER_WORKERS=1`; respetar `RunMetadata.experiment_name`, `RunMetadata.run_name` y `RunMetadata.judge_enabled` de `data-model.md` §5.1. **Depende de**: T029. **Done**: runner simulado con dobles produce dos corridas comparables sin mezclar evidencias.
- [x] T031 [US5] Implementar agregación explícita del juez en `evals/run_triage_eval.py`: `yes/(yes+no)`, cobertura, N/D, deduplicación por `case_id`, exclusión de errores y fuente `mlflow`/`explicit`; respetar `JudgeVerdict.value`, `JudgeVerdict.status`, `MetricAggregate.value`, `MetricAggregate.coverage` y `MetricAggregate.status`; no convertir errores del juez en `no` ni confundir `fallback_unobserved` con error del juez. **Depende de**: T030. **Done**: las pruebas de agregación, N/D, deduplicación y distinción de errores pasan.
- [x] T032 [US5] Implementar verificaciones de aislamiento y parámetros sanitizados en `evals/run_triage_eval.py`: corpus de ocho IDs, cero `TRIAGE-*`, solo `EVAL_DATABASE_URL`, fallo explícito sin infraestructura y sin claves/DSN; respetar `RunMetadata.eval_db_host`, `RunMetadata.eval_db_port` y `RunMetadata.eval_db_name`. **Depende de**: T030. **Done**: las pruebas de aislamiento y ausencia de secretos pasan.
- [x] T033 [US5] Implementar artefacto por caso, resumen JSON y plantilla de calibración en `evals/run_triage_eval.py`; incluir `RunMetadata` y `HumanCalibrationRecord.run_id`, `.run_name`, `.judge_model`, `.judge_uri`, `.judge_rubric_version` con campos humanos vacíos. **Depende de**: T030, T032. **Done**: el artefacto contiene una fila por caso y la plantilla no inventa veredictos.
- [x] T034 [US5] Ejecutar `uv run pytest -v tests/test_week4_triage_evals.py -k "bdd_006_06 or bdd_006_07_runner or skip_judge_runner or judge_aggregation or run_metadata or isolation_post"` y confirmar verde. **Depende de**: T031, T032, T033. **Done**: BDD-006-06, la integración BDD-006-07 del runner y las pruebas de runner, agregación, metadatos y aislamiento pasan.

**Checkpoint**: US5 completa; comparación lista para validación offline.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Puertas de calidad finales, fronteras y verificación de que no se tocó producción.

- [x] T035 [P] Ejecutar `uv run ruff check src/ evals/ tests/` y verificar TID251 en `src/domain/`, `src/application/` y `src/adapters/inbound/`, además del aislamiento de `evals/`. **Depende de**: T034. **Done**: Ruff sin errores y fronteras intactas.
- [x] T036 [P] Ejecutar `uv run pytest -v` y confirmar las 191 pruebas y 10 subtests heredados más las pruebas nuevas de H006. **Depende de**: T034. **Done**: suite completa verde; se conserva el conteo heredado.
- [x] T037 [P] Verificar que ningún archivo de `src/` cambió: `git diff --name-only -- src/` vacío y revisión de `git status --short src/`. **Depende de**: T034. **Done**: cero archivos de producción modificados.
- [x] T038 [P] Verificar que `evals/datasets/triage_golden.json` conserva exactamente las diez etiquetas de `spec.md`, incluidas las estrategias `expected_agent_strategy="langgraph_agent"`, y su `sha256`; ninguna expectativa fue ajustada tras observar resultados. **Depende de**: T034. **Done**: las etiquetas, estrategias y huella coinciden; no hay cambios de referencia.
- [x] T039 [P] Revisar parámetros, artefactos y código de `evals/` para confirmar que no se registran claves, contraseñas ni DSNs completos. **Depende de**: T034. **Done**: no hay secretos en parámetros, artefactos ni fixtures.
- [x] T040 Ejecutar la validación offline de `quickstart.md` §1: `uv run ruff check src/ evals/ tests/` y `uv run pytest -v`, sin Docker, Gemini, Internet, PostgreSQL real ni MLflow activo. **Depende de**: T035, T036, T037, T038, T039. **Done**: la validación offline pasa y no se declaran resultados experimentales.

---

## Phase 9: Reto 3 — Actividades experimentales y humanas posteriores

**Purpose**: Separar la implementación/verificación offline de las actividades que requieren resultados reales, infraestructura y participación humana. **Ninguna tarea de esta fase debe marcarse completada durante la implementación offline.**

- [x] T041 Reto 3: con `db-eval` y MLflow activos, ejecutar `uv run --env-file .env python -m evals.seed_corpus`, `uv run --env-file .env python -m evals.run_dedup_eval` y `uv run --env-file .env python -m evals.run_triage_eval`; registrar los `run_id` reales de deduplicación y de `triage_rules_baseline`/`triage_langgraph_agent`, y no inventar métricas. **Depende de**: T040 y de la infraestructura/proveedor reales. **Done**: existen corridas reales identificadas con dataset y parámetros trazables.
- [x] T042 Reto 3: inspeccionar las corridas reales y verificar deduplicación con los ocho casos y sus tres métricas; triaje con dos corridas comparables, mismas diez entradas, ocho canónicos intactos, ausencia de `TRIAGE-*`, exclusión del propio incidente, cobertura del juez y distinción entre `yes`/`no`, error del proveedor, cuota, timeout, N/D y `fallback_unobserved` sin inferir causas. **Depende de**: T041. **Done**: observaciones reales registradas con limitaciones y sin resultados inventados.
- [ ] T043 Reto 3: realizar una ronda de calibración Humano-vs-Juez sobre una corrida identificada de los diez casos `TRIAGE-01`..`TRIAGE-10`; registrar severidad y equipo obtenidos, asignar el veredicto humano antes de revelar el del juez, registrar ambos veredictos y un comentario crítico por caso, calcular matriz de confusión 2×2 con TP, TN, FP y FN, acuerdo simple y Kappa de Cohen opcional, y formular una propuesta concreta de mejora de la rúbrica. Si faltan veredictos válidos, no calcular un acuerdo definitivo; no convertir errores o ausentes en `no`. **Depende de**: T042 y participación humana. **Done**: evidencia de calibración real, ciega, trazable y con limitaciones explícitas.
- [ ] T044 Reto 3: crear/actualizar `EVALS_LOG.md` en la raíz cumpliendo exactamente la plantilla del Taller Autónomo de la Semana 4: encabezado con estudiante, fecha, modelos utilizados y servidor MLflow; Sección 1 «Comparación Cuantitativa: Baseline Determinista vs. Agentes LangGraph (MLflow 3)» con 1.1 deduplicación de ocho casos y `duplicate_decision_exact/mean`, `short_circuit_strategy/mean` y `dedup_rationale_groundedness/mean`; 1.2 triaje de diez casos y `severity_exact_match/mean`, `team_exact_match/mean`, `domain_contract_and_strategy/mean` y `triage_rationale_quality/mean` con su cobertura; run IDs y observaciones de casos relevantes. Sección 2 «Auditoría de Calibración Humano-vs-Juez» con los diez casos, severidad/equipo obtenidos, veredicto humano, veredicto del juez, acuerdo y comentario crítico, matriz 2×2 TP/TN/FP/FN, acuerdo simple y Kappa opcional, y propuesta de mejora de la rúbrica. Sección 3 «Análisis Arquitectónico y Metodológico» con ADR-006, comparación con LangSmith/Arize Phoenix/Langfuse, protección Ruff TID251, sesgos de autopreferencia/verbosidad/rationale-first, orden causal ADR-006/Constitución/Spec Kit, ambigüedades de clarify e inconsistencias de analyze. Sección 4 «Evidencia de Verificación» con salida completa de `uv run ruff check src/ evals/ tests/`, salida completa de `uv run pytest -v`, resúmenes reales de `run_dedup_eval`/`run_triage_eval` y descripción de la comprobación en MLflow UI o inspector CLI. No incluir secretos ni resultados no ejecutados. **Depende de**: T041, T042, T043. **Done**: `EVALS_LOG.md` cumple la plantilla exacta y refleja únicamente corridas reales y revisadas.
- [ ] T045 Reto 3: archivar el informe y las evidencias reales en `evidence/H006/` sin secretos, incluida la salida de verificación, los resúmenes de corridas y la constancia de inspección en MLflow UI o inspector CLI; dejar constancia de las limitaciones (recuperación contextual, variabilidad del juez, modelo predeterminado no disponible, causa de fallback no expuesta). **Depende de**: T044. **Done**: evidencia real archivada; no se alteraron expectativas ni producción.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: T001 → T002 → T003.
- **Phase 2 (Foundational)**: T004 depende de T003; bloquea US1–US5.
- **US1 (P1)**: T005–T007 (tests, mismo archivo) → T008 → T009 → T010.
- **US2 (P1)**: T011 → T012 → T013; depende de T010.
- **US3 (P1)**: T014 → T015 → T016; depende de T013.
- **US4 (P2)**: T017–T020 (tests unitarios, mismo archivo) → T021/T022 en paralelo → T023; depende de T016.
- **US5 (P2)**: T024–T028 (tests, mismo archivo; T024 incluye la integración BDD-006-07 del runner) → T029 → T030 → T031/T032/T033 → T034; depende de T023.
- **Polish**: T035–T039 en paralelo después de T034 → T040.
- **Reto 3**: T041 → T042 → T043 → T044 → T045; depende de T040 y de infraestructura/humanos reales.

### User Story Dependencies

- **US1** es la base: sin dataset validado no se pueden evaluar métricas.
- **US2 y US3** comparten `evals/scorers/triage_scorers.py` y `tests/test_week4_triage_evals.py`, por lo que se ejecutan secuencialmente (US2 → US3), aunque sus contratos son independientes.
- **US4** depende de US1–US3 para construir el juez sobre predicciones y evidencias.
- **US5** depende de US1–US4 para comparar, agregar y aislar.
- **US1–US5** no dependen de Reto 3; Reto 3 depende de la implementación completa.

### Within Each User Story

- Pruebas primero; confirmar fallo antes de implementar.
- Implementación mínima después; ejecutar pruebas focalizadas.
- No avanzar si una prueba de la historia falla.
- Todas las pruebas nuevas deben ser offline.

---

## Parallel Opportunities

- **US4**: después de T020, T021 (scorers/juez) y T022 (observadores) pueden ejecutarse en paralelo porque modifican archivos distintos.
- **Polish**: después de T034, T035–T039 pueden ejecutarse en paralelo: Ruff, suite completa, verificación de `src/`, etiquetas y secretos son comprobaciones independientes.
- **No paralelizar**: las pruebas de una misma historia comparten `tests/test_week4_triage_evals.py`; US2/US3 comparten el módulo de scorers; US5 comparte el runner y exige ejecución secuencial para aislar evidencias.
- **Ejemplo US4**:
  - `T021`: implementar juez y selector de scorers en `evals/scorers/triage_scorers.py`.
  - `T022`: implementar `RecordingSemanticStore` y `EvidenceBundle` en `evals/observers.py`, con aislamiento por generación y sin envolver el LLM.
- **Ejemplo Polish**:
  - `T035`: Ruff.
  - `T036`: suite completa.
  - `T037`: `git diff --name-only -- src/`.
  - `T038`: etiquetas y `sha256` del dataset.
  - `T039`: búsqueda de secretos en `evals/`.

---

## Implementation Strategy

### MVP First

1. Completar Phase 1 y Phase 2.
2. Completar US1 (dataset validado e inmutable).
3. **STOP and VALIDATE**: ejecutar BDD-006-01 y las pruebas de etiquetas.
4. El MVP técnico es el dataset confiable; aún no hay comparación de métricas.

### Incremental Delivery

1. US1: dataset y validador.
2. US2: exactitud de severidad y equipo.
3. US3: contrato/estrategia y distinción baseline/fallback.
4. US4: juez, `--skip-judge` y evidencias referenciadas.
5. US5: runner comparativo, aislamiento, agregación y metadatos de calibración.
6. Polish: Ruff, suite completa y verificación de no cambios en `src/`.
7. Reto 3: corridas reales, calibración humana, `EVALS_LOG.md` y archivo de evidencias.

### TDD/BDD Discipline

- Cada `test_bdd_006_*` se escribe antes de su implementación y debe fallar por ausencia de la funcionalidad.
- La implementación debe ser la mínima para pasar la prueba.
- Tras cada historia: ejecutar sus pruebas focalizadas y las regresiones.
- No se declaran resultados de exactitud, calidad ni mejora; solo se valida el comportamiento offline.

---

## Traceability

### FR → Tasks

| Requisitos | Tareas |
|---|---|
| FR-001..FR-003 (dataset, validación, inmutabilidad) | T005, T006, T007, T008, T009, T010, T038 |
| FR-004 (experimento y dos corridas) | T024, T030, T034 |
| FR-005, FR-006 (severidad/equipo exactos) | T011, T012, T013 |
| FR-007, FR-008 (contrato/estrategia y literales) | T014, T015, T016 |
| FR-009, FR-010 (juez y modelo parametrizable) | T017, T021, T023 |
| FR-011 (skip judge) | T018, T025, T030, T031 |
| FR-012 (trazabilidad de corrida) | T026, T027, T032, T033, T039 |
| FR-013 (veredictos vs errores/ausentes) | T019, T020, T022, T026, T031 |
| FR-014 (db-eval, corpus y aislamiento) | T024, T028, T032 |
| FR-015 (evals fuera de producción) | T001, T035, T037 |
| FR-016 (no modificar producción) | T001, T037 |
| FR-017 (pruebas offline) | T002, T003, T004, T035, T036, T040 |
| FR-018 (baseline real y estrategia nativa) | T024, T029, T030 |
| FR-019 (calibración humana) | T027, T033, T043 |
| FR-020 (resultados reales, sin invención) | T038, T040, T041, T042, T044, T045 |
| FR-021 (evidencias referenciadas) | T018, T019, T022, T024, T029, T034 |
| FR-022 (fórmula del juez y N/D) | T025, T026, T031 |
| FR-023 (agregación explícita y no duplicados) | T026, T031, T034 |
| FR-024 (recuperación contextual) | T024, T028, T041, T042 |

### SC → Tasks

| Criterio | Tareas |
|---|---|
| SC-001 (dataset completo) | T005, T006, T008, T010, T038 |
| SC-002 (severidad/equipo por caso y agregado) | T011, T012, T013 |
| SC-003 (contrato/estrategia) | T014, T015, T016 |
| SC-004 (juez trazable y skip judge) | T017, T018, T021, T023, T025 |
| SC-005 (dos corridas comparables) | T024, T028, T030, T034 |
| SC-006 (offline y regresiones) | T002, T003, T004, T035, T036, T040 |
| SC-007 (db-eval y cero cambios operativos) | T028, T032, T037 |
| SC-008 (trazabilidad real) | T027, T032, T033, T038, T039, T042, T044, T045 |
| SC-009 (calibración humana) | T027, T033, T043 |
| SC-010 (fórmula y cobertura del juez) | T025, T026, T031 |
| SC-011 (una evaluación por caso) | T026, T031, T034 |
| SC-012 (solo evidencias referenciadas) | T018, T019, T022, T024, T029, T034 |

### BDD → Tasks

| Escenario | Funciones y tareas |
|---|---|
| BDD-006-01 | `test_bdd_006_01_golden_dataset_structure_and_coverage`; T005, T008, T009, T010 |
| BDD-006-02 | `test_bdd_006_02_severity_and_team_exact_match`; T011, T012, T013 |
| BDD-006-03 | `test_bdd_006_03_domain_contract_and_strategy`; T014, T015, T016 |
| BDD-006-04 | `test_bdd_006_04_judge_configuration_without_network`; T017, T021, T023 |
| BDD-006-05 | `test_bdd_006_05_skip_judge_uses_only_deterministic` y `test_bdd_006_05_skip_judge_runner_integration`; T018, T023, T025, T031 |
| BDD-006-06 | `test_bdd_006_06_same_inputs_corpus_isolation`; T024, T028, T030, T034 |
| BDD-006-07 | `test_bdd_006_07_judge_uses_referenced_evidence` y `test_bdd_006_07_runner_evidence_integration`; T019, T022, T024, T029, T034 |

### Research Decisions → Tasks

| Decisión | Tareas |
|---|---|
| D-01 dataset y validación | T005–T009 |
| D-02 baseline real y estrategia nativa | T024, T029, T030 |
| D-03 scorers deterministas | T011–T016 |
| D-04 juez, errores y skip | T017, T018, T021, T023, T025 |
| D-05 evidencias sin tocar producción | T019, T020, T022, T024, T029, T034 |
| D-06 corpus y aislamiento | T024, T028, T032 |
| D-07 runner, trazabilidad y agregación | T024–T034 |
| D-08 pruebas offline | T003, T004, T035, T036, T040 |
| D-09 calibración Humano-vs-Juez | T027, T033, T043, T044 |

### Contracts → Tasks

| Contrato | Tareas |
|---|---|
| `contracts/golden-dataset.md` | T005–T010 |
| `contracts/scorers.md` | T011–T023 |
| `contracts/runner.md` | T024–T034 |
| `contracts/evidence-trace.md` | T018–T022, T024, T029, T034 |
| `contracts/human-calibration.md` | T027, T033, T043, T044 |

### Constitution IX and ADR-006 → Tasks

- **Principio IX**: T003, T017, T019, T021, T022, T024, T028, T032, T035, T036, T043, T044.
- **ADR-006**: T001, T003, T024, T028, T032, T035, T036.

---

## Reto 3 Boundary

Las tareas T041–T045 corresponden al cierre experimental y documental posterior a la implementación offline:

- Requieren `db-eval`, MLflow, Gemini y resultados reales.
- Requieren participación humana para la calibración y la diligencia de `EVALS_LOG.md`.
- No se inventan métricas, veredictos ni evidencias.
- La implementación offline terminó en T040. Las corridas y su inspección respaldan T041 y T042 en `EVALS_LOG.md` y `evidence/H006/`. T043–T045 siguen abiertas.

---

## Notes

- [P] solo en tareas de archivos distintos y sin dependencia incompleta.
- Las pruebas de una misma historia comparten archivo y no son paralelizables.
- No se modifica `src/`, `evals/seed_corpus.py`, `evals/inspect_eval.py` ni las etiquetas del golden dataset.
- No se alteran Roadmap, ADR-006 ni la Constitución.
- La auditoría de `/speckit.analyze` y su remediación documental precedieron a la implementación registrada en `d659177`.
- No se realiza commit ni push.
- `EVALS_LOG.md` se crea/actualiza solo en Reto 3 con resultados reales.
- El estudiante decidió diferir T043 para una actividad posterior. El instrumento `evidence/H006/triage_human_independent.md` está preparado para recabar valoraciones independientes. T044 depende de T043 y T045 depende de T044. Las tres tareas permanecen abiertas.
