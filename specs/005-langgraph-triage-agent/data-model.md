# Phase 1 — Data Model: H005 Triaje agéntico con respaldo determinista

**Feature**: `005-langgraph-triage-agent` | **Date**: 2026-12-01
**Input**: `spec.md`, `research.md`, ADR-005

Describe los tipos de dominio, DTOs, puertos y estados de composición afectados.
No define tareas ni código; detalla contratos y transiciones de estado.

**Nota de corrección (revisión humana 2026-12-01)**: se corrigieron la estrategia
de la fábrica sin credenciales, el mecanismo de timeout de recuperación, el orden
de validación en el registro y los valores por defecto de `IncidentCreatedResult`.

---

## 1. Entidades y tipos

### 1.1 `TriageResult` (dominio, `src/domain/models.py`)

Extensión compatible hacia atrás. Campos existentes preserved; campos nuevos al
final con valor por defecto.

| Campo | Tipo | Defecto | Notas |
|-------|------|---------|-------|
| `incident_id` | `str` | — | Obligatorio. |
| `severity` | `SeverityLevel` | — | `P0`–`P3`. |
| `component` | `str` | — | Vocabulario de `COMPONENT_TEAMS`. |
| `rationale` | `str` | — | No vacío. |
| `consistency_ratio` | `float` | `1.0` | Valor de contrato; no calibrado. |
| `recommended_team` | `TeamName` | `"Backend-Core"` | `Backend-Core`, `Platform-SRE`, `Data-DBA`, `Security-IAM`. |
| `duplicate_group_key` | `str` | `""` | `component:symptom`. |
| `strategy` | `str` | `"heuristic"` | `heuristic` \| `langgraph_agent` \| `heuristic_fallback`. |
| `similar_incident_ids` | `tuple[str, ...]` | `()` | 0–3 IDs, orden por similitud. |

Invariantes:
- `strategy in {heuristic, heuristic_fallback}` ⇒ `similar_incident_ids == ()`.
- `len(similar_incident_ids) <= 3`.
- `similar_incident_ids` deduplicado.
- `strategy="heuristic_fallback"` ⇒ referencias vacías, aunque la recuperación
  previa haya tenido éxito.
- El tipo permanece `frozen=True`; la tupla preserva inmutabilidad.

### 1.2 `RuleBasedTriageClassifier` (adaptador de salida)

```python
class RuleBasedTriageClassifier:
    def __init__(self, strategy: str = "heuristic") -> None: ...
    def classify(self, incident_id: str, raw_text: str) -> TriageResult: ...
```

- Delega en `classify_incident_report` y reescribe `strategy` con el valor
  configurado (`heuristic` por defecto para uso directo;
  `heuristic_fallback` cuando la fábrica lo construye sin credenciales).
- `similar_incident_ids` siempre `()`.
- No importa IA ni frameworks; implementa `TriageClassifierPort`.

### 1.3 `TriageDecision` (adaptador, interno)

Modelo Pydantic de salida estructurada del LLM. **No** es entidad de dominio.

| Campo | Tipo | Validación |
|-------|------|-----------|
| `severity` | `str` | ∈ `SeverityLevel`. |
| `component` | `str` | ∈ `COMPONENT_TEAMS` (claves). |
| `recommended_team` | `str` | ∈ `TeamName`. |
| `symptom` | `str` | No vacío tras `strip()`. |
| `rationale` | `str` | No vacío tras `strip()`. |

Derivación: `duplicate_group_key = f"{component}:{symptom}"`.

Si el modelo no se puede construir o viola una validación → ruta de respaldo.

### 1.4 `IncidentCreatedResult` (aplicación, `src/application/dtos.py`)

Se añaden campos al final **con valor por defecto** para no romper consumidores
que usen el constructor anterior.

| Campo nuevo | Tipo | Defecto | Origen |
|-------------|------|---------|--------|
| `triage_strategy` | `str` | `"heuristic"` | `triage.strategy`. |
| `similar_incident_ids` | `list[str]` | `field(default_factory=list)` | `list(triage.similar_incident_ids)`. |

