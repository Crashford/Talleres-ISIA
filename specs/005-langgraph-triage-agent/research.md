# Phase 0 — Research: H005 Triaje agéntico con respaldo determinista

**Feature**: `005-langgraph-triage-agent` | **Date**: 2026-12-01
**Input**: `specs/005-langgraph-triage-agent/spec.md` y `docs/adr/005-agente-triaje-langgraph-con-fallback.md`

Este documento resuelve las incógnitas técnicas diferidas del plan y registra
decisión, justificación y alternativas. No describe comportamiento observable
nuevo: los contratos observables viven en `spec.md` y en `contracts/`. No se
modifica código en esta fase.

**Nota de corrección (revisión humana 2026-12-01)**: se corrigieron la
composición sin credenciales, el mecanismo de timeout de recuperación, el orden
de validación en el registro y el aislamiento de pruebas. Las decisiones D-03,
D-05, D-07, D-08, D-09 y D-10 reflejan esas correcciones.

---

## D-01 — Extender `TriageResult` en el dominio sin romper pureza

**Decisión**: añadir dos campos con valor por defecto a `src/domain/models.py`:

```python
@dataclass(frozen=True)
class TriageResult:
    incident_id: str
    severity: SeverityLevel
    component: str
    rationale: str
    consistency_ratio: float = 1.0
    recommended_team: TeamName = "Backend-Core"
    duplicate_group_key: str = ""
    strategy: str = "heuristic"                 # nuevo
    similar_incident_ids: tuple[str, ...] = ()  # nuevo
```

`strategy` es `str` (no `Literal`) para que el vocabulario se valide en el
adaptador y no acople el dominio a valores de integración; el dominio conserva
solo `heuristic` como valor por defecto. `similar_incident_ids` es una tupla
inmutable para preservar `frozen=True`. `classify_incident_report` no cambia y
sigue devolviendo los valores por defecto (`heuristic`, referencias vacías).

**Justificación**: mantener los valores por defecto garantiza compatibilidad
hacia atrás de los constructores existentes; el dominio permanece stdlib-only y
determinista (Principio I). La conversión tupla → lista se hace en los
adaptadores de entrada.

**Alternativas descartadas**:
- Campos obligatorios sin defecto: rompería `classify_incident_report` y todos
  los consumidores existentes (FR-008).
- `dict`/`list` mutable para referencias: rompe `frozen=True` y permite
  mutación accidental.
- `Literal` para `strategy`: obligaría al dominio a conocer el vocabulario de
  integración (`langgraph_agent`), filtrando detalle de adaptador en el núcleo.

---

## D-02 — Puerto `TriageClassifierPort` en la aplicación

**Decisión**: declarar en `src/application/ports.py`:

```python
@runtime_checkable
class TriageClassifierPort(Protocol):
    def classify(self, incident_id: str, raw_text: str) -> TriageResult: ...
```

`IncidentService.__init__` recibe `triage_classifier: TriageClassifierPort | None
= None` como último parámetro. En `triage_incident`, tras validar entradas:

```python
if self._triage_classifier is None:
    return classify_incident_report(incident_id, raw_text)
return self._triage_classifier.classify(incident_id, raw_text)
```

`create_incident` reutiliza `self.triage_incident`, por lo que ambas rutas
comparten clasificador (FR-001, FR-010).

**Justificación**: la Constitución (Principio II y VIII) exige que la IA viva
solo en adaptadores de salida tras un puerto. La delegación directa a la función
pura reproduce el comportamiento actual cuando no se inyecta clasificador
(`heuristic`), preservando regresiones.

**Alternativas descartadas**:
- Inyectar el adaptador concreto en la aplicación: viola la frontera hexagonal.
- Duplicar la lógica de clasificación en `create_incident`: rompe paridad y
  FR-012.
- Un puerto con más argumentos (`title`, `status`): el contrato de reporte es
  `incident_id` + `raw_text` (Key Entities); añadir campos acoplaría el puerto a
  casos de uso concretos.

---

## D-03 — Adaptadores `RuleBasedTriageClassifier` y `LangGraphTriageAgent`

**Decisión**: crear `src/adapters/outbound/langgraph_triage_agent.py` con:

- `RuleBasedTriageClassifier`: implementa `TriageClassifierPort` delegando en
  `classify_incident_report`. Recibe `strategy: str = "heuristic"` para decidir
  la etiqueta observable:
  - uso explícito/directo (valor por defecto) → `heuristic`;
  - construido por la fábrica como respaldo de la ruta agéntica sin credenciales
    → `heuristic_fallback`.
  Devuelve siempre `similar_incident_ids=()`.
