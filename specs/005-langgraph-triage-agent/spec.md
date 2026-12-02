# Feature Specification: H005 — Triaje agéntico con respaldo determinista

**Feature Branch**: `005-langgraph-triage-agent`

**Created**: 2026-12-01

**Status**: Draft (clarificaciones resueltas 2026-12-01; pendiente de aprobación para `/speckit.plan`; sin implementación)

**Input**: User description: "Cuando llegue un reporte de incidente, tanto para triaje directo como para registro completo, queremos que IncidentOps comprenda el problema real incluso cuando el reporte no utilice palabras clave literales, consulte incidentes históricos similares como referencia de contexto y nunca deje de responder ante fallos del servicio de inteligencia artificial, siempre que las demás dependencias necesarias estén operativas."

**Contrato observable frente a detalle interno**: los escenarios BDD-005-01 a BDD-005-05, los requisitos FR-001 a FR-013 y los criterios SC-001 a SC-007 describen únicamente comportamiento observable por REST, CLI y MCP: campos JSON, códigos HTTP y de salida, y valores de estrategia. Los puertos, adaptadores, clases y detalles de implementación se definirán en `plan.md` y en los contratos de diseño posteriores.

## User Scenarios & Testing *(mandatory)*

### US1 — Comprender el reporte y clasificarlo con contexto (P1)

Operaciones necesita que un reporte que describe el problema con palabras distintas a las de las reglas literales se clasifique correctamente, sin exigir que el reportante use términos exactos.

**Why this priority**: es el valor central del hito; sin comprensión contextual el triaje sigue dependiendo de coincidencias literales.

**Independent Test**: enviar un reporte de caída total de cobros que evite las palabras «502» y «urgente» por triaje directo y por registro, y comprobar severidad, componente, equipo y estrategia.

- **BDD-005-01 — Given** un reporte de caída total de cobros que no contiene las palabras «502» ni «urgente», y el servicio de clasificación contextual disponible, **When** se solicita el triaje directo o se registra el incidente, **Then** la severidad es P0, el componente es payments-gateway, el equipo responsable es Backend-Core y la estrategia expuesta es `langgraph_agent`.

### US2 — Nunca dejar de responder ante fallos de inteligencia artificial (P1)

Operaciones necesita que el triaje siga respondiendo aunque el servicio de inteligencia artificial no esté disponible, aplicando un respaldo determinista automático.

**Why this priority**: un fallo del proveedor generativo no puede impedir la clasificación ni dejar al reporte sin respuesta.

**Independent Test**: provocar ausencia de credenciales, error del proveedor, tiempo agotado del proveedor generativo y respuesta inválida con dobles de prueba, y comprobar que cada caso devuelve una clasificación completa con estrategia de respaldo.

- **BDD-005-03 — Given** que el servicio de inteligencia artificial no puede completar la clasificación por ausencia de credenciales, error del proveedor, tiempo agotado del proveedor generativo o resultado inválido, **When** llega un reporte por triaje directo o registro, **Then** la respuesta contiene una clasificación completa, conserva todos los campos existentes, expone la estrategia `heuristic_fallback`, deja `similar_incident_ids` vacío y no se produce un error de la interfaz por el fallo del proveedor.

### US3 — Enriquecer la clasificación con incidentes históricos similares (P2)

Operaciones necesita que la clasificación use incidentes históricos parecidos, abiertos o resueltos, como referencia de contexto, sin depender de ellos para responder.

**Why this priority**: aporta contexto útil al clasificador, pero la clasificación debe continuar aun sin referencias.

**Independent Test**: preparar incidentes históricos con similitud suficiente, clasificar un nuevo reporte y comprobar las referencias expuestas; repetir con recuperación vacía y con fallo de recuperación.

- **BDD-005-02 — Given** incidentes históricos similares, abiertos o resueltos, cuya similitud alcanza el umbral mínimo de 0.45, **When** se clasifica un nuevo reporte, **Then** la clasificación usa como contexto como máximo tres referencias y la respuesta expone `similar_incident_ids` como lista con sus identificadores, sin superar tres elementos.

### US4 — Rechazar entradas inválidas antes de clasificar o almacenar (P2)

Operaciones necesita que las solicitudes inválidas se rechacen de forma homogénea antes de invocar clasificadores o almacenamiento.

**Why this priority**: evita clasificaciones y persistencia de reportes sin contenido y mantiene la paridad de errores entre interfaces.

