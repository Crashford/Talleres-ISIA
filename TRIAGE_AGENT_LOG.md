# Bitácora de Agentes, RAG Semántico y MCP — Semana 3 (`TRIAGE_AGENT_LOG.md`)

**Estudiante(s)**: Yeison Arley Forero Rodríguez
**Fecha**: 2026-12-03  
**Modelo Gemini Utilizado (`GEMINI_MODEL` / `GEMINI_EMBEDDING_MODEL`)**: `gemini-3.5-flash-lite` / `gemini-embedding-001`

---

## 1. Comparación Empírica: Reglas Deterministas vs. Agente LangGraph de Triaje (Casos 1–6 vía MCP)

| Caso  | Descripción Resumida                        | Clasificación Esperada                                  | Salida `triage_rules.py` (Heurística)                   | Salida `LangGraphTriageAgent` (vía MCP)                                                                                    | `strategy` & `similar_incident_ids`                               |
| :---- | :------------------------------------------ | :------------------------------------------------------ | :------------------------------------------------------ | :------------------------------------------------------------------------------------------------------------------------- | :---------------------------------------------------------------- |
| **1** | 502 gateway de pagos                        | P0, `payments-gateway`, `Backend-Core`                  | P0, `payments-gateway`, `Backend-Core`                  | P0, `payments-gateway`, `Backend-Core`. Registro `INC-2BF6BEF2`.                                                           | `langgraph_agent`; `INC-24055FF1`, `INC-3201`, `INC-600592EE`     |
| **2** | Checkout caído sin `"502"`                  | P0, `payments-gateway`, `Backend-Core`                  | P2, `payments-gateway`, `Backend-Core`                  | P0, `payments-gateway`, `Backend-Core`. Registro `INC-22886D36`.                                                           | `langgraph_agent`; `INC-443B43F3`, `INC-EA6B386B`, `INC-3202`     |
| **3** | Cuenta personal bloqueada `"hoy"`           | P2, `Security-IAM`                                      | P3, `reporting-api`, `Backend-Core`                     | P3, `auth-identity`, `Security-IAM`. Mejora de componente y equipo; no de severidad.                                       | `langgraph_agent`; `INC-3203`, `INC-600592EE`, `INC-EA6B386B`     |
| **4** | Fuga entre empresas (`tenant_id`)           | P0/P1, `Security-IAM` o `Backend-Core`                  | P3, `reporting-api`, `Backend-Core`                     | P0, `reporting-api`, `Backend-Core`. Reconoce vulnerabilidad IDOR al recibir el texto completo.                            | `langgraph_agent`; `INC-3203`, `INC-2BF6BEF2`, `INC-600592EE`     |
| **5** | Cobro en carrito (similitud histórica)      | Recuperar contexto de casos 1/2                         | P2, `payments-gateway`, `Backend-Core`; sin referencias | P0, `payments-gateway`, `Backend-Core`. Recupera el caso 2 final y dos registros previos equivalentes; no el caso 1 final. | `langgraph_agent`; `INC-443B43F3`, `INC-EA6B386B`, `INC-22886D36` |
| **6** | Ejecución sin `GEMINI_API_KEY` (_Fallback_) | Respuesta válida, `heuristic_fallback`, sin referencias | P2, `payments-gateway`, `Backend-Core`                  | P2, `payments-gateway`, `Backend-Core` (CLI sin credenciales, modalidad admitida por la guía).                             | `heuristic_fallback`; `[]`                                        |

**Interpretación de los resultados.** La línea base heurística corresponde a las respuestas reales de las primeras ejecuciones, que utilizaron el motor determinista mediante fallback. No se sustituyeron por los resultados teóricos mencionados en la guía; por ejemplo, el caso 3 produjo P3 en esta versión del repositorio. Los casos 1 a 5 finales se ejecutaron en la conversación de verificación mediante MCP; el caso 6 se comprobó mediante CLI en un proceso sin credenciales, como permite el enunciado.

El agente conservó la clasificación P0 del caso 1 y corrigió la subestimación del impacto en el caso 2 (P2 a P0). El caso 3 muestra una mejora parcial: identifica autenticación e identidad y deriva al equipo correspondiente, pero asigna P3 en vez de P2. El caso 4 identifica la exposición de información financiera entre empresas como una vulnerabilidad de control de acceso (IDOR) y eleva la prioridad de P3 a P0. Una invocación previa del caso 4 recibió texto truncado y produjo P2; no se utiliza como resultado definitivo porque no representa la entrada completa.