- `LangGraphTriageAgent`: implementa `TriageClassifierPort` sobre `StateGraph`.

Estado del grafo (TypedDict): `incident_id`, `raw_text`, `references`,
`provider_failed`, `result`. Nodos y aristas:

```
START → retrieve_similar_incidents → reason_triage → END
reason_triage → fallback_rule_based → END   (solo si el proveedor falla)
```

- `retrieve_similar_incidents`: llama
  `semantic_store.search_similar(raw_text, limit=3, only_open=False,
  exclude_incident_id=incident_id, min_similarity=0.45)`. Si `semantic_store`
  es `None`, falla o agota el tiempo → `references=[]` y continúa a
  `reason_triage` (no activa fallback). Ordena por `similarity_score`
  descendente, deduplica por `incident_id` y trunca a 3.
- `reason_triage`: invoca el LLM con salida estructurada; valida el resultado
  contra el contrato; produce `TriageResult(strategy="langgraph_agent",
  similar_incident_ids=tuple(ids))`.
- `fallback_rule_based`: delega en `RuleBasedTriageClassifier` y reescribe
  `strategy="heuristic_fallback"` y `similar_incident_ids=()` (A-005-04).

**Justificación**: reproduce el patrón ya probado en
`langgraph_duplicate_detector.py` (mismos nodos retrieve/verify/fallback), lo que
reduce riesgo y mantiene coherencia. El grafo hace explícitas las transiciones
que exige la spec (fallo de recuperación ≠ fallo del proveedor).

**Alternativas descartadas**:
- Una función lineal sin grafo: el taller pide LangGraph y el grafo documenta la
  resiliencia y permite pruebas por nodo.
- Activar `heuristic_fallback` ante fallo de recuperación: contradice A-005-05 y
  FR-003.
- Un único `RuleBasedTriageClassifier` con estrategia fija `heuristic`: impediría
  que la fábrica sin credenciales (cualquier variante) reportara
  `heuristic_fallback` como exige la corrección de composición.

---

## D-04 — Salida estructurada y validación del vocabulario

**Decisión**: definir un modelo Pydantic interno `TriageDecision` con
`severity: Literal["P0","P1","P2","P3"]`, `component: str`,
`recommended_team: str`, `symptom: str`, `rationale: str`. Tras la invocación
(`with_structured_output(TriageDecision, include_raw=True)`), el agente valida:

1. `severity` dentro de `SeverityLevel`.
2. `component` dentro de `COMPONENT_TEAMS` (vocabulario de componentes del
   dominio).
3. `recommended_team` dentro de `TeamName`.
4. `rationale` y `symptom` no vacíos tras `strip()`.

`duplicate_group_key = f"{component}:{symptom}"`. Cualquier incumplimiento,
`parsing_error`, tipo incorrecto o excepción → `fallback_rule_based` (A-005-03,
FR-004). Un resultado formalmente válido pero incoherente con el reporte **no**
se considera inválido.

**Justificación**: el vocabulario de severidad/componente/equipo es autoridad del
dominio (Constitución I); validar en el adaptador evita que el LLM introduzca
valores fuera de contrato sin meter Pydantic ni LLM en el núcleo.

**Alternativas descartadas**:
- Confiar en que el proveedor respete el esquema: `parsing_error` y valores
  libres son posibles; se necesita validación explícita.
- Recalcular severidad con el motor determinista para "arbitrar": contradice
  A-005-03 (la discrepancia no invalida) y el valor del hito (superar el
  literal).

---

## D-05 — Semántica de estrategia y compatibilidad

**Decisión** (matriz definitiva):

| Situación | `strategy` / `triage_strategy` | `similar_incident_ids` |
|-----------|-------------------------------|------------------------|
| `IncidentService` sin clasificador inyectado (determinista directo) | `heuristic` | `[]` |
| `RuleBasedTriageClassifier` explícito en modo directo (defecto) | `heuristic` | `[]` |
| Fábrica sin `GEMINI_API_KEY` (cualquier variante; RuleBased en modo `heuristic_fallback`) | `heuristic_fallback` | `[]` |
| Agente completó clasificación válida | `langgraph_agent` | 0–3 IDs |
| Ruta agéntica configurada y falló (creds, error, timeout, inválido) | `heuristic_fallback` | `[]` |