**Independent Test**: enviar identificadores o textos vacíos y compuestos solo por espacios por cada interfaz, y comprobar el rechazo sin clasificación ni persistencia.

- **BDD-005-04 — Given** un `incident_id` o un `raw_text` vacío o compuesto exclusivamente por espacios, **When** se solicita el triaje directo o el registro por REST, CLI o MCP, **Then** REST responde HTTP 422, la CLI termina con código de salida 1 y MCP devuelve un error controlado, sin invocar clasificadores ni almacenamiento.

### US5 — Mantener paridad entre REST, CLI y MCP (P2)

Operaciones necesita obtener el mismo comportamiento y los mismos campos clasificatorios desde las tres interfaces, según las operaciones disponibles en cada una.

**Why this priority**: la paridad evita resultados divergentes y preserva la confianza en cualquiera de los canales de soporte.

**Independent Test**: ejecutar las mismas entradas por triaje directo y por registro en REST, CLI y MCP y comparar campos de clasificación, estrategia y referencias.

- **BDD-005-05 — Given** el mismo reporte y las mismas condiciones de clasificación, **When** se ejecuta el triaje directo o el registro por REST, CLI y MCP según las operaciones disponibles en cada interfaz, **Then** los campos de severidad, componente, equipo responsable, clave de correlación, estrategia y referencias similares son equivalentes entre interfaces, y no se alteran SLA, estados, persistencia ni detección de duplicados.

### Edge Cases

- **Recuperación vacía**: si ningún incidente histórico alcanza el umbral de 0.45, la clasificación continúa con el reporte original y `similar_incident_ids` queda vacío; si el servicio de inteligencia artificial sigue disponible, la estrategia es `langgraph_agent`.
- **Fallo de recuperación**: si la recuperación de incidentes históricos falla, la clasificación agéntica continúa usando únicamente el reporte original cuando el proveedor generativo sigue disponible, `similar_incident_ids` queda vacío y la respuesta no falla por este motivo.
- **Fallback tras recuperación exitosa**: si la recuperación devolvió referencias pero la clasificación agéntica falla y se aplica el respaldo determinista, `similar_incident_ids` queda vacío para no atribuir al respaldo un contexto que no utilizó.
- **Tiempo agotado de recuperación**: si la recuperación semántica supera el tiempo de espera, se trata como fallo de recuperación: la clasificación agéntica continúa con el reporte original, `similar_incident_ids` queda vacío y no se aplica `heuristic_fallback` por este motivo.
- **Tiempo agotado del modelo**: si el proveedor generativo supera el tiempo permitido, se aplica el respaldo determinista con estrategia `heuristic_fallback`.
- **Respuesta estructurada inválida**: si la respuesta del clasificador contextual no cumple el contrato de clasificación (campos faltantes, tipos incorrectos o valores fuera del vocabulario de severidad, componente o equipo), se aplica el respaldo determinista con estrategia `heuristic_fallback`.
- **Más de tres referencias**: si la recuperación devuelve más de tres incidentes similares, solo se exponen tres identificadores como máximo.
- **Historial resuelto**: la recuperación considera incidentes abiertos y resueltos; no se limita a incidentes activos.
- **Estrategias distintas**: la estrategia de clasificación de triaje no se mezcla con la estrategia de detección de duplicados; cada información conserva su nombre y su significado.
- **Compatibilidad hacia atrás**: los campos, respuestas y comportamientos existentes de triaje, registro, resumen, SLA y salud se conservan; las nuevas estrategias y referencias son información adicional.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: clasificar severidad, componente, equipo responsable y clave de correlación mediante comprensión contextual tanto en el triaje directo como en el registro completo del incidente, sin exigir palabras clave literales.
- **FR-002**: recuperar incidentes históricos similares incluyendo incidentes abiertos y resueltos, con un máximo de tres referencias y un umbral mínimo de similitud de 0.45.
- **FR-003**: continuar la clasificación usando únicamente el reporte original cuando no existan incidentes históricos similares o falle su recuperación (incluido el tiempo agotado de recuperación), sin impedir la clasificación agéntica mientras el proveedor generativo siga disponible.
- **FR-004**: aplicar automáticamente el respaldo determinista, cuando la ruta agéntica esté configurada, ante ausencia de credenciales, error del proveedor generativo, tiempo agotado del proveedor generativo o resultado inválido, sin dejar de responder.
- **FR-005**: exponer la estrategia de clasificación utilizada con los valores `heuristic` (uso directo del clasificador determinista y valor por defecto del contrato de dominio para compatibilidad hacia atrás), `langgraph_agent` (clasificación agéntica exitosa) y `heuristic_fallback` (respaldo automático cuando la ruta agéntica estaba configurada y no pudo completarse, incluida la ausencia de credenciales).
- **FR-006**: exponer `similar_incident_ids` tanto en el triaje directo como en el registro completo, como colección de máximo tres identificadores históricos convertida a lista en las respuestas JSON; cuando la estrategia sea `heuristic_fallback`, la lista es vacía.
- **FR-007**: usar `strategy` en la respuesta del triaje directo y `triage_strategy` en la respuesta del registro completo del incidente, sin confundir esta información con la estrategia de detección de duplicados.
- **FR-008**: preservar todos los campos, comportamientos y contratos existentes de los hitos anteriores; las nuevas estrategias y referencias son información adicional y no sustituyen campos previos.
- **FR-009**: rechazar `incident_id` o `raw_text` vacíos o compuestos exclusivamente por espacios antes de invocar clasificadores o almacenamiento: REST responde HTTP 422, CLI termina con código de salida 1 y MCP devuelve un error controlado.
- **FR-010**: mantener paridad funcional entre REST, CLI y MCP en el triaje directo y en el registro de incidentes, según las operaciones disponibles en cada adaptador.
- **FR-011**: preservar las políticas existentes de SLA, estados, persistencia y detección de duplicados, sin redefinir sus reglas ni sus contratos.
- **FR-012**: la clasificación de respaldo debe producir, para el mismo reporte, un resultado equivalente al que produce el motor determinista vigente, conservando la compatibilidad de los consumidores existentes.
- **FR-013**: las pruebas automatizadas de aceptación deben ser completamente offline, mediante dobles de prueba del modelo generativo y de la recuperación semántica, sin requerir credenciales reales, Internet ni Docker.

