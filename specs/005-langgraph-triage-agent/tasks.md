# Tasks: H005 — Triaje agéntico con respaldo determinista

**Input**: Design documents from `/specs/005-langgraph-triage-agent/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/rest.md`, `contracts/cli.md`, `contracts/mcp.md`, `contracts/ports.md`, `quickstart.md`

**Tests**: Obligatorias. La especificación exige aceptación BDD offline, regresiones y pruebas de borde; no son opcionales.

**Organization**: Tareas agrupadas por historia de usuario. Las historias que escriben en `tests/test_spec_005_triage_agent.py` se ejecutan secuencialmente.

**Guardia de alcance**: `tasks.md` es el único entregable de esta fase. No editar `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/`, `quickstart.md`, Constitución ni ADR. No añadir dependencias, no invocar Gemini real, no usar Docker y no marcar tareas completadas al generar este archivo.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: puede ejecutarse en paralelo (archivos distintos, sin dependencias pendientes).
- **[Story]**: historia de usuario de `spec.md` (`US1`–`US5`).
- Cada tarea incluye rutas exactas y, cuando aplica, los campos de `data-model.md` que implementa.

## Path Conventions

- Proyecto único: `src/` y `tests/` en la raíz.
- Nuevos archivos permitidos por el plan: `src/adapters/outbound/langgraph_triage_agent.py` y `tests/test_spec_005_triage_agent.py`.
- No se crean módulos de dominio, aplicación o adaptadores fuera de los ya previstos.

## Canonical Field References

Referencias canónicas usadas por las tareas. Una tarea que implementa o valida un campo restringido debe citar esta tabla y la sección de `data-model.md` indicada.

| Entidad | Campo | Estado | Definición canónica | Tareas |
|---|---|---|---|---|
| `TriageResult` | `strategy` | Nuevo | `data-model.md` §1.1 `TriageResult.strategy` | T005, T008, T020, T027, T035, T045 |
| `TriageResult` | `similar_incident_ids` | Nuevo | `data-model.md` §1.1 `TriageResult.similar_incident_ids` | T005, T035, T045 |
| `TriageResult` | `incident_id`, `severity`, `component`, `rationale`, `consistency_ratio`, `recommended_team`, `duplicate_group_key` | Existentes, preservar | `data-model.md` §1.1 `TriageResult.incident_id`, `TriageResult.severity`, `TriageResult.component`, `TriageResult.rationale`, `TriageResult.consistency_ratio`, `TriageResult.recommended_team`, `TriageResult.duplicate_group_key` | T005, T020, T025, T047 |
| `TriageDecision` | `severity` | Nuevo, interno | `data-model.md` §1.3 `TriageDecision.severity` | T020, T024, T026 |
| `TriageDecision` | `component` | Nuevo, interno | `data-model.md` §1.3 `TriageDecision.component` | T020, T024, T026 |
| `TriageDecision` | `recommended_team` | Nuevo, interno | `data-model.md` §1.3 `TriageDecision.recommended_team` | T020, T024, T026 |
| `TriageDecision` | `symptom` | Nuevo, interno | `data-model.md` §1.3 `TriageDecision.symptom` | T020, T024, T026 |
| `TriageDecision` | `rationale` | Nuevo, interno | `data-model.md` §1.3 `TriageDecision.rationale` | T020, T024, T026 |
| `RuleBasedTriageClassifier` | `strategy` | Nuevo, adaptador | `data-model.md` §1.2 `RuleBasedTriageClassifier.strategy` | T008, T009, T022 |
| `IncidentCreatedResult` | `triage_strategy` | Nuevo | `data-model.md` §1.4 `IncidentCreatedResult.triage_strategy` | T006, T011, T045, T046 |
| `IncidentCreatedResult` | `similar_incident_ids` | Nuevo | `data-model.md` §1.4 `IncidentCreatedResult.similar_incident_ids` | T006, T011, T045, T046 |
| `IncidentCreatedResult` | `incident_id`, `title`, `component`, `severity`, `created_at`, `status`, `resolved_at`, `recommended_team`, `duplicate_group_key`, `rationale`, `consistency_ratio`, `is_duplicate`, `duplicate_of` | Existentes, preservar | `data-model.md` §1.4 `IncidentCreatedResult.incident_id`, `IncidentCreatedResult.title`, `IncidentCreatedResult.component`, `IncidentCreatedResult.severity`, `IncidentCreatedResult.created_at`, `IncidentCreatedResult.status`, `IncidentCreatedResult.resolved_at`, `IncidentCreatedResult.recommended_team`, `IncidentCreatedResult.duplicate_group_key`, `IncidentCreatedResult.rationale`, `IncidentCreatedResult.consistency_ratio`, `IncidentCreatedResult.is_duplicate`, `IncidentCreatedResult.duplicate_of` | T006, T011, T040, T047 |

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Preparar el entorno de pruebas aislado, el módulo de aceptación H005 y un esqueleto importable para RED sin errores de importación.

- [X] T001 [P] Verificar en `pyproject.toml` que `langgraph`, `langchain-google-genai`, `pydantic`, `pgvector` y `psycopg` ya están declarados; no modificar dependencias. Revisar también los bloqueos de importación en `src/adapters/inbound/ruff.toml`.
- [X] T002 Crear `tests/test_spec_005_triage_agent.py` con docstring, imports y dobles reutilizables para LLM estructurado (`parsed`/`raw`/`parsing_error`), almacén semántico, repositorio, clasificador espía y `psycopg.connect` falso; crear además un esqueleto importable de `src/adapters/outbound/langgraph_triage_agent.py` con `RuleBasedTriageClassifier` y `LangGraphTriageAgent` sin lógica funcional, de modo que las pruebas RED fallen por comportamiento y no por importación.
- [X] T003 [P] Añadir en `tests/conftest.py` una fixture autouse que elimine `GEMINI_API_KEY` y `GOOGLE_API_KEY`, y aísle `DATABASE_URL` en un archivo SQLite temporal por prueba, permitiendo que las fixtures/pruebas lo sobrescriban; además, aplicar monkeypatch autouse a `src.adapters.inbound.cli.create_incident_service` para devolver un `IncidentService` determinista con el repositorio adecuado en regresiones/paridad REST/CLI. Exponer un opt-out/override explícito (fixture o marker) para que pruebas de composición real de fábrica, aceptación BDD o CLI por defecto sin credenciales puedan desactivar o sustituir ese monkeypatch; el aislamiento de credenciales y `DATABASE_URL` se mantiene en toda la suite.

