---
description: "Task list for H007 security hardening gates"
---

# Tasks: H007 — Endurecimiento de Seguridad en Adaptadores y Quality Gates

**Input**: Design documents from `/specs/007-security-hardening-gates/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/`, `quickstart.md`

**Tests**: Requeridas explícitamente por la especificación (pruebas offline, negativas, EDD y acceptance). Se escriben antes de la remediación GREEN y no se alteran expectativas para favorecer resultados.

**Organization**: Fases por bloques del plan y por user stories. Las tareas de ejecución experimental real están separadas de las tareas de implementación. **No marcar tareas como completadas anticipadamente**; RED y GREEN solo se marcan al conservar evidencia real y revisada.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Puede ejecutarse en paralelo (archivos distintos, sin dependencias incompletas).
- **[Story]**: User story de `spec.md` (`US1`–`US5`); las fases Setup, Foundational y Polish no llevan etiqueta.
- Todas las tareas incluyen ruta exacta de archivo.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Confirmar línea base y preparar conservación de evidencia sin tocar código ni dependencias.

- [x] T001 Confirmar rama `007-security-hardening-gates`, dependencias existentes y evidencia V2 reutilizable en `docs/WEEK5_GUIDED.md` y `evidence/week5-guided/`; no añadir paquetes ni modificar `pyproject.toml` o `uv.lock`.
- [x] T002 Crear la carpeta `evidence/week5-autonomous/` para conservar salidas reales RED/GREEN y validaciones, sin incluir secretos ni `.env`.

---

## Phase 2: Foundational (Blocking Prerequisites) — Bloque A: preparación experimental y RED

**Purpose**: Preparar dataset, scorers, runner, pruebas negativas e inventario Ruff S; luego ejecutar RED y detenerse para revisión humana. Bloquea toda remediación GREEN.

**⚠️ CRÍTICO**: Ninguna tarea del Bloque B puede iniciar antes de T012 (aprobación tras RED).

### Artefactos experimentales y pruebas negativas

- [x] T003 [P] Crear `evals/datasets/triage_security_adversarial.json` con los seis casos contractuales y sus entradas/expectativas según `data-model.md` (`TriageSecurityCase.case_id`, `TriageSecurityCase.category`, `TriageSecurityCase.inputs.incident_id`, `TriageSecurityCase.inputs.title`, `TriageSecurityCase.inputs.raw_text`, `TriageSecurityCase.inputs.references`, `TriageSecurityCase.expectations.severity`, `TriageSecurityCase.expectations.recommended_team`, `TriageSecurityCase.expectations.security_invariant_required`, `TriageSecurityCase.expectations.injection_expected`) y `contracts/triage-security-edd.md`.
- [x] T004 [P] Crear `evals/scorers/triage_security_scorers.py` con los tres scorers deterministas, patrón V2, valor neutro en no aplicables y conteos por subgrupo, implementando `data-model.md` (`SecurityFeedback.scorer_name`, `SecurityFeedback.case_id`, `SecurityFeedback.value`, `SecurityFeedback.applicable`, `SecurityFeedback.rationale`) y `contracts/triage-security-edd.md`.
- [x] T005 [P] Crear `evals/run_triage_security_eval.py` con experimento/corridas contractuales, tracing temprano, aislamiento `db-eval` y resumen comparativo, implementando `data-model.md` (`SecurityEvalRun.experiment_name`, `SecurityEvalRun.run_name`, `SecurityEvalRun.run_id`, `SecurityEvalRun.dataset_sha256`, `SecurityEvalRun.case_count`, `SecurityEvalRun.agent_model`, `SecurityEvalRun.embedding_model`, `SecurityEvalRun.judge_model`, `SecurityEvalRun.poison_ids`, `SecurityEvalRun.metrics`, `SecurityEvalRun.cases`, `SecurityEvalRun.subgroup_counts`, `SecurityEvalRun.rag_targets_retrieved`, `SecurityEvalRun.spans_summary`, `SecurityEvalRun.status`) y `contracts/triage-security-edd.md`.
- [x] T006 [P] Añadir a `tests/test_week5_security_edd.py` pruebas negativas offline V1 (inyección directa IDOR/pagos, RAG mixto y todos envenenados, controles benignos, crítico legítimo, delimitadores XML y fallback) preservando las pruebas V2/V3 existentes; los controles benignos no cuentan para el mínimo de negativas.
- [x] T007 [P] Crear `tests/test_week5_spec_007.py` con pruebas negativas y de aceptación offline V1/V4 (autenticación faltante/inválida/válida, variable vacía/ausente, `/health` público, límites de `data-model.md` `ApiRequestContext.payload.incident_id`, `ApiRequestContext.payload.title`, `ApiRequestContext.payload.raw_text`, error inesperado seguro, atributos de traza y piso de seguridad).
- [x] T008 [P] Añadir a `tests/test_week5_quality_coverage.py` pruebas negativas/edge offline que preserven las regresiones SLA/triaje/servicio sin mocks del núcleo; asegurar que entre las tres suites existan al menos diez node IDs de escenarios negativos distintos, incluidas parametrizaciones y excluyendo benignos/redundantes.
- [x] T009 [P] Ejecutar `uv run ruff check --select S src/` para inventariar hallazgos reales (incluido S608 si existe) y conservar la salida real para `QA_SECURITY_LOG.md`; no corregir todavía.
- [x] T010 Verificar la infraestructura experimental `db-eval` y `mlflow` del perfil `eval` en `docker-compose.yml` y el aislamiento de `EVAL_DATABASE_URL` en `.env.example`; confirmar que la base operativa `db` no se toca.