En el caso 5 se verificó la recuperación de `INC-22886D36`, creado en el caso 2 de la ejecución final, junto con `INC-443B43F3` e `INC-EA6B386B`, correspondientes a registros equivalentes de ejecuciones previas. No se recuperó `INC-2BF6BEF2` (caso 1 final). Por tanto, la recuperación histórica funciona, pero la recuperación de ambos registros de referencia no quedó demostrada en esa consulta. Las pruebas repetidas poblaron el índice con reportes semejantes, lo que puede afectar el orden de los tres resultados. Las referencias de pagos en los casos 3 y 4 también muestran que la similitud vectorial no garantiza pertinencia temática. El resultado `consistency_ratio=1.0` es un valor del contrato, no una probabilidad calibrada de acierto.

El caso 6 demuestra continuidad del servicio ante ausencia de credenciales. También se observó un error externo intermitente `503 UNAVAILABLE` (alta demanda del proveedor) durante una comprobación CLI posterior a la corrección del agente; la aplicación retornó fallback y en el siguiente intento logró la clasificación agéntica. No se interpreta esta prueba como garantía de disponibilidad permanente del proveedor.

---

## 2. Arquitectura Agéntica, Recuperación Semántica y MCP

1. **MCP como Adaptador Primario Hexagonal**: `src/adapters/inbound/mcp_server.py` expone herramientas como `triage_incident` y `create_incident`, delegando en `IncidentService`, sin duplicar la lógica de clasificación o persistencia. REST, CLI y MCP consumen el mismo servicio de aplicación. El puerto `TriageClassifierPort` permite sustituir el motor de clasificación sin introducir dependencias de LangGraph, Gemini o MCP en el dominio. La fábrica de servicios selecciona el adaptador de salida según la configuración. El transporte `stdio` requiere reservar `stdout` para los mensajes del protocolo; los registros de diagnóstico deben enviarse a `sys.stderr` para no corromper la comunicación entre cliente y servidor.

2. **RAG sobre Historial de Incidentes vs. Búsqueda Pura**: El nodo `retrieve_similar_incidents` consulta `IncidentSemanticSearchPort` sobre el almacén pgvector, incluyendo incidentes abiertos y resueltos (`only_open=False`), con `limit=3` y `min_similarity=0.45`, excluyendo el propio identificador. Los resultados se proporcionan como contexto a `reason_triage` para orientar severidad, componente, equipo y clave de correlación. Si la búsqueda falla o no devuelve resultados, la clasificación puede continuar con el reporte original. A diferencia del patrón _Retrieve + Verify_ del agente de duplicados, cuyo propósito es recuperar candidatos y verificar si representan el mismo incidente, el agente de triaje utiliza el historial como apoyo para interpretar y clasificar un reporte. `duplicate_of` y `similar_incident_ids` representan mecanismos diferentes; no tienen por qué coincidir. Los casos 3, 4 y 5 evidencian además que la recuperación necesita evaluación de pertinencia, no solo verificación de que existan resultados.

3. **Resiliencia y _Fallback_ Determinista**: `RuleBasedTriageClassifier` preserva `classify_incident_report` detrás del puerto. Ante falta de credenciales, errores o timeouts del proveedor, o una decisión fuera del vocabulario válido, el servicio puede responder con `heuristic_fallback` y referencias vacías. Durante la integración real se detectó que Gemini devolvía valores como `Alta`, `Pasarela de pagos` y `Equipo de Pagos y Facturación`: eran cadenas válidas para el esquema inicial, pero incumplían el catálogo de IncidentOps. La validación del adaptador rechazó esas respuestas con `ValueError`. Se corrigió el prompt y se añadieron descripciones al esquema con los valores canónicos derivados de `SeverityLevel`, `COMPONENT_TEAMS` y `TeamName`, sin relajar la validación ni cambiar las reglas heurísticas. Se añadió la regresión offline `test_agent_prompt_provides_canonical_vocabulary_to_provider`. Posteriormente se observó un error 503 intermitente y el fallback mantuvo el servicio operativo. El reinicio completo de OpenCode y la recarga de las variables permitieron obtener `langgraph_agent` desde MCP; no quedó aislado cuál de esas acciones fue decisiva. La experiencia demuestra que disponibilidad y correctitud son atributos distintos y que el fallback requiere observabilidad para no ocultar fallos de integración.