**Checkpoint**: Base de pruebas aislada y esqueleto importable; ninguna prueba puede alcanzar Gemini ni una base compartida por accidente, y el monkeypatch autouse de CLI dispone de opt-out/override para composiciones reales.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Contratos de dominio/aplicación y cableado mínimo compartido por todas las historias.

**CRITICAL**: Ninguna historia puede comenzar hasta completar esta fase.

- [X] T004 Añadir primero en `tests/test_spec_005_triage_agent.py` pruebas de contrato ejecutables para `TriageResult.strategy`/`similar_incident_ids` (`data-model.md` §1.1) y `IncidentCreatedResult.triage_strategy`/`similar_incident_ids` (`data-model.md` §1.4): defaults, inmutabilidad de la tupla, referencias vacías para `heuristic`/`heuristic_fallback`, máximo tres IDs deduplicados, defaults del DTO y preservación de campos existentes. Deben fallar por comportamiento, no por importación. **RED**.
- [X] T005 [P] Añadir en `src/domain/models.py` los campos nuevos `TriageResult.strategy: str = "heuristic"` y `TriageResult.similar_incident_ids: tuple[str, ...] = ()` según `data-model.md` §1.1 `TriageResult.strategy` y `TriageResult.similar_incident_ids`; conservar `frozen=True`, los constructores existentes y los campos existentes `TriageResult.incident_id`, `TriageResult.severity`, `TriageResult.component`, `TriageResult.rationale`, `TriageResult.consistency_ratio`, `TriageResult.recommended_team` y `TriageResult.duplicate_group_key` conforme a `data-model.md` §1.1. Mantener `strategy` como `str`, sin `Literal` y sin validar el vocabulario de integración en el dominio. Validar únicamente las invariantes de referencias aprobadas (A-005-01, A-005-04). **GREEN de T004 para dominio**.
- [X] T006 [P] Añadir al final de `src/application/dtos.py` los campos nuevos `IncidentCreatedResult.triage_strategy: str = "heuristic"` y `IncidentCreatedResult.similar_incident_ids: list[str] = field(default_factory=list)` según `data-model.md` §1.4 `IncidentCreatedResult.triage_strategy` y `IncidentCreatedResult.similar_incident_ids`, preservando `IncidentCreatedResult.incident_id`, `IncidentCreatedResult.title`, `IncidentCreatedResult.component`, `IncidentCreatedResult.severity`, `IncidentCreatedResult.created_at`, `IncidentCreatedResult.status`, `IncidentCreatedResult.resolved_at`, `IncidentCreatedResult.recommended_team`, `IncidentCreatedResult.duplicate_group_key`, `IncidentCreatedResult.rationale`, `IncidentCreatedResult.consistency_ratio`, `IncidentCreatedResult.is_duplicate` y `IncidentCreatedResult.duplicate_of` de `data-model.md` §1.4 y la compatibilidad posicional (A-005-02). **GREEN de T004 para DTO**.
- [X] T007 Añadir en `src/application/ports.py` el `TriageClassifierPort` con `classify(incident_id: str, raw_text: str) -> TriageResult`, marcado `@runtime_checkable`, sin imports de adaptadores ni frameworks, conforme a `data-model.md` §2.1.
- [X] T008 Crear en `src/adapters/outbound/langgraph_triage_agent.py` la clase `RuleBasedTriageClassifier` según `data-model.md` §1.2 `RuleBasedTriageClassifier.strategy`: implementa `TriageClassifierPort`, delega en `classify_incident_report`, reescribe `strategy` al valor configurado y deja `similar_incident_ids=()` conforme a `data-model.md` §1.1 `TriageResult.strategy` y `TriageResult.similar_incident_ids`. Validar en el adaptador que el valor configurado pertenezca a `{"heuristic", "heuristic_fallback"}`; no usar `Literal` ni mover esa validación al dominio (A-005-01).
- [X] T009 Añadir en `tests/test_spec_005_triage_agent.py` pruebas de contrato de `RuleBasedTriageClassifier` (`data-model.md` §1.2): valores válidos `heuristic` y `heuristic_fallback`, rechazo de estrategias no permitidas, referencias siempre vacías y equivalencia con el motor determinista. Son pruebas GREEN del adaptador porque el módulo ya existe; no se usan para simular un RED por importación.
- [X] T010 Modificar `src/application/services.py`: `IncidentService.__init__` acepta `triage_classifier: TriageClassifierPort | None = None` al final; `triage_incident` usa un helper compartido para validar `incident_id`/`raw_text` y delega en el clasificador inyectado o en `classify_incident_report` (estrategia `heuristic` por defecto), conforme a `contracts/ports.md` §2; el default produce `TriageResult.strategy`=`heuristic` según `data-model.md` §1.1 `TriageResult.strategy` (A-005-01).
- [X] T011 Modificar `src/application/services.py` para propagar `triage.strategy` a `IncidentCreatedResult.triage_strategy` y `list(triage.similar_incident_ids)` a `IncidentCreatedResult.similar_incident_ids` según `data-model.md` §1.4 `IncidentCreatedResult.triage_strategy` y `IncidentCreatedResult.similar_incident_ids`, conservando sin cambios `IncidentCreatedResult.incident_id`, `IncidentCreatedResult.title`, `IncidentCreatedResult.component`, `IncidentCreatedResult.severity`, `IncidentCreatedResult.created_at`, `IncidentCreatedResult.status`, `IncidentCreatedResult.resolved_at`, `IncidentCreatedResult.recommended_team`, `IncidentCreatedResult.duplicate_group_key`, `IncidentCreatedResult.rationale`, `IncidentCreatedResult.consistency_ratio`, `IncidentCreatedResult.is_duplicate` y `IncidentCreatedResult.duplicate_of` de `data-model.md` §1.4, SLA, estados, persistencia, índice semántico y detección de duplicados (A-005-02).
- [X] T012 Añadir en `src/adapters/inbound/api/schemas.py` `strategy` y `similar_incident_ids` a `TriageResponse`; añadir `triage_strategy` y `similar_incident_ids` a `IncidentCreatedResponse`, según `data-model.md` §1.1 `TriageResult.strategy` y `TriageResult.similar_incident_ids` y §1.4 `IncidentCreatedResult.triage_strategy` y `IncidentCreatedResult.similar_incident_ids`, preservando `TriageResult.incident_id`, `TriageResult.severity`, `TriageResult.component`, `TriageResult.rationale`, `TriageResult.consistency_ratio`, `TriageResult.recommended_team`, `TriageResult.duplicate_group_key` e `IncidentCreatedResult.incident_id`, `IncidentCreatedResult.title`, `IncidentCreatedResult.component`, `IncidentCreatedResult.severity`, `IncidentCreatedResult.created_at`, `IncidentCreatedResult.status`, `IncidentCreatedResult.resolved_at`, `IncidentCreatedResult.recommended_team`, `IncidentCreatedResult.duplicate_group_key`, `IncidentCreatedResult.rationale`, `IncidentCreatedResult.consistency_ratio`, `IncidentCreatedResult.is_duplicate`, `IncidentCreatedResult.duplicate_of` (A-005-02).
- [X] T013 Añadir en `src/adapters/inbound/api/app.py` el parámetro `service_factory: Callable[[], IncidentService] | None = None` a `create_app`; si se proporciona, todos los endpoints lo usan; si es `None`, se conserva `create_incident_service(repo_factory)`.
- [X] T014 Cambiar en `src/adapters/inbound/cli.py` el comando `triage` para usar `create_incident_service(repository_factory).triage_incident(...)`, manteniendo la firma, el JSON y el código de salida 1 ante `ValidationError`.
- [X] T015 Modificar `tests/conftest.py` para que `client` use `create_app(service_factory=lambda: IncidentService())` y `api_client` use un servicio determinista con el repositorio de `DATABASE_URL`; añadir una fixture compartida de servicio determinista sin clasificador agéntico y mantener el monkeypatch autouse de CLI de T003 para regresiones/paridad. Documentar el mecanismo explícito de opt-out/override para pruebas que deban ejercitar la fábrica real o la composición predeterminada de CLI, sin debilitar el aislamiento de credenciales y `DATABASE_URL`.
- [X] T016 [P] Actualizar `tests/test_spec_001_triage.py`: añadir `"strategy": "heuristic"` y `"similar_incident_ids": []` al JSON exacto y hacer que las pruebas CLI deterministas usen el monkeypatch autouse de T003 (o un override local explícito equivalente) para inyectar un `IncidentService` determinista; no cambiar los demás campos ni expectativas. Conservar la cobertura de regresión de `data-model.md` §6.
- [X] T017 [P] Actualizar `tests/test_spec_003_lifecycle_sla.py` para que las pruebas CLI deterministas usen el monkeypatch autouse de T003 (o un override local explícito equivalente) con un `IncidentService` determinista y `repository_factory`, conservando paridad REST/CLI, SLA, estados, persistencia y duplicados; ajustar solo los campos aditivos de `data-model.md` §1.4 si alguna comparación exacta lo requiere.
- [X] T018 Verificar que `tests/test_week3_mcp_and_dedup_agent.py` siga pasando con el nuevo parámetro de `IncidentService`; conservar expectativas de duplicados y la compatibilidad posicional, sin debilitar pruebas ni depender de la fábrica real en pruebas que deben ser deterministas.

