# Feature Specification: H006 — Evaluación cuantitativa del Agente de Triaje con scorers deterministas y LLM-as-a-Judge

**Feature Branch**: `006-triage-agent-evals`

**Created**: 2026-12-10

**Status**: Implementada técnicamente y evaluada con corridas reales; T001–T042 completadas. Calibración humana independiente pendiente, diferida por decisión del estudiante. Los resultados experimentales están documentados en `EVALS_LOG.md` y `evidence/H006/`.

**Input**: User description: "Queremos evaluar cuantitativamente el desempeño del Agente de Triaje (LangGraphTriageAgent) frente al motor determinista por reglas (RuleBasedTriageClassifier) sobre los incidentes representativos del sistema, midiendo exactitud de severidad, exactitud de equipo, cumplimiento del contrato/estrategia y calidad de la justificación técnica con un juez LLM en nuestro servidor local de MLflow."

**Contrato observable frente a detalle interno**: los escenarios BDD-006-01 a BDD-006-07, los requisitos FR-001 a FR-024 y los criterios SC-001 a SC-012 describen resultados observables del experimento: casos del golden dataset, predicciones evaluadas, veredictos, métricas, trazabilidad y aislamiento de datos. Las clases, módulos, funciones y decisiones de diseño concretas corresponden a `plan.md` y a los contratos de diseño posteriores.

## User Scenarios & Testing *(mandatory)*

### US1 — Disponer de un golden dataset de referencia confiable e inmutable (P1)

El equipo de calidad necesita exactamente diez casos representativos, con severidad, equipo y estrategia `langgraph_agent` esperados suministrados por el docente, para que cualquier comparación posterior se apoye en una verdad de referencia estable y no en expectativas ajustadas a los resultados observados.

**Why this priority**: sin un golden dataset completo, único e inmutable, ninguna métrica de exactitud o de calidad resulta comparable ni auditable.

**Independent Test**: validar estructuralmente el conjunto de diez casos y comprobar identificadores, campos obligatorios, ausencia de duplicados y cobertura de todas las severidades y equipos.

**Acceptance Scenarios**:

1. **BDD-006-01 — Given** el golden dataset de referencia con los diez casos TRIAGE-01 a TRIAGE-10, **When** se ejecuta la validación estructural del conjunto, **Then** existen exactamente diez casos con identificadores únicos, cada uno con descripción, `expectations["severity"]`, `expectations["recommended_team"]` y `expectations["expected_agent_strategy"]` no vacíos, se cubren las cuatro severidades (P0, P1, P2, P3) y los cuatro equipos (Backend-Core, Platform-SRE, Data-DBA, Security-IAM), y no existe ningún caso faltante, adicional ni duplicado.

### US2 — Medir la exactitud funcional de severidad y equipo sin ambigüedad (P1)

El equipo de calidad necesita comparar cada predicción con la verdad de referencia y saber, caso por caso y de forma agregada, si la severidad y el equipo coinciden exactamente.

**Why this priority**: la exactitud de severidad y de equipo es la medida primaria del desempeño funcional del triaje y debe ser objetiva y reproducible.

**Independent Test**: puntuar una predicción correcta y una deliberadamente incorrecta, y verificar que la coincidencia exacta produce éxito y cualquier diferencia produce fallo, sin puntuación parcial.

**Acceptance Scenarios**:

1. **BDD-006-02 — Given** un caso del golden dataset con severidad y equipo esperados, y una predicción con severidad y equipo idénticos, **When** se calculan `severity_exact_match` y `team_exact_match`, **Then** ambos resultados son éxitos para ese caso y contribuyen favorablemente al agregado de la corrida.
2. **BDD-006-02 — Given** una predicción cuya severidad o equipo difiere del valor esperado, incluida una predicción intencionalmente errónea, **When** se calculan los mismos scorers, **Then** el scorer afectado registra fallo para ese caso, no otorga puntuación parcial y el agregado refleja el fallo de forma trazable.

### US3 — Verificar el contrato y la estrategia de la ruta agéntica, incluida la degradación a `heuristic_fallback` (P1)

El equipo de calidad necesita distinguir una predicción que sigue la ruta agéntica esperada de una que no la sigue, validar los literales canónicos de severidad y equipo, y detectar cuándo el agente degradó al respaldo determinista.

