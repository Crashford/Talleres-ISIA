# Semana 5 — Práctica guiada: seguridad y calidad

Base: `25513a4`. Alcance: V2 (deduplicación) y V3 (MCP), observabilidad y calidad. V1 y V4 quedan reservados para el autónomo. H006 conserva sus pendientes.

## Fase RED

- Observabilidad opt-in en adaptadores de salida.
- V2: entradas y candidatos externos sin delimitación XML ni veto determinista. El código previo ya contiene una advertencia de sistema y filtrado de IDs; no se presume que un ataque tenga éxito.
- V3: alta sin modo de solo lectura y respuestas sin advertencia externa.
- Dataset de seis casos, dos semillas adversariales temporales, tres scorers deterministas, pruebas negativas offline.
- La guía de esta semana exige scorers sin juez para seguridad; no se altera la Constitución ni las evaluaciones de calidad anteriores.
- No se ha ejecutado la fase RED real desde este entorno: no hay credenciales ni servicios locales. Ejecutar el commit RED antes de GREEN para obtener evidencia real. No se simularon resultados.

Las trazas pueden contener reportes: habilitar únicamente con datos de prueba autorizados y un servidor controlado.