**Checkpoint**: Contratos aditivos y pruebas de contrato listos; regresiones H001/H003/H004 y Semana 3 verdes con el servicio determinista inyectado.

---

## Phase 3: User Story 1 — Comprender el reporte y clasificarlo con contexto (Priority: P1) - MVP

**Goal**: Clasificar un reporte con lenguaje no literal mediante el agente, exponiendo `langgraph_agent`.

**Independent Test**: Enviar un reporte de caída total de cobros sin «502» ni «urgente» y comprobar severidad P0, componente `payments-gateway`, equipo `Backend-Core` y estrategia `langgraph_agent` por triaje directo y registro.

### Tests for User Story 1

- [X] T019 [US1] Añadir en `tests/test_spec_005_triage_agent.py` la aceptación `test_bdd_005_01_contextual_classification` con un LLM falso que devuelva una decisión válida para el reporte paráfrasis; ejercitar triaje directo y registro con `LangGraphTriageAgent` y `semantic_store=None`, y comprobar P0, `payments-gateway`, `Backend-Core` y `strategy`/`triage_strategy == "langgraph_agent"`. El esqueleto importable de T002 garantiza que el fallo inicial sea de comportamiento. **RED**.

### Implementation for User Story 1

- [X] T020 [US1] Implementar en `src/adapters/outbound/langgraph_triage_agent.py` `TriageDecision` y `LangGraphTriageAgent` según `data-model.md` §1.3 y §1.1: `TriageDecision` Pydantic con campos obligatorios `TriageDecision.severity: str`, `TriageDecision.component: str`, `TriageDecision.recommended_team: str`, `TriageDecision.symptom: str`, `TriageDecision.rationale: str`; validar `TriageDecision.severity ∈ SeverityLevel`, `TriageDecision.component ∈ COMPONENT_TEAMS`, `TriageDecision.recommended_team ∈ TeamName`, `TriageDecision.symptom`/`TriageDecision.rationale` no vacíos tras `strip()` y tipos correctos; derivar `duplicate_group_key = f"{component}:{symptom}"`. Implementar `StateGraph`, prompt y `with_structured_output(TriageDecision, include_raw=True)`; procesar `parsed`, `raw` y `parsing_error`; en éxito devolver `TriageResult` con `TriageResult.strategy="langgraph_agent"`, `TriageResult.similar_incident_ids` vacío y `TriageResult.incident_id`, `TriageResult.severity`, `TriageResult.component`, `TriageResult.rationale`, `TriageResult.consistency_ratio`, `TriageResult.recommended_team` y `TriageResult.duplicate_group_key` de `data-model.md` §1.1 preservados; aceptar `semantic_store`, LLM y timeouts inyectables. No añadir verificador semántico ni exigir coincidencia con el clasificador determinista (A-005-01, A-005-03). **GREEN de T019**.