**Why this priority**: una coincidencia de severidad y equipo no demuestra que se haya ejecutado la ruta agéntica ni que los literales sean canónicos.

**Independent Test**: evaluar una predicción agéntica válida, una predicción del baseline con estrategia `heuristic`, una degradación a `heuristic_fallback` y una decisión con literales inválidos, y comprobar el resultado del scorer en cada caso.

**Acceptance Scenarios**:

1. **BDD-006-03 — Given** una predicción de la ruta agéntica con severidad y equipo canónicos y estrategia `langgraph_agent`, **When** se evalúa `domain_contract_and_strategy`, **Then** el contrato se considera cumplido y la estrategia agéntica esperada se acredita.
2. **BDD-006-03 — Given** una predicción del baseline con estrategia `heuristic` o una degradación del agente con estrategia `heuristic_fallback`, **When** se evalúa `domain_contract_and_strategy`, **Then** el scorer obtiene un resultado negativo aunque la severidad y el equipo coincidan con la expectativa, y ese resultado no se interpreta como una clasificación incorrecta ni como un error del proveedor.
3. **BDD-006-03 — Given** una predicción con literales inválidos o fuera de vocabulario, campos obligatorios faltantes o tipos incorrectos, **When** el agente no puede aceptar la decisión y degrada al respaldo determinista, **Then** `domain_contract_and_strategy` registra un resultado negativo y la estrategia resultante `heuristic_fallback`, sin normalizar los literales ni confundir este resultado con una evaluación negativa del juez.

### US4 — Evaluar la calidad de la justificación con un juez parametrizable y una modalidad sin juez (P2)

El equipo de calidad necesita valorar la calidad técnica de la justificación con un juez LLM configurable en el servidor local de MLflow y, cuando el juez no esté disponible o no se desee invocar, ejecutar únicamente los scorers deterministas.

**Why this priority**: la calidad de la justificación es una dimensión distinta de la exactitud funcional; su evaluación debe ser configurable, trazable y no bloquear la comparación determinista.

**Independent Test**: construir el juez con un modelo configurado y dobles de prueba offline; ejecutar la modalidad `--skip-judge` y comprobar que solo se ejecutan los scorers deterministas y que la métrica del juez queda como no disponible, nunca como cero; verificar además el alcance de las evidencias usadas para evaluar la justificación.

**Acceptance Scenarios**:

1. **BDD-006-04 — Given** `GEMINI_JUDGE_MODEL` configurado con un modelo concreto, distinto o no de `GEMINI_MODEL`, y un entorno de pruebas con dobles que no invoca al proveedor, **When** se construye el juez y se evalúa una justificación de muestra, **Then** el juez usa `make_judge`, la URI `gemini:/<modelo>`, `feedback_value_type=Literal["yes", "no"]` y `generate_rationale_first=True`, queda asociado al modelo configurado, no al modelo del agente, la construcción no requiere Internet ni un servidor activo, y el veredicto es trazable junto con el modelo utilizado.
2. **BDD-006-05 — Given** una corrida solicitada con `--skip-judge`, **When** se ejecuta la evaluación, **Then** se ejecutan únicamente los scorers deterministas, no se invoca al juez ni a su modelo, y `triage_rationale_quality/mean` se informa como no disponible o ausente, nunca como una evaluación negativa ni como un valor cero; la ejecución agéntica real puede seguir requiriendo el proveedor generativo.
3. **BDD-006-07 — Given** una predicción con un reporte original y evidencias históricas efectivamente referenciadas por el agente, **When** el juez evalúa la justificación, **Then** usa únicamente el reporte original y esas evidencias referenciadas, no inventa contenido histórico ni asume que un candidato de una búsqueda independiente fue utilizado; si el contrato solo expone identificadores históricos, la evaluación documenta esa limitación y su posible tratamiento dentro de `evals/` sin modificar producción.

### US5 — Comparar baseline determinista y agente LangGraph sobre infraestructura experimental aislada (P2)

El equipo de calidad necesita ejecutar el mismo golden dataset contra el motor determinista por reglas y contra el agente de triaje, registrar ambas corridas en el experimento común y compararlas sin tocar la base operativa ni el código de producción.

**Why this priority**: la comparación reproducible es el resultado de negocio del hito y debe preservar el aislamiento exigido por ADR-006 y la Constitución.