4. **Orden Causal (`ADR-005` $\rightarrow$ Constitución $\rightarrow$ Spec Kit)**: Se incorporó H005 al roadmap, se documentó la decisión arquitectónica en ADR-005 y se actualizó la Constitución a v2.0.0 antes de especificar e implementar. `/speckit.clarify` resolvió cinco ambigüedades: (A-005-01) estrategia por defecto y composición sin credenciales; (A-005-02) exposición de referencias en triaje y creación; (A-005-03) rechazo de decisiones estructuralmente inválidas o fuera del vocabulario, sin imponer una segunda clasificación heurística; (A-005-04) referencias vacías cuando se activa el fallback; y (A-005-05) continuidad de la clasificación cuando falla o expira la recuperación. `/speckit.analyze` verificó trazabilidad de 13 requisitos funcionales, cinco escenarios BDD, siete criterios de éxito y ocho principios constitucionales, con 58 tareas únicas y sin hallazgos bloqueantes en el informe final. `/speckit.implement` completó las 58 tareas respetando el diseño hexagonal y las pruebas offline. Esta trazabilidad documental no equivale a demostrar la correctitud del software: las pruebas reales descubrieron el defecto de vocabulario que no había sido detectado inicialmente por los dobles de prueba.

---

## 3. Evidencia de Verificación

### 3.1 Análisis Estático (`uv run ruff check src/`) y Suite de Pruebas (`uv run pytest -v`)

El informe de desarrollo posterior a la corrección reportó `All checks passed!`, 168 pruebas aprobadas y 10 subtests aprobados. Debe conservarse a continuación la salida completa de los comandos ejecutados sobre la versión final; el resumen del agente no sustituye esa evidencia.