### Tests for Composition Before Factory Implementation

- [X] T021 [US1] Añadir en `tests/test_spec_005_triage_agent.py` pruebas de composición de fábrica antes de implementarla: con credenciales y `repo_factory` personalizado debe construirse `LangGraphTriageAgent` con `semantic_store=None` y conservarse la detección de duplicados; sin `GEMINI_API_KEY` (normal y `repo_factory` personalizado) debe usarse `RuleBasedTriageClassifier(strategy="heuristic_fallback")`; `IncidentService` directo sin clasificador debe producir `heuristic`. Usar la fábrica real y dobles solo para el agente/LLM; no añadir monkeypatches adicionales a `create_incident_service` ni invocar Gemini. Si la prueba invoca CLI, desactivar explícitamente el monkeypatch autouse de T003 para no ocultar errores de composición. **RED**.

### Implementation for Factory Composition

- [X] T022 [US1] Actualizar `src/adapters/outbound/factory.py` para que `create_incident_service` siempre componga un clasificador inicial: sin `GEMINI_API_KEY` usa `RuleBasedTriageClassifier(strategy="heuristic_fallback")`; con clave usa `LangGraphTriageAgent` con `semantic_store=None` y conserva el detector de duplicados y la rama `repo_factory` personalizado con su comportamiento previo de duplicados. No integrar todavía el almacén semántico; esa responsabilidad es de T036. Citar `data-model.md` §1.2 `RuleBasedTriageClassifier.strategy` y §6, y reflejar `TriageResult.strategy` resultante (`heuristic_fallback` sin clave; `langgraph_agent` con agente exitoso) según `data-model.md` §1.1 `TriageResult.strategy` (A-005-01). **GREEN de T021**.
- [X] T023 [US1] Ejecutar `uv run pytest tests/test_spec_005_triage_agent.py tests/test_week3_mcp_and_dedup_agent.py -v` y corregir solo la implementación de US1 si la composición rompe duplicados o la compatibilidad posicional. **REFACTOR/VERIFY US1**.

**Checkpoint**: US1 funciona de forma independiente y el agente exitoso expone `langgraph_agent`; T021 precede a T022 y T019 precede a T020.

---

## Phase 4: User Story 2 — Nunca dejar de responder ante fallos de inteligencia artificial (Priority: P1)

**Goal**: Aplicar respaldo determinista automático ante credenciales ausentes, error, timeout o resultado inválido del proveedor.

**Independent Test**: Provocar ausencia de credenciales, error del proveedor, tiempo agotado y respuesta inválida con dobles; comprobar clasificación completa, `heuristic_fallback` y `similar_incident_ids` vacío sin error de interfaz.

### Tests for User Story 2

- [X] T024 [US2] Añadir en `tests/test_spec_005_triage_agent.py` la aceptación `test_bdd_005_03_fallback_on_provider_failure` parametrizada para ausencia de credenciales vía fábrica real y composición predeterminada de CLI con opt-out/override del monkeypatch autouse, error del proveedor, timeout de generación y salida estructurada inválida: `parsed=None`, `parsing_error`, campos obligatorios faltantes, tipos incorrectos, `severity`/`component`/`recommended_team` fuera de vocabulario y `symptom`/`rationale` vacíos (`data-model.md` §1.3 `TriageDecision.severity`, `TriageDecision.component`, `TriageDecision.recommended_team`, `TriageDecision.symptom` y `TriageDecision.rationale`; A-005-03). Ejercitar triaje y registro; comprobar clasificación completa, campos existentes de §1.1/§1.4 preservados, `heuristic_fallback`, referencias `[]` y ausencia de excepción de interfaz. Las pruebas de fábrica/CLI real no deben quedar ocultas por el monkeypatch autouse de T003. **RED**.
- [X] T025 [US2] Añadir en `tests/test_spec_005_triage_agent.py` la verificación de equivalencia FR-012: para el mismo reporte, el resultado del respaldo conserva `TriageResult.severity`, `TriageResult.component`, `TriageResult.recommended_team`, `TriageResult.duplicate_group_key`, `TriageResult.rationale` y `TriageResult.consistency_ratio` del motor determinista según `data-model.md` §1.1, cambiando solo `strategy` a `heuristic_fallback` y dejando `similar_incident_ids` vacío. No exigir coincidencia semántica con la ruta agéntica. **RED**.

### Implementation for User Story 2

- [X] T026 [US2] Implementar en `src/adapters/outbound/langgraph_triage_agent.py` la ruta `fallback_rule_based` y la captura de excepciones/timeout/resultado inválido del proveedor conforme a `data-model.md` §1.3 `TriageDecision.severity`, `TriageDecision.component`, `TriageDecision.recommended_team`, `TriageDecision.symptom` y `TriageDecision.rationale`: construir el LLM en `reason_triage` con `ChatGoogleGenerativeAI(timeout=TRIAGE_LLM_TIMEOUT_SECONDS, max_retries=1)` (20 s por defecto), procesar `parsed`, `raw` y `parsing_error`, y tratar cualquier campo faltante, tipo incorrecto, valor fuera de vocabulario o cadena vacía como inválido. No propagar el fallo del proveedor ni añadir verificador semántico (A-005-03, A-005-04). **GREEN de T024**.
- [X] T027 [US2] Asegurar en `src/adapters/outbound/langgraph_triage_agent.py` que todo fallback use `RuleBasedTriageClassifier(strategy="heuristic_fallback")` conforme a `data-model.md` §1.2 `RuleBasedTriageClassifier.strategy` y devuelva `TriageResult.similar_incident_ids=()` según `data-model.md` §1.1 `TriageResult.similar_incident_ids` y §1.1 `TriageResult.strategy`, aunque la recuperación hubiera tenido éxito; no convertir fallos de recuperación en fallback (A-005-04, A-005-05). **GREEN de T024/T025**.
- [X] T028 [US2] Ejecutar `uv run pytest tests/test_spec_005_triage_agent.py -v` y corregir la implementación de US2 hasta que ausencia de credenciales, error, timeout e inválido devuelvan respuesta completa con `heuristic_fallback`. **REFACTOR/VERIFY US2**.