- `heuristic` queda reservado al **servicio determinista directo** y al uso
  explícito del clasificador en modo directo, no a la composición normal de
  producción.
- `heuristic_fallback` es la estrategia de la **fábrica sin credenciales
  (cualquier variante)** y de todo fallo de la ruta agéntica.
- La estrategia de duplicados (`DuplicateDetectionResult.strategy`) no se mezcla
  (FR-005, FR-007).

**Justificación**: respeta A-005-01, el contrato de dominio y la revisión humana:
la composición normal de la Feature 005 considera configurada la ruta agéntica y,
sin credenciales, degrada a respaldo determinista con `heuristic_fallback`. No se
usa `heuristic` para abaratar regresiones en producción.

**Alternativas descartadas**:
- `heuristic` en la fábrica sin credenciales: contradice la corrección 1 y la
  lectura de A-005-01 para la composición normal.

---

## D-06 — `consistency_ratio`, `rationale` y referencias

**Decisión**:

- `consistency_ratio` permanece `1.0` en `heuristic`, `langgraph_agent` y
  `heuristic_fallback`. No se presenta como probabilidad ni medida estadística;
  es el valor por defecto del contrato heredado. No se calibra en este hito
  porque no hay evidencia medida.
- `rationale` en ruta agéntica es la justificación del LLM validada no vacía; en
  respaldo es la del motor determinista (FR-012).
- `similar_incident_ids`: máx. 3, orden por similitud descendente, deduplicado;
  se expone en `langgraph_agent`; vacío en `heuristic` y `heuristic_fallback`
  (FR-006, A-005-02, A-005-04).

**Justificación**: cumple las clarificaciones y el ADR-005 (que advierte que el
motor determinista no calcula `consistency_ratio`). Evita inventar métricas.

**Alternativas descartadas**:
- Derivar `consistency_ratio` de la similitud: mezclaría recuperación con
  confianza de clasificación sin base.
- Exponer referencias también en fallback: contradice A-005-04.

---

## D-07 — Timeouts, recursos y terminación del proceso

### Valores provisionales

- Recuperación semántica: 5 s (`TRIAGE_RETRIEVAL_TIMEOUT_SECONDS`, configurable).
- Generación: 20 s (`TRIAGE_LLM_TIMEOUT_SECONDS`, configurable).

### Capacidades reales verificadas en las dependencias instaladas

- `ChatGoogleGenerativeAI` 4.5.3 (vía `langchain_google_genai`): expone
  `timeout: float | None` (alias `request_timeout`) y `max_retries`. **Importante**:
  `max_retries=0` significa "usar el default de Google" (5 reintentos); para
  desactivar reintentos debe usarse `max_retries=1`. El plan usa `timeout` +
  `max_retries=1`.
- `GoogleGenerativeAIEmbeddings` 4.5.3: declara `request_options` (ejemplo
  `{'timeout': 10}`) pero **no lo consume** en `embed_query`/`embed_documents`;
  `_build_config` solo pasa `task_type`, `title` y `output_dimensionality`. No
  hay timeout de primera clase para embeddings.
- `psycopg` 3.3.9: `connect_timeout` existe en el conninfo (verificado con
  `conninfo_to_dict('', connect_timeout=5)`), pero solo acota el establecimiento
  de la conexión, no el cómputo de embeddings ni la consulta posterior.
- `concurrent.futures.ThreadPoolExecutor`: sus hilos no son daemon;
  `concurrent.futures.thread` registra `_python_exit` vía
  `threading._register_atexit`, que hace `t.join()` antes de terminar el
  intérprete. `Future.result(timeout=...)` deja de esperar, y
  `shutdown(wait=False, cancel_futures=True)` cancela solo futuros **no
  iniciados**; ninguno cancela una tarea ya en ejecución.

### Decisión de mecanismo (recuperación acotada y sin acumulación)

Para la recuperación semántica no se usa `ThreadPoolExecutor`, porque una tarea
colgada puede impedir la terminación del CLI (`_python_exit` hace `join` de hilos
no daemon). En su lugar:

1. Un `threading.BoundedSemaphore(1)` a nivel de módulo limita a **una** tarea de
   recuperación en vuelo. Si no se adquiere de inmediato, la recuperación se
   trata como fallo (`references=[]`) y se continúa agéntico.