### Key Entities

- **Reporte de incidente**: identificador del incidente y texto original del reporte; ambos obligatorios y no vacíos. El texto alimenta la clasificación y no necesariamente se persiste ni se devuelve.
- **Clasificación de triaje**: severidad, componente, equipo responsable, clave de correlación, justificación, proporción de consistencia, estrategia de clasificación y referencias similares.
- **Estrategia de clasificación**: valor observable `heuristic`, `langgraph_agent` o `heuristic_fallback`; se reporta como `strategy` en triaje directo y como `triage_strategy` en el registro.
- **Incidente histórico similar**: incidente abierto o resuelto usado como contexto en la clasificación agéntica, identificado por su identificador y con una similitud que alcanza el umbral mínimo; se expone como lista vacía cuando la estrategia es `heuristic_fallback`.
- **Incidente registrado**: los campos existentes del incidente más la estrategia de triaje y las referencias similares, sin alterar su significado previo.
- **Estrategia de detección de duplicados**: información independiente de la estrategia de clasificación; no se comparte nombre ni significado.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: los cinco escenarios BDD-005-01 a BDD-005-05 pasan con funciones de aceptación `test_bdd_005_*` trazables.
- **SC-002**: el 100% de las respuestas de triaje directo y de registro expone la estrategia correspondiente (`strategy` o `triage_strategy`) y `similar_incident_ids` como lista de cero a tres identificadores.
- **SC-003**: el 100% de los casos que activan respaldo (ausencia de credenciales, error del proveedor, tiempo agotado del proveedor generativo o resultado inválido) devuelve una clasificación completa con estrategia `heuristic_fallback` y `similar_incident_ids` vacío, sin fallar la solicitud.
- **SC-004**: el 100% de las entradas vacías o compuestas solo por espacios se rechaza con HTTP 422 en REST, código de salida 1 en CLI y error controlado en MCP, sin clasificar ni persistir.
- **SC-005**: para las mismas entradas, REST, CLI y MCP devuelven campos de clasificación, estrategia y referencias equivalentes, conservando SLA, estados, persistencia y detección de duplicados.
- **SC-006**: el 100% de las pruebas automatizadas se ejecuta offline sin credenciales reales, Internet ni Docker, y las regresiones de los hitos anteriores continúan pasando.
- **SC-007**: el 100% de los casos con recuperación vacía o fallida (incluido el tiempo agotado de recuperación) continúa la clasificación mientras el proveedor generativo esté disponible, exponiendo `similar_incident_ids` vacío y estrategia `langgraph_agent`; si el proveedor también falla, se aplica `heuristic_fallback` con `similar_incident_ids` vacío.

