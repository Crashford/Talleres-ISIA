# Contrato de puertos y adaptadores — H005 Triaje agéntico

**Feature**: `005-langgraph-triage-agent`
Aplica a `src/application/ports.py`, `src/application/services.py` y
`src/adapters/outbound/langgraph_triage_agent.py`. Respeta la Constitución II y
VIII y ADR-005.

**Nota de corrección (revisión humana 2026-12-01)**: la fábrica sin credenciales
(cualquier variante) compone `heuristic_fallback`; recuperación acotada con hilo
daemon + semáforo, `max_retries=1` y validación temprana en el registro.

---

## 1. `TriageClassifierPort` (nuevo)

```python
@runtime_checkable
class TriageClassifierPort(Protocol):
    def classify(self, incident_id: str, raw_text: str) -> TriageResult: ...
```

- Precondición: `incident_id` y `raw_text` son `str` no vacíos (validados por
  `IncidentService`).
- Postcondición: `TriageResult` con `severity`/`component`/`recommended_team`
  dentro del vocabulario y `strategy` coherente con la ruta.
- El puerto no conoce transporte, persistencia ni configuración.

---

## 2. `IncidentService` (aplicación)

```python
class IncidentService:
    def __init__(
        self,
        repository_factory: Callable[[], AbstractContextManager[IncidentRepositoryPort]] | None = None,
        semantic_store: IncidentSemanticSearchPort | None = None,
        duplicate_detector: DuplicateDetectorPort | None = None,
        triage_classifier: TriageClassifierPort | None = None,  # nuevo, al final
    ) -> None: ...
```

Reglas:
- `triage_incident`: valida (helper compartido) y luego
  - `triage_classifier is None` → `classify_incident_report(...)` (`heuristic`).
  - en otro caso → `triage_classifier.classify(...)`.
- `create_incident`:
  - **Valida título, `raw_text`, estado, fecha e identificador antes de abrir el
    repositorio.** Reutiliza el helper de validación de `triage_incident`.
  - `incident_id is None` (omitido) → genera `INC-<8 hex>`; `str` vacío o solo
    espacios → `ValidationError` (no se colapsan ambos casos).
  - Tras abrir el repositorio y comprobar `supports_persistent_writes()`,
    clasifica y guarda, conservando el orden actual (no invoca al proveedor si el
    almacenamiento es efímero).
  - Propaga `triage.strategy` a `IncidentCreatedResult.triage_strategy` y
    `list(triage.similar_incident_ids)` a `similar_incident_ids`.
- El servicio no captura excepciones del clasificador para convertirlas en
  fallback; esa responsabilidad vive en `LangGraphTriageAgent`. Fallos de
  repositorio se propagan según el contrato existente.
- `semantic_store` sigue usándose para indexación y búsqueda de duplicados sin
  cambios.

---

## 3. `RuleBasedTriageClassifier` (adaptador de salida)

```python
class RuleBasedTriageClassifier:
    def __init__(self, strategy: str = "heuristic") -> None: ...
    def classify(self, incident_id: str, raw_text: str) -> TriageResult:
        return replace(classify_incident_report(incident_id, raw_text),
                       strategy=self._strategy, similar_incident_ids=())
```

- Implementa `TriageClassifierPort`.
- Modo directo (defecto): `strategy="heuristic"`.
- Modo respaldo de la fábrica sin credenciales (cualquier variante):
  `strategy="heuristic_fallback"`.
- `similar_incident_ids=()` siempre.
- Es el respaldo determinista (FR-012) y el clasificador por defecto del agente.

---

## 4. `LangGraphTriageAgent` (adaptador de salida)

```python
class LangGraphTriageAgent:
    def __init__(
        self,
        semantic_store: IncidentSemanticSearchPort | None,
        fallback: TriageClassifierPort | None = None,
        llm=None,
        retrieval_timeout_seconds: float = 5.0,
        llm_timeout_seconds: float = 20.0,
        model: str | None = None,
    ) -> None: ...

    def classify(self, incident_id: str, raw_text: str) -> TriageResult: ...
```

### Nodos

1. `retrieve_similar_incidents`
   - Si `semantic_store is None` → `references=[]`.
   - Llama `search_similar(raw_text, limit=3, only_open=False,
     exclude_incident_id=incident_id, min_similarity=0.45)` dentro de un hilo
     daemon con espera acotada (ver §4.1).
   - Error, vacío o timeout → `references=[]`, **sin** activar fallback.
   - Éxito → ordena por similitud descendente, deduplica, trunca a 3.
2. `reason_triage`
   - Construye el LLM si `llm is None`:
     `ChatGoogleGenerativeAI(timeout=llm_timeout_seconds, max_retries=1, ...)`.
     `max_retries=1` desactiva reintentos; `max_retries=0` **no** los desactiva
     (usa el default de Google).
   - `with_structured_output(TriageDecision, include_raw=True)`.
   - Valida (`research.md` D-04). Válido →
     `TriageResult(strategy="langgraph_agent", similar_incident_ids=tuple(ids))`.
   - Excepción, timeout, `parsing_error` o inválido → `provider_failed=True`.
