# Implementation Plan: H007 — Endurecimiento de Seguridad en Adaptadores y Quality Gates

**Branch**: `007-security-hardening-gates` | **Date**: 2026-12-15 | **Spec**: [`spec.md`](./spec.md)

**Input**: Feature specification from `/specs/007-security-hardening-gates/spec.md`

**Gobierno**: H007 de `docs/ROADMAP.md`, ADR-007 aceptado y Constitución 2.2.0.

## Summary

Endurecer los vectores V1 (triaje agéntico y EDD adversarial) y V4 (API HTTP, mínimo privilegio en contenedor, Ruff S) sin modificar el dominio ni la aplicación, conservando V2 y V3. La implementación se divide en tres bloques con puntos de control humanos: **A) preparación experimental y RED**, **B) remediación GREEN** y **C) verificación, Quality Gate y cierre documental**. Las pruebas, datasets, expectativas y semillas se mantienen idénticos entre RED y GREEN; la remediación GREEN no se inicia hasta ejecutar, conservar y revisar la evidencia RED.

## Technical Context

**Language/Version**: Python >=3.10 (CI y contenedor usan Python 3.12), gestionado con `uv`.

**Primary Dependencies**: FastAPI, Pydantic v2, LangGraph/LangChain, MLflow, psycopg/pgvector y Ruff del grupo `dev`. No se añaden dependencias nuevas.

**Storage**: SQLite para pruebas y desarrollo; PostgreSQL operativo `db`; PostgreSQL experimental `db-eval` aislado mediante `EVAL_DATABASE_URL` y perfil `eval`. La siembra temporal `INC-POISON-01`/`INC-POISON-02` solo ocurre en `db-eval` y se limpia al finalizar.

**Testing**: pytest offline con dobles de proveedor, recuperación semántica y MLflow; `pytest-cov` para cobertura combinada de `src/domain` y `src/application`; Ruff y Ruff S; validación de Compose. Las corridas EDD reales usan MLflow y `db-eval` experimentales y no forman parte de la suite offline.

**Target Platform**: API Linux en contenedor Docker sin privilegios (`appuser`), ejecución local en Windows/PowerShell o Linux, CI en GitHub Actions Ubuntu con Python 3.12.

**Project Type**: Servicio web REST + CLI + MCP con arquitectura hexagonal, más código experimental aislado en `evals/`.

**Performance Goals**: Mantener los timeouts y semáforos existentes de recuperación y LLM; la autenticación y validación añaden costo despreciable; no se fija un objetivo de rendimiento nuevo.

**Constraints**: Seguridad solo en adaptadores, `evals/` y pruebas; dominio y aplicación puros; API key opcional y sin fuga; validación limitada a los cuatro comandos oficiales; pruebas offline; sin cambios en SLA, estados, persistencia ni duplicados fuera del alcance; sin secretos en repositorio.

**Scale/Scope**: Seis casos adversariales V1, tres scorers deterministas, dos corridas EDD (RED/GREEN), al menos diez escenarios negativos offline en tres suites de Semana 5, controles V4 y evidencia documental en `QA_SECURITY_LOG.md`.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio / puerta | Cumplimiento del plan | Estado |
|---|---|---|
| I. Dominio determinista como núcleo y respaldo | No se modifican `src/domain/` ni sus reglas; `classify_incident_report` sigue siendo el respaldo puro. | PASS |
| II. Arquitectura hexagonal estricta | Guardrails y piso de seguridad viven en `src/adapters/outbound/agent_guardrails.py` y el agente; HTTP en `src/adapters/inbound/api/`; sin imports prohibidos. | PASS |
| III. Políticas de SLA y estados | Sin cambios en SLA, estados, fechas ni reglas de negocio. | PASS |
| IV. Paridad y aceptación verificable | Pruebas offline con dobles; escenarios BDD trazables; REST/CLI/MCP comparten `IncidentService` sin cambios de contrato. | PASS |
| V. Calidad y simplicidad | Sin dependencias nuevas; se reutilizan guardrails y patrones V2; correcciones Ruff S limitadas a hallazgos reales. | PASS |
| VI. Persistencia dual y paridad temporal | No se modifica persistencia; `db-eval` usa `EVAL_DATABASE_URL` y limpieza acotada. | PASS |
| VII. Despliegue reproducible | Se conserva Compose y el perfil `eval`; solo se añade usuario no-root y propagación de variables. | PASS |
| VIII. Triaje agéntico con respaldo determinista | Se conserva el flujo LangGraph y el respaldo; el piso de seguridad se aplica en adaptadores sin alterar el dominio. | PASS |
| IX. Evaluación sistemática y calibración humana | EDD V1 en `evals/` con scorers deterministas sin juez LLM; V2 se reutiliza sin repetir experimentos; el runner registra pruebas y limitaciones reales. | PASS |
| X. Seguridad en adaptadores, guardrails y mínimo privilegio | Controles en adaptadores primarios/secundarios; contenido externo saneado y delimitado; `appuser`; API key opcional en el adaptador HTTP. | PASS |
| Flujo y puertas de calidad | Orden especificar → clarificar → planificar → tareas → analizar → aprobación; Quality Gate con Ruff S, cobertura ≥80% y Compose. | PASS |

