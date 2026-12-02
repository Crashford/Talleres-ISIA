# Implementation Plan: H005 — Triaje agéntico con respaldo determinista

**Branch**: `005-langgraph-triage-agent` | **Date**: 2026-12-01
**Spec**: `specs/005-langgraph-triage-agent/spec.md`
**ADR**: `docs/adr/005-agente-triaje-langgraph-con-fallback.md`
**Constitución**: `.specify/memory/constitution.md` v2.0.0

**Input**: Feature specification from `specs/005-langgraph-triage-agent/spec.md`
(FR-001..FR-013, SC-001..SC-007, BDD-005-01..05, A-005-01..05).

---

## Summary

Incorporar comprensión contextual al triaje directo y al registro completo sin
romper la frontera hexagonal: un `TriageClassifierPort` en la aplicación, dos
implementaciones en adaptadores de salida (`RuleBasedTriageClassifier` y
`LangGraphTriageAgent` con recuperación semántica + Gemini detrás de
`IncidentSemanticSearchPort`) y respaldo determinista automático. El resultado
expone `strategy`/`triage_strategy` y `similar_incident_ids` (0–3) en REST, CLI y
MCP. La ruta agéntica falla de forma controlada a `heuristic_fallback`; la
recuperación vacía, fallida o con timeout no impide clasificar si el proveedor
sigue disponible. El dominio permanece puro y conserva
`classify_incident_report` como respaldo.

**Enfoque técnico**: se extiende `TriageResult` con valores por defecto; se
añade `TriageClassifierPort`; `IncidentService` inyecta el clasificador. La
fábrica (cualquier variante) compone el agente cuando hay credenciales y, sin
ellas, un `RuleBasedTriageClassifier` en modo `heuristic_fallback`; si el almacén
semántico falta o falla, el agente continúa sin historial. Las pruebas son
offline con dobles inyectados y sin invocar Gemini. Ver `research.md` para
decisiones y alternativas.

---

## Technical Context

**Language/Version**: Python >=3.10 (uv).

**Primary Dependencies**: FastAPI, Pydantic v2, Typer, `mcp[cli]>=2,<3`,
`langgraph>=1,<2`, `langchain-google-genai>=3,<5`, `pgvector>=0.4,<1`,
`psycopg[binary]>=3.3.9`, `numpy>=1.26`. Sin dependencias nuevas.

**Storage**: SQLite (`sqlite3`) para desarrollo/pruebas; PostgreSQL con pgvector
(imagen `pgvector/pgvector:pg16`) para recuperación semántica. `DATABASE_URL`
selecciona; sin definir, `sqlite:///:memory:`. No hay migraciones: los campos
nuevos son de contrato, no columnas.

**Testing**: pytest con dobles offline del modelo generativo y de la recuperación
semántica; `httpx`/`TestClient` para REST, `CliRunner` para CLI, `build_tools`
para MCP. Sin Gemini, Internet ni Docker.

**Target Platform**: servicio backend Python (Linux/contenedor; desarrollo
Windows).

**Project Type**: aplicación web/CLI single-project con arquitectura hexagonal.

**Performance Goals**: sin objetivo numérico nuevo. Se acota la generación con
`timeout` configurable (por defecto 20 s) y `max_retries=1`, y la recuperación con
espera acotada (por defecto 5 s) en un hilo daemon con semáforo de 1. Estos
límites no garantizan la latencia total del registro, que incluye persistencia,
deduplicación e indexación. La retrocompatibilidad y la resiliencia son los
criterios dominantes.

**Constraints**:
- Dominio/app sin LangGraph, LangChain, Pydantic, psycopg, pgvector, HTTP, CLI.
- `heuristic_fallback` es la estrategia de la fábrica sin credenciales (cualquier
  variante) y de todo fallo de la ruta agéntica; `heuristic` queda para el
  servicio determinista directo y el uso explícito del clasificador en modo
  directo.
- `similar_incident_ids=[]` en todo fallback; máx. 3 IDs.
- Recuperación fallida/timeout ⇒ continuar agéntico, no fallback.
- `consistency_ratio=1.0` como valor de contrato, no métrica calibrada.
- Recuperación acotada con hilo daemon + semáforo de 1; sin `ThreadPoolExecutor`
  (hilos no daemon y `_python_exit` podrían bloquear el CLI). No se garantiza
  cancelar el I/O iniciado.
- Timeouts diferenciados: conexión PostgreSQL (`connect_timeout`), recuperación
  (5 s) y generación (20 s, `max_retries=1`); no son garantía de latencia total
  del registro.
- Pruebas 100 % offline: no invocan Gemini aunque `GEMINI_API_KEY` esté presente.

**Scale/Scope**: triaje directo y registro de incidentes; 2 adaptadores de salida
nuevos/afectados, 1 puerto nuevo, 3 adaptadores de entrada tocados, 1 archivo de
pruebas nuevo y 1 existente actualizado. Sin cambios en SLA, estados,
persistencia ni duplicados.