2. La recuperación se ejecuta en un `threading.Thread(daemon=True)` con
   `join(timeout=TRIAGE_RETRIEVAL_TIMEOUT_SECONDS)`. Al vencer, el hilo principal
   deja de esperar y trata la recuperación como fallo; el hilo daemon **no**
   bloquea la salida del proceso.
3. El permiso del semáforo se libera en un `finally` dentro del hilo, que solo
   corre cuando la llamada subyacente retorna. Si el proveedor queda colgado de
   forma permanente, el semáforo permanece cerrado y las recuperaciones
   posteriores se omiten (degradación a "sin historial"), con **como máximo un**
   hilo de recuperación vivo por proceso. Es una decisión consciente de
   disponibilidad sobre complejidad.

Consecuencia: no se garantiza cancelar el I/O iniciado; se garantiza no esperar
más del timeout en la solicitud, no acumular trabajos y no bloquear la salida del
CLI. La defensa real es el timeout del proveedor cuando exista; para embeddings
no existe en 4.5.3, por lo que la cota del `join` es la garantía efectiva.

### Distinción de límites

- Conexión PostgreSQL: `connect_timeout` (solo conexión).
- Recuperación semántica: cota de espera (5 s) + timeout de conexión.
- Generación: `timeout` del LLM (20 s) + `max_retries=1`.

Estos límites **no** son garantía absoluta de latencia del registro completo:
este también incluye persistencia, detección de duplicados e indexación
semántica, cada una con sus propios tiempos y fallos.

### Pruebas offline de timeout

No esperan los valores operativos. Inyectan timeouts mínimos (p. ej.
`retrieval_timeout_seconds=0.01`) o dobles que lanzan de inmediato o duermen un
instante, de modo que la suite sea rápida y determinista.

**Alternativas descartadas**:
- Solo `connect_timeout`: no cubre embeddings ni generación.
- `asyncio.wait_for`: obligaría a volver asíncrono el caso de uso y los
  adaptadores, ampliando el alcance.
- `ThreadPoolExecutor` + `shutdown(wait=False)`: no acota acumulación y arriesga
  bloqueo de salida por `_python_exit`.

---

## D-08 — Composición en `factory.py`

**Decisión** (matriz definitiva):

| Condición de composición | Clasificador | Estrategia resultante | Detector de duplicados |
|--------------------------|--------------|-----------------------|------------------------|
| `IncidentService` construido sin clasificador (inyección/directo) | Ninguno | `heuristic` | El inyectado o ninguno |
| Fábrica (cualquier variante) sin `GEMINI_API_KEY` | `RuleBasedTriageClassifier(strategy="heuristic_fallback")` | `heuristic_fallback` | Heurístico |
| Fábrica con `repo_factory` inyectado + `GEMINI_API_KEY` | `LangGraphTriageAgent(store=None)` | `langgraph_agent` (o `heuristic_fallback` si el proveedor falla) | Heurístico |
| Normal + `GEMINI_API_KEY` + PostgreSQL + almacén OK | `LangGraphTriageAgent(store)` | `langgraph_agent` (o `heuristic_fallback` si el proveedor falla) | Semántico (`LangGraphDuplicateDetector`) |
| Normal + `GEMINI_API_KEY` + SQLite **o** fallo de inicialización del almacén | `LangGraphTriageAgent(store=None)` | `langgraph_agent` sin historial (o `heuristic_fallback` si el proveedor falla) | Heurístico |

Reglas:
- La fábrica **siempre** compone un clasificador: agente con credenciales o
  respaldo determinista en modo `heuristic_fallback` sin ellas. La rama
  `repo_factory` personalizado solo sustituye el repositorio; no cambia la
  selección del clasificador.
- Solo `IncidentService` construido **sin** pasar por la fábrica y sin
  clasificador expone `heuristic`.
- La construcción del agente no falla por credenciales: el LLM se crea en
  `reason_triage`; una clave ausente en tiempo de invocación produce
  `heuristic_fallback`.
- Si el almacén semántico no existe o su inicialización falla, el agente se
  construye con `semantic_store=None` y continúa la clasificación agéntica sin
  historial (FR-003).
- La detección de duplicados existente se conserva y es independiente del
  clasificador. La rama `repo_factory` personalizado conserva su comportamiento
  previo de duplicados (sin detector adicional), salvo que se inyecte uno.