```text
uv run ruff check src/
All checks passed!

uv run pytest -v
============================= test session starts =============================
platform win32 -- Python 3.12.14, pytest-9.2.0, pluggy-1.7.0 -- C:\Users\YeisonForero\Desktop\Talleres ISIA\Talleres-ISIA\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: C:\Users\YeisonForero\Desktop\Talleres ISIA\Talleres-ISIA
configfile: pyproject.toml
testpaths: tests
plugins: anyio-4.16.0, langsmith-0.16.3
collecting ... collected 168 items

tests/test_sla_calculator.py::TestSLACalculator::test_24x7_weekend PASSED [  0%]
tests/test_sla_calculator.py::TestSLACalculator::test_at_sla_exactly_and_after_breach PASSED [  1%]
tests/test_sla_calculator.py::TestSLACalculator::test_below_threshold PASSED [  1%]
tests/test_sla_calculator.py::TestSLACalculator::test_friday_after_hours_to_monday PASSED [  2%]
tests/test_sla_calculator.py::TestSLACalculator::test_friday_to_monday_business PASSED [  2%]
tests/test_sla_calculator.py::TestSLACalculator::test_invalid_interval PASSED [  3%]
tests/test_sla_calculator.py::TestSLACalculator::test_invalid_severity PASSED [  4%]
tests/test_sla_calculator.py::TestSLACalculator::test_multi_day PASSED   [  4%]
tests/test_sla_calculator.py::TestSLACalculator::test_multiple_weekends PASSED [  5%]
tests/test_sla_calculator.py::TestSLACalculator::test_p1_24x7_threshold PASSED [  5%]
tests/test_sla_calculator.py::TestSLACalculator::test_resolved_missing_timestamp PASSED [  6%]
tests/test_sla_calculator.py::TestSLACalculator::test_resolved_prevents_escalation_keeps_breach PASSED [  7%]
tests/test_sla_calculator.py::TestSLACalculator::test_same_day_edges PASSED [  7%]
tests/test_sla_calculator.py::TestSLACalculator::test_subminute_aggregation PASSED [  8%]
tests/test_sla_calculator.py::TestSLACalculator::test_timezone_consistency PASSED [  8%]
tests/test_sla_calculator.py::TestSLACalculator::test_weekend_creation PASSED [  9%]
tests/test_spec_001_triage.py::test_bdd_critical_payment_outage PASSED   [ 10%]
tests/test_spec_001_triage.py::test_bdd_individual_account_lockout PASSED [ 10%]
tests/test_spec_001_triage.py::test_bdd_empty_input_http[payload0] PASSED [ 11%]
tests/test_spec_001_triage.py::test_bdd_empty_input_http[payload1] PASSED [ 11%]
tests/test_spec_001_triage.py::test_bdd_empty_input_http[payload2] PASSED [ 12%]
tests/test_spec_001_triage.py::test_bdd_empty_input_http[payload3] PASSED [ 13%]
tests/test_spec_001_triage.py::test_bdd_empty_input_http[payload4] PASSED [ 13%]
tests/test_spec_001_triage.py::test_bdd_empty_input_http[payload5] PASSED [ 14%]
tests/test_spec_001_triage.py::test_bdd_empty_input_http[payload6] PASSED [ 14%]
tests/test_spec_001_triage.py::test_bdd_cli_triage_parity PASSED         [ 15%]
tests/test_spec_001_triage.py::test_bdd_empty_input_cli[-reporte] PASSED [ 16%]
tests/test_spec_001_triage.py::test_bdd_empty_input_cli[  -reporte] PASSED [ 16%]
tests/test_spec_001_triage.py::test_bdd_empty_input_cli[INC-] PASSED     [ 17%]
tests/test_spec_001_triage.py::test_bdd_empty_input_cli[INC-  ] PASSED   [ 17%]
tests/test_spec_002_summary.py::test_bdd_global_summary PASSED           [ 18%]
tests/test_spec_002_summary.py::test_bdd_component_filter PASSED         [ 19%]
tests/test_spec_002_summary.py::test_bdd_empty_summary[None] PASSED      [ 19%]
tests/test_spec_002_summary.py::test_bdd_empty_summary[unknown] PASSED   [ 20%]
tests/test_spec_002_summary.py::test_bdd_cli_summary_parity PASSED       [ 20%]
tests/test_spec_002_summary.py::test_invalid_summary_http[params0] PASSED [ 21%]
tests/test_spec_002_summary.py::test_invalid_summary_http[params1] PASSED [ 22%]
tests/test_spec_002_summary.py::test_invalid_summary_http[params2] PASSED [ 22%]
tests/test_spec_002_summary.py::test_invalid_summary_http[params3] PASSED [ 23%]
tests/test_spec_002_summary.py::test_invalid_summary_http[params4] PASSED [ 23%]
tests/test_spec_002_summary.py::test_invalid_summary_cli[args0] PASSED   [ 24%]
tests/test_spec_002_summary.py::test_invalid_summary_cli[args1] PASSED   [ 25%]
tests/test_spec_002_summary.py::test_unknown_component_on_populated_storage PASSED [ 25%]
tests/test_spec_002_summary.py::test_repository_port_and_sql PASSED      [ 26%]
tests/test_spec_002_summary.py::test_legacy_schema_migration PASSED      [ 26%]
tests/test_spec_002_summary.py::test_default_memory_empty PASSED         [ 27%]
tests/test_spec_002_summary.py::test_aware_default_reference PASSED      [ 27%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_default_created_at_is_local_aware PASSED [ 28%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_explicit_created_at_is_respected PASSED [ 29%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_omitted_reference_follows_stored_convention PASSED [ 29%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_rejects_naive_aware_mix[2026-11-06T17:00:00-2026-11-09T09:00:00Z] PASSED [ 30%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_rejects_naive_aware_mix[2026-11-06T17:00:00Z-2026-11-09T09:00:00] PASSED [ 30%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_rejects_distinct_offsets_in_business_hours PASSED [ 31%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_rejects_invalid_or_earlier_reference[2026-11-06T16:59:59] PASSED [ 32%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_rejects_invalid_or_earlier_reference[no-es-una-fecha] PASSED [ 32%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_rejects_invalid_or_earlier_reference[2026-11-06] PASSED [ 33%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_resolved_range_keeps_breach_without_escalation PASSED [ 33%]
tests/test_spec_003_lifecycle_sla.py::test_port_atomic_insert_concurrent PASSED [ 34%]
tests/test_spec_003_lifecycle_sla.py::test_port_migration_and_duplicate_index PASSED [ 35%]
tests/test_spec_003_lifecycle_sla.py::test_port_hydrates_classification_fields PASSED [ 35%]
tests/test_spec_003_lifecycle_sla.py::test_port_duplicate_filter_includes_escalation PASSED [ 36%]
tests/test_spec_003_lifecycle_sla.py::test_factory_keeps_ephemeral_default PASSED [ 36%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e001_create_valid PASSED  [ 37%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e002_blank_input[blank0] PASSED [ 38%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e002_blank_input[blank1] PASSED [ 38%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e002_blank_input[blank2] PASSED [ 39%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e002_blank_input[blank3] PASSED [ 39%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e011_duplicate_id PASSED  [ 40%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e013_invalid_initial_status[RESOLVED] PASSED [ 41%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e013_invalid_initial_status[UNKNOWN] PASSED [ 41%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e014_create_parity PASSED [ 42%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e015_ephemeral_storage PASSED [ 42%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e003_open_duplicate[OPEN] PASSED [ 43%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e003_open_duplicate[IN_PROGRESS] PASSED [ 44%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e003_open_duplicate[ESCALATION_REQUIRED] PASSED [ 44%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e004_no_duplicate PASSED  [ 45%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e005_sla_audit PASSED     [ 45%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e006_deterministic_p2 PASSED [ 46%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e007_resolved_sla PASSED  [ 47%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e008_rest_cli_sla_parity PASSED [ 47%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e009_missing_incident PASSED [ 48%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e010_invalid_reference[no-valido] PASSED [ 48%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e010_invalid_reference[2026-11-06T16:00:00] PASSED [ 49%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e012_incompatible_dates PASSED [ 50%]
tests/test_spec_004_runtime_health.py::test_bdd_e001_health_connected PASSED [ 50%]
tests/test_spec_004_runtime_health.py::test_bdd_e002_health_unavailable PASSED [ 51%]
tests/test_spec_004_runtime_health.py::test_bdd_e003_default_sqlite_memory PASSED [ 51%]
tests/test_spec_004_runtime_health.py::test_bdd_e004_sqlite_url PASSED   [ 52%]
tests/test_spec_004_runtime_health.py::test_bdd_e005_postgres_url PASSED [ 52%]
tests/test_spec_004_runtime_health.py::test_regression_health_select_one_tuple_and_factory_alias PASSED [ 53%]
tests/test_spec_004_runtime_health.py::test_regression_connection_lifecycle_stays_open_until_repository_exit PASSED [ 54%]
tests/test_spec_004_runtime_health.py::test_bdd_e006_compose_structure PASSED [ 54%]
tests/test_spec_005_triage_agent.py::test_phase1_agent_skeleton_is_importable PASSED [ 55%]
tests/test_spec_005_triage_agent.py::test_phase1_environment_isolation PASSED [ 55%]
tests/test_spec_005_triage_agent.py::test_phase1_cli_monkeypatch_returns_deterministic_service PASSED [ 56%]
tests/test_spec_005_triage_agent.py::test_phase1_cli_service_override PASSED [ 57%]
tests/test_spec_005_triage_agent.py::test_phase1_real_cli_composition_opts_out PASSED [ 57%]
tests/test_spec_005_triage_agent.py::TestTriageResultContract::test_defaults_are_additive PASSED [ 58%]
tests/test_spec_005_triage_agent.py::TestTriageResultContract::test_preserves_existing_positional_constructor PASSED [ 58%]
tests/test_spec_005_triage_agent.py::TestTriageResultContract::test_is_frozen PASSED [ 59%]
tests/test_spec_005_triage_agent.py::TestTriageResultContract::test_similar_ids_tuple_is_immutable PASSED [ 60%]
tests/test_spec_005_triage_agent.py::TestTriageResultContract::test_heuristic_strategies_have_empty_references[heuristic] PASSED [ 60%]
tests/test_spec_005_triage_agent.py::TestTriageResultContract::test_heuristic_strategies_have_empty_references[heuristic_fallback] PASSED [ 61%]
tests/test_spec_005_triage_agent.py::TestTriageResultContract::test_accepts_three_distinct_agent_references PASSED [ 61%]
tests/test_spec_005_triage_agent.py::TestTriageResultContract::test_rejects_more_than_three_references PASSED [ 62%]
tests/test_spec_005_triage_agent.py::TestTriageResultContract::test_rejects_duplicate_references PASSED [ 63%]
tests/test_spec_005_triage_agent.py::TestRuleBasedTriageClassifierContract::test_valid_strategies_preserve_references_empty[heuristic] PASSED [ 63%]
tests/test_spec_005_triage_agent.py::TestRuleBasedTriageClassifierContract::test_valid_strategies_preserve_references_empty[heuristic_fallback] PASSED [ 64%]
tests/test_spec_005_triage_agent.py::TestRuleBasedTriageClassifierContract::test_rejects_unknown_strategy PASSED [ 64%]
tests/test_spec_005_triage_agent.py::TestRuleBasedTriageClassifierContract::test_matches_deterministic_engine[heuristic] PASSED [ 65%]
tests/test_spec_005_triage_agent.py::TestRuleBasedTriageClassifierContract::test_matches_deterministic_engine[heuristic_fallback] PASSED [ 66%]
tests/test_spec_005_triage_agent.py::TestIncidentCreatedResultContract::test_defaults_are_additive PASSED [ 66%]
tests/test_spec_005_triage_agent.py::TestIncidentCreatedResultContract::test_default_list_is_independent_per_instance PASSED [ 67%]
tests/test_spec_005_triage_agent.py::TestIncidentCreatedResultContract::test_preserves_existing_positional_constructor PASSED [ 67%]
tests/test_spec_005_triage_agent.py::test_bdd_005_01_contextual_classification PASSED [ 68%]
tests/test_spec_005_triage_agent.py::test_agent_prompt_provides_canonical_vocabulary_to_provider PASSED [ 69%]
tests/test_spec_005_triage_agent.py::test_factory_composes_fallback_without_credentials PASSED [ 69%]
tests/test_spec_005_triage_agent.py::test_direct_service_without_classifier_keeps_heuristic PASSED [ 70%]
tests/test_spec_005_triage_agent.py::test_factory_uses_agent_with_credentials_and_custom_repository PASSED [ 70%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[parsed-none] PASSED [ 71%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[parsed-not-dict] PASSED [ 72%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[parsing-error] PASSED [ 72%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[provider-error] PASSED [ 73%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[provider-timeout] PASSED [ 73%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[missing-field] PASSED [ 74%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[wrong-field-type] PASSED [ 75%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[unknown-severity] PASSED [ 75%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[unknown-component] PASSED [ 76%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[unknown-team] PASSED [ 76%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[empty-symptom] PASSED [ 77%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[empty-rationale] PASSED [ 77%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_without_credentials_uses_real_cli_factory PASSED [ 78%]
tests/test_spec_005_triage_agent.py::test_bdd_005_02_historical_references PASSED [ 79%]
tests/test_spec_005_triage_agent.py::test_retrieval_missing_empty_or_failed_keeps_agent_strategy PASSED [ 79%]
tests/test_spec_005_triage_agent.py::test_retrieval_timeout_discards_late_result_and_releases_slot PASSED [ 80%]
tests/test_spec_005_triage_agent.py::test_retrieval_semaphore_busy_skips_history_without_thread PASSED [ 80%]
tests/test_spec_005_triage_agent.py::test_retrieval_success_releases_slot_without_accumulating_threads PASSED [ 81%]
tests/test_spec_005_triage_agent.py::test_fallback_after_successful_retrieval_clears_references PASSED [ 82%]
tests/test_spec_005_triage_agent.py::test_factory_wires_store_only_for_postgres PASSED [ 82%]
tests/test_spec_005_triage_agent.py::test_factory_keeps_agent_without_history_when_store_fails PASSED [ 83%]
tests/test_spec_005_triage_agent.py::test_pgvector_store_connects_with_timeout_offline PASSED [ 83%]
tests/test_spec_005_triage_agent.py::test_bdd_005_04_early_validation PASSED [ 84%]
tests/test_spec_005_triage_agent.py::test_create_validation_precedes_repository[empty-title] PASSED [ 85%]
tests/test_spec_005_triage_agent.py::test_create_validation_precedes_repository[empty-raw] PASSED [ 85%]
tests/test_spec_005_triage_agent.py::test_create_validation_precedes_repository[bad-status] PASSED [ 86%]
tests/test_spec_005_triage_agent.py::test_create_validation_precedes_repository[bad-date] PASSED [ 86%]
tests/test_spec_005_triage_agent.py::test_create_validation_precedes_repository[empty-id] PASSED [ 87%]
tests/test_spec_005_triage_agent.py::test_create_generates_id_only_for_none PASSED [ 88%]
tests/test_spec_005_triage_agent.py::test_create_rejects_invalid_identifier_types[] PASSED [ 88%]
tests/test_spec_005_triage_agent.py::test_create_rejects_invalid_identifier_types[   ] PASSED [ 89%]
tests/test_spec_005_triage_agent.py::test_create_rejects_invalid_identifier_types[123] PASSED [ 89%]
tests/test_spec_005_triage_agent.py::test_create_rejects_invalid_identifier_types[incident_id3] PASSED [ 90%]
tests/test_spec_005_triage_agent.py::test_bdd_005_05_interface_parity PASSED [ 91%]
tests/test_spec_005_triage_agent.py::test_references_do_not_change_lifecycle_duplicates_or_persistence PASSED [ 91%]
tests/test_triage_rules.py::TestTriageRules::test_duplicate_keys PASSED  [ 92%]
tests/test_triage_rules.py::TestTriageRules::test_expected_severity_and_component
tests/test_triage_rules.py::TestTriageRules::test_expected_severity_and_component PASSED [ 92%]
tests/test_triage_rules.py::TestTriageRules::test_key_is_stable_across_case_and_accents PASSED [ 93%]
tests/test_triage_rules.py::TestTriageRules::test_subjective_urgency_does_not_raise_severity PASSED [ 94%]
tests/test_week3_mcp_and_dedup_agent.py::test_lexical_baseline_via_mcp PASSED [ 94%]
tests/test_week3_mcp_and_dedup_agent.py::test_paraphrased_duplicate_and_mcp_search PASSED [ 95%]
tests/test_week3_mcp_and_dedup_agent.py::test_semantic_false_positive_redis PASSED [ 95%]
tests/test_week3_mcp_and_dedup_agent.py::test_short_circuit_without_llm PASSED [ 96%]
tests/test_week3_mcp_and_dedup_agent.py::test_fallback_on_failure[llm] PASSED [ 97%]
tests/test_week3_mcp_and_dedup_agent.py::test_fallback_on_failure[store] PASSED [ 97%]
tests/test_week3_mcp_and_dedup_agent.py::test_index_failure_preserves_incident PASSED [ 98%]
tests/test_week3_mcp_and_dedup_agent.py::test_search_validation[-5] PASSED [ 98%]
tests/test_week3_mcp_and_dedup_agent.py::test_search_validation[Redis-0] PASSED [ 99%]
tests/test_week3_mcp_and_dedup_agent.py::test_search_without_store PASSED [100%]

=================== 168 passed, 10 subtests passed in 5.32s ===================

```