## Assumptions

- La ruta agéntica se intenta cuando la composición la ha configurado; si está configurada pero no puede completarse (incluida la ausencia de credenciales), se aplica el respaldo determinista con `heuristic_fallback`. Si no se configura ruta agéntica, el triaje usa directamente el clasificador determinista con `heuristic`.
- `heuristic` es el valor por defecto del contrato de dominio para compatibilidad hacia atrás y para el uso directo del clasificador determinista; `heuristic_fallback` se observa cuando la ruta agéntica está configurada y no puede completarse (incluida la ausencia de credenciales que impide inicializar el agente), sustituyéndola por el respaldo automático.
- `similar_incident_ids` se expone tanto en la respuesta de triaje directo como en la de registro completo del incidente.
- Un resultado agéntico inválido es aquel que no cumple el contrato de clasificación: campos obligatorios faltantes, tipos incorrectos o valores fuera del vocabulario de severidad, componente o equipo definido por el dominio.
- `similar_incident_ids` refleja referencias disponibles solo en `langgraph_agent`; en `heuristic_fallback` se expone vacío aunque la recuperación previa haya tenido éxito.
- El motor determinista vigente es la referencia de respaldo; este hito no redefine sus reglas de severidad, componente, equipo ni correlación.
- Las pruebas usan dobles de prueba del proveedor generativo y de la recuperación semántica; no se usan credenciales reales, servicios externos, Internet ni Docker.
- El alcance se limita al triaje directo y al registro de incidentes; no se añaden playbooks, runbooks, funcionalidades de cierre, transiciones de estado ni cambios en SLA, persistencia o detección de duplicados.
- No se establecen métricas de precisión, rendimiento o disponibilidad distintas de los escenarios y criterios definidos por el taller.
- Un tiempo agotado de la recuperación semántica se trata como fallo de recuperación, no como tiempo agotado del modelo; solo este último activa `heuristic_fallback`.
- La garantía de resiliencia cubre fallos del proveedor generativo y de la recuperación semántica; los fallos de persistencia o repositorio se propagan según los contratos existentes y no se convierten en clasificaciones de respaldo.
- Los términos de negocio se corresponden con los campos JSON existentes: severidad → `severity`, componente → `component`, equipo responsable → `recommended_team`, clave de correlación → `duplicate_group_key`, justificación → `rationale` y proporción de consistencia → `consistency_ratio`; se conservan sin renombrar.
- La paridad exige que REST, CLI y MCP invoquen el mismo caso de uso compuesto; la forma concreta de composición e inyección corresponde a `plan.md`.

## Clarifications

### Sesión 2026-12-01 — Ambigüedades materiales resueltas por revisión humana

- **A-005-01 — Estrategia ante ausencia de credenciales**: RESUELTA. `heuristic_fallback` solo se observa cuando la ruta agéntica estaba configurada y el agente falló (credenciales ausentes, error del proveedor, tiempo agotado del proveedor generativo o resultado inválido). `heuristic` permanece como valor por defecto del contrato de dominio y para el uso directo del clasificador determinista. `langgraph_agent` se observa solo ante clasificación agéntica exitosa.
- **A-005-02 — Referencias en el registro**: RESUELTA. `similar_incident_ids` se expone tanto en la respuesta del triaje directo como en la del registro completo del incidente, como lista de cero a tres identificadores.
- **A-005-03 — Definición de resultado agéntico inválido**: RESUELTA. Se considera inválido únicamente el resultado que incumple el contrato de clasificación (campos obligatorios faltantes, tipos incorrectos o valores fuera del vocabulario de severidad, componente o equipo). Un resultado formalmente válido pero incoherente con el reporte no se trata como inválido en este hito.
- Q: ¿Qué debe contener `similar_incident_ids` cuando la recuperación de históricos tiene éxito pero se activa `heuristic_fallback`? (A-005-04) → A: Lista vacía en todo fallback; el respaldo determinista no usa referencias históricas.
- Q: ¿Cómo se trata un tiempo agotado de la recuperación semántica? (A-005-05) → A: Como fallo de recuperación; continuar la clasificación agéntica con el reporte original y `similar_incident_ids` vacío, sin activar `heuristic_fallback`.