**Checkpoint**: US2 funciona de forma independiente; un fallo de IA nunca impide responder.

---

## Phase 5: User Story 3 — Enriquecer la clasificación con incidentes históricos similares (Priority: P2)

**Goal**: Usar hasta tres incidentes históricos abiertos o resueltos como contexto, sin depender de ellos para responder.

**Independent Test**: Preparar históricos con similitud ≥ 0.45, clasificar un reporte y comprobar referencias; repetir con recuperación vacía, fallida, con timeout y con semáforo ocupado.

### Tests for User Story 3

- [X] T029 [US3] Añadir en `tests/test_spec_005_triage_agent.py` la aceptación `test_bdd_005_02_historical_references` con un almacén falso que devuelva incidentes abiertos y resueltos por encima de 0.45, más de tres candidatos y duplicados; comprobar `strategy == "langgraph_agent"` y `similar_incident_ids` como lista de como máximo tres IDs deduplicados según `data-model.md` §1.1 `TriageResult.similar_incident_ids`. **RED**.
- [X] T030 [US3] Añadir en `tests/test_spec_005_triage_agent.py` pruebas de borde y concurrencia conforme a `data-model.md` §3.1: recuperación vacía, fallo de `search_similar`, timeout de recuperación, `semantic_store=None`, semáforo ocupado, resultado tardío descartado, liberación del semáforo en `finally` tras éxito y tras timeout, recuperación posterior exitosa, ausencia de acumulación de hilos y no dejar hilos pendientes entre casos. Usar `threading.Event`/barreras y timeouts mínimos para sincronización controlada; en fallos, `strategy` sigue `langgraph_agent` con referencias `[]`, sin fallback por recuperación (A-005-05). **RED**.
- [X] T031 [US3] Añadir en `tests/test_spec_005_triage_agent.py` la prueba de fallback tras recuperación exitosa: el almacén devuelve referencias, el LLM falla y la respuesta debe ser `heuristic_fallback` con `similar_incident_ids == []` según `data-model.md` §1.1/§4; verificar también que el agente llama a `search_similar(raw_text, limit=3, only_open=False, exclude_incident_id=<id>, min_similarity=0.45)` (A-005-04, A-005-05). **RED**.
- [X] T032 [US3] Añadir en `tests/test_spec_005_triage_agent.py` una prueba de cableado de fábrica con PostgreSQL normal + clave + almacén disponible (monkeypatch/dobles) que confirme que el agente recibe el almacén; y otra con almacén no disponible que confirme `semantic_store=None` y clasificación agéntica sin historial. Usar la fábrica real; el doble del almacén se referencia como atributo del módulo `factory` para permitir monkeypatch. No alterar la detección de duplicados. Si se invoca CLI, desactivar explícitamente el monkeypatch autouse de T003. **RED**.
- [X] T033 [US3] Añadir en `tests/test_spec_005_triage_agent.py` una prueba offline con dobles de `psycopg.connect` (sin PostgreSQL real) que verifique que `PgVectorIncidentSemanticStore.index_incident` y `.search_similar` conectan con `connect_timeout=5`, conservan el DSN y no cambian firmas, esquema ni política de duplicados, conforme a `contracts/ports.md` §5. Inyectar embeddings falsos y una conexión falsa que registre kwargs. **RED**.

### Implementation for User Story 3

- [X] T034 [US3] Implementar en `src/adapters/outbound/langgraph_triage_agent.py` el nodo `retrieve_similar_incidents` conforme a `data-model.md` §3.1 y `contracts/ports.md` §4.1: `BoundedSemaphore(1)` de módulo con adquisición no bloqueante, `threading.Thread(daemon=True)`, `join(TRIAGE_RETRIEVAL_TIMEOUT_SECONDS)` (5 s por defecto), liberación del permiso en `finally` dentro del hilo, descarte de resultados tardíos, ausencia de acumulación de hilos y sin `ThreadPoolExecutor`. Si el semáforo está ocupado, continuar sin historial (`references=[]`); cuando la operación bloqueada termina, una recuperación posterior puede ejecutarse. Capturar cualquier error/timeout como `references=[]` y continuar siempre a `reason_triage`; no afirmar que se cancela el I/O subyacente (A-005-05). **GREEN de T030**.
- [X] T035 [US3] Ordenar por `similarity_score` descendente, deduplicar por `incident_id`, truncar a tres y pasar las referencias al razonamiento; en éxito, rellenar `TriageResult.similar_incident_ids` con los IDs usados según `data-model.md` §1.1 `TriageResult.similar_incident_ids`, descartar resultados de intentos vencidos y no mezclar esta estrategia con `DuplicateDetectionResult.strategy` (A-005-04, A-005-05). **GREEN de T029/T031**.
- [X] T036 [US3] Integrar en `src/adapters/outbound/factory.py` el almacén semántico solo en la rama normal con PostgreSQL y credenciales; si el almacén no existe o falla su inicialización, construir el agente con `semantic_store=None`; conservar la rama personalizada sin almacén, la selección de clasificador de T022 y el detector de duplicados existente. Referenciar `PgVectorIncidentSemanticStore` como atributo del módulo `factory` para permitir el doble de T032. Citar `data-model.md` §6. **GREEN de T032**.
- [X] T037 [US3] Añadir `connect_timeout=5` a las dos llamadas `psycopg.connect(self.dsn, connect_timeout=5)` de `src/adapters/outbound/pgvector_semantic_store.py` (`index_incident` y `search_similar`), conforme a `contracts/ports.md` §5; no cambiar firmas públicas, esquema, embeddings, `IncidentSemanticSearchPort` ni políticas de detección de duplicados. Documentar que solo acota el establecimiento de conexión. **GREEN de T033**.
- [X] T038 [US3] Ejecutar `uv run pytest tests/test_spec_005_triage_agent.py -v` y ajustar la implementación de US3 hasta que referencias, timeout, liberación del semáforo y fallos de recuperación cumplan FR-002, FR-003 y SC-007. **REFACTOR/VERIFY US3**.