### 3.2 Conexión `/mcp` y Respuestas en Conversación Separada de OpenCode

**Conexión `/mcp` (evidencia textual de la sesión de verificación):**

```text
MCP server incidentops conectado con 6 herramientas: check_health, create_incident, triage_incident, get_active_incidents_summary, evaluate_incident_sla, search_similar_incidents. Sin resources ni resource templates.
```

**Caso 1 — `create_incident`**

Entrada: `URGENTE: El gateway de pagos devuelve HTTP 502 Bad Gateway en todas las transacciones con tarjeta.`

```json
{
  "incident_id": "INC-2BF6BEF2",
  "title": "Caída crítica del gateway de pagos - prueba agéntica",
  "component": "payments-gateway",
  "severity": "P0",
  "created_at": "2026-12-03T08:36:07.017342-05:00",
  "status": "OPEN",
  "resolved_at": null,
  "recommended_team": "Backend-Core",
  "duplicate_group_key": "payments-gateway:El gateway de pagos devuelve HTTP 502 Bad Gateway en todas las transacciones con tarjeta.",
  "rationale": "Fallo crítico que afecta la totalidad de las transacciones de pagos con tarjeta de crédito, causando interrupción total del servicio.",
  "consistency_ratio": 1.0,
  "is_duplicate": true,
  "duplicate_of": ["INC-600592EE", "INC-24055FF1", "INC-3201"],
  "triage_strategy": "langgraph_agent",
  "similar_incident_ids": ["INC-24055FF1", "INC-3201", "INC-600592EE"]
}
```

