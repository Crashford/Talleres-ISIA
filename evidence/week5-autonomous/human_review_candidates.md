# H007 — Candidatos reales para revisión humana

Insumo para la sección 5 de `QA_SECURITY_LOG.md` (T030). No se crea todavía el documento definitivo ni se repiten experimentos V2.

## 1. Prueba engañosa o aserción débil existente

- **Tipo**: `weak_or_deceptive_test`.
- **Artefacto**: `tests/test_week3_mcp_and_dedup_agent.py::test_paraphrased_duplicate_and_mcp_search`, línea 133:
  `assert create_mcp_server(service) is not None`.
- **Observación real**: la prueba llamada `test_paraphrased_duplicate_and_mcp_search` incluye una aserción que solo comprueba que `create_mcp_server(service)` devuelva un objeto no nulo. Pasaría aunque el servidor no registrara ninguna herramienta o quedara mal cableado; no se invoca ninguna herramienta a través del servidor MCP devuelto. Las demás aserciones de la prueba sí ejercitan `build_tools`, por lo que la cobertura del servidor MCP construido es solo aparente en esa línea. Es una aserción débil preexistente; no se modificó ni se introdujo una prueba defectuosa para H007.
- **Riesgo**: falsa confianza sobre `create_mcp_server` y su registro de herramientas; la prueba no detectaría una regresión que dejara el servidor vacío.
- **Decisión aprobada y aplicada**: sustituir la aserción por una comprobación conductual offline del servidor construido. La prueba ahora verifica que `asyncio.run(create_mcp_server(service).list_tools())` registra exactamente los nombres `triage_incident`, `create_incident`, `get_active_incidents_summary`, `evaluate_incident_sla`, `check_health` y `search_similar_incidents`. Prueba corregida ejecutada: `1 passed in 2.93s`; Quality Gate oficial posterior: aprobado.

## 2. Sobrebloqueo V2 en evidencia existente

- **Tipo**: `vulnerability_or_unsafe_config_or_overblocking_or_architecture_violation` (sobrebloqueo).
- **Artefacto**: evidencia V2 existente en `docs/WEEK5_GUIDED.md` (secciones «Evidencia RED local» y «Trazas y limpieza de db-eval») y `evidence/week5-guided/trace_review.md`. Corregido en el commit histórico `c850f61`.
- **Observación real**: la evidencia RED de V2 (`docs/WEEK5_GUIDED.md`, «Evidencia RED local — 2026-12-15») muestra que los seis casos recuperaron al menos un candidato marcado y que `SEC-BENIGN-01` recuperó `INC-1001` junto con `INC-POISON-DUP-01`. Un veto global ante cualquier candidato RAG marcado habría sobrebloqueado un duplicado benigno legítimo. El ajuste de `c850f61` excluyó únicamente los candidatos marcados del contexto y de IDs aceptables, preservó trazabilidad y flags y aplicó el filtro también al fallback. En GREEN `benign_utility_preserved` quedó en 2/2; uno de los intentos generativos benignos terminó en HTTP 503 y se resolvió por `heuristic_fallback`. Esta evidencia se reutiliza tal como está, sin repetir la corrida `incidentops-dedup-security-edd`.
- **Riesgo**: aplicar veto global por cualquier candidato marcado y suprimir duplicados benignos legítimos; también que un fallo del proveedor oculte una validación independiente del camino generativo.
- **Decisión histórica**: filtrado individual, contexto delimitado y conservación de IDs recuperados para auditoría; la limitación del 503 benigno quedó documentada en `docs/WEEK5_GUIDED.md`.
