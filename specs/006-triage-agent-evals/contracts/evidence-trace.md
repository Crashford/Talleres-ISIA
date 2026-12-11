# Contrato de observación de evidencias — H006

**Feature**: `006-triage-agent-evals`
**Módulos experimentales**: `evals/observers.py` (o equivalente dentro de `evals/`)
**Ámbito**: exclusivamente `evals/`; no modifica `src/`.

---

## 1. Problema

`TriageResult` expone `similar_incident_ids` (0–3), no el contenido de las
referencias. El juez necesita el reporte original y las evidencias históricas
efectivamente referenciadas, sin inventar contenido ni hacer una búsqueda
independiente. Modificar producción está prohibido.

## 2. `RecordingSemanticStore`

Implementa `IncidentSemanticSearchPort` y delega en el almacén real:

```python
class RecordingSemanticStore:
    def __init__(self, delegate): ...
    def index_incident(self, *args, **kwargs): ...
    def search_similar(self, query_text, limit=5, only_open=True,
                       exclude_incident_id=None, min_similarity=0.45): ...
    def begin_case(self, case_id: str) -> None: ...
    def evidence_for(self, case_id: str) -> list[SimilarIncidentMatch]: ...
    def record_for(self, case_id: str) -> RetrievalRecord | None: ...
```

### 2.1 Delegación

- `index_incident` delega sin registrar evidencia de predicción.
- `search_similar` delega en el almacén real y devuelve exactamente su resultado.
- No altera argumentos, resultados, excepciones, orden, límite, similitud ni
  exclusión.
- No hace una segunda búsqueda ni consulta el corpus por su cuenta.

### 2.2 Clave y aislamiento

- La clave es `exclude_incident_id`, que el agente envía igual al `incident_id`
  evaluado.
- `search_similar` exige `exclude_incident_id` no vacío; si falta, registra un
  error de aislamiento.
- Cada llamada captura la generación activa del caso; solo se conserva si sigue
  siendo la generación actual.
- `begin_case(case_id)` incrementa la generación y limpia la evidencia previa del
  caso antes de cada predicción.
- Un hilo tardío o un reintento no contamina otra predicción.
- Las recuperaciones de validación o reintentos no se contabilizan como evidencia
  de una predicción evaluada; solo la generación activa de la predicción final
  alimenta `EvidenceBundle`.
- El runner ejecuta secuencialmente cuando sea necesario para garantizar el
  aislamiento, considerando también los hilos internos de LangGraph.

### 2.3 Verificación de exclusión

- `exclude_incident_id` debe ser igual al `case_id` observado.
- Ninguna referencia devuelta puede tener `incident_id == case_id`.
- Una violación produce un error experimental explícito; no se corrige en
  silencio ni se descarta sin registro.

### 2.4 Registro

`RetrievalRecord` contiene:

- `case_id`, `generation`;
- `query_text`, `limit`, `only_open`, `min_similarity`, `exclude_incident_id`;
- `matches` (título, componente, estado, similitud, snippet);
- `outcome` (`ok`/`error`) y `error_category` si corresponde.

## 3. `EvidenceBundle`

Antes de predecir: `begin_case(case_id)`.

Después de predecir:

1. Tomar `result.similar_incident_ids`.
2. Resolver **solo** esos IDs contra la evidencia registrada en la misma
   generación.
3. Construir `historical_evidence` con las referencias resueltas.
4. Determinar:

| Estado | Regla |
|---|---|
| `complete` | Todos los IDs del resultado tienen evidencia resuelta. |
| `none` | El resultado no tiene IDs. |
| `not_applicable` | Baseline sin ruta de recuperación. |
| `unresolved` | Hay IDs sin evidencia resuelta; no se inventa contenido. |

5. Determinar `retrieval_status`: `ok`, `empty`, `error`, `not_called` o
   `unknown`.
6. Determinar `prediction_status`: `baseline`, `agent_ok` o
   `fallback_unobserved`.

### 3.1 Fallback y timeout

- Si el agente devuelve `heuristic_fallback`, el resultado no tiene IDs;
  `historical_evidence=[]` y `evidence_status="none"`.
- Si la causa específica del fallback no está expuesta por el contrato, se
  registra `fallback_unobserved`; no se inventan causas de cuota, credenciales,
  timeout o contrato inválido.
- Los errores del juez se clasifican aparte en `JudgeVerdict.status`
  (`provider_error`, `quota`, `timeout`, `unavailable`, `skipped`) cuando exista
  evidencia suficiente; un error del juez no es `fallback_unobserved`.
- Si la recuperación excede el timeout, el resultado puede no tener IDs; una
  grabación tardía no se usa porque solo se resuelven los IDs del resultado.
- Si hay un error de recuperación, se registra `retrieval_status="error"`; el
  agente puede seguir con `langgraph_agent` sin historial.
- El juez no debe interpretar un fallback como una evaluación negativa de
  calidad; el rationale determinista se evalúa con el reporte original.

## 4. Entrada del juez

El juez recibe:

- `{{ inputs }}`: reporte original;
- `{{ outputs }}`: predicción, `historical_evidence`, `evidence_status`,
  `retrieval_status`, `prediction_status`.

No recibe:

- `{{ expectations }}`;
- el corpus completo;
- candidatos de búsquedas independientes;
- contenido histórico no referenciado.

La rúbrica indica explícitamente que, si `evidence_status` es `none` o
`not_applicable`, no se exige soporte histórico; si es `unresolved` o hubo error,
no se inventa evidencia y se penalizan afirmaciones históricas no sustentadas.

## 5. Limitación documentada

El contrato de producción solo expone IDs de referencias, no citas del LLM.
`similar_incident_ids` representa las referencias recuperadas y puestas a
disposición del agente, no necesariamente cada cita textual. El observador
registra exactamente lo recuperado en la misma llamada; el juez se limita a esos
IDs. La evaluación mide recuperación contextual, no generalización pura sobre
datos desconocidos. Tampoco se expone la causa interna de un fallback; por eso se
usa `fallback_unobserved` y se documenta la limitación.

## 6. Transparencia y pruebas

- El observador no altera la clasificación ni el comportamiento del agente; una
  prueba debe verificar que argumentos, resultados, excepciones, orden y límites
  son idénticos a los del adaptador real con el mismo doble.
- Las excepciones se propagan sin cambios.
- El runner ejecuta secuencialmente cuando sea necesario para aislar evidencias,
  considerando también los hilos internos de LangGraph.
- Las pruebas offline cubren:
  - aislamiento por caso y generación, sin contaminación entre predicciones;
  - rechazo de una referencia con el mismo ID;
  - ausencia de búsquedas independientes;
  - delegación exacta de argumentos, resultados, excepciones, orden y límites;
  - errores del juez y `fallback_unobserved` sin inferir causas;
  - evidencia `complete`, `none`, `not_applicable` y `unresolved`.

## 7. Criterios de aceptación

- Solo evidencias de la misma llamada y de los IDs del resultado.
- Sin contenido inventado ni segunda búsqueda.
- Sin cambios en `src/` ni en `TriageResult`.
- Sin envolver el LLM ni alterar el comportamiento evaluado.
- El juez no recibe expectativas ni el corpus.
- La limitación de IDs y de causa de fallback queda visible en el artefacto por
  caso.