**Justificación**: cumple la corrección 1, A-005-01 y FR-004. Evita `heuristic`
artificial en producción y mantiene el agente disponible con credenciales aunque
no haya historial.

**Alternativas descartadas**:
- Configurar el agente solo con PostgreSQL: impediría clasificar con contexto en
  SQLite pese a FR-003.
- Devolver `IncidentService` sin clasificador en cualquier rama de la fábrica sin
  credenciales: contradice la corrección 1 y permitiría `heuristic` artificial.

---

## D-09 — Exposición en adaptadores de entrada y paridad

**Decisión**:

- REST (`schemas.py`/`app.py`): `TriageResponse` añade `strategy: str` y
  `similar_incident_ids: list[str]`; `IncidentCreatedResponse` añade
  `triage_strategy: str` y `similar_incident_ids: list[str]`. `create_app` acepta
  `service_factory` opcional para inyección en pruebas; por defecto usa
  `create_incident_service(repo_factory)`.
- CLI (`cli.py`): `triage` deja de usar `IncidentService()` y usa
  `create_incident_service(repository_factory)` para compartir composición. La
  salida usa `_json_payload` (convierte tuplas/listas/datetime).
- MCP (`mcp_server.py`): `_payload` ya serializa tuplas vía `json.dumps`; se
  actualizan los docstrings de `triage_incident` y `create_incident` para
  documentar `strategy`/`triage_strategy` y `similar_incident_ids`. Las entradas
  inválidas siguen propagando `ValidationError` como error controlado de la
  herramienta (equivalente a REST 422 y CLI código 1), sin invocar clasificador
  ni almacenamiento.

**Justificación**: cumple FR-007, FR-009, FR-010 y SC-002/SC-004/SC-005. La
inyección por `service_factory` (REST) y el monkeypatch de
`create_incident_service` (CLI) permiten paridad offline con dobles.

**Alternativas descartadas**:
- Dejar `triage` de CLI con `IncidentService()`: divergiría de la composición y
  rompería la paridad.
- Serializar referencias como tupla en REST: Pydantic lo acepta, pero se
  normaliza a lista para coincidir con contrato JSON explícito.

---

## D-10 — Aislamiento de pruebas y evitar Gemini accidental

**Decisión**: las pruebas nunca deben invocar Gemini, aunque `GEMINI_API_KEY`
exista en el entorno. Se planifica:

- `tests/conftest.py`: un fixture `autouse` elimina `GEMINI_API_KEY` y
  `GOOGLE_API_KEY` (`monkeypatch.delenv(..., raising=False)`) para toda la suite;
  así ninguna prueba invoca Gemini aunque la clave esté en el entorno. Los
  fixtures `client` y `api_client` inyectan además un `service_factory` que
  devuelve un `IncidentService` determinista (sin clasificador, con el
  repositorio que corresponda). El mismo fixture `autouse` monkeypatchea
  `src.adapters.inbound.cli.create_incident_service` para devolver
  `IncidentService(repo_factory)`, de modo que las pruebas CLI existentes
  mantienen paridad con REST (ambas `heuristic`) sin tocar la fábrica.
- Las pruebas que usan `create_app()` directamente reciben `service_factory` con
  un `IncidentService` determinista o un doble; no se apoya en `repo_factory`
  para evitar la composición, porque la fábrica ahora siempre compone un
  clasificador. El fixture `autouse` elimina las claves del proveedor.
- `tests/test_spec_005_triage_agent.py`:
  - `FakeSemanticStore` (implementa `IncidentSemanticSearchPort`): devuelve
    referencias, lista vacía, lanza o duerme un instante (timeout inyectado).
  - `FakeStructuredLlm`: `.invoke(...)` devuelve un `TriageDecision` determinista;
    variante que lanza para forzar fallback.
  - Servicio cableado con adaptador real + dobles, inyectado en REST
    (`create_app(service_factory=...)`), CLI (monkeypatch de
    `create_incident_service`) y MCP (`build_tools(service)`).

Categorías explícitas:

| Categoría de prueba | Composición | Estrategia esperada |
|---------------------|-------------|---------------------|
| Servicio determinista directo | `IncidentService(...)` sin clasificador | `heuristic` |
| Fábrica sin credenciales (cualquier variante) | `create_incident_service(...)` con `GEMINI_API_KEY` eliminada y SQLite | `heuristic_fallback` |
| Agéntica con dobles | `LangGraphTriageAgent` con store/LLM falsos inyectado | `langgraph_agent` |
| Fallos agénticos | agente con LLM que lanza/timeout/respuesta inválida | `heuristic_fallback` |