**Checkpoint**: US3 funciona de forma independiente; las referencias enriquecen sin ser requisito para responder y el timeout no acumula hilos ni cancela I/O.

---

## Phase 6: User Story 4 — Rechazar entradas inválidas antes de clasificar o almacenar (Priority: P2)

**Goal**: Rechazar `incident_id`/`raw_text` vacíos o solo espacios antes de invocar clasificador o almacenamiento, con paridad REST/CLI/MCP.

**Independent Test**: Enviar identificadores o textos vacíos/solo espacios por cada interfaz y comprobar rechazo sin clasificación ni persistencia.

### Tests for User Story 4

- [X] T039 [US4] Añadir en `tests/test_spec_005_triage_agent.py` la aceptación `test_bdd_005_04_early_validation` parametrizada para triaje y registro, en REST, CLI y MCP, con `incident_id`/`raw_text` vacíos o solo espacios; usar clasificador y repositorio espía y comprobar REST 422, CLI código 1, error controlado MCP y cero invocaciones de clasificación/persistencia. Citar `data-model.md` §5.3. **RED**.
- [X] T040 [US4] Añadir en `tests/test_spec_005_triage_agent.py` regresiones de identificador y DTO: `incident_id=None` sigue generando `INC-<8 hex>`; cadena vacía o solo espacios se rechaza; tipo incorrecto se rechaza; el orden de validación de `create_incident` rechaza antes de abrir el repositorio; `IncidentCreatedResult` conserva sus defaults y constructores previos según `data-model.md` §1.4 campos existentes y §5.1. **RED**.

### Implementation for User Story 4

- [X] T041 [US4] En `src/application/services.py`, extraer un helper interno compartido para validar `incident_id` y `raw_text`, reutilizado por `triage_incident` y `create_incident`, conservando los mensajes existentes que contienen «vacío», conforme a `data-model.md` §5.1/§5.2. **GREEN de T039/T040**.
- [X] T042 [US4] Reordenar `IncidentService.create_incident` para validar `title`, `raw_text`, `status`, `created_at` e `incident_id` antes de abrir el repositorio o invocar clasificadores, según el orden de `data-model.md` §5.1; conservar la generación automática solo para `None`, el rechazo de vacío/espacios y el orden persistencia-clasificación posterior. **GREEN de T040**.
- [X] T043 [US4] Verificar que `src/adapters/inbound/api/app.py`, `src/adapters/inbound/cli.py` y `src/adapters/inbound/mcp_server.py` mantienen el mapeo de `ValidationError` a 422, código 1 y error controlado respectivamente, sin invocar clasificador ni almacenamiento en entradas inválidas. **GREEN de T039**.
- [X] T044 [US4] Ejecutar `uv run pytest tests/test_spec_005_triage_agent.py tests/test_spec_001_triage.py tests/test_spec_003_lifecycle_sla.py -v` y corregir la implementación de US4 sin cambiar contratos de SLA, estados, persistencia ni duplicados. **REFACTOR/VERIFY US4**.

**Checkpoint**: US4 funciona de forma independiente; las entradas inválidas se rechazan de forma homogénea y temprana.

---

## Phase 7: User Story 5 — Mantener paridad entre REST, CLI y MCP (Priority: P2)

**Goal**: Obtener los mismos campos clasificatorios, estrategia y referencias desde las tres interfaces, sin alterar SLA, estados, persistencia ni duplicados.

**Independent Test**: Ejecutar las mismas entradas por triaje y registro en REST, CLI y MCP y comparar campos de clasificación, estrategia y referencias.

### Tests for User Story 5

- [X] T045 [US5] Añadir en `tests/test_spec_005_triage_agent.py` la aceptación `test_bdd_005_05_interface_parity` con el mismo reporte y dobles deterministas; comparar REST, CLI y MCP en triaje y registro para `severity`, `component`, `recommended_team`, `duplicate_group_key`, `strategy`/`triage_strategy` y `similar_incident_ids` según `data-model.md` §1.1/§1.4 (A-005-02). Usar el monkeypatch autouse de CLI de T003 o un override local explícito equivalente, restaurándolo automáticamente; la prueba de paridad puede desactivarlo si necesita ejercitar la composición predeterminada. **RED**.
- [X] T046 [US5] Añadir en `tests/test_spec_005_triage_agent.py` pruebas de serialización: REST/CLI/MCP exponen `similar_incident_ids` como lista JSON de 0 a 3 elementos, `triage_strategy` solo en registro, `strategy` solo en triaje, sin `raw_text`, conservando todos los campos previos de `data-model.md` §1.4 y sin mezclar la estrategia de duplicados (A-005-02). **RED**.
- [X] T047 [US5] Añadir en `tests/test_spec_005_triage_agent.py` una regresión de no interferencia: tras ejecutar triaje y registro con referencias, comprobar que `is_duplicate`/`duplicate_of`, estados, SLA y persistencia se comportan igual que antes, que los campos existentes de `data-model.md` §1.1/§1.4 se preservan y que `tests/test_week3_mcp_and_dedup_agent.py` sigue verde. **RED**.

### Implementation for User Story 5