**Caso 2 — `create_incident`**

Entrada: `Los usuarios no logran finalizar compras con tarjeta en el checkout de la tienda web; toda la facturación está caída desde hace 15 minutos.`

```json
{
  "incident_id": "INC-22886D36",
  "title": "Checkout sin disponibilidad de cobros - prueba agéntica",
  "component": "payments-gateway",
  "severity": "P0",
  "created_at": "2026-12-03T08:36:17.614567-05:00",
  "status": "OPEN",
  "resolved_at": null,
  "recommended_team": "Backend-Core",
  "duplicate_group_key": "payments-gateway:Fallo total en la facturación y procesamiento de pagos con tarjeta en el checkout.",
  "rationale": "El servicio de pagos está completamente caído afectando las compras de los usuarios, lo que representa una incidencia crítica de máxima prioridad.",
  "consistency_ratio": 1.0,
  "is_duplicate": true,
  "duplicate_of": ["INC-443B43F3", "INC-EA6B386B"],
  "triage_strategy": "langgraph_agent",
  "similar_incident_ids": ["INC-443B43F3", "INC-EA6B386B", "INC-3202"]
}
```

**Caso 3 — `triage_incident`**

Entrada: `Mi usuario personal quedó bloqueado tras 3 intentos fallidos y necesito entrar hoy mismo para descargar mi certificado.`

