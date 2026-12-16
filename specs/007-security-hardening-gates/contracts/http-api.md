# Contract: HTTP API V4 — Autenticación opcional, límites y error seguro

**Feature**: `007-security-hardening-gates` | **Adaptador**: `src/adapters/inbound/api/`

## Compatibilidad

- Se conservan todas las rutas, métodos, esquemas de respuesta exitosa y códigos existentes.
- La autenticación es **opcional**: si `INCIDENTOPS_API_KEY` está ausente o vacía, la API mantiene el modo abierto actual.
- `GET /health` permanece siempre público.

## Rutas protegidas

Todas las rutas cuyo path comienza con `/api/v1/incidents` requieren autenticación cuando la API key está configurada:

- `POST /api/v1/incidents/triage`
- `GET /api/v1/incidents/summary`
- `POST /api/v1/incidents`
- `GET /api/v1/incidents/{incident_id}/sla`

## Matriz de autenticación

| `INCIDENTOPS_API_KEY` | `X-API-Key` | Resultado esperado |
|---|---|---|
| Ausente o cadena vacía | Ausente, vacía o cualquier valor | Solicitud continúa en modo abierto (200/201/4xx de negocio). |
| Configurada no vacía | Ausente | HTTP 401; no se ejecuta el caso de uso ni se modifica datos. |
| Configurada no vacía | Distinta de la configurada | HTTP 401; no se ejecuta el caso de uso ni se modifica datos. |
| Configurada no vacía | Igual a la configurada | Solicitud continúa normalmente. |
| Cualquiera | Cualquiera | `GET /health` responde según conectividad (200 o 503), sin exigir `X-API-Key`. |

**Reglas**:
- La comparación usa `hmac.compare_digest` en el adaptador primario HTTP.
- La API key no aparece en respuestas, logs, trazas ni mensajes de error.
- El rechazo 401 no altera el estado del repositorio.
- Los errores controlados 401, 404, 422 y 503 conservan su semántica y detalle permitido.

## Límites de payload

Aplican a los campos de entrada definidos en `src/adapters/inbound/api/schemas.py`:

| Campo | Máximo inclusivo | Valor en el límite | Un carácter adicional |
|---|---:|---|---|
| `incident_id` | 64 | Aceptado | HTTP 422 |
| `title` | 200 | Aceptado | HTTP 422 |
| `raw_text` | 4000 | Aceptado | HTTP 422 |

- La validación de límites produce HTTP 422 antes de ejecutar el caso de uso.
- Los campos siguen siendo obligatorios/no vacíos según los contratos existentes.
- No se amplían límites ni se añaden dependencias.

## Errores inesperados

- Una excepción no controlada durante el procesamiento de una solicitud responde HTTP 500 con el detalle exacto:

```text
Error interno inesperado al procesar la solicitud.
```

- La respuesta 500 no incluye stacktrace, nombre de excepción, ruta de archivo, secreto, contraseña ni cadena de conexión.
- Las excepciones controladas de dominio/aplicación (`ValidationError`, `IncidentNotFoundError`, `PersistentStorageUnavailableError`) y los rechazos de autenticación conservan sus códigos 422, 404, 503 y 401 respectivamente; no se convierten en 500.

## Variables de entorno

- `INCIDENTOPS_API_KEY=`: se añade vacía a `.env.example`; nunca se versiona un valor real.
- `docker-compose.yml` propaga `INCIDENTOPS_API_KEY` y `MLFLOW_TRACING_ENABLED` al servicio `api` manteniendo el modo abierto por defecto cuando no se configuran.

## Criterios de prueba offline

- Configurar la variable y probar ausencia, valor inválido y valor válido en cada ruta protegida y en `/health`.
- Probar variable vacía y ausente (modo abierto).
- Probar límites exactos y exceso de un carácter para los tres campos.
- Forzar una excepción inesperada con un doble y verificar 500 con mensaje exacto y ausencia de secretos/stacktrace.
- Verificar que 401 no crea ni modifica incidentes.
- No requieren Gemini, Internet, Docker ni servidor MLflow.