- [X] T048 [US5] Actualizar en `src/adapters/inbound/mcp_server.py` los docstrings de `triage_incident` y `create_incident` para documentar `TriageResult.strategy` y `TriageResult.similar_incident_ids` (`data-model.md` §1.1) e `IncidentCreatedResult.triage_strategy` y `IncidentCreatedResult.similar_incident_ids` (`data-model.md` §1.4); no cambiar firmas, persistencia ni herramientas no afectadas (A-005-02). **GREEN de T045/T046**.
- [X] T049 [US5] Asegurar en `src/adapters/inbound/cli.py` que `_json_payload` serialice correctamente tuplas/listas y que `triage` y `create` emitan `TriageResult.strategy`, `TriageResult.similar_incident_ids` (`data-model.md` §1.1) e `IncidentCreatedResult.triage_strategy`, `IncidentCreatedResult.similar_incident_ids` (`data-model.md` §1.4); conservar `summary`, `sla` y `health` sin cambios (A-005-02). **GREEN de T045/T046**.
- [X] T050 [US5] Verificar en `src/adapters/inbound/api/schemas.py` y `src/adapters/inbound/api/app.py` que `TriageResult.strategy`, `TriageResult.similar_incident_ids` (`data-model.md` §1.1) e `IncidentCreatedResult.triage_strategy`, `IncidentCreatedResult.similar_incident_ids` (`data-model.md` §1.4) no se pierden por `response_model` y que `create_app(service_factory=...)` se usa en las pruebas de paridad; no alterar endpoints no afectados (A-005-02). **GREEN de T045/T046**.
- [X] T051 [US5] Ejecutar `uv run pytest tests/test_spec_005_triage_agent.py tests/test_spec_001_triage.py tests/test_spec_002_summary.py tests/test_spec_003_lifecycle_sla.py tests/test_spec_004_runtime_health.py tests/test_week3_mcp_and_dedup_agent.py -v` y corregir solo la integración de US5. **REFACTOR/VERIFY US5**.

**Checkpoint**: Las cinco historias funcionan juntas y la paridad REST/CLI/MCP queda demostrada.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Validación final, fronteras arquitectónicas y trazabilidad.

- [X] T052 Ejecutar `uv run ruff check src/` y corregir cualquier violación introducida por los cambios. No ejecutar en paralelo con T053.
- [X] T053 Ejecutar `uv run ruff check .` y corregir cualquier violación introducida en pruebas o raíz. Depende de T052 para evitar correcciones concurrentes sobre los mismos archivos fuente; no marcar `[P]`.
- [X] T054 Ejecutar `uv run pytest -v` con `GEMINI_API_KEY` y `GOOGLE_API_KEY` ausentes y sin Docker; confirmar que toda la suite es offline, que las regresiones H001–H004 y Semana 3 pasan y que las pruebas con opt-out del monkeypatch de CLI cubren la fábrica/composición predeterminada sin ocultar errores de integración.
- [X] T055 [P] Revisar fronteras hexagonales: `src/domain/` no importa aplicación/adaptadores; `src/application/` no importa adaptadores/frameworks; los adaptadores de entrada no importan `langgraph`, `langchain_*`, `pgvector` ni `langgraph_triage_agent`; la composición pasa solo por `factory.py`.
- [X] T056 [P] Revisar trazabilidad FR-001–FR-013, SC-001–SC-007, BDD-005-01–05 y D-01–D-10 contra las tareas; añadir en `tasks.md` solo las correcciones de trazabilidad necesarias, sin tocar los documentos de diseño.
- [X] T057 Validar el flujo offline de `quickstart.md` sin credenciales reales, Internet ni Docker; comprobar fábrica sin clave (`heuristic_fallback`), servicio directo (`heuristic`), agente con dobles (`langgraph_agent`) y fallback con referencias vacías.
- [X] T058 Ejecutar `git status --short` y revisar que no se hayan añadido `.env`, credenciales, artefactos de Gemini/Docker ni cambios ajenos a H005; no crear commits sin autorización explícita.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: sin dependencias.
- **Foundational (Phase 2)**: depende de Setup; bloquea todas las historias.
- **US1 (Phase 3)**: depende de Foundational.
- **US2 (Phase 4)**: depende de US1 por el agente y el mismo archivo de pruebas.
- **US3 (Phase 5)**: depende de US1 y US2 por el agente, la ruta de fallback y el mismo archivo de pruebas.
- **US4 (Phase 6)**: funcionalmente depende de Foundational, pero se ejecuta después de US3 porque T039/T040 comparten `tests/test_spec_005_triage_agent.py`.
- **US5 (Phase 7)**: depende de US1–US4 completadas y del mismo archivo de pruebas.
- **Polish (Phase 8)**: depende de todas las historias deseadas.

### User Story Dependencies

- **US1 (P1)**: sin dependencia de otras historias; entrega el agente exitoso.
- **US2 (P1)**: integra el fallback sobre el agente de US1; debe seguir siendo verificable de forma independiente.
- **US3 (P2)**: integra recuperación semántica sobre el agente de US1/US2; verificable con almacén falso.
- **US4 (P2)**: funcionalmente independiente; se ejecuta secuencialmente tras US3 por el archivo de pruebas compartido.
- **US5 (P2)**: requiere que las cuatro historias anteriores estén funcionales.

### Within Each User Story

- Escribir primero las pruebas y confirmar que fallan por comportamiento (RED), no por importación; el esqueleto de T002 evita import errors accidentales.
- Implementar el mínimo para pasarlas (GREEN).
- Refactorizar y ejecutar la verificación de la historia (REFACTOR/VERIFY).
- Modelos/DTO antes de servicios; servicios antes de adaptadores; adaptadores antes de paridad.
- No avanzar de historia sin ejecutar su prueba independiente y su checkpoint.

### Parallel Opportunities

- T001, T002 y T003 preparan archivos distintos; T001 y T003 pueden ejecutarse en paralelo, y T002 no debe solaparse con T003 en `tests/conftest.py`.
- Tras T004, T005 y T006 tocan archivos distintos y pueden ejecutarse en paralelo.
- T010/T011 comparten `services.py` y son secuenciales.
- T012/T013/T014 tocan adaptadores distintos, pero se ejecutan después de los contratos de servicio.
- T016 y T017 tocan pruebas distintas y pueden ejecutarse en paralelo tras T015.
- Las historias US1–US5 no se paralelizan entre sí porque comparten `tests/test_spec_005_triage_agent.py`.
- T052 y T053 son secuenciales porque ambas ejecutan Ruff y pueden corregir los mismos archivos.
- T055 y T056 son revisiones de solo lectura/escritura de `tasks.md` sin archivos fuente compartidos; pueden ejecutarse en paralelo tras T053.

---

## Parallel Example: Foundational Contracts

```text
Task: "T005 Añadir strategy/similar_incident_ids a TriageResult"
Task: "T006 Añadir triage_strategy/similar_incident_ids a IncidentCreatedResult"
```

---

## Implementation Strategy

### MVP First (US1 + US2, ambas P1)