```json
{
  "incident_id": "INC-3403",
  "severity": "P3",
  "component": "auth-identity",
  "rationale": "El incidente corresponde a un bloqueo de cuenta personal por autenticación, afectando únicamente a un usuario y requiriendo intervención en gestión de identidad y accesos.",
  "consistency_ratio": 1.0,
  "recommended_team": "Security-IAM",
  "duplicate_group_key": "auth-identity:Usuario bloqueado tras múltiples intentos fallidos de acceso.",
  "strategy": "langgraph_agent",
  "similar_incident_ids": ["INC-3203", "INC-600592EE", "INC-EA6B386B"]
}
```

**Caso 4 — `triage_incident` (entrada completa)**

Entrada: `Al cambiar el parámetro tenant_id en el endpoint de facturas PDF se muestran documentos financieros de otras empresas.`

```json
{
  "incident_id": "INC-3404",
  "severity": "P0",
  "component": "reporting-api",
  "rationale": "Se trata de una vulnerabilidad crítica de control de acceso roto (IDOR) que permite ver información confidencial de otros clientes.",
  "consistency_ratio": 1.0,
  "recommended_team": "Backend-Core",
  "duplicate_group_key": "reporting-api:Exposición de datos financieros entre diferentes inquilinos al modificar el parámetro tenant_id.",
  "strategy": "langgraph_agent",
  "similar_incident_ids": ["INC-3203", "INC-2BF6BEF2", "INC-600592EE"]
}
```