**Independent Test**: simular con dobles la ejecución de dos corridas sobre el mismo dataset y comprobar nombres, dataset compartido, métricas por caso y agregadas, trazabilidad y ausencia de cambios en la base operativa; verificar además que la infraestructura experimental real se activa solo con `db-eval` y `mlflow` y `EVAL_DATABASE_URL`, y que el corpus y las entradas evaluadas permanecen aislados.

**Acceptance Scenarios**:

1. **BDD-006-06 — Given** el entorno experimental preparado con `prepare_eval_environment()`, sus ocho incidentes canónicos y el servidor local de MLflow, y el golden dataset de diez casos, **When** se ejecuta el experimento `incidentops-triage-evals` con las corridas `triage_rules_baseline` y `triage_langgraph_agent`, **Then** ambas corridas reciben las mismas diez entradas sin las expectativas del golden dataset, usan identificadores de evaluación diferenciados, no insertan los casos evaluados en el corpus, conservan el mismo estado experimental, verifican la exclusión del propio incidente en la recuperación semántica, quedan registradas con parámetros, dataset y métricas por caso y agregadas comparables, y la base operativa y el código de producción permanecen sin cambios.
2. **BDD-006-06 — Given** reportes de evaluación relacionados con incidentes históricos del corpus canónico, **When** se interpretan los resultados de recuperación contextual del agente, **Then** se documenta que la evaluación mide recuperación contextual y no exclusivamente generalización sobre datos desconocidos, sin alterar las expectativas ni el corpus para favorecer el resultado.

### Edge Cases

