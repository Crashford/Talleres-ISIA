# Contrato REST — H005 Triaje agéntico

**Feature**: `005-langgraph-triage-agent`
Aplica a `src/adapters/inbound/api/schemas.py` y `app.py`. Solo se documentan los
cambios; el resto del contrato existente se conserva (FR-008).

---

## POST `/api/v1/incidents/triage`

Clasifica un reporte sin persistirlo.

### Request (sin cambios)

```json
{
  "incident_id": "INC-1001",
  "raw_text": "La pasarela de cobros dejó de procesar transacciones"
}
```

- `incident_id` y `raw_text`: `StrictStr` no vacíos.
- Vacío/solo espacios/tipo incorrecto → `422`.

### Response 200 (campos existentes + nuevos)

```json
{
  "incident_id": "INC-1001",
  "severity": "P0",
  "component": "payments-gateway",
  "rationale": "Caída general de cobros...",
  "consistency_ratio": 1.0,
  "recommended_team": "Backend-Core",
  "duplicate_group_key": "payments-gateway:http-502-outage",
  "strategy": "langgraph_agent",
  "similar_incident_ids": ["INC-0990", "INC-0871"]
}
```

Campos nuevos:
- `strategy: str` ∈ `heuristic` | `langgraph_agent` | `heuristic_fallback`.
- `similar_incident_ids: list[str]`, 0–3 elementos; `[]` si `strategy` es
  `heuristic` o `heuristic_fallback`.

La estrategia depende de la composición, no del endpoint:
- Servicio determinista directo (`IncidentService` sin clasificador) → `heuristic`.
- Fábrica sin `GEMINI_API_KEY` (cualquier variante) → `heuristic_fallback`
  (RuleBased en modo respaldo).
- Agente con credenciales → `langgraph_agent`; si el proveedor falla →
  `heuristic_fallback`.

### Errores

| Código | Condición |
|--------|-----------|
| `422` | `incident_id`/`raw_text` vacío, solo espacios o tipo incorrecto. No invoca clasificador. |
| `500` no esperado | Solo fallos fuera del contrato (p. ej. repositorio). Un fallo del proveedor generativo **no** produce error: se aplica `heuristic_fallback` con 200. |

---

## POST `/api/v1/incidents`

Registra un incidente y lo clasifica.

### Request (sin cambios)

```json
{
  "title": "Cobros no procesan",
  "raw_text": "La pasarela de cobros dejó de procesar transacciones",
  "incident_id": "INC-1001",
  "created_at": "2026-12-01T10:00:00",
  "status": "OPEN"
}
```

### Response 201 (campos existentes + nuevos)

```json
{
  "incident_id": "INC-1001",
  "title": "Cobros no procesan",
  "component": "payments-gateway",
  "severity": "P0",
  "created_at": "2026-12-01T10:00:00",
  "status": "OPEN",
  "resolved_at": null,
  "recommended_team": "Backend-Core",
  "duplicate_group_key": "payments-gateway:http-502-outage",
  "rationale": "Caída general de cobros...",
  "consistency_ratio": 1.0,
  "is_duplicate": false,
  "duplicate_of": [],
  "triage_strategy": "langgraph_agent",
  "similar_incident_ids": ["INC-0990"]
}
```

Campos nuevos:
- `triage_strategy: str` (equivalente a `strategy` del triaje, nombre distinto
  para el registro; no confundir con la estrategia de duplicados).
- `similar_incident_ids: list[str]`, 0–3 elementos.

`is_duplicate`/`duplicate_of` conservan su significado y su estrategia propia.

### Errores

| Código | Condición |
|--------|-----------|
| `422` | `title`/`raw_text` vacíos, `status` inválido, `created_at` inválido o ID existente. No invoca clasificador si la validación ocurre antes. |
| `503` | Almacenamiento no persistente (`sqlite:///:memory:`). |
| `500` no esperado | Fallo de repositorio. Un fallo del proveedor generativo **no** produce error: `heuristic_fallback` con 201. |

---

## Errores de serialización

- Las respuestas se construyen con `asdict(result)`; `similar_incident_ids`
  (tupla en dominio) se normaliza a `list[str]` en el contrato Pydantic.
- El resto de endpoints (`/health`, `/summary`, `/sla`) no cambian.

---

## Compatibilidad

- Los campos previos mantienen nombre y significado.
- Los campos nuevos son aditivos; clientes que ignoren campos desconocidos no se
  rompen.
- El servicio determinista directo expone `"strategy": "heuristic"` y
  `"similar_incident_ids": []`; la fábrica sin `GEMINI_API_KEY` (cualquier
  variante) expone `"strategy": "heuristic_fallback"` y
  `"similar_incident_ids": []`.

---

## Inyección para pruebas

`create_app` acepta `service_factory: Callable[[], IncidentService] | None`. Si se
proporciona, todos los endpoints usan ese servicio (permite dobles offline). Si
es `None`, el comportamiento actual se conserva:

```python
def create_app(repo_factory=repository_factory, service_factory=None):
    def service():
        return service_factory() if service_factory is not None else create_incident_service(repo_factory)
```

Aislamiento obligatorio: los fixtures que usen `create_app()` deben inyectar un
servicio determinista o un doble y, cuando apliquen la fábrica, eliminar
`GEMINI_API_KEY` del entorno. Así ninguna prueba invoca Gemini aunque la clave
esté presente (FR-013).