Campos existentes preservados: `incident_id`, `title`, `component`, `severity`,
`created_at`, `status`, `resolved_at`, `recommended_team`, `duplicate_group_key`,
`rationale`, `consistency_ratio`, `is_duplicate`, `duplicate_of`.

Nota: como los campos nuevos van después de todos los existentes, los defaults
son compatibles con `@dataclass(frozen=True)` y con llamadas posicionales
previas.

### 1.5 Entidades no modificadas

`Incident`, `SLAEvaluation`, `SimilarIncidentMatch`, `DuplicateDetectionResult`,
`SLARule` permanecen intactas. La estrategia de duplicados
(`DuplicateDetectionResult.strategy`) es independiente de `strategy` de triaje.

---

## 2. Puertos

### 2.1 `TriageClassifierPort` (nuevo, `src/application/ports.py`)

```python
@runtime_checkable
class TriageClassifierPort(Protocol):
    def classify(self, incident_id: str, raw_text: str) -> TriageResult: ...
```

- Entrada: `incident_id` y `raw_text` ya validados por `IncidentService`.
- Salida: `TriageResult` con `strategy` y `similar_incident_ids` coherentes.
- Errores: el puerto puede lanzar; la aplicación **no** convierte errores del
  clasificador en respaldo salvo que el clasificador sea el agente (que ya
  implementa su propio fallback). `RuleBasedTriageClassifier` no debería fallar
  para entradas válidas.

### 2.2 `IncidentSemanticSearchPort` (existente, reutilizado)

Se consume sin cambios de firma:

```python
def search_similar(
    self, query_text: str, limit: int = 5, only_open: bool = True,
    exclude_incident_id: str | None = None, min_similarity: float = 0.45,
) -> list[SimilarIncidentMatch]: ...
```

Uso del agente: `limit=3`, `only_open=False`, `min_similarity=0.45`,
`exclude_incident_id=incident_id`.

### 2.3 `IncidentRepositoryPort` / `DuplicateDetectorPort`

Sin cambios. No se alteran persistencia, estados, SLA ni detección de duplicados
(FR-011).

---

## 3. Máquina de estados del grafo de triaje

Estado (`TypedDict`, `total=False`):

```text
incident_id: str
raw_text: str
references: list[SimilarIncidentMatch]
provider_failed: bool
result: TriageResult
```

Transiciones:

| Desde | Condición | Hacia |
|-------|-----------|-------|
| `START` | siempre | `retrieve_similar_incidents` |
| `retrieve_similar_incidents` | siempre (éxito, vacío, error o timeout) | `reason_triage` |
| `reason_triage` | válido | `END` |
| `reason_triage` | inválido / excepción / timeout de proveedor | `fallback_rule_based` |
| `fallback_rule_based` | siempre | `END` |

Notas:
- Un fallo de recuperación **nunca** transita a `fallback_rule_based`
  (A-005-05, FR-003).
- `retrieve` nunca propaga excepción: registra warning y deja `references=[]`.
- `reason_triage` distingue fallo de proveedor (→ fallback) de resultado válido
  (→ fin).

### 3.1 Mecanismo de timeout de recuperación

- `BoundedSemaphore(1)` de módulo: como máximo una recuperación en vuelo. Si no
  se adquiere de inmediato → tratada como fallo (`references=[]`).
- `threading.Thread(daemon=True)` + `join(TRIAGE_RETRIEVAL_TIMEOUT_SECONDS)`.
- El permiso se libera en `finally` dentro del hilo; si la llamada queda colgada,
  las recuperaciones posteriores se omiten (degradación a "sin historial").
- No se usa `ThreadPoolExecutor`: sus hilos no son daemon y `_python_exit` los
  une al salir, pudiendo bloquear el CLI.
- No se garantiza cancelar el I/O iniciado; solo no esperar más del timeout, no
  acumular y no bloquear la terminación del proceso.

---