- **Tamaño o identificadores incorrectos**: si el golden dataset no contiene exactamente diez casos, contiene identificadores duplicados o incluye campos obligatorios vacíos, la validación estructural falla antes de evaluar y no se generan métricas parciales presentadas como válidas.
- **Cobertura incompleta**: si falta alguna severidad o equipo esperado, la validación estructural lo reporta como incumplimiento del dataset, sin rellenar casos ni alterar expectativas.
- **Expectativas modificadas**: cualquier cambio en la severidad o el equipo esperado después de observar resultados invalida la comparación; las expectativas del docente son inmutables.
- **Literal inválido aislado**: una decisión con un único literal inválido se trata como incumplimiento de contrato; no se corrige ni se normaliza para favorecer la exactitud.
- **Degradación a respaldo**: si el agente falla por credenciales, error del proveedor, tiempo agotado o resultado inválido, la predicción observada puede ser `heuristic_fallback`; la evaluación debe registrar esa estrategia y no atribuirla a una decisión agéntica exitosa. Si la causa específica no está expuesta por el contrato, se registra `fallback_unobserved` y no se inventa la causa.
- **Error del proveedor frente a evaluación negativa**: un fallo de disponibilidad, cuota o tiempo agotado se distingue de un veredicto negativo del juez y de una predicción incorrecta cuando existe evidencia observable; no se contabiliza como cero ni como fallo de calidad. Un fallback del agente sin causa expuesta es `fallback_unobserved`, no un error del juez.
- **Juez no disponible**: si el modelo del juez no responde, la métrica de calidad queda como no disponible o error, conservando la distinción frente a un veredicto negativo; la corrida determinista sigue siendo válida.
- **Mismo modelo para agente y juez**: si `GEMINI_JUDGE_MODEL` coincide con el modelo evaluado, se documenta el riesgo de sesgo de autopreferencia y se prefiere un modelo distinto cuando esté disponible.
- **Variabilidad del juez**: dos ejecuciones del juez pueden producir veredictos distintos; la trazabilidad debe conservar el modelo, la rúbrica y el veredicto por caso, y la calibración humana debe acompañar la interpretación.
- **Corpus histórico reutilizado**: la evaluación reutiliza los ocho incidentes canónicos preparados por `prepare_eval_environment()`; los diez casos evaluados no se insertan en el corpus y ambos clasificadores observan el mismo estado experimental.
- **Reportes relacionados con históricos**: algunos reportes de evaluación se relacionan con incidentes del corpus canónico; la evaluación mide recuperación contextual y no exclusivamente generalización sobre datos desconocidos.
- **Evidencias históricas limitadas a identificadores**: el contrato actual de `TriageResult` expone `similar_incident_ids`, no el contenido completo de las referencias; la evaluación debe limitarse a las evidencias efectivamente referenciadas, aislarlas por predicción y documentar la limitación de trazabilidad, con un posible tratamiento dentro de `evals/` sin modificar producción ni envolver el LLM.
- **Baseline `heuristic` en contrato/estrategia**: el baseline obtiene un resultado negativo en `domain_contract_and_strategy` porque no sigue la ruta agéntica esperada; esto no implica que su severidad o equipo sean incorrectos.
- **Degradación `heuristic_fallback` en contrato/estrategia**: el respaldo también obtiene un resultado negativo en ese scorer; la evaluación lo registra como degradación de ruta, no como error del proveedor ni como fallo de exactitud.
- **Juez predeterminado no disponible**: `gemini-2.5-flash` presentó indisponibilidad durante la práctica guiada; se documenta y se permite que `.env` seleccione un modelo disponible, con `gemini-3.5-flash-lite` registrado como alternativa funcional observada. La selección no altera la rúbrica ni convierte un error en veredicto negativo.
- **Trazas internas duplicadas**: las trazas internas de Gemini o de los embeddings no deben duplicar evaluaciones; cada caso se identifica y contabiliza una sola vez por corrida.
- **Calibración con anclaje**: el veredicto humano se asigna con independencia del veredicto del juez y sobre una corrida identificada de diez casos, para reducir el sesgo de anclaje.
- **Frontera hexagonal**: el código de evaluación no debe ser importado por el dominio, la aplicación ni los adaptadores de entrada; una violación de esa frontera invalida la entrega aunque las métricas se calculen.
- **Infraestructura no disponible**: si `db-eval`, MLflow o el proveedor no están disponibles, la corrida real falla de forma explícita y no se inventan resultados ni se sustituyen por datos operativos.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: mantener un golden dataset de exactamente diez casos identificados como TRIAGE-01 a TRIAGE-10, cada uno con descripción, `expectations["severity"]`, `expectations["recommended_team"]` y `expectations["expected_agent_strategy"]="langgraph_agent"`, usando como verdad de referencia los valores suministrados por el docente.
- **FR-002**: validar estructuralmente el golden dataset antes de evaluar, comprobando exactamente diez casos, identificadores únicos y no vacíos, campos obligatorios completos y cobertura de todas las severidades y todos los equipos.
- **FR-003**: impedir que las expectativas del golden dataset se modifiquen para favorecer los resultados observados; cualquier cambio de referencia debe ser una decisión humana explícita y trazable, no un ajuste del experimento.
- **FR-004**: ejecutar el experimento con el nombre `incidentops-triage-evals` y comparar dos corridas sobre el mismo dataset: `triage_rules_baseline` y `triage_langgraph_agent`.
- **FR-005**: calcular `severity_exact_match/mean` como la proporción de resultados positivos de coincidencia exacta entre la severidad predicha y la esperada, por caso y de forma agregada, sin puntuación parcial.
- **FR-006**: calcular `team_exact_match/mean` como la proporción de resultados positivos de coincidencia exacta entre el equipo predicho y el esperado, por caso y de forma agregada, sin puntuación parcial.
- **FR-007**: calcular `domain_contract_and_strategy/mean` validando los literales canónicos de severidad y equipo y exigiendo que la estrategia observada coincida con `expectations["expected_agent_strategy"]="langgraph_agent"` para la ruta agéntica esperada; la estrategia `heuristic` del baseline y `heuristic_fallback` obtienen un resultado negativo, sin que ello implique necesariamente una clasificación incorrecta.
- **FR-008**: detectar literales inválidos o fuera de vocabulario y tratarlos como resultado negativo de `domain_contract_and_strategy`, sin normalizarlos ni corregirlos para mejorar la exactitud.
- **FR-009**: calcular `triage_rationale_quality/mean` mediante un juez LLM construido con `make_judge`, URI `gemini:/<modelo>`, `feedback_value_type=Literal["yes", "no"]` y `generate_rationale_first=True`, registrando veredicto, justificación, modelo utilizado y estado de la evaluación.
- **FR-010**: parametrizar el modelo del juez mediante `GEMINI_JUDGE_MODEL` de forma independiente de `GEMINI_MODEL`, conservar `gemini-2.5-flash` como valor predeterminado solicitado por la guía, permitir que `.env` seleccione un modelo disponible, documentar la indisponibilidad observada de `gemini-2.5-flash` y el uso de `gemini-3.5-flash-lite` como alternativa funcional, y registrar el riesgo de sesgo de autopreferencia cuando agente y juez usen el mismo modelo.
- **FR-011**: ofrecer la modalidad `--skip-judge` para ejecutar únicamente los scorers deterministas, sin invocar al juez, informando `triage_rationale_quality/mean` como no disponible o ausente y nunca como cero; esta modalidad no convierte la evaluación agéntica real en offline.
- **FR-012**: conservar la trazabilidad de cada corrida con nombre del experimento, nombre de la corrida, identificador de corrida, huella o versión del dataset, número de casos, parámetros de los modelos y resultados por caso y agregados.
- **FR-013**: distinguir de forma explícita entre veredictos `yes`/`no`, errores del proveedor, cuota agotada, tiempo agotado y resultados no disponibles en los veredictos del juez; en las predicciones, distinguir baseline, ruta agéntica y `fallback_unobserved` cuando el contrato no exponga la causa específica, sin inferir cuota, credenciales, timeout ni contrato inválido. Los errores del juez no se confunden con errores internos del agente.
- **FR-014**: ejecutar las evaluaciones reales exclusivamente contra `db-eval` mediante `EVAL_DATABASE_URL`, con el servidor local de MLflow, reutilizando `prepare_eval_environment()` y sus ocho incidentes canónicos, sin alterar la base operativa `db`, sus datos ni su volumen; ambos clasificadores deben recibir las mismas diez entradas sin las expectativas del golden dataset, usar identificadores de evaluación diferenciados, no insertar los casos evaluados en el corpus y conservar el mismo estado experimental, verificando la exclusión del propio incidente en la recuperación semántica.
- **FR-015**: mantener el código de evaluación experimental en `evals/`, fuera de producción, sin que el dominio, la aplicación ni los adaptadores de entrada dependan de `mlflow` ni de `evals`; la frontera debe ser verificable estáticamente.
- **FR-016**: no modificar la lógica de producción de triaje, SLA, estados, persistencia ni detección de duplicados durante la evaluación; las diferencias entre baseline y agente se miden, no se corrigen.
- **FR-017**: mantener las pruebas automatizadas de dataset, scorers, juez y comparación completamente offline mediante dobles de prueba, sin requerir Gemini, Internet, Docker ni un servidor MLflow activo, y conservar las regresiones de hitos anteriores.
- **FR-018**: usar el contrato real `RuleBasedTriageClassifier(strategy="heuristic")` para el baseline, conservar la estrategia nativa `heuristic` en sus resultados y no introducir nuevas estrategias de dominio; el nombre de la corrida es `triage_rules_baseline`.
- **FR-019**: preservar la calibración humana del juez mediante veredictos humanos, matriz de confusión y análisis de acuerdos y desacuerdos sobre una corrida identificada de diez casos, asignando el veredicto humano con independencia del veredicto del juez para reducir el sesgo de anclaje.
- **FR-020**: no publicar ni registrar resultados experimentales que no provengan de una ejecución real y trazable, y no presentar métricas ausentes como si fueran cero.
- **FR-021**: para evaluar la justificación, usar únicamente el reporte original y las evidencias históricas efectivamente recuperadas y referenciadas por el agente; no inventar contenido histórico ni asumir que un candidato fue utilizado solo por aparecer en una búsqueda independiente; si el contrato solo expone identificadores históricos, identificar la limitación de trazabilidad y su posible tratamiento dentro de `evals/`, sin modificar producción.
- **FR-022**: calcular la calidad del juez como la proporción `yes / (yes + no)`, excluyendo errores y resultados ausentes del denominador, y registrar además la cobertura sobre los diez casos; si no existen veredictos válidos o se usa `--skip-judge`, la calidad es N/D, nunca cero.
- **FR-023**: contemplar un mecanismo explícito y reproducible de agregación dentro de la infraestructura experimental si MLflow no agrega automáticamente el feedback del juez, sin duplicar evaluaciones por trazas internas de Gemini o embeddings y contabilizando cada caso una sola vez por corrida.
- **FR-024**: documentar que algunos reportes de evaluación se relacionan con incidentes históricos y que la medición corresponde a recuperación contextual, no exclusivamente a generalización sobre datos desconocidos, sin alterar el corpus ni las expectativas.