1. Completar Setup y Foundational.
2. Implementar US1 (comprensión contextual) y US2 (respaldo automático).
3. **STOP and VALIDATE**: ejecutar sus pruebas independientes y las regresiones.
4. US1+US2 constituyen el MVP P1 porque el valor central no puede depender de que Gemini esté disponible.

### Incremental Delivery

1. Setup + Foundational → contratos aditivos y regresiones verdes.
2. US1 → clasificación contextual con `langgraph_agent`.
3. US2 → resiliencia con `heuristic_fallback`.
4. US3 → referencias históricas, timeout de recuperación y `connect_timeout`.
5. US4 → validación temprana homogénea.
6. US5 → paridad REST/CLI/MCP.
7. Polish → lint, suite completa, fronteras y trazabilidad.

### Sequential Team Strategy

1. Un equipo completa Setup + Foundational.
2. Tras Foundational, un solo desarrollador ejecuta US1 → US2 → US3 → US4 → US5 en orden, porque todas escriben en `tests/test_spec_005_triage_agent.py`.
3. No se paralizan historias ni correcciones de Ruff sobre los mismos archivos.
4. T055/T056 pueden revisarse en paralelo solo después de T053; Polish se ejecuta cuando todas las historias están verdes.

---

## Traceability

| Requisito | Tareas principales |
|-----------|--------------------|
| FR-001, BDD-005-01 | T019–T023 |
| FR-002, FR-003, BDD-005-02 | T029–T038 |
| FR-004, FR-005, BDD-005-03 | T024–T028 |
| FR-006, FR-007 | T005, T006, T011, T035, T045–T050 |
| FR-008 | T016–T018, T047, T051, T054 |
| FR-009, BDD-005-04 | T039–T044 |
| FR-010, BDD-005-05 | T045–T051 |
| FR-011 | T018, T021, T047, T051, T054 |
| FR-012 | T025, T027 |
| FR-013, SC-006 | T001–T004, T024–T025, T054, T057 |
| SC-001 | T019, T024, T029, T039, T045 |
| SC-002 | T005, T006, T011, T045, T046 |
| SC-003 | T024–T028 |
| SC-004 | T039–T044 |
| SC-005 | T045–T051 |
| SC-007 | T029–T038 |

### Design Decision Coverage

| Decisión | Tareas principales |
|----------|--------------------|
| D-01 | T004, T005, T020, T035 |
| D-02 | T007, T010, T011 |
| D-03 | T002, T008, T020, T026, T027, T034, T035 |
| D-04 | T020, T024, T026 |
| D-05 | T005, T008, T010, T022, T027, T045 |
| D-06 | T020, T025, T029, T031, T035, T046 |
| D-07 | T030, T033, T034, T037 |
| D-08 | T021, T022, T032, T036 |
| D-09 | T012–T014, T016, T017, T045–T050 |
| D-10 | T003, T015–T017, T024, T045, T054 |

### Ambiguity Resolution Coverage

| Decisión | Resolución (spec.md Clarifications) | Tareas principales |
|----------|-------------------------------------|--------------------|
| A-005-01 | Estrategia ante ausencia de credenciales: `heuristic` por defecto y uso directo; `heuristic_fallback` solo tras fallo de la ruta agéntica configurada; `langgraph_agent` solo en clasificación agéntica exitosa | T005, T008, T010, T020, T022 |
| A-005-02 | `similar_incident_ids` expuesto en triaje y registro como lista de 0–3 IDs | T006, T011, T012, T045, T046, T048–T050 |
| A-005-03 | Resultado agéntico inválido = incumplimiento del contrato de clasificación; la incoherencia formal con el reporte no invalida | T020, T024, T026 |
| A-005-04 | `similar_incident_ids` vacío en todo `heuristic_fallback`, aunque la recuperación previa haya tenido éxito | T005, T026, T027, T031 |
| A-005-05 | Timeout/fallo de recuperación semántica se trata como fallo de recuperación: continúa el agente con referencias vacías y no activa `heuristic_fallback` | T030, T031, T034, T035 |

---

## Notes

- F-01: las tareas que tocan campos restringidos citan `data-model.md` y `Entity.field`; la tabla **Canonical Field References** distingue campos nuevos, existentes preservados y campos internos de `TriageDecision`.
- F-02: T037 añade solo `connect_timeout=5`; T033 lo verifica offline con dobles de `psycopg`; no se cambian firmas, esquema ni duplicados.
- F-03: T034 exige `finally`, descarte tardío, no acumulación y recuperación posterior; no se afirma cancelación del I/O subyacente.
- F-04: `TriageResult.strategy` sigue siendo `str` con default `heuristic`; el vocabulario se valida en T008/T020/T022, no en el dominio y sin `Literal`.
- F-05: T020/T024/T026 detallan validación de `TriageDecision` y el tratamiento de `parsed`/`raw`/`parsing_error`; no se añade verificador semántico ni comparación con el determinista.
- F-06/F-07: las historias que comparten `tests/test_spec_005_triage_agent.py` son secuenciales; T052/T053 son Ruff secuenciales.
- F-08: T004, T019, T021, T024, T025, T029–T033, T039, T040 y T045–T047 son RED antes de su implementación; T020, T022, T026, T027, T034–T037, T041–T043 y T048–T050 son GREEN; los checkpoints REFACTOR/VERIFY cierran cada historia.
- F-09: T022 compone el clasificador inicial sin almacén; T036 integra el almacén semántico posteriormente.
- F-10: T003 mantiene autouse el aislamiento de credenciales, `DATABASE_URL` y el monkeypatch de CLI para regresiones/paridad deterministas, con opt-out/override explícito para T021, T024, T032, BDD y CLI real; ninguna prueba de fábrica o composición predeterminada debe quedar oculta por ese monkeypatch.
- `[P]` solo aplica a archivos distintos y sin dependencia pendiente; no paralelizar tareas del mismo archivo.
- No marcar ninguna tarea como completada sin ejecutar su verificación.
- No introducir llamadas reales a Gemini, Internet, Docker ni credenciales en pruebas.
- No modificar los documentos de diseño aprobados; si aparece una contradicción material, detenerse y reportarla antes de continuar.
- No crear commits ni ramas sin autorización explícita.