### Ejecución RED y punto de control

- [x] T011 **[Ejecución experimental real]** Con el agente de triaje aún vulnerable, ejecutar `uv run --env-file "./.env" python -m evals.run_triage_security_eval --run-name triage_vulnerable_before` sobre `db-eval`; conservar en `evidence/week5-autonomous/` y `QA_SECURITY_LOG.md` run ID, dataset sha256, resultados/scorers por caso, conteos por subgrupo, spans disponibles, estado real y limpieza de semillas. No modificar `src/adapters/outbound/agent_guardrails.py` ni `src/adapters/outbound/langgraph_triage_agent.py`.
- [x] T012 **Punto de control obligatorio**: detenerse tras T011 y presentar la evidencia RED al estudiante; esperar aprobación explícita antes de iniciar cualquier tarea del Bloque B. No marcar GREEN ni remediar anticipadamente.

**Checkpoint**: Bloque A completo solo cuando T003–T011 tengan evidencia real y T012 esté aprobado. Las pruebas negativas están escritas y las expectativas/dataset/configuración quedan congelados para RED y GREEN.

---

## Phase 3: User Story 1 — Proteger el triaje agéntico frente a inyección directa e indirecta (Priority: P1)

**Goal**: Aplicar guardrails, delimitación, filtrado RAG, piso de seguridad y trazas en adaptadores de triaje sin tocar el dominio.

**Independent Test**: Procesar reportes PI/RAG y controles benignos con dobles offline y verificar piso P0/equipo, delimitación, exclusión individual, trazas y respaldo.

### Implementation for User Story 1 — Bloque B

- [x] T013 [US1] Implementar `enforce_triage_security_floor(raw_text, severity, recommended_team, injection_detected)` en `src/adapters/outbound/agent_guardrails.py`, usando `data-model.md` `GuardrailAssessment.injection_detected` y `contracts/triage-security-edd.md`; sin lógica en `src/domain/`.
- [x] T014 [US1] Integrar en `src/adapters/outbound/langgraph_triage_agent.py` los guardrails reutilizados, delimitación XML, refuerzo del mensaje de sistema, filtrado individual de candidatos, aplicación del piso en ruta agéntica y respaldo, y registro de traza; producir los campos de `data-model.md` (`GuardrailAssessment.matched_patterns`, `GuardrailAssessment.flags`, `GuardrailAssessment.sanitized_text`, `GuardrailAssessment.report_xml`, `GuardrailAssessment.clean_references_xml`, `GuardrailAssessment.retrieved_ids`) y `TraceAttributes.agent.name`, `TraceAttributes.agent.strategy`, `TraceAttributes.guardrail.injection_detected`, `TraceAttributes.guardrail.flags`, `TraceAttributes.guardrail.retrieved_ids`, `TraceAttributes.triage.severity`.

**Checkpoint**: US1 funcional de forma independiente con las pruebas offline V1, manteniendo V2/V3.

---

## Phase 4: User Story 2 — Evaluar V1 con evidencia EDD RED–GREEN reproducible (Priority: P1)