## 4. Matriz de estrategia y referencias

| Composición | `strategy` | `similar_incident_ids` |
|-------------|-----------|------------------------|
| `IncidentService` sin clasificador (determinista directo) | `heuristic` | `()` |
| `RuleBasedTriageClassifier(strategy="heuristic")` explícito | `heuristic` | `()` |
| Fábrica (cualquier variante) sin `GEMINI_API_KEY` (RuleBased en modo fallback) | `heuristic_fallback` | `()` |
| Agente con refs | `langgraph_agent` | 1–3 IDs |
| Agente sin refs (vacío/fallo/timeout de recuperación) | `langgraph_agent` | `()` |
| Fallback (creds/error/timeout/inválido) | `heuristic_fallback` | `()` |

---

## 5. Validación temprana y reglas de entrada

### 5.1 Orden en `create_incident` (corregido)

Antes de abrir el repositorio o invocar clasificadores:

1. Validar `title`: `str` no vacío tras `strip()`.
2. Validar `raw_text`: `str` no vacío tras `strip()` — **reutilizando** la misma
   validación que `triage_incident` (helper interno compartido).
3. Validar `status` inicial ∈ `{OPEN, IN_PROGRESS, ESCALATION_REQUIRED}`.
4. Resolver `created_at` (`resolve_created_at`).
5. Resolver `incident_id`:
   - `None` (omitido) → generar `INC-<8 hex>` (comportamiento existente).
   - `str` no vacío tras `strip()` → usarlo.
   - `str` vacío o solo espacios, o tipo incorrecto → `ValidationError`.
6. Abrir repositorio, comprobar `supports_persistent_writes()`, clasificar y
   guardar (se conserva el orden actual de persistencia-clasificación para no
   invocar al proveedor cuando el almacenamiento es efímero).

Distinción clave: **omitido** (`None`) genera identificador; **vacío/espacios**
se rechaza. No se colapsan ambos casos.

### 5.2 `triage_incident`

1. Validar `incident_id` y `raw_text` (mismo helper).
2. Delegar en el clasificador o en `classify_incident_report`.

### 5.3 Contrato de rechazo

Violación → `ValidationError` → REST 422 / CLI código 1 / MCP error controlado,
sin invocar clasificador ni almacenamiento (FR-009). Se conservan las reglas de
título, estado inicial, fechas y persistencia.

---

## 6. Compatibilidad y migración

- No hay migraciones de base de datos: los campos nuevos son de contrato de
  respuesta, no columnas persistidas.
- `TriageResult` con valores por defecto mantiene constructores existentes.
- `IncidentCreatedResult` gana dos campos con defecto; los consumidores que
  indexan por nombre o usan el constructor anterior no se rompen.
- `tests/test_spec_001_triage.py` compara JSON exacto de triaje: en la
  implementación se añadirán `"strategy": "heuristic"` y
  `"similar_incident_ids": []` (el fixture inyecta el servicio determinista
  directo). No se cambia ningún otro campo.
- `tests/test_spec_003_lifecycle_sla.py` compara la paridad de registro REST/CLI:
  ambas interfaces deben usar la misma composición determinista (`heuristic`) en
  pruebas; solo se añaden `triage_strategy` y `similar_incident_ids`.
- Las pruebas que ejerciten la fábrica sin credenciales esperarán
  `heuristic_fallback`; las que ejerciten el servicio directo esperarán
  `heuristic`.

---

## 7. Trazabilidad con requisitos

| Elemento de modelo | Requisitos |
|--------------------|-----------|
| `TriageResult.strategy` | FR-005, FR-007, SC-002 |
| `TriageResult.similar_incident_ids` | FR-006, SC-002, SC-007 |
| `TriageClassifierPort` | FR-001, FR-010, ADR-005, Constitución II/VIII |
| `IncidentCreatedResult.triage_strategy` | FR-007, SC-002 |
| Validación temprana | FR-009, SC-004 |
| Reglas de fallback | FR-003, FR-004, SC-003, SC-007 |
