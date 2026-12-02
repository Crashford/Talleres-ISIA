# Contrato MCP — H005 Triaje agéntico

**Feature**: `005-langgraph-triage-agent`
Aplica a `src/adapters/inbound/mcp_server.py`. Solo se documentan cambios; el
resto del contrato se conserva (FR-008, FR-010).

---

## Herramientas afectadas

### `triage_incident(incident_id, raw_text)`

Clasifica sin persistir. La respuesta añade campos:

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

Docstring a actualizar: incluir `strategy` y `similar_incident_ids` en `Returns`.

### `create_incident(title, raw_text, incident_id=None, created_at=None)`

Registra y clasifica. La respuesta añade:

- `triage_strategy: str`
- `similar_incident_ids: list[str]`

Docstring a actualizar: añadir ambos campos a `Returns`. No cambia la firma ni la
persistencia.

---

## Serialización

- `_payload` usa `json.dumps(asdict(result))`; `json.dumps` serializa tuplas como
  arreglos JSON, por lo que `similar_incident_ids` (tupla en dominio) se emite
  como `list`.
- `datetime` se serializa con el `default=encode` existente.

---

## Errores controlados

Las entradas inválidas (`incident_id`/`raw_text`/`title` vacíos o solo espacios)
siguen propagando `ValidationError` desde `IncidentService`. El SDK de MCP la
devuelve como error de la herramienta, sin invocar clasificador ni
almacenamiento y sin producir un payload de éxito (FR-009).

Un fallo del proveedor generativo **no** produce error MCP: el adaptador agéntico
aplica `heuristic_fallback` y devuelve la clasificación completa con
`similar_incident_ids=[]`. La fábrica sin `GEMINI_API_KEY` (cualquier variante)
también expone `heuristic_fallback`; el servicio determinista directo expone
`heuristic`.

---

## Herramientas no afectadas

`get_active_incidents_summary`, `evaluate_incident_sla`, `check_health`,
`search_similar_incidents` conservan contrato y firma.

---

## Inyección para pruebas

`build_tools(service)` ya acepta un `IncidentService`; las pruebas de paridad
construyen el servicio con dobles del clasificador y de la recuperación y
comparan la salida de `triage_incident` y `create_incident` con REST y CLI. Los
dobles se inyectan explícitamente y, cuando se ejercite la fábrica, se elimina
`GEMINI_API_KEY` del entorno para impedir llamadas reales.

---

## Paridad

Para las mismas entradas y condiciones, MCP devuelve los mismos campos
clasificatorios que REST y CLI (`severity`, `component`, `recommended_team`,
`duplicate_group_key`, estrategia y referencias), sin alterar SLA, estados,
persistencia ni detección de duplicados (FR-011, SC-005).
