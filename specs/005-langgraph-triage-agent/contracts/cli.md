# Contrato CLI — H005 Triaje agéntico

**Feature**: `005-langgraph-triage-agent`
Aplica a `src/adapters/inbound/cli.py`. Solo se documentan cambios; el resto del
contrato se conserva (FR-008).

---

## `triage` (cambio de composición, misma interfaz)

```sh
uv run python -m src.adapters.inbound.cli triage \
  --incident-id INC-1001 \
  --raw-text "La pasarela de cobros dejó de procesar transacciones"
```

### Cambio

- Antes: `IncidentService().triage_incident(...)` (siempre determinista).
- Después: `create_incident_service(repository_factory).triage_incident(...)`
  para compartir composición con REST y MCP.

La composición decide la ruta:
- Fábrica sin `GEMINI_API_KEY` (cualquier variante) → `heuristic_fallback`
  (RuleBased en modo respaldo).
- Fábrica con credenciales → `langgraph_agent`; si el proveedor falla →
  `heuristic_fallback`.
- `IncidentService` determinista directo (sin clasificador) → `heuristic` (no es
  el camino por defecto del CLI, que usa la fábrica).

### Salida 0 (JSON, campos existentes + nuevos)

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

- Se emite con `_json_payload` (convierte `datetime`, tuplas y listas).
- `similar_incident_ids` se emite como lista JSON.

### Errores

| Código salida | Condición |
|---------------|-----------|
| `1` | `incident_id`/`raw_text` vacío o solo espacios → mensaje en stderr, sin JSON. |
| `1` | Error de aplicación (`ValidationError`) propagado. |
| `0` | Fallo del proveedor generativo no cambia el código: se emite
`heuristic_fallback` con clasificación completa. |

### Terminación del proceso

La recuperación semántica usa un hilo daemon con espera acotada y un semáforo de
una tarea; no se usa `ThreadPoolExecutor` (hilos no daemon unidos en
`_python_exit`). Por tanto, una recuperación colgada no impide que el CLI
termine. No se garantiza cancelar el I/O iniciado, solo no esperar más del
timeout y no acumular recuperaciones.

---

## `create` (sin cambios de interfaz)

```sh
uv run python -m src.adapters.inbound.cli create \
  --title "Cobros no procesan" \
  --raw-text "La pasarela de cobros dejó de procesar transacciones" \
  --incident-id INC-1001
```

La salida añade `triage_strategy` y `similar_incident_ids` al JSON existente,
manteniendo todos los campos previos. Código `0` en éxito; `1` en errores de
aplicación (validación, duplicado, almacenamiento no persistente).

---

## `summary`, `sla`, `health` (sin cambios)

No incorporan estrategia de triaje ni referencias; su contrato permanece.

---

## Paridad con REST/MCP

- Las tres interfaces invocan el mismo `IncidentService` y el mismo caso de uso.
- Para las mismas entradas y condiciones, `severity`, `component`,
  `recommended_team`, `duplicate_group_key`, `strategy`/`triage_strategy` y
  `similar_incident_ids` coinciden.
- Pruebas offline: `monkeypatch` de `src.adapters.inbound.cli.create_incident_service`
  para inyectar un servicio con dobles del clasificador y de la recuperación.

---

## Compatibilidad

- Los consumidores que parseen el JSON existente siguen recibiendo todos los
  campos previos; los nuevos son aditivos.
- El cambio de `IncidentService()` a `create_incident_service(...)` hace que el
  CLI use la composición normal: sin `GEMINI_API_KEY` la estrategia es
  `heuristic_fallback`. Las pruebas que quieran `heuristic` deben inyectar un
  `IncidentService` determinista mediante monkeypatch de
  `create_incident_service`; las que ejerciten la fábrica eliminan
  `GEMINI_API_KEY`.
