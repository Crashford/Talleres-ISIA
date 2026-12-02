# Quickstart — H005 Triaje agéntico con respaldo determinista

**Feature**: `005-langgraph-triage-agent` | **Date**: 2026-12-01

Guía de validación para revisión humana y para la futura implementación. Todas
las verificaciones automatizadas son **offline**: usan dobles de prueba del
clasificador y de la recuperación semántica; no requieren Gemini, Internet ni
Docker (FR-013, Constitución IV).

**Nota de corrección (revisión humana 2026-12-01)**: la fábrica sin
`GEMINI_API_KEY` (cualquier variante) expone `heuristic_fallback`; el servicio
determinista directo expone `heuristic`. No se declara cumplimiento de pruebas
aún no ejecutadas.

---

## 0. Requisitos

```sh
uv sync
```

Dependencias ya declaradas: `langgraph`, `langchain-google-genai`, `pydantic`,
`psycopg[binary]`, `pgvector`, `mcp[cli]`. No se añaden paquetes nuevos.

---

## 1. Verificación esperada de fronteras y regresiones

```sh
uv run ruff check src/
uv run pytest -v
```

Se espera que pasen sin violaciones de importación y que las regresiones de
H001–H004 sigan verdes. No se afirma que ya hayan pasado: la Feature 005 aún no
se ha implementado.

La expectativa JSON de `tests/test_spec_001_triage.py` se amplía en la
implementación con `"strategy": "heuristic"` y `"similar_incident_ids": []`
(su fixture inyecta el servicio determinista directo), conservando el resto de
campos.

---

## 2. Pruebas de aceptación H005 (offline)

```sh
uv run pytest -v tests/test_spec_005_triage_agent.py
```

Casos esperados (`test_bdd_005_*`):

| Escenario | Verificación |
|-----------|--------------|
| BDD-005-01 | Reporte de cobros sin «502»/«urgente» ⇒ `P0`, `payments-gateway`, `Backend-Core`, `strategy=langgraph_agent`. |
| BDD-005-02 | Históricos ≥ 0.45 ⇒ `similar_incident_ids` con 1–3 IDs. |
| BDD-005-03 | Creds ausentes / error / timeout proveedor / inválido ⇒ clasificación completa, `heuristic_fallback`, referencias `[]`, sin error de interfaz. |
| BDD-005-04 | Entradas vacías ⇒ REST 422, CLI 1, MCP error controlado; sin clasificar ni persistir. |
| BDD-005-05 | Mismas entradas ⇒ paridad REST/CLI/MCP. |

Casos adicionales obligatorios:
- Fallback **tras** recuperación exitosa ⇒ `similar_incident_ids=[]`.
- Timeout de recuperación ⇒ `langgraph_agent` con referencias `[]` (no fallback),
  usando un timeout inyectado pequeño (p. ej. `0.01` s).
- Ausencia de `GEMINI_API_KEY` con la fábrica (cualquier variante) ⇒
  `heuristic_fallback`.

### Categorías y aislamiento de pruebas

| Categoría | Composición | Estrategia |
|-----------|-------------|-----------|
| Servicio determinista directo | `IncidentService(...)` sin clasificador | `heuristic` |
| Fábrica sin credenciales (cualquier variante) | `create_incident_service(...)` con `GEMINI_API_KEY` eliminada y SQLite | `heuristic_fallback` |
| Agéntica con dobles | `LangGraphTriageAgent` con almacén y LLM falsos | `langgraph_agent` |
| Fallos agénticos | LLM que lanza/timeout/respuesta inválida | `heuristic_fallback` |

Ninguna prueba debe invocar Gemini aunque `GEMINI_API_KEY` esté presente en el
entorno: un fixture `autouse` elimina `GEMINI_API_KEY`/`GOOGLE_API_KEY`, los
fixtures inyectan servicios deterministas o dobles (`service_factory`,
`build_tools`, monkeypatch de `create_incident_service`) y las pruebas agénticas
construyen el agente con LLM falso en lugar de usar la fábrica. Para conservar la
paridad existente, las pruebas REST y CLI usan la misma composición determinista
(`heuristic`); la fábrica sin credenciales se prueba aparte y por invocación
directa (`heuristic_fallback`).

---

## 3. Uso local determinista

### 3.1 CLI y fábrica normal (sin IA)

Con `DATABASE_URL` SQLite (por defecto `sqlite:///:memory:`) y sin
`GEMINI_API_KEY`, la fábrica normal usa el respaldo determinista en modo
`heuristic_fallback`:

```sh
uv run python -m src.adapters.inbound.cli triage \
  --incident-id INC-1001 \
  --raw-text "HTTP 502 Bad Gateway en pasarela de pagos"
```

Salida esperada (extracto): `"severity": "P0"`,
`"strategy": "heuristic_fallback"`, `"similar_incident_ids": []`.