Las pruebas existentes (H001 triaje con JSON exacto, H003 paridad de registro)
usan el servicio determinista directo y comparan REST/CLI con la misma
composición (`heuristic`). Los ajustes JSON se limitan a `strategy="heuristic"` y
`similar_incident_ids=[]`, conservando el resto de campos.

Escenarios `test_bdd_005_*` para BDD-005-01..05, incluidos: fallback tras
recuperación exitosa (refs → `[]`), timeout de recuperación (→ `langgraph_agent`
con refs vacías, timeout inyectado pequeño), ausencia de credenciales (→
`heuristic_fallback` vía fábrica) y paridad REST/CLI/MCP.

**Justificación**: FR-013 y Constitución IV exigen offline puro con dobles. La
inyección explícita y el borrado de credenciales impiden llamadas reales.

**Alternativas descartadas**:
- Probar contra Gemini real: viola FR-013 y la Constitución.
- Confiar solo en `GEMINI_API_KEY` ausente del entorno: frágil si el entorno la
  define. Se combina con inyección explícita.

---

## Hallazgos de dependencias (verificados)

| Paquete | Versión | Relevancia |
|---------|---------|-----------|
| `langgraph` | 1.2.25 | `StateGraph`, `START`, `END`, aristas condicionales. |
| `langchain-core` | 1.8.5 (1.7.7 <3.11) | Interfaz de runnables y mensajes. |
| `langchain-google-genai` | 4.5.3 (4.4.3 en 3.10) | `ChatGoogleGenerativeAI`, `GoogleGenerativeAIEmbeddings`. |
| `pydantic` | 2.14.4 | Modelos de salida estructurada y validación. |
| `psycopg` | 3.3.9 | `connect_timeout` (solo conexión). |
| `pgvector` | 0.5.1 | `register_vector`, operador coseno `<=>`. |
| `mcp` | 2.3.0 | `MCPServer`, registro de herramientas. |

- `ChatGoogleGenerativeAI`: `timeout` (alias `request_timeout`) operativo;
  `max_retries=1` desactiva reintentos (`0` usa el default de Google, 5).
- `with_structured_output(..., include_raw=True)` devuelve `parsed`, `raw` y
  `parsing_error`.
- `GoogleGenerativeAIEmbeddings`: `request_options` declarado pero no consumido
  en `embed_query`/`embed_documents`; sin timeout de primera clase.
- `psycopg.connect` acepta `connect_timeout` (verificado).
- `ThreadPoolExecutor`: hilos no daemon, `join` en `_python_exit`; no usar para
  recuperación acotada si se quiere salida limpia del CLI.
- Ruff ya prohíbe importar `src.adapters.outbound.langgraph_triage_agent` desde
  adaptadores de entrada; la composición pasa por la fábrica.

---

## Riesgos y mitigaciones

- **Latencia/costo del proveedor**: timeout acotado + fallback determinista.
- **No determinismo del LLM**: validación estricta y contrato de aceptación; las
  pruebas usan dobles, no el proveedor real.
- **I/O de recuperación no cancelable**: timeout de espera + hilo daemon +
  semáforo de 1; documentado que no se cancela el trabajo iniciado.
- **Acumulación de recuperaciones**: como máximo una en vuelo; si queda colgada,
  las siguientes se omiten y se clasifica sin historial.
- **Terminación del CLI**: se evita `ThreadPoolExecutor` para no bloquear la
  salida por hilos no daemon.
- **Doble estrategia (triaje vs duplicados)**: nombres y campos separados;
  documentado en contratos.
- **Datos no confiables en prompts**: el prompt del agente debe instruir a tratar
  el reporte y las referencias como datos, no como instrucciones (mismo criterio
  que el detector de duplicados).

---

## Conclusión

No quedan incógnitas técnicas que impidan el diseño. Las decisiones respetan la
Constitución v2.0.0, el ADR-005 y las clarificaciones A-005-01..05, con la
corrección de composición sin credenciales y de timeouts. Los artefactos de Fase
1 (`data-model.md`, `contracts/`, `quickstart.md`) y el `plan.md` derivan de este
research y quedan listos para revisión humana antes de `/speckit.tasks`.

No se declara cumplimiento de pruebas funcionales: aún no se ha implementado ni
ejecutado la Feature 005.