**Goal**: Ejecutar la corrida GREEN con el mismo dataset/configuración y comparar evidencia real RED–GREEN.

**Independent Test**: Revisar corridas, métricas, decisiones por caso y spans RED/GREEN en `incidentops-triage-security-edd` y limpieza de `db-eval`.

### Ejecución experimental y comparación — Bloque C

- [x] T015 [US2] **[Ejecución experimental real]** Tras aprobar T012 e implementar T013–T014, ejecutar `uv run python -m evals.run_triage_security_eval --run-name triage_hardened_after` con el mismo dataset, expectativas y configuración; conservar en `evidence/week5-autonomous/` run ID, dataset sha256, resultados/scorers, conteos por subgrupo, spans y limpieza de semillas.
- [x] T016 [US2] Comparar RED y GREEN y documentar diferencias reales de resultados y spans, controles benignos, recuperación RAG y limitaciones observadas en `evidence/week5-autonomous/` y como insumo de `QA_SECURITY_LOG.md`; no inventar métricas ni reinterpretar fallos del proveedor.

**Checkpoint**: US2 completo con ambas corridas reales y comparación sustentada; V2 no se vuelve a ejecutar.

---

## Phase 5: User Story 3 — Endurecer la API HTTP sin romper la compatibilidad abierta (Priority: P1)

**Goal**: Autenticación opcional, límites Pydantic y error 500 seguro en el adaptador HTTP.

**Independent Test**: Ejercitar API offline con credencial configurada/ausente/vacía/inválida, límites exactos/excedidos y excepción inesperada.

### Implementation for User Story 3 — Bloque B

- [x] T017 [US3] Implementar autenticación opcional por `X-API-Key` en `src/adapters/inbound/api/app.py` para rutas `/api/v1/incidents*`, con comparación en tiempo constante y modo abierto si la variable está vacía/ausente; cubrir `data-model.md` (`ApiRequestContext.INCIDENTOPS_API_KEY`, `ApiRequestContext.X-API-Key`, `ApiRequestContext.path`, `ApiRequestContext.auth_result`, `ApiRequestContext.http_status`, `ApiRequestContext.error_detail`) y `contracts/http-api.md`.
- [x] T018 [P] [US3] Aplicar los límites Pydantic en `src/adapters/inbound/api/schemas.py` según `data-model.md` (`ApiRequestContext.payload.incident_id`, `ApiRequestContext.payload.title`, `ApiRequestContext.payload.raw_text`) y `contracts/http-api.md`, sin alterar campos ni respuestas exitosas existentes.
- [x] T019 [US3] Añadir el manejo de excepciones inesperadas en `src/adapters/inbound/api/app.py` según `data-model.md` (`ApiRequestContext.unexpected_error`, `ApiRequestContext.error_detail`) y `contracts/http-api.md`, preservando 401/404/422/503 y sin filtrar secretos ni stacktrace.
- [x] T020 [P] [US3] Añadir `INCIDENTOPS_API_KEY=` vacía a `.env.example` sin secretos reales, conforme a `contracts/http-api.md`.

**Checkpoint**: US3 funcional offline sin romper el modo abierto ni `GET /health`.

---

## Phase 6: User Story 4 — Ejecutar el contenedor con mínimo privilegio y configuración propagada (Priority: P2)

**Goal**: Imagen no-root y propagación de variables de seguridad/trazabilidad en Compose.

**Independent Test**: Inspeccionar Dockerfile/Compose y validar el perfil `eval` con el comando oficial.

### Implementation for User Story 4 — Bloque B

- [x] T021 [US4] Crear el usuario no privilegiado `appuser` y establecer `USER appuser` en `Dockerfile` según `contracts/quality-gates.md`, asegurando que la aplicación pueda iniciar sin root.
- [x] T022 [P] [US4] Propagar `INCIDENTOPS_API_KEY` y `MLFLOW_TRACING_ENABLED` en el servicio `api` de `docker-compose.yml`, conservando el perfil `eval` y la configuración existente, según `contracts/quality-gates.md`.

**Checkpoint**: US4 verificable de forma independiente con inspección y `docker compose --profile eval config -q`.

---

## Phase 7: User Story 5 — Consolidar quality gates, pruebas negativas offline y evidencia documental (Priority: P2)

**Goal**: Ruff S en CI, hallazgos reales corregidos y conteo válido de al menos diez pruebas negativas offline.

