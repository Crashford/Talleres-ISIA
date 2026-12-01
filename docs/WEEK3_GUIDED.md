# Semana 3 — Práctica guiada MCP, pgvector y LangGraph

## Plan y alcance

Evolución incremental de H001–H004. Mantener reglas de triaje y SLA, repositorios,
contratos REST/CLI y pruebas anteriores. MCP delega en IncidentService; los
puertos de búsqueda y duplicados separan el núcleo de la infraestructura.
No se implementa el agente de triaje autónomo de la siguiente práctica.

## Checklist de cambios

- [x] 1.1 Declarar SDK MCP v2 y restricciones Ruff para las fronteras.
- [x] 1.2 Implementar cinco herramientas MCP iniciales y serialización ISO 8601.
- [x] 1.3 Registrar MCP local SQLite (commit 1469bae); añadir prueba de regresión léxica con las muestras.
- [x] 2.1 Declarar LangGraph, Gemini y pgvector; configurar Compose y variables sin secretos.
- [x] 2.2 Incorporar contratos, modelos y adaptador pgvector de 768 dimensiones e índice HNSW.
- [x] 2.3 Implementar grafo de recuperación, verificación estructurada y fallback; centralizar composición.
- [x] 2.4 Escribir y ejecutar pruebas offline con dobles en memoria.
- [x] Resolver y versionar uv.lock actualizado (commit 61b2066). Ruff pasó; primera ejecución pytest: 105 passed, 1 failed (cambio de DATABASE_URL después de crear la API). Corregido en 0fcc5a8: 106 passed, 10 subtests passed; Compose config correcto.
- [ ] Verificar Docker, OpenCode /mcp, carga real de muestras y los casos INC-3201–INC-3203 con Gemini.
- [x] Eliminar rama histórica ya integrada, tras verificar SHA y ascendencia. GitHub confirma que solo existe main.

## Ejecución local (PowerShell)

Desde la raíz, con Python 3.12, uv, Docker y OpenCode instalados:

```powershell
git switch main
git pull --ff-only
uv lock
uv sync
uv run ruff check src/
uv run pytest -v
docker compose config -q
```

El lockfile ya está actualizado y versionado; no publicar credenciales. Para uso normal basta uv sync --locked.
Para reproducir la primera fase sin Gemini, usar las cuatro variables de
OpenCode con DATABASE_URL SQLite y GEMINI_API_KEY vacía:

```powershell
$env:DATABASE_URL = "sqlite:///./incidentops_dev.db"
$env:GEMINI_API_KEY = ""
$env:GEMINI_MODEL = "gemini-3.5-flash-lite"
$env:GEMINI_EMBEDDING_MODEL = "gemini-embedding-001"
opencode
```

En OpenCode ejecutar /mcp. El estado final expone seis herramientas (en el
primer commit eran cinco). Registrar las diez muestras de data/sample_incidents.json
usando create_incident; como no tienen título, usar su id como título.
Consultar get_active_incidents_summary. Registrar INC-3101 (502 y pagos con tarjeta)
e INC-3102 (paráfrasis sin 502), según la guía; observar la correlación léxica.
En SQLite search_similar_incidents reportará que no hay almacén semántico.

## Demostración real PostgreSQL

Copiar .env.example a .env, completar la clave en el archivo local y verificar
que los modelos de la guía estén habilitados en Google AI Studio. La clave no
se versiona. Cargar las variables en la terminal sin imprimir secretos:

```powershell
Get-Content .env | ForEach-Object {
    if ($_ -match '^([^#=]+)=(.*)$') {
        [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2], 'Process')
    }
}
docker compose up -d db
docker compose ps
opencode
```

Ejecutar /mcp y registrar mediante create_incident:

| ID | Título | raw_text |
|---|---|---|
| INC-3201 | Error 502 en pasarela de pagos | URGENTE: El gateway de pagos devuelve HTTP 502 Bad Gateway en cobros con tarjeta. |
| INC-3202 | Fallo al finalizar compra en checkout | Los clientes reportan que no pueden completar compras con tarjeta en la tienda web desde hace 10 minutos. |
| INC-3203 | Saturación de tokens JWT en Redis | El gateway de pagos responde normal, pero el caché Redis de sesiones está rechazando tokens JWT por memoria llena. |

Buscar con search_similar_incidents(query="no pasan los pagos con tarjeta en checkout").
Guardar las respuestas JSON reales (sin claves). Se espera correlación de
INC-3201 e INC-3202 y rechazo de INC-3203 como duplicado; no es evidencia de
ejecución hasta comprobarlo con el proveedor real. SQLite y PostgreSQL son bases
distintas; las muestras anteriores no migran automáticamente. Los incidentes
históricos no indexados requieren un proceso explícito de reindexación futuro.

## Reflexión

La heurística exacta pierde paráfrasis; la similitud coseno recupera candidatos,
pero no demuestra una misma causa raíz. La verificación estructurada restringe
las decisiones a IDs recuperados. Sin candidatos se evita el LLM; ante errores
se conserva la heurística, que puede seguir perdiendo paráfrasis. El triaje
continúa siendo determinista y puede asignar distinta severidad, componente y
equipo a una paráfrasis. Se conserva esa deuda para la práctica autónoma.

## Decisiones y gobernanza

Se usa el SDK MCP v2 oficial y se publica PostgreSQL únicamente en 127.0.0.1:5432 para desarrollo. La constitución 1.1.0 describe MCP como futuro y fija postgres:16-alpine: esta práctica autoriza la evolución técnica, pero su enmienda formal y ADR quedan para revisión humana/trabajo autónomo, sin alterar los ADR históricos. Se mantiene el lockfile y las comprobaciones de CI.

## Evidencia CI — 2026-12-01

- [Ejecución inicial](https://github.com/Crashford/Talleres-ISIA/actions/runs/46686965830): lockfile resuelto; Ruff correcto; pytest 105 passed y 1 failed por la regresión de configuración dinámica.
- [Revalidación y consolidación](https://github.com/Crashford/Talleres-ISIA/actions/runs/46687258063): 106 passed, 10 subtests passed; Ruff correcto; docker compose config -q correcto; eliminación confirmada de practica-guiada-sdd-semana-2.
- [CI de regresión Python 3.10 y 3.12](https://github.com/Crashford/Talleres-ISIA/actions/runs/46687257802): pasos de Ruff y pytest satisfactorios en ambas versiones.
- El workflow temporal con permiso de escritura se retira tras cumplir su propósito. El CI habitual mantiene uv sync --locked y permisos de solo lectura.

Las pruebas offline incluyen un repositorio y almacén semántico en memoria y un LLM determinista; no demuestran llamadas reales a Gemini ni la salud de una instancia pgvector. La demostración en OpenCode y la evaluación con datos reales siguen pendientes.