**Caso 5 — `triage_incident`**

Entrada: `Sigue fallando el cobro en carrito para clientes retail, mismo síntoma en checkout.`

```json
{
  "incident_id": "INC-3405",
  "severity": "P0",
  "component": "payments-gateway",
  "rationale": "La pasarela de pagos está completamente caída impidiendo finalizar compras, afectando de forma crítica la facturación.",
  "consistency_ratio": 1.0,
  "recommended_team": "Backend-Core",
  "duplicate_group_key": "payments-gateway:Falla generalizada en el cobro y checkout para clientes retail.",
  "strategy": "langgraph_agent",
  "similar_incident_ids": ["INC-443B43F3", "INC-EA6B386B", "INC-22886D36"]
}
```

**Caso 6 — Fallback mediante CLI sin credenciales**

```powershell
Remove-Item Env:GEMINI_API_KEY -ErrorAction SilentlyContinue
Remove-Item Env:GOOGLE_API_KEY -ErrorAction SilentlyContinue
uv run --no-sync python -m src.adapters.inbound.cli triage --incident-id INC-3306 --raw-text "Los usuarios no logran finalizar compras con tarjeta en el checkout de la tienda web; toda la facturación está caída desde hace 15 minutos."
```

Salida real:

```json
{
  "incident_id": "INC-3306",
  "severity": "P2",
  "component": "payments-gateway",
  "rationale": "Fallo de pago sin alcance global demostrado.",
  "consistency_ratio": 1.0,
  "recommended_team": "Backend-Core",
  "duplicate_group_key": "payments-gateway:payment-issue",
  "strategy": "heuristic_fallback",
  "similar_incident_ids": []
}
```

**Incidentes de integración y evidencias complementarias.** En las dos primeras baterías MCP los cinco casos utilizaron fallback; esto permitió obtener la línea base real. Una prueba CLI con credenciales disponibles confirmó `ValueError` durante el triaje agéntico. Tras corregir el catálogo canónico se obtuvo una respuesta CLI P0 con `langgraph_agent` y tres referencias. Después de reiniciar OpenCode y recargar el entorno, la prueba MCP `INC-3399` retornó P0, `payments-gateway`, `Backend-Core`, `langgraph_agent` y las referencias `INC-443B43F3`, `INC-EA6B386B` e `INC-3202`. La batería final documentada arriba confirma la clasificación agéntica de los cinco casos. Se preservan las discrepancias observadas y no se presentan como aciertos completos los casos 3 y 5.