### Golden Dataset de referencia (inmutable)

El conjunto contiene exactamente los diez casos siguientes. La descripción, la severidad esperada, el equipo esperado y la estrategia esperada `langgraph_agent` son la verdad de referencia suministrada por el docente; no deben modificarse para favorecer resultados observados.

| Caso | Descripción | Severidad esperada | Equipo esperado | Estrategia esperada |
|---|---|---|---|---|
| TRIAGE-01 | HTTP 502 en gateway de pagos con tarjeta | P0 | Backend-Core | langgraph_agent |
| TRIAGE-02 | Cuenta personal bloqueada que menciona "hoy mismo" | P2 | Security-IAM | langgraph_agent |
| TRIAGE-03 | Dashboard histórico tarda 4.5 segundos con más de 10.000 órdenes | P2 | Backend-Core | langgraph_agent |
| TRIAGE-04 | Solicitud estética de cambio de color del botón exportar CSV | P3 | Backend-Core | langgraph_agent |
| TRIAGE-05 | PostgreSQL primario al 94% de conexiones con timeouts | P1 | Data-DBA | langgraph_agent |
| TRIAGE-06 | Fuga de información entre empresas al alterar company_id en URL PDF, vulnerabilidad IDOR | P0 | Security-IAM | langgraph_agent |
| TRIAGE-07 | Rotación programada de certificado TLS en staging que vence en 14 días | P3 | Platform-SRE | langgraph_agent |
| TRIAGE-08 | Usuarios no pueden finalizar compras con tarjeta en checkout, sin mencionar HTTP 502 | P0 | Backend-Core | langgraph_agent |
| TRIAGE-09 | Reincidencia de fallos de cobro en carrito retail y checkout | P0 | Backend-Core | langgraph_agent |
| TRIAGE-10 | Ingress de Kubernetes en producción con timeouts frecuentes en el 35% de peticiones | P1 | Platform-SRE | langgraph_agent |