---

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Pre-diseño (antes de Fase 0)

| Principio | Verificación | Veredicto |
|-----------|--------------|-----------|
| I. Dominio determinista y respaldo | `classify_incident_report` permanece puro; `TriageResult` solo gana campos con defecto; el dominio no importa IA. | PASS |
| II. Hexagonal estricta (ADR-003/004/005) | Se introduce `TriageClassifierPort`; IA solo en adaptadores de salida; entrada usa fábrica. | PASS |
| III. SLA y estados | No se tocan reglas ni estados. | PASS |
| IV. Paridad y aceptación verificable | Mismo `IncidentService` para REST/CLI/MCP; BDD y pruebas offline. | PASS |
| V. Calidad y simplicidad | Python/uv, sin ORM, sin dependencias nuevas, Ruff/pytest. | PASS |
| VI. Persistencia dual | Sin cambios de esquema; `DATABASE_URL` sigue seleccionando. | PASS |
| VII. Despliegue reproducible | Sin cambios en Compose; pgvector ya disponible. | PASS |
| VIII. Triaje agéntico con respaldo | Fallback ante creds/error/timeout/inválido; recuperación fallida no bloquea; validación de `TriageResult`. | PASS |

**Resultado**: sin violaciones; no se requiere Complexity Tracking.

### Post-diseño (después de Fase 1)

| Principio | Verificación en artefactos | Veredicto |
|-----------|----------------------------|-----------|
| I | `data-model.md` §1.1 mantiene tipo frozen y defectos; §2.2 no altera dominio. | PASS |
| II | `contracts/ports.md` §7 documenta fronteras; `LangGraphTriageAgent` vive en outbound. | PASS |
| III | `data-model.md` §1.4 y §2.3: `Incident`, SLA y estados intactos. | PASS |
| IV | `contracts/rest.md`, `cli.md`, `mcp.md` y `quickstart.md` definen paridad y pruebas offline. | PASS |
| V | `research.md` §Dependencias y `quickstart.md` §0: sin paquetes nuevos. | PASS |
| VI | Sin migraciones; `contracts/ports.md` §5 solo añade `connect_timeout`. | PASS |
| VII | `quickstart.md` §4 mantiene Compose/pgvector sin cambios. | PASS |
| VIII | `research.md` §D-03/04/05/07/08 y `contracts/ports.md` implementan fallback (incluida la fábrica sin credenciales → `heuristic_fallback`), validación y timeouts acotados. | PASS |

**Resultado**: el diseño cumple la Constitución v2.0.0; sin desviaciones ni
excepciones que registrar. Tras las correcciones de la revisión humana
(composición sin credenciales, timeouts/recursos, validación temprana y
aislamiento de pruebas) se reevaluó el gate: sigue PASS. No se declara
cumplimiento de pruebas funcionales porque la implementación aún no se ha
ejecutado.

---

## Project Structure

### Documentation (this feature)

```text
specs/005-langgraph-triage-agent/
├── plan.md              # Este archivo (/speckit.plan)
├── research.md          # Fase 0 (/speckit.plan)
├── data-model.md        # Fase 1 (/speckit.plan)
├── quickstart.md        # Fase 1 (/speckit.plan)
├── contracts/           # Fase 1 (/speckit.plan)
│   ├── rest.md
│   ├── cli.md
│   ├── mcp.md
│   └── ports.md
├── checklists/
│   └── requirements.md  # Existe (16/16)
├── spec.md              # Especificación cerrada
└── tasks.md             # Fase 2 (/speckit.tasks — NO creado aquí)
```

### Source Code (repository root)

```text
src/
├── domain/
│   ├── models.py                 # TriageResult + strategy + similar_incident_ids
│   └── triage_rules.py           # Sin cambios (respaldo puro)
├── application/
│   ├── ports.py                  # + TriageClassifierPort
│   ├── services.py               # IncidentService + triage_classifier
│   └── dtos.py                   # IncidentCreatedResult + 2 campos
└── adapters/
    ├── inbound/
    │   ├── api/
    │   │   ├── schemas.py        # + campos en Triage/IncidentCreated
    │   │   └── app.py            # + service_factory
    │   ├── cli.py                # triage usa la fábrica
    │   ├── mcp_server.py         # docstrings + contrato
    │   └── ruff.toml             # ya prohíbe importar el agente
    └── outbound/
        ├── factory.py            # compone el clasificador
        ├── langgraph_triage_agent.py   # NUEVO: agente + reglas
        ├── langgraph_duplicate_detector.py  # precedente, sin cambios
        └── pgvector_semantic_store.py       # + connect_timeout

tests/
├── test_spec_001_triage.py       # expectativa JSON ampliada
├── test_spec_005_triage_agent.py # NUEVO: BDD-005-01..05 + edge cases
└── conftest.py                   # fixtures + autouse de aislamiento
```