3. `fallback_rule_based`
   - `result = fallback.classify(...)` (o `classify_incident_report`).
   - Reescribe `strategy="heuristic_fallback"`, `similar_incident_ids=()`.

### Aristas

```text
START → retrieve_similar_incidents → reason_triage
reason_triage --válido--> END
reason_triage --inválido--> fallback_rule_based → END
```

### 4.1 Espera acotada y recursos

- `BoundedSemaphore(1)` de módulo: una sola recuperación en vuelo; si no se
  adquiere de inmediato → `references=[]` (fallo de recuperación).
- `threading.Thread(daemon=True)` + `join(retrieval_timeout_seconds)`.
- El permiso se libera en `finally` dentro del hilo; una llamada colgada deja el
  semáforo cerrado y las siguientes recuperaciones se omiten.
- `Future.result(timeout)` / `shutdown(wait=False, cancel_futures=True)` no
  cancelan una tarea ya iniciada; por eso no se usa `ThreadPoolExecutor`, cuyos
  hilos no daemon se unen en `_python_exit` y podrían bloquear el CLI.

### Garantías

- `classify` siempre devuelve `TriageResult` para entradas válidas.
- Un fallo del proveedor generativo produce `heuristic_fallback` con referencias
  vacías (FR-004, A-005-04).
- Un fallo de recuperación produce `langgraph_agent` con referencias vacías si el
  proveedor responde (FR-003, A-005-05).

---

## 5. `PgVectorIncidentSemanticStore` (adaptador existente)

Cambio mínimo:
- Añadir `connect_timeout` (p. ej. 5 s) a `psycopg.connect`.
- Solo acota el establecimiento de conexión; no el cómputo de embeddings ni la
  generación.
- Sin cambios de firma pública ni de esquema.
- Sigue implementando `IncidentSemanticSearchPort`.

---

## 6. Composición (`factory.create_incident_service`)

| Condición | Servicio resultante | Estrategia |
|-----------|---------------------|-----------|
| `IncidentService` sin clasificador (inyección/directo) | `IncidentService(...)` | `heuristic` |
| Fábrica (cualquier variante) sin `GEMINI_API_KEY` | `RuleBasedTriageClassifier(strategy="heuristic_fallback")` | `heuristic_fallback` |
| Fábrica con `repo_factory` inyectado + `GEMINI_API_KEY` | agente con `semantic_store=None` + duplicados previos | `langgraph_agent` / `heuristic_fallback` |
| Normal + `GEMINI_API_KEY` + PostgreSQL + almacén OK | agente con `PgVectorIncidentSemanticStore` + duplicados semánticos | `langgraph_agent` / `heuristic_fallback` |
| Normal + `GEMINI_API_KEY` + SQLite **o** fallo del almacén | agente con `semantic_store=None` + duplicados heurísticos | `langgraph_agent` / `heuristic_fallback` |

Reglas:
- La fábrica **siempre** compone un clasificador; sin credenciales usa el
  respaldo determinista en modo `heuristic_fallback`. Solo `IncidentService`
  construido sin pasar por la fábrica y sin clasificador expone `heuristic`.
- La rama `repo_factory` personalizado solo sustituye el repositorio; no cambia la
  selección del clasificador.
- La construcción del agente no falla por credenciales: el LLM se crea en
  `reason_triage`; una clave ausente en invocación produce `heuristic_fallback`.
- Si el almacén semántico falta o su inicialización falla, el agente sigue con
  `semantic_store=None` y clasifica sin historial.
- La detección de duplicados existente se conserva y es independiente; la rama
  `repo_factory` personalizado mantiene su comportamiento previo de duplicados.

Variables de entorno opcionales:
- `GEMINI_MODEL` (modelo del clasificador).
- `TRIAGE_LLM_TIMEOUT_SECONDS` (por defecto 20).
- `TRIAGE_RETRIEVAL_TIMEOUT_SECONDS` (por defecto 5).

---

## 7. Fronteras de importación

- `src/domain` y `src/application` no importan LangGraph, LangChain, Pydantic,
  psycopg ni pgvector.
- Los adaptadores de entrada no importan `langgraph_triage_agent`; usan la
  fábrica (Ruff ya lo prohíbe en `src/adapters/inbound/ruff.toml`).
- `src/adapters/outbound/langgraph_triage_agent.py` importa LangGraph, Pydantic y
  el cliente de Gemini, y consume `TriageClassifierPort`,
  `IncidentSemanticSearchPort`, `TriageResult` y `classify_incident_report`.

---

## 8. DTO `IncidentCreatedResult` (compatibilidad)

```python
@dataclass(frozen=True)
class IncidentCreatedResult:
    # ... campos existentes sin cambios ...
    triage_strategy: str = "heuristic"
    similar_incident_ids: list[str] = field(default_factory=list)
```

Los defaults preservan el constructor anterior; el servicio siempre pasa los
valores reales del triaje.