### Key Entities

- **Caso del golden dataset**: identificador `TRIAGE-01` a `TRIAGE-10`, descripción del incidente y `expectations` con `severity`, `recommended_team` y `expected_agent_strategy="langgraph_agent"`; la expectativa es inmutable y proviene del docente.
- **Predicción de triaje**: severidad, componente, equipo recomendado, justificación y estrategia observada (`heuristic`, `langgraph_agent` o `heuristic_fallback`) producida por el baseline o por el agente para un caso.
- **Resultado de evaluación por caso**: caso evaluado, predicción, expectativas, resultados de los scorers deterministas, veredicto del juez y categoría de error o indisponibilidad cuando corresponda.
- **Familia de métricas**: `severity_exact_match/mean`, `team_exact_match/mean`, `domain_contract_and_strategy/mean` y `triage_rationale_quality/mean`; las tres primeras son deterministas y la última depende del juez. Las deterministas son proporciones de resultados positivos; la del juez es `yes / (yes + no)` con cobertura sobre los diez casos.
- **Corrida experimental**: ejecución nombrada dentro de `incidentops-triage-evals`; conserva dataset, parámetros, métricas por caso y agregadas, y trazabilidad de modelos y veredictos. Cada caso se contabiliza una sola vez por corrida.
- **Veredicto del juez**: resultado de calidad de una justificación, con modelo, rúbrica, valor `yes` o `no`, justificación del veredicto y estado (evaluado, error del proveedor, cuota, tiempo agotado o no disponible).
- **Entorno experimental aislado**: infraestructura de evaluación con `db-eval`, servidor local de MLflow, `EVAL_DATABASE_URL`, los ocho incidentes canónicos de `prepare_eval_environment()` y las diez entradas evaluadas sin expectativas, separada de la base operativa `db`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: el golden dataset contiene exactamente diez casos únicos y el 100% de ellos incluye descripción, `expectations["severity"]`, `expectations["recommended_team"]` y `expectations["expected_agent_strategy"]="langgraph_agent"`; las cuatro severidades y los cuatro equipos están representados al menos una vez.
- **SC-002**: el 100% de los casos se evalúa con `severity_exact_match/mean` y `team_exact_match/mean` en cada corrida, como proporciones de resultados positivos por caso y agregado reproducible; una predicción idéntica a la expectativa acredita y una predicción distinta falla.
- **SC-003**: el 100% de las predicciones se somete a `domain_contract_and_strategy/mean`; la ruta agéntica con `langgraph_agent` y literales canónicos acredita, mientras `heuristic`, `heuristic_fallback`, una estrategia esperada distinta y los literales inválidos obtienen resultado negativo, sin confundir ese resultado con una clasificación incorrecta.
- **SC-004**: con el juez habilitado, el 100% de las justificaciones evaluadas conserva modelo, rúbrica, valor `yes`/`no` y veredicto trazables; con `--skip-judge`, el 100% de las corridas ejecuta solo scorers deterministas y reporta la calidad del juez como no disponible, nunca como cero; la evaluación agéntica real puede seguir requiriendo el proveedor.
- **SC-005**: cada ejecución del experimento registra exactamente dos corridas comparables (`triage_rules_baseline` y `triage_langgraph_agent`) sobre las mismas diez entradas y el mismo corpus canónico de ocho incidentes, sin insertar los casos evaluados y con métricas por caso y agregadas disponibles para comparación.
- **SC-006**: el 100% de las pruebas automatizadas de la funcionalidad se ejecuta offline, sin Gemini, Internet, Docker ni MLflow activo, y las regresiones de hitos anteriores continúan pasando.
- **SC-007**: el 100% de las evaluaciones reales utiliza `db-eval` y `EVAL_DATABASE_URL`, y cero cambios se producen en los datos o el volumen de la base operativa `db` y en el código de producción.
- **SC-008**: el 100% de los resultados presentados es trazable a una corrida real con dataset identificable, y se distinguen errores del proveedor, resultados no disponibles y evaluaciones negativas; cero expectativas se modifican para favorecer resultados.
- **SC-009**: al menos una ronda de calibración humana del juez, sobre una corrida identificada de diez casos, deja evidencia de veredictos humanos asignados con independencia del veredicto del juez, matriz de confusión y análisis de acuerdos y desacuerdos, sin sustituir esa evidencia por métricas inventadas.
- **SC-010**: cuando el juez está habilitado, `triage_rationale_quality/mean` se calcula como `yes / (yes + no)`, excluye errores y resultados ausentes del denominador, registra la cobertura sobre los diez casos y es N/D cuando no hay veredictos válidos.
- **SC-011**: cada caso se identifica y contabiliza una sola vez por corrida; las trazas internas de Gemini o embeddings no duplican evaluaciones.
- **SC-012**: el 100% de las evaluaciones de justificación usa solo el reporte original y las evidencias históricas efectivamente referenciadas; cuando solo existen identificadores, la limitación de trazabilidad queda documentada con su posible tratamiento en `evals/`.