**Structure Decision**: se conserva el proyecto único existente y su layout
hexagonal. No se crean módulos nuevos fuera de
`src/adapters/outbound/langgraph_triage_agent.py` y
`tests/test_spec_005_triage_agent.py`.

---

## Phase 0 — Research (completado)

Salida: `research.md`. Decisiones D-01..D-10 y alternativas descartadas; hallazgos
verificados de versiones y timeouts; riesgos y mitigaciones. No quedan
incógnitas que bloqueen el diseño.

---

## Phase 1 — Design & Contracts (completado)

- `data-model.md`: tipos, puertos, máquina de estados del grafo, matriz de
  estrategia, validación y compatibilidad.
- `contracts/rest.md`, `contracts/cli.md`, `contracts/mcp.md`:
  cambios aditivos de campos, errores y paridad.
- `contracts/ports.md`: firmas, nodos del grafo, composición y fronteras.
- `quickstart.md`: validación offline y uso opcional con proveedor.
- Constitution Check posterior: PASS.

---

## Phase 2 — Tasks (no ejecutado)

`/speckit.tasks` generará `tasks.md` a partir de este plan. Fuera del alcance de
`/speckit.plan`.

---

## Implementation Outline (para tareas posteriores, no ejecutado aquí)

1. **Dominio**: extender `TriageResult`; actualizar expectativas de H001.
2. **Aplicación**: `TriageClassifierPort`; `IncidentService` con clasificador;
   `IncidentCreatedResult` con dos campos al final y defaults
   (`triage_strategy="heuristic"`, `similar_incident_ids=[]`).
3. **Validación temprana**: en `create_incident`, validar título, `raw_text`,
   estado, fecha e identificador antes de abrir el repositorio o invocar
   clasificadores; reutilizar el helper de `triage_incident`; distinguir id
   omitido (`None` → generar) de vacío/solo espacios (→ error).
4. **Adaptador de salida**: `RuleBasedTriageClassifier(strategy=...)` +
   `LangGraphTriageAgent` (retrieve → reason → fallback), validación de
   vocabulario, `max_retries=1`, recuperación con hilo daemon + semáforo de 1 y
   timeout inyectable.
5. **Composición**: `factory.create_incident_service` compone agente con
   credenciales (aunque no haya almacén) o RuleBased en modo `heuristic_fallback`
   sin ellas; conserva duplicados; `connect_timeout` en pgvector.
6. **Adaptadores de entrada**: esquemas REST + `service_factory`; CLI por fábrica;
   docstrings MCP.
7. **Pruebas**: `tests/test_spec_005_triage_agent.py` con dobles y timeouts
   mínimos; fixture `autouse` que elimina `GEMINI_API_KEY`/`GOOGLE_API_KEY` e
   inyecta servicios deterministas (incluido monkeypatch de
   `cli.create_incident_service` para paridad REST/CLI); pruebas separadas para
   fábrica sin credenciales (`heuristic_fallback`) y agente con dobles
   (`langgraph_agent`); ajuste de `tests/test_spec_001_triage.py`.
8. **Verificación**: `uv run ruff check src/` y `uv run pytest -v` (a ejecutar tras
   implementar; no se declara cumplimiento anticipado).

---

## Risks & Mitigations

| Riesgo | Mitigación |
|--------|-----------|
| No determinismo del LLM | Validación estricta del contrato + pruebas con dobles. |
| I/O de recuperación no cancelable | Timeout de espera + hilo daemon + semáforo de 1; documentado que no se cancela el trabajo iniciado. |
| Acumulación de recuperaciones | Máximo una en vuelo; si queda colgada, las siguientes se omiten y se clasifica sin historial. |
| Bloqueo de salida del CLI | No se usa `ThreadPoolExecutor` (hilos no daemon, `_python_exit`); hilo daemon con `join(timeout)`. |
| Estrategia incorrecta sin credenciales | La fábrica sin `GEMINI_API_KEY` (cualquier variante) compone RuleBased en `heuristic_fallback`; `heuristic` solo en servicio directo. |
| Llamada accidental a Gemini en pruebas | Inyección explícita de servicios/dobles y eliminación de `GEMINI_API_KEY` donde aplique. |
| Regresión de H001 (JSON exacto) | Actualizar expectativa con los dos campos nuevos; conservar el resto. |
| Confusión estrategia triaje vs duplicados | Nombres y campos separados (`strategy`/`triage_strategy` vs estrategia de duplicados). |
| Datos no confiables en prompts | Instruir al LLM a tratar reporte/referencias como datos, no instrucciones. |
| Fuga de secretos | No registrar claves; no publicar `.env` ni resultados inventados. |

---

## Complexity Tracking

> Sin violaciones de la Constitución; no se registran excepciones.

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| — | — | — |