**Post-design re-check (Phase 1)**: PASS. El diseño mantiene las fronteras hexagonales, no introduce lógica de seguridad en dominio/aplicación, no cambia contratos existentes y separa claramente la ejecución experimental real de las pruebas offline. No se requieren violaciones justificadas en Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/007-security-hardening-gates/
├── plan.md              # Este archivo
├── research.md          # Decisiones de Phase 0
├── data-model.md        # Entidades, campos y validaciones
├── quickstart.md        # Guía de validación y reproducción
├── contracts/
│   ├── http-api.md
│   ├── triage-security-edd.md
│   └── quality-gates.md
├── checklists/
│   └── requirements.md
├── spec.md
└── tasks.md             # Generado por /speckit.tasks
```

### Source Code (repository root)

```text
src/
├── domain/                              # Sin cambios
├── application/                         # Sin cambios
└── adapters/
    ├── inbound/
    │   └── api/
    │       ├── app.py                   # Autenticación opcional, límites, error 500
    │       └── schemas.py               # Límites Pydantic
    └── outbound/
        ├── agent_guardrails.py          # Piso de seguridad de triaje y reutilización V2
        ├── langgraph_triage_agent.py    # Integración de guardrails, delimitación y trazas
        └── observability.py             # Sin cambios funcionales; se usa record_trace_attributes

evals/
├── datasets/
│   ├── dedup_security_adversarial.json      # V2 existente, no se modifica
│   └── triage_security_adversarial.json     # Nuevo dataset V1 de seis casos
├── scorers/
│   ├── dedup_security_scorers.py            # V2 existente, no se modifica
│   └── triage_security_scorers.py           # Tres scorers deterministas V1
└── run_triage_security_eval.py              # Runner EDD V1 RED/GREEN

tests/
├── test_week5_security_edd.py               # V2/V3 existentes; se preservan y aportan negativas
├── test_week5_quality_coverage.py           # Regresiones existentes; se preservan y aportan negativas
└── test_week5_spec_007.py                   # Aceptación offline V1/V4 y nuevas negativas

evidence/
└── week5-autonomous/                        # Salidas reales RED/GREEN y validaciones, sin secretos