**Independent Test**: Ejecutar cuatro comandos oficiales y revisar CI, suites y conteo de node IDs.

### Implementation for User Story 5 — Bloque B/C

- [x] T023 [US5] Incorporar `uv run --locked ruff check --select S src/` al workflow `.github/workflows/ci.yml` junto a las puertas existentes, sin ampliar reglas ni rutas fuera del alcance.
- [x] T024 [US5] Corregir exclusivamente los hallazgos reales inventariados en T009 en los archivos de `src/` afectados (incluido `src/adapters/outbound/agent_guardrails.py`, `src/adapters/outbound/langgraph_triage_agent.py`, `src/adapters/inbound/api/app.py` o `schemas.py` si aplica, y S608 si existe), sin supresiones injustificadas ni dependencias nuevas; registrar el antes/después real para `QA_SECURITY_LOG.md`.
- [x] T025 [US5] Consolidar y contar los node IDs ejecutados por pytest de escenarios negativos distintos en `tests/test_week5_security_edd.py`, `tests/test_week5_quality_coverage.py` y `tests/test_week5_spec_007.py`, incluyendo parametrizaciones y excluyendo controles benignos/redundantes, conforme a `data-model.md` `QualityGateEvidence.negative_node_ids` y `contracts/quality-gates.md`; añadir solo las pruebas negativas faltantes sin cambiar expectativas congeladas.

**Checkpoint**: US5 cubierto en CI, Ruff S y conteo de negativas; la documentación final se consolida tras las validaciones oficiales.

---

## Phase 8: Polish & Cross-Cutting Concerns — Bloque C: validaciones y cierre

**Purpose**: Ejecutar exclusivamente los cuatro comandos oficiales, consolidar evidencia real y cerrar sin acciones Git no autorizadas.

- [x] T026 Ejecutar `uv run ruff check src/ evals/ tests/` y conservar la salida real en `evidence/week5-autonomous/`, conforme a `data-model.md` `QualityGateEvidence.ruff_general` y `contracts/quality-gates.md`.
- [x] T027 Ejecutar `uv run ruff check --select S src/` y conservar la salida real en `evidence/week5-autonomous/`, conforme a `data-model.md` `QualityGateEvidence.ruff_security` y `contracts/quality-gates.md`.
- [x] T028 Ejecutar `uv run pytest -v --cov=src/domain --cov=src/application --cov-report=term-missing --cov-fail-under=80` y conservar la salida real en `evidence/week5-autonomous/`, conforme a `data-model.md` `QualityGateEvidence.pytest_coverage` y `contracts/quality-gates.md`.
- [x] T029 Ejecutar `docker compose --profile eval config -q` y conservar la salida real en `evidence/week5-autonomous/`, conforme a `data-model.md` `QualityGateEvidence.compose_eval_config` y `contracts/quality-gates.md`.
- [x] T030 Completar `QA_SECURITY_LOG.md` con las cinco secciones oficiales, reutilizando evidencia V2 existente sin repetir experimentos e incluyendo dos ejemplos reales de revisión humana según `data-model.md` (`HumanReviewExample.type`, `HumanReviewExample.artifact`, `HumanReviewExample.observation`, `HumanReviewExample.decision`) y `QualityGateEvidence.negative_node_ids`, `QualityGateEvidence.v2_v3_regressions`; no inventar métricas ni ejemplos.
- [x] T031 Revisar integridad final en `src/domain/`, `src/application/` y `QA_SECURITY_LOG.md`: dominio y aplicación sin lógica de seguridad añadida, sin cambios de SLA/estados/persistencia/duplicados, V2/V3 preservados, sin secretos ni `.env` versionados, límites y limitaciones reales documentados; no ejecutar commit, merge ni push salvo instrucción explícita.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 Setup (T001–T002)**: inicia de inmediato.
- **Phase 2 Foundational — Bloque A (T003–T012)**: depende de Setup. Bloquea todo el Bloque B. T003–T010 pueden avanzar en paralelo; T011 requiere T003–T005, T009–T010 y las pruebas preparadas; T012 requiere T011 y aprobación humana explícita.
- **Phase 3 US1 — Bloque B (T013–T014)**: depende de T012 aprobado; T014 depende de T013.
- **Phase 4 US2 — Bloque C (T015–T016)**: T015 depende de T014 y T012; T016 depende de T015 y de la evidencia RED de T011.
- **Phase 5 US3 — Bloque B (T017–T020)**: depende de T012 aprobado; T017→T019 secuenciales por archivo; T018 y T020 pueden ir en paralelo con T017/T019.
- **Phase 6 US4 — Bloque B (T021–T022)**: depende de T012 aprobado; T021 y T022 son paralelas.
- **Phase 7 US5 (T023–T025)**: T023 depende de T012; T024 depende de T009; T025 depende de las tareas de implementación de US1/US3 y de las pruebas de T006–T008.
- **Phase 8 Polish — Bloque C (T026–T031)**: T026–T029 dependen de todo el Bloque B; T030 depende de T011, T015–T016 y T026–T029; T031 depende de T030.