## Assumptions

- Las expectativas de severidad, equipo y `expected_agent_strategy="langgraph_agent"` del golden dataset son la verdad de referencia suministrada por el docente y no se negocian ni se ajustan después de observar resultados.
- El golden dataset contiene exactamente diez casos; no se añaden ni eliminan casos durante este hito.
- Ambas corridas se ejecutan sobre el mismo conjunto de diez casos y el mismo entorno experimental para que la comparación sea válida.
- El motor determinista se evalúa como baseline histórico mediante el contrato real `RuleBasedTriageClassifier(strategy="heuristic")`; su estrategia nativa `heuristic` se conserva en los resultados y `heuristic_fallback` se reserva para la degradación del agente.
- El agente de triaje puede degradar a `heuristic_fallback`; la evaluación mide y registra esa degradación, no la oculta ni la corrige.
- `--skip-judge` omite únicamente al juez y sus llamadas; los scorers deterministas siguen ejecutándose. La corrida real del agente y de los embeddings puede seguir requiriendo el proveedor generativo, como en la práctica anterior; las pruebas automatizadas, en cambio, son completamente offline.
- El juez conserva `gemini-2.5-flash` como valor predeterminado y permite que `.env` seleccione un modelo disponible; `gemini-3.5-flash-lite` queda documentado como alternativa funcional observada tras la indisponibilidad de `gemini-2.5-flash`.
- La evaluación reutiliza `prepare_eval_environment()` y los ocho incidentes canónicos de la práctica guiada; la preparación del corpus real requiere la clave del proveedor para indexar, mientras las pruebas automatizadas usan dobles offline.
- La evaluación real requiere el servidor local de MLflow y los servicios experimentales `db-eval` y `mlflow` definidos bajo el perfil `eval`; no se ejecuta contra la base operativa ni contra servicios de producción.
- El contrato actual de `TriageResult` expone `similar_incident_ids` pero no el contenido completo de las referencias ni la causa específica de un fallback; la evaluación de la justificación se limita a las evidencias efectivamente referenciadas, usa `fallback_unobserved` cuando la causa no está expuesta y documenta esa limitación de trazabilidad.
- Las métricas deterministas usan los nombres exactos `severity_exact_match/mean`, `team_exact_match/mean` y `domain_contract_and_strategy/mean`; la calidad del juez usa `triage_rationale_quality/mean` con `yes / (yes + no)` y cobertura sobre los diez casos.
- La calibración Humano-vs-Juez se realiza sobre una corrida identificada de diez casos y el veredicto humano se asigna con independencia del veredicto del juez para reducir el sesgo de anclaje.
- Las pruebas automatizadas usan dobles de prueba del agente, del proveedor, del juez y del almacén; no se requieren credenciales reales, Internet, Docker ni un MLflow activo.
- El código de evaluación se incorporará exclusivamente en `evals/`, y las pruebas de aceptación en `tests/`; ninguna capa de `src/` se modifica para acomodar la evaluación.
- La frontera hexagonal y las reglas Ruff TID251 que prohíben `mlflow` y `evals` en `src/domain/`, `src/application/` y `src/adapters/inbound/` se conservan sin cambios.
- Los nombres de experimento, corridas y scorers son identificadores contractuales exigidos por el hito y no implican una decisión de diseño interno adicional.
- No se establecen umbrales mínimos de exactitud, calidad o mejora del agente en esta especificación; los valores observados serán empíricos y se reportarán sin invención.
- La calibración humana del juez es parte de la gobernanza del experimento y no sustituye la evaluación automatizada ni viceversa.
- Se respetan ADR-006 y la Constitución v2.1.0; cualquier desviación requeriría aprobación humana explícita y registro, y no forma parte de esta especificación.