### 3.2 Servicio determinista directo (biblioteca/tests)

Solo si se construye `IncidentService` sin clasificador se obtiene `heuristic`:

```python
from src.application.services import IncidentService
IncidentService().triage_incident("INC-1001", "HTTP 502 Bad Gateway en pagos")
# strategy == "heuristic", similar_incident_ids == ()
```

Registro persistente local (fábrica normal): la salida incluye
`triage_strategy` y `similar_incident_ids` junto a los campos previos.

```sh
$env:DATABASE_URL="sqlite:///incidents.db"
uv run python -m src.adapters.inbound.cli create \
  --title "Cobros no procesan" \
  --raw-text "La pasarela de cobros dejó de procesar transacciones"
```

---

## 4. Composición y estrategias (matriz)

| Condición | Clasificador | Estrategia |
|-----------|--------------|-----------|
| `IncidentService` sin clasificador (directo) | Ninguno | `heuristic` |
| Fábrica (cualquier variante) sin `GEMINI_API_KEY` | RuleBased en modo respaldo | `heuristic_fallback` |
| Fábrica con `repo_factory` inyectado + `GEMINI_API_KEY` | Agente sin historial | `langgraph_agent` / `heuristic_fallback` |
| Fábrica normal + `GEMINI_API_KEY` + PostgreSQL + almacén OK | Agente con historial | `langgraph_agent` / `heuristic_fallback` |
| Fábrica normal + `GEMINI_API_KEY` + SQLite o fallo del almacén | Agente sin historial | `langgraph_agent` / `heuristic_fallback` |

---

## 5. Uso opcional con proveedor real (no requerido para aceptación)

Solo si se desea validación manual:

```sh
$env:GEMINI_API_KEY="<clave>"
$env:DATABASE_URL="postgresql://postgres:postgres@localhost:5432/incidentops"
uv run uvicorn src.adapters.inbound.api.app:app
```

Consideraciones:
- Con `GEMINI_API_KEY` y PostgreSQL, el agente usa `PgVectorIncidentSemanticStore`
  para recuperar hasta 3 referencias.
- Con `GEMINI_API_KEY` y SQLite, o si el almacén falla al inicializar, el agente
  clasifica sin historial (referencias `[]`).
- Un fallo/timeout del proveedor produce `heuristic_fallback`, no un error HTTP.
- No publicar claves ni resultados inventados en la evidencia.

---

## 6. Timeouts y recursos

Valores provisionales configurables:
- Recuperación semántica: `TRIAGE_RETRIEVAL_TIMEOUT_SECONDS=5`.
- Generación: `TRIAGE_LLM_TIMEOUT_SECONDS=20`.

Precisiones:
- `ChatGoogleGenerativeAI` usa `timeout` y `max_retries=1` (con `0` **no** se
  desactivan los reintentos; se usa el default de Google).
- `GoogleGenerativeAIEmbeddings` 4.5.3 no ofrece timeout de primera clase;
  `request_options` está declarado pero no se consume.
- `psycopg` `connect_timeout` solo acota la conexión.
- La recuperación acotada usa un hilo daemon + semáforo de una tarea; no se usa
  `ThreadPoolExecutor` (hilos no daemon unidos en `_python_exit`, riesgo de
  bloquear el CLI). No se cancela el I/O ya iniciado.
- Estos límites no garantizan la latencia total del registro, que también incluye
  persistencia, deduplicación e indexación semántica.
- Las pruebas de timeout inyectan valores mínimos (p. ej. `0.01` s) en lugar de
  esperar 5/20 s.

---

## 7. REST y MCP (comprobaciones puntuales)

REST:

```sh
uv run uvicorn src.adapters.inbound.api.app:app
curl -s -X POST http://localhost:8000/api/v1/incidents/triage ^
  -H "Content-Type: application/json" ^
  -d "{\"incident_id\":\"INC-1001\",\"raw_text\":\"La pasarela de cobros dejó de procesar transacciones\"}"
```

MCP (transporte stdio):

```sh
uv run python -m src.adapters.inbound.mcp_server
```

Verificar que `triage_incident` y `create_incident` documentan y devuelven
`strategy`/`triage_strategy` y `similar_incident_ids`.

---

## 8. Criterios de aceptación (resumen)

- `uv run ruff check src/` sin errores (a verificar tras implementar).
- `uv run pytest -v` verde, incluidas regresiones y
  `tests/test_spec_005_triage_agent.py` (a verificar tras implementar).
- 100 % de respuestas exponen estrategia y referencias (0–3).
- `heuristic_fallback` siempre con referencias vacías; recuperación fallida nunca
  activa fallback.
- Fábrica sin credenciales (cualquier variante) ⇒ `heuristic_fallback`; servicio
  directo ⇒ `heuristic`.
- Paridad REST/CLI/MCP en los campos clasificatorios.
- Sin credenciales reales, Internet ni Docker en las pruebas.