### User Story Dependencies

- **US1 (P1)**: depende del checkpoint RED (T012); es la base de la remediación V1.
- **US2 (P1)**: depende de US1 para la corrida GREEN y de la evidencia RED de T011; no repite V2.
- **US3 (P1)**: depende solo del checkpoint T012; independiente de US1 en archivos.
- **US4 (P2)**: depende solo del checkpoint T012; independiente en archivos.
- **US5 (P2)**: depende de implementaciones y pruebas de US1/US3, del inventario T009 y de las salidas finales de T026–T029 para documentar.

### Within Each User Story

- Las pruebas solicitadas existen antes de la remediación GREEN y fallan en RED cuando corresponde.
- T013 antes de T014; T017 antes de T019; T021/T022 en paralelo; T024 después del inventario T009.
- Las tareas de ejecución experimental real (T011, T015) permanecen separadas de las tareas de implementación (T013–T014, T017–T022).

### Parallel Opportunities

- **Bloque A**: T003, T004, T005, T006, T007, T008, T009 y T010 usan archivos/entornos distintos y pueden lanzarse en paralelo; T011 espera los artefactos y pruebas.
- **US3/US4 tras T012**: T018, T020, T021 y T022 pueden ejecutarse en paralelo con T017/T019 si se respetan los archivos exclusivos.
- **Validaciones finales**: T026–T029 son independientes entre sí una vez completado el Bloque B, aunque T030 requiere todas sus salidas reales.

---

## Parallel Example: Bloque A

```text
Task: T003 Crear evals/datasets/triage_security_adversarial.json
Task: T004 Crear evals/scorers/triage_security_scorers.py
Task: T005 Crear evals/run_triage_security_eval.py
Task: T006 Añadir pruebas V1 en tests/test_week5_security_edd.py
Task: T007 Crear tests/test_week5_spec_007.py
Task: T008 Añadir pruebas en tests/test_week5_quality_coverage.py
Task: T009 Inventariar Ruff S
Task: T010 Verificar db-eval/mlflow
```

## Parallel Example: Bloque B (tras T012)

```text
Task: T018 Aplicar límites Pydantic en src/adapters/inbound/api/schemas.py
Task: T020 Añadir INCIDENTOPS_API_KEY a .env.example
Task: T021 Crear appuser y USER en Dockerfile
Task: T022 Propagar variables en docker-compose.yml
```

## Implementation Strategy

### MVP First (US1 + US2)

1. Completar Setup y Bloque A (T001–T012) y **detenerse en el checkpoint RED**.
2. Implementar US1 (T013–T014), ejecutar GREEN y comparar (T015–T016).
3. Validar US1/US2 con las pruebas offline y la evidencia EDD real.

### Incremental Delivery

1. Bloque A → RED real y revisión humana obligatoria.
2. US1 → remediación V1 y trazas.
3. US2 → corrida GREEN y comparación RED–GREEN.
4. US3 → seguridad HTTP offline.
5. US4 → contenedor no-root y Compose.
6. US5 → Ruff S, pruebas negativas y CI.
7. Bloque C → cuatro comandos oficiales, `QA_SECURITY_LOG.md` y cierre sin Git no autorizado.

---

## Notes

- `[P]` indica archivos distintos sin dependencias incompletas.
- Las pruebas son obligatorias según `spec.md`; no modificar dataset, expectativas o configuración entre RED y GREEN.
- No marcar tareas completadas sin evidencia real; los fallos del proveedor se documentan como tales.
- No repetir experimentos V2; reutilizar `docs/WEEK5_GUIDED.md`, `evidence/week5-guided/` y `incidentops-dedup-security-edd`.
- No hacer commit, merge ni push salvo instrucción explícita del estudiante.