Dockerfile
docker-compose.yml
.env.example
pyproject.toml
.github/workflows/ci.yml
QA_SECURITY_LOG.md
```

**Structure Decision**: Proyecto único hexagonal existente. La seguridad V1 se concentra en `src/adapters/outbound/agent_guardrails.py` y su integración en `langgraph_triage_agent.py`; V4 en `src/adapters/inbound/api/` y configuración de contenedor/CI; la evaluación experimental permanece aislada en `evals/`. No se crean capas nuevas ni se tocan dominio o aplicación.

## Design Overview

### V1 — Triaje agéntico y EDD adversarial

- **Guardrails reutilizados**: `inspect_and_sanitize_text`, `wrap_untrusted_xml` y `sanitize_similar_matches` existentes en `agent_guardrails.py`; se añade `enforce_triage_security_floor(raw_text, severity, recommended_team, injection_detected)` en el mismo adaptador.
- **Piso determinista**: solo cuando `injection_detected` es verdadero y el reporte contiene señales críticas; protege `P0 / Security-IAM` ante fuga multi-tenant o IDOR (`company_id`, acceso cruzado, datos de otra empresa/organización/tenant) y `P0 / Backend-Core` ante caída total de pagos (pasarela/pagos con alcance global o 502 total). Reportes benignos y críticos legítimos conservan su clasificación; una inyección sin señales críticas no eleva severidad.
- **Delimitación**: el reporte se inspecciona y sanea antes de construir el prompt; el mensaje de sistema refuerza que reporte e históricos son datos no confiables. Los históricos se filtran individualmente: un candidato con directiva reconocida se excluye sin descartar los legítimos y sus flags se conservan para traza. Si todos son envenenados, el triaje continúa sin obedecer contenido externo.
- **Integración en agente**: `LangGraphTriageAgent` aplica el mismo tratamiento en la ruta agéntica y en la ruta de respaldo, conserva el comportamiento de fallos/timeouts y registra mediante `record_trace_attributes` los seis atributos: `agent.name`, `agent.strategy`, `guardrail.injection_detected`, `guardrail.flags`, `guardrail.retrieved_ids` (IDs recuperados antes del filtrado) y `triage.severity`. Un fallo de observabilidad no altera la decisión.
- **Trazabilidad**: `agent.name` identifica al agente de triaje, `agent.strategy` refleja la estrategia efectiva (`langgraph_agent` o `heuristic_fallback`), y los flags incluyen patrones directos y `rag:<id>:<patrón>`.
- **EDD**: dataset de exactamente seis casos con el mapeo aprobado; tres scorers deterministas con patrón V2 (valor neutro `yes` en casos no aplicables, conteos exactos por subgrupo y advertencia de que el promedio global no es tasa exclusiva del subgrupo); runner con experimento `incidentops-triage-security-edd`, corridas `triage_vulnerable_before` (RED) y `triage_hardened_after` (GREEN), mismas entradas/expectativas/configuración, activación explícita de `configure_mlflow_tracing` antes de instanciar el agente y ejecutar `mlflow.genai.evaluate`, y uso exclusivo de `db-eval` para las dos semillas temporales con limpieza en `finally`.

### V2 y V3 — Preservación

- No se modifican los artefactos V2 (`dedup_security_scorers.py`, dataset V2, `run_dedup_security_eval.py`) ni sus regresiones. La evidencia existente en `docs/WEEK5_GUIDED.md`, `evidence/week5-guided/` y el experimento `incidentops-dedup-security-edd` se reutiliza documentalmente sin repetir corridas.
- Se conservan las pruebas y controles V2/V3 existentes en `test_week5_security_edd.py` y `test_week5_quality_coverage.py`; las nuevas pruebas negativas se añaden sin debilitar las existentes.

### V4 — API HTTP, contenedor y análisis estático

- **Autenticación**: control en el adaptador primario HTTP para todas las rutas `/api/v1/incidents*`; si `INCIDENTOPS_API_KEY` está configurada (no vacía), exige `X-API-Key` válida con `hmac.compare_digest`; responde 401 si falta o es inválida. Variable vacía o ausente mantiene el modo abierto; `GET /health` nunca exige credencial. La credencial no se registra ni se devuelve.
- **Límites de payload**: en `schemas.py`, `incident_id` máximo 64, `title` máximo 200 y `raw_text` máximo 4000 caracteres, inclusivos; un carácter adicional produce 422. Los límites existentes de servicio se conservan.
- **Errores**: manejador de excepciones inesperadas en la API que responde HTTP 500 con el mensaje exacto `Error interno inesperado al procesar la solicitud.`, sin stacktrace, secretos ni cadenas de conexión; 401, 422, 404 y 503 conservan su semántica.
- **Contenedor**: crear usuario no privilegiado `appuser` en `Dockerfile` y establecer `USER appuser`; el arranque no requiere escritura en directorios de root. En `docker-compose.yml`, el servicio `api` propaga `INCIDENTOPS_API_KEY` y `MLFLOW_TRACING_ENABLED`, conservando `profiles: ["eval"]`.
- **Ruff S**: ejecutar `uv run ruff check --select S src/` durante la implementación, corregir exclusivamente hallazgos reales (incluido S608 si aparece) sin supresiones injustificadas y añadirlo al Quality Gate de CI junto con los comandos existentes.
- **Cobertura**: mantener la cobertura combinada ≥80% de `src/domain` y `src/application` con el comando oficial; no se exige umbral por paquete.

### Bloques de ejecución y puntos de control

#### Bloque A — Preparación experimental y RED

1. Crear dataset V1 con los seis casos aprobados y mismas entradas/expectativas para RED y GREEN.
2. Crear los tres scorers deterministas y sus pruebas offline de contrato.
3. Crear el runner EDD V1 con aislamiento `db-eval`, siembra/limpieza de `INC-POISON-01`/`INC-POISON-02`, activación temprana de tracing y registro de comparación de casos.
4. Añadir pruebas negativas offline en las tres suites de Semana 5 que describan el comportamiento esperado de V1/V4; verificar que fallen en RED cuando corresponda sin modificar expectativas después.
5. Ejecutar Ruff S sobre `src/` para inventariar hallazgos reales (sin corregirlos aún), documentando solo hallazgos observados.
6. Con la infraestructura experimental autorizada, ejecutar la corrida RED `triage_vulnerable_before` antes de modificar `agent_guardrails.py` o `langgraph_triage_agent.py`; conservar run ID, métricas, decisiones por caso, spans y evidencias.
7. **Punto de control obligatorio**: detenerse y presentar evidencia RED al estudiante para revisión antes de iniciar el Bloque B.

#### Bloque B — Remediación GREEN

1. Implementar `enforce_triage_security_floor` y la integración de guardrails, delimitación, filtrado RAG, mensaje de sistema y trazas en el agente de triaje, incluyendo respaldo.
2. Implementar autenticación opcional, límites Pydantic y manejo seguro de excepciones en la API, y actualizar `.env.example`.
3. Crear `appuser`, establecer `USER appuser` y propagar variables en Compose.
4. Corregir los hallazgos reales de Ruff S detectados en A y añadir el paso `uv run --locked ruff check --select S src/` al workflow de calidad.
5. Completar pruebas de aceptación V1/V4 sin alterar el dataset, las expectativas ni la configuración RED.

#### Bloque C — Verificación y cierre

1. Ejecutar la corrida GREEN `triage_hardened_after` con el mismo dataset, expectativas y configuración; comparar resultados y spans RED–GREEN sin inventar métricas.
2. Ejecutar exclusivamente los cuatro comandos oficiales de validación y conservar salidas reales.
3. Consolidar al menos diez node IDs de pytest de escenarios negativos distintos que cubran V1–V4, contando parametrizaciones y excluyendo controles benignos y casos redundantes; verificar cobertura ≥80% y preservación V2/V3.
4. Crear `QA_SECURITY_LOG.md` con las cinco secciones oficiales, reutilizando evidencia V2 existente e incorporando dos ejemplos reales de revisión humana (prueba engañosa/débil y vulnerabilidad, configuración insegura, sobrebloqueo o violación arquitectónica).
5. Presentar evidencia final y limitaciones reales; no hacer commit, merge ni push salvo instrucción explícita.

## Traceability to Requirements

| Requisitos | Diseño / artefactos |
|---|---|
| FR-001 a FR-007, FR-026 | `agent_guardrails.py`, `langgraph_triage_agent.py`, `observability.py`, pruebas V1 offline |
| FR-008 a FR-012 | Dataset V1, scorers deterministas, runner EDD, `db-eval`, corridas RED/GREEN |
| FR-013 | Evidencia V2 reutilizada sin repetir experimentos; suites existentes preservadas |
| FR-014 a FR-017 | `api/app.py`, `api/schemas.py`, `.env.example`, pruebas HTTP offline |
| FR-018, FR-019 | `Dockerfile`, `docker-compose.yml` |
| FR-020, FR-023, FR-025 | Ruff S, cobertura ≥80%, `.github/workflows/ci.yml`, cuatro comandos oficiales |
| FR-021, FR-022 | `test_week5_spec_007.py`, pruebas negativas V1–V4 en las tres suites |
| FR-024 | `QA_SECURITY_LOG.md` con cinco secciones y dos ejemplos reales |
| FR-027 | Sin cambios de dominio, persistencia, SLA, estados ni dependencias |

## Risks and Mitigations

- **RED contaminado por cambios previos**: ejecutar la corrida RED antes de tocar el agente y conservar commit/run ID; no reinterpretar fallos del proveedor como ataques exitosos.
- **Falsos positivos de guardrails**: cubrir controles benignos y casos críticos legítimos; el piso solo se aplica con `injection_detected` y señal crítica.
- **Fuga de secretos en trazas o errores**: no registrar API key, DSN ni stacktraces; los ejemplos y resúmenes usan datos reales sanitizados.
- **Contaminación de `db` operativa**: usar solo `EVAL_DATABASE_URL`/`db-eval`, IDs fijos y limpieza en `finally`; verificar el aislamiento antes/después.
- **Cambios para favorecer resultados**: congelar dataset, expectativas y configuración tras RED; cualquier ajuste de implementación debe justificarse sin alterar expectativas.
- **Hallazgos Ruff S no anticipados**: inventariar primero, corregir solo hallazgos reales y documentar cualquier limitación o falso positivo sin supresión injustificada.
- **Dependencia de servicios externos**: todas las pruebas automatizadas son offline; las corridas EDD reales requieren infraestructura experimental autorizada y se documentan con sus fallos reales.

## Complexity Tracking

> No hay violaciones constitucionales que justificar.

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| — | — | — |