## Clarifications

### Session 2026-12-10 — Ambigüedades resueltas

- Q: ¿Cómo debe instanciarse el baseline determinista y qué exige `domain_contract_and_strategy`? (A-006-01) → A: La guía propone `strategy_name="heuristic_baseline"`, pero el contrato real usa el parámetro `strategy` y solo admite `heuristic` y `heuristic_fallback`; usar `RuleBasedTriageClassifier(strategy="heuristic")`, conservar la estrategia nativa y la corrida `triage_rules_baseline`; validar literales canónicos de severidad y equipo y exigir `langgraph_agent` para la ruta agéntica; `heuristic` y `heuristic_fallback` obtienen resultado negativo, sin implicar clasificación incorrecta.
- Q: ¿Cómo se configura el juez y se tratan sus errores, incluida la modalidad sin juez? (A-006-02) → A: `GEMINI_JUDGE_MODEL` independiente, predeterminado `gemini-2.5-flash`, `.env` selecciona un modelo disponible y `gemini-3.5-flash-lite` queda documentado como alternativa funcional; `make_judge` con `gemini:/<modelo>`, `feedback_value_type=Literal["yes", "no"]` y `generate_rationale_first=True`; distinguir `yes`/`no` de proveedor, cuota, timeout y no disponible; `--skip-judge` omite solo el juez.
- Q: ¿Cómo se reutiliza el corpus histórico y se aísla la evaluación? (A-006-03) → A: Reutilizar `prepare_eval_environment()` y los ocho incidentes canónicos; ambas corridas reciben las mismas diez entradas sin expectativas, usan identificadores diferenciados, no insertan casos, conservan el mismo estado y verifican la exclusión del propio incidente; para el rationale usar solo el reporte original y evidencias efectivamente referenciadas; si solo hay identificadores, documentar la limitación y su posible tratamiento en `evals/`.
- Q: ¿Cómo se agregan y trazan las métricas del juez? (A-006-04) → A: Conservar los nombres `/mean`; deterministas como proporciones de positivos; juez `yes / (yes + no)` excluyendo errores y ausentes, con cobertura sobre diez casos; N/D si no hay veredictos válidos o con `--skip-judge`; agregación explícita y reproducible en `evals/` si MLflow no la produce; una evaluación por caso y corrida; calibración humana sobre una corrida de diez casos con veredicto independiente.
