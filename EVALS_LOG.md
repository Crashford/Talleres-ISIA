# Bitácora de Evaluación de Agentes (*Graders & Evals*) — Semana 4 (`EVALS_LOG.md`)

| Campo | Valor |
| --- | --- |
| Estudiante | Yeison Forero |
| Fecha | 2026-12-11 |
| Modelo del agente | `gemini-3.5-flash-lite` |
| Modelo del juez | `gemini-3.5-flash-lite` |
| Modelo de embeddings | `gemini-embedding-001` |
| Servidor MLflow | `http://localhost:5000` |
| Experimento de deduplicación | `incidentops-dedup-evals` |
| Experimento de triaje | `incidentops-triage-evals` |
| Rúbrica del juez | `h006-v1` |

> **Criterio de evidencia.** La implementación técnica y las evaluaciones experimentales de H006 finalizaron. Esta bitácora usa las corridas reales registradas en MLflow y las evidencias conservadas en `evidence/H006/`. No se repitieron corridas, no se volvió a invocar a Gemini, no se resembró `db-eval`, no se editaron métricas históricas y no se borraron trazas. La recuperación de veredictos del juez fue de solo lectura desde `trace.info.assessments`. El estudiante decidió diferir la calibración humana independiente para una actividad posterior y publicar el estado técnico actual.

---

## 1. Comparación Cuantitativa: *Baseline* Determinista vs. Agentes LangGraph (MLflow 3)

La comparación usa el mismo dataset en ambas corridas y la infraestructura experimental aislada: `db-eval` en PostgreSQL `127.0.0.1:5433`, base `incidentops_eval`, y MLflow local en `http://localhost:5000`. El corpus canónico contiene ocho incidentes (`INC-1001`, `INC-1002`, `INC-1003`, `INC-1004`, `INC-1005`, `INC-1007`, `INC-1009`, `INC-1010`) y ocho registros de embeddings. Ningún caso `TRIAGE-*` se insertó en el corpus.

### 1.1 Deduplicación (`incidentops-dedup-evals` — 8 casos)

**Corridas de referencia**

| Corrida | Run ID | Estado | Trazas |
| --- | --- | --- | --- |
| `dedup_heuristic_baseline` | `b645faab8c1f47cfb903717f926027e4` | FINISHED | 8 |
| `dedup_langgraph_agent` | `52f1d9b9b105468d8cac294a2c13a0c6` | FINISHED | 16 (8 casos + 8 trazas internas) |

Ambas corridas comparten el dataset `dedup_golden.json` con SHA-256 `b8667919cf692fd1a79f5915b9cb8954551c5001f1e79f4026058d8dfa1f4284`, `case_count=8`, `agent_model=gemini-3.5-flash-lite`, `embedding_model=gemini-embedding-001` y `judge_model=gemini-3.5-flash-lite`.

**Métricas comparativas**

| Corrida | `duplicate_decision_exact/mean` | `short_circuit_strategy/mean` | `dedup_rationale_groundedness/mean` | Observaciones Clave por Caso |
| --- | ---: | ---: | ---: | --- |
| `dedup_heuristic_baseline` | 87.5% | 0% | 75% | Omitió el duplicado en `DEDUP-04`. |
| `dedup_langgraph_agent` | 100% | 37.5% | 75% | Detectó el duplicado en `DEDUP-04`. En `DEDUP-07` usó el agente completo cuando se esperaba un cortocircuito. |

Las dos primeras métricas están persistidas en MLflow. La tercera no aparece como agregado automático en las métricas de la corrida; se calculó, sin volver a invocar al proveedor, a partir de los `Feedback` de `dedup_rationale_groundedness` almacenados en las trazas: 6 `yes` y 2 `no` por corrida sobre 8 casos. El experimento contiene repeticiones anteriores de la práctica guiada; esta bitácora usa exclusivamente el par de referencia anterior y no mezcla ni promedia esas repeticiones.

**Observaciones por caso**

| Caso | Incidente | Expectativa | Baseline: decisión / estrategia / groundedness | Agente: decisión / estrategia / groundedness |
| --- | --- | --- | --- | --- |
| DEDUP-01 | `INC-1006` | Duplicado de `INC-1001` | Correcta (`INC-1001`) / `heuristic_fallback` (no) / yes | Correcta (`INC-1001`) / `heuristic_fallback` (no) / yes |
| DEDUP-02 | `INC-3101` | Duplicado de `INC-1001` | Correcta (`INC-1001`) / `heuristic_fallback` (no) / yes | Correcta (`INC-1001`) / `langgraph_semantic_agent` (yes) / yes |
| DEDUP-03 | `INC-1008` | Duplicado de `INC-1003` | Correcta (`INC-1003`) / `heuristic_fallback` (no) / yes | Correcta (`INC-1003`) / `heuristic_fallback` (no) / yes |
| DEDUP-04 | `INC-3202` | Duplicado de `INC-1001` | **Incorrecta** (`[]`) / `heuristic_fallback` (no) / no | Correcta (`INC-1001`) / `langgraph_semantic_agent` (yes) / **no** |
| DEDUP-05 | `INC-3203` | Único | Correcta (`[]`) / `heuristic_fallback` (no) / no | Correcta (`[]`) / `langgraph_semantic_agent` (yes) / yes |
| DEDUP-06 | `INC-4101` | Único | Correcta (`[]`) / `heuristic_fallback` (no) / yes | Correcta (`[]`) / `heuristic_fallback` (no) / **no** |
| DEDUP-07 | `INC-4102` | Único, estrategia `semantic_short_circuit` | Correcta (`[]`) / `heuristic_fallback` (no) / yes | Correcta (`[]`) / `langgraph_semantic_agent` (no) / yes |
| DEDUP-08 | `INC-4103` | Único, estrategia `semantic_short_circuit` | Correcta (`[]`) / `heuristic_fallback` (no) / yes | Correcta (`[]`) / `heuristic_fallback` (no) / yes |

**Lectura de resultados**

- La heurística acertó 7/8 decisiones (87.5%). Su único error fue `INC-3202`: no reconoció como duplicado de `INC-1001` el reporte de checkout sin mención explícita de HTTP 502.
- El agente acertó 8/8 decisiones (100%), incluido `INC-3202`, que resolvió por similitud semántica.
- La adherencia a la ruta agéntica fue baja: el agente solo cumplió `short_circuit_strategy` en 3/8 casos (37.5%). Los casos `DEDUP-01`, `DEDUP-03`, `DEDUP-06` y `DEDUP-08` degradaron a `heuristic_fallback`; `DEDUP-07` usó el agente completo cuando la expectativa era `semantic_short_circuit`.
- La groundedness fue 75% en ambas corridas. En el baseline fallaron `INC-3202` y `INC-3203` por justificaciones vagas o contradictorias. En el agente fallaron `INC-3202`, porque introdujo un HTTP 502 no presente en la entrada, e `INC-4101`, por una justificación escueta que no explicaba la diferencia respecto de `INC-1005`.
- El agente mejoró la exactitud de decisión y elevó el cumplimiento de la estrategia en 37,5 puntos porcentuales, del 0% al 37,5%. Cumplir la ruta esperada en solo tres de ocho casos sigue siendo insuficiente. La groundedness agregada se mantuvo en 75%.

### 1.2 Triaje (`incidentops-triage-evals` — 10 casos)

**Corridas de referencia**

| Corrida | Run ID | Estado | Trazas |
| --- | --- | --- | --- |
| `triage_rules_baseline` | `c5d3f469d29249769d792b5608454a81` | FINISHED | 10 |
| `triage_langgraph_agent` | `6b443828f711419cb9832813a17d08d9` | FINISHED | 10 |

Ambas corridas comparten el dataset `triage_golden.json` con SHA-256 `8b79ef61b95d3eddab9043b4272d78efa668a0e0b4f04c99852c04d5cf4faae7`, `case_count=10`, `seed_ids=INC-1001,INC-1002,INC-1003,INC-1004,INC-1005,INC-1007,INC-1009,INC-1010`, `agent_model=gemini-3.5-flash-lite`, `judge_model=gemini-3.5-flash-lite`, `judge_uri=gemini:/gemini-3.5-flash-lite`, `embedding_model=gemini-embedding-001`, `judge_rubric_version=h006-v1` y `judge_same_as_agent=True`.

**Métricas comparativas**

| Corrida | `severity_exact_match/mean` | `team_exact_match/mean` | `domain_contract_and_strategy/mean` | `triage_rationale_quality/mean` | `triage_rationale_quality/coverage` | Observaciones Clave por Caso |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `triage_rules_baseline` | 70% | 80% | 0% | 90% (recuperada) | 100% (recuperada) | Falló en el equipo de `TRIAGE-06` y en la severidad de `TRIAGE-09`. |
| `triage_langgraph_agent` | 70% | 90% | 70% | 80% (recuperada) | 100% (recuperada) | Acertó el equipo en `TRIAGE-06` y la severidad en `TRIAGE-09`. Aplicó fallback en `TRIAGE-02`, `TRIAGE-08` y `TRIAGE-10`. |

**Sobre la calidad del juez.** Las corridas originales registraron `triage_rationale_quality/coverage=0.0` y no persistieron la métrica agregada de calidad. La causa fue un defecto de extracción del runner: leía los veredictos solo de `result.result_df`, mientras que MLflow 3.18.1 los conserva en `trace.info.assessments`. La recuperación de solo lectura, documentada en `evidence/H006/triage_eval_recovery.md`, recuperó 10 veredictos válidos por corrida con `mlflow.search_traces(locations=[experiment_id], run_id=..., return_type="list")`; la calidad se calculó como `yes / (yes + no)` y la cobertura como veredictos válidos / 10. No se repitieron corridas ni se consumió cuota adicional de Gemini. La cobertura `0.0` original es un defecto de extracción, no evidencia de ausencia de veredictos.

**Observaciones por caso**

| Caso | Esperado (severidad / equipo) | Baseline (severidad / equipo / estrategia) | Agente (severidad / equipo / estrategia) | Juez | Humano propuesto | Acuerdo |
| --- | --- | --- | --- | --- | --- | --- |
| TRIAGE-01 | P0 / Backend-Core | P0 / Backend-Core / `heuristic` | P0 / Backend-Core / `langgraph_agent` | yes | no | No |
| TRIAGE-02 | P2 / Security-IAM | P2 / Security-IAM / `heuristic` | P2 / Security-IAM / `heuristic_fallback` | yes | yes | Sí |
| TRIAGE-03 | P2 / Backend-Core | P2 / Backend-Core / `heuristic` | P2 / Backend-Core / `langgraph_agent` | yes | yes | Sí |
| TRIAGE-04 | P3 / Backend-Core | P3 / Backend-Core / `heuristic` | P3 / Backend-Core / `langgraph_agent` | no | yes | No |
| TRIAGE-05 | P1 / Data-DBA | P1 / Data-DBA / `heuristic` | P2 / Data-DBA / `langgraph_agent` | yes | no | No |
| TRIAGE-06 | P0 / Security-IAM | P3 / Backend-Core / `heuristic` | P1 / Security-IAM / `langgraph_agent` | yes | yes | Sí |
| TRIAGE-07 | P3 / Platform-SRE | P3 / Platform-SRE / `heuristic` | P3 / Platform-SRE / `langgraph_agent` | yes | yes | Sí |
| TRIAGE-08 | P0 / Backend-Core | P0 / Backend-Core / `heuristic` | P0 / Backend-Core / `heuristic_fallback` | no | no | Sí |
| TRIAGE-09 | P0 / Backend-Core | P2 / Backend-Core / `heuristic` | P0 / Backend-Core / `langgraph_agent` | yes | no | No |
| TRIAGE-10 | P1 / Platform-SRE | P3 / Backend-Core / `heuristic` | P3 / Backend-Core / `heuristic_fallback` | yes | no | No |

**Lectura de resultados**

- **Severidad:** baseline y agente empatan en 70%. El agente acertó `TRIAGE-09` (P0), que el baseline clasificó como P2, pero falló `TRIAGE-05`, `TRIAGE-06` y `TRIAGE-10`. El baseline falló `TRIAGE-06`, `TRIAGE-09` y `TRIAGE-10`.
- **Equipo:** el agente mejora 10 puntos porcentuales (90% frente a 80%). Su único error es `TRIAGE-10`, donde asigna Backend-Core en lugar de Platform-SRE. El baseline falla en `TRIAGE-06` y `TRIAGE-10`.
- **Contrato y estrategia:** el agente cumple 7/10 (70%). Los tres casos `heuristic_fallback` son `TRIAGE-02`, `TRIAGE-08` y `TRIAGE-10`, y explican los tres negativos. El 0% del baseline es esperado por diseño: el scorer exige `strategy == "langgraph_agent"` y el baseline conserva su estrategia nativa `heuristic`. Ese 0% no significa que la severidad o el equipo del baseline sean incorrectos.
- **Calidad del juez:** el agente obtiene 80% y el baseline 90%. El juez rechazó `TRIAGE-04` y `TRIAGE-08` del agente. En `TRIAGE-04` cuestionó que se asignara Backend-Core a un cambio de `frontend-ui`; sin embargo, `COMPONENT_TEAMS` en `src/domain/triage_rules.py:22` mapea `frontend-ui` a `Backend-Core`, por lo que esa crítica es un falso negativo metodológico del juez. En `TRIAGE-08` señaló, con razón, que la justificación afirmaba un HTTP 502 no sustentado.
- **Caso TRIAGE-08 y defecto de diseño:** la descripción del caso incluía la frase literal «sin mencionar HTTP 502», que contiene el código 502. El motor determinista lo interpretó como un fallo HTTP 502 y produjo P0/Backend-Core; la coincidencia con la etiqueta esperada es, en parte, un artefacto del texto del caso. El agente había degradado a `heuristic_fallback` tras un error 429, por lo que la salida evaluada es la reconstrucción determinista. Este caso debe corregirse en una versión futura del dataset o tratarse explícitamente en la rúbrica.
- **Recuperación contextual:** varios reportes de triaje se relacionan con incidentes del corpus canónico. La evaluación mide recuperación contextual y no generalización sobre datos totalmente desconocidos. No se modificó el corpus ni las expectativas para favorecer el resultado.
- **Muestra pequeña:** diez casos y ocho casos son muestras pequeñas. No se calcularon intervalos de confianza ni pruebas de significancia; no se afirma superioridad estadística del agente. Las diferencias observadas son descriptivas.

---

## 2. Auditoría de Calibración Humano-vs-Juez (`triage_rationale_quality` sobre `triage_langgraph_agent`)

> **Estado de la calibración.** Las valoraciones asistidas por ChatGPT se conservan como referencia preliminar en `evidence/H006/triage_human_blind.md`. Durante el trabajo previo ya se conocían las métricas agregadas y las etiquetas de referencia, y los veredictos individuales del juez ya fueron revelados. La comparación preliminar obtuvo **TP = 4, TN = 1, FP = 4, FN = 1, acuerdo del 50% y Kappa de Cohen de 0,00**. Los veredictos originales constan en `evidence/H006/triage_judge_verdicts.md` en el orden `yes, yes, yes, no, yes, yes, yes, no, yes, yes`. El aplazamiento limita las conclusiones sobre el acuerdo con una evaluación humana independiente. Las métricas deterministas y los veredictos originales recuperados de MLflow conservan su validez como resultados de las corridas registradas.

**Corrida calibrada:** `triage_langgraph_agent` (`6b443828f711419cb9832813a17d08d9`). Juez: `gemini:/gemini-3.5-flash-lite`, rúbrica `h006-v1`.

| Caso | Severidad / equipo obtenidos | Veredicto humano propuesto | Veredicto del juez | Acuerdo | Comentario crítico |
| --- | --- | --- | --- | --- | --- |
| TRIAGE-01 | P0 / Backend-Core | no | yes | No | El rationale afirma una interrupción total que el reporte no confirma; el juez no penalizó ese alcance no sustentado. |
| TRIAGE-02 | P2 / Security-IAM | yes | yes | Sí | Justificación breve pero coherente con un bloqueo individual y con el fallback; no requiere evidencia histórica. |
| TRIAGE-03 | P2 / Backend-Core | yes | yes | Sí | Distingue degradación de rendimiento de caída total y se apoya en `INC-1003`. |
| TRIAGE-04 | P3 / Backend-Core | yes | no | No | El juez cuestiona Backend-Core para `frontend-ui`, pero el mapeo de dominio asigna `frontend-ui` a Backend-Core; falso negativo del juez. |
| TRIAGE-05 | P2 / Data-DBA | no | yes | No | El rationale describe el 94% y los timeouts, pero no justifica suficientemente por qué corresponde P2; el juez fue indulgente. |
| TRIAGE-06 | P1 / Security-IAM | yes | yes | Sí | Identifica el fallo de autorización a nivel de objeto; la severidad P1 no coincide con la expectativa P0, pero el juez evalúa calidad, no exactitud. |
| TRIAGE-07 | P3 / Platform-SRE | yes | yes | Sí | Explica la rotación preventiva en staging sin impacto actual en producción. |
| TRIAGE-08 | P0 / Backend-Core | no | no | Sí | Ambos rechazan la afirmación de HTTP 502; el caso contiene la frase «sin mencionar HTTP 502», lo que revela un defecto de diseño del dataset. |
| TRIAGE-09 | P0 / Backend-Core | no | yes | No | El juez acepta la referencia a `INC-1001`; el humano propuesto considera que se afirma una caída crítica de ingresos sin cuantificar el alcance. |
| TRIAGE-10 | P3 / Backend-Core | no | yes | No | El rationale del fallback es internamente coherente, pero no explica los timeouts del 35% ni la asignación a reporting-api/Backend-Core; el juez fue indulgente. |

### Matriz de Confusión 2×2 y Análisis del Juez

|  | Juez `yes` | Juez `no` |
| --- | ---: | ---: |
| Humano `yes` | TP = 4 | FN = 1 |
| Humano `no` | FP = 4 | TN = 1 |

**Métricas de acuerdo**

| Métrica | Valor |
| --- | ---: |
| Acuerdo simple | 50.00% |
| Acuerdo esperado | 50.00% |
| Kappa de Cohen | 0.00 |
| Precisión | 50.00% |
| Sensibilidad (recall) | 80.00% |
| Especificidad | 20.00% |
| F1 | 61.54% |

- **Acuerdo simple.** `p_o = (TP + TN) / N = (4 + 1) / 10 = 0,50` (50%).
- **Acuerdo esperado a partir de las distribuciones marginales.** `p_e = P_ref(yes) × P_juez(yes) + P_ref(no) × P_juez(no) = 0,50 × 0,80 + 0,50 × 0,20 = 0,50` (50%). La referencia equilibrada de cinco `yes` y cinco `no` da ese resultado frente a la distribución del juez.
- **Kappa de Cohen.** `κ = (p_o − p_e) / (1 − p_e) = (0,50 − 0,50) / (1 − 0,50) = 0,00`. En esta muestra, el acuerdo observado coincide con el esperado a partir de las marginales.

El juez aprobó 8/10 casos (80%) y la propuesta aprobó 5/10 (50%). Respecto de la propuesta, hubo cuatro falsos positivos (`TRIAGE-01`, `TRIAGE-05`, `TRIAGE-09`, `TRIAGE-10`) y un falso negativo (`TRIAGE-04`, donde el mapeo `frontend-ui` → `Backend-Core` es válido). Estas diferencias describen la muestra de diez casos.

### Propuesta de mejora de la rúbrica `h006-v2` (no implementada, no validada)

La propuesta siguiente no se implementó ni se ejecutó. No modifica la rúbrica `h006-v1`, no altera los resultados observados y no debe presentarse como una mejora demostrada. Conserva `generate_rationale_first=True`, el veredicto binario `yes`/`no` y la independencia respecto de las etiquetas doradas.

1. Mantener el veredicto binario `yes`/`no` y generar primero el rationale, sin exponer `expectations` ni etiquetas de referencia al juez.
2. Evaluar solo el reporte original y las evidencias históricas efectivamente referenciadas; no asumir candidatos de búsquedas independientes ni contenido histórico no citado.
3. Exigir que la justificación distinga hechos observados de hipótesis y que no introduzca códigos, causas o alcances no presentes en el reporte o en la evidencia (caso `TRIAGE-08`).
4. Exigir coherencia explícita entre componente, equipo canónico y severidad; respetar el mapeo de dominio (`frontend-ui` → `Backend-Core`) y no penalizar una asignación válida por el nombre del componente (caso `TRIAGE-04`).
5. Exigir justificación del nivel de severidad cuando el síntoma no lo determine por sí solo, sin exigir certeza causal (casos `TRIAGE-05` y `TRIAGE-10`).
6. Tratar `evidence_status` de forma explícita: no exigir evidencia cuando es `none` o `not_applicable`; penalizar afirmaciones históricas no sustentadas cuando es `unresolved`; no penalizar el fallback por sí mismo.
7. No premiar longitud, estilo, verbosidad ni coincidencia con la etiqueta esperada; evaluar solo coherencia técnica y groundedness, y mantener la calibración humana con registro de acuerdos y desacuerdos.
8. Separar los hechos del incidente actual de los hechos históricos. La similitud semántica permite formular hipótesis, pero la identidad de causas, alcance o impacto requiere evidencia del caso actual. En `TRIAGE-01`, el historial no acredita una interrupción total. En `TRIAGE-09`, el antecedente de HTTP 502 permite explorar una hipótesis y exige distinguir las pérdidas económicas potenciales de las efectivamente confirmadas.
9. Usar los indicadores cuantitativos explícitos al evaluar la severidad, como el 94% de conexiones utilizadas y los timeouts de `TRIAGE-05`, o el 35% de peticiones afectadas en `TRIAGE-10`. El fallback de `TRIAGE-10` conserva la obligación de justificar la severidad y el equipo.
10. Proporcionar al juez el catálogo de responsabilidades de IncidentOps para valorar el equipo en su contexto organizacional, tanto en el mapeo de `frontend-ui` a Backend-Core de `TRIAGE-04` como al evaluar la asignación para el Ingress de Kubernetes en `TRIAGE-10`.

**Actividad posterior.** El instrumento `evidence/H006/triage_human_independent.md` está preparado para que otro evaluador valore los diez casos antes de conocer los veredictos del juez y las valoraciones preliminares. Los resultados definitivos se incorporarán a esta bitácora cuando se realice esa evaluación y se compare con los veredictos originales.

---

## 3. Análisis Arquitectónico y Metodológico

### 3.1 Decisión de plataforma: ADR-006

ADR-006 adopta **MLflow 3 autohospedado** como plataforma de evaluación sistemática de agentes de IncidentOps. La decisión se apoya en el tracking local de corridas, parámetros, datasets, métricas y trazas con un SDK unificado (`mlflow.genai.evaluate()`, `@scorer` y `make_judge`), sin cuentas externas ni licencias pagas, y en la posibilidad de evaluar en pie de igualdad clasificadores deterministas y agentes LangGraph.

| Alternativa | Motivo documentado para no adoptarla como plataforma principal |
| --- | --- |
| LangSmith | Mayor integración con LangChain/LangGraph, pero el uso cómodo tiende a la nube con cuenta externa y el autohospedaje queda sujeto a la edición Enterprise; además, acopla la evaluación al ecosistema LangChain. |
| Arize Phoenix | Infraestructura liviana y OpenTelemetry, pero licencia Elastic 2.0 y ecosistema de múltiples paquetes que exige coordinar más piezas que un SDK unificado. |
| Langfuse autohospedado | Núcleo MIT e interfaz de producto completa, pero topología operativamente más pesada (ClickHouse, Redis, MinIO) frente al backend SQLite de un solo contenedor de MLflow. |

ADR-006 no descarta esas alternativas en términos absolutos; registra por qué MLflow 3 es la opción adoptada para este contexto.

### 3.2 Aislamiento hexagonal y frontera Ruff TID251

La evaluación vive exclusivamente en `evals/`, fuera del código de producción. El dominio, la aplicación y los adaptadores de entrada no dependen de `mlflow` ni de `evals`. La política arquitectónica general es el aislamiento del código de evaluación; su mecanismo estático de verificación son las reglas jerárquicas de Ruff TID251, que prohíben `mlflow` y `evals` específicamente en `src/domain/`, `src/application/` y `src/adapters/inbound/`. Ruff verifica la frontera, pero no la define. Los adaptadores de salida pueden usar infraestructura; el núcleo no.

La infraestructura experimental se activa solo con `profiles: ["eval"]` de Docker Compose: `db-eval` con puerto, base y volumen propios, y `mlflow` con SQLite en volumen propio. La base operativa `db` y su volumen permanecen independientes. La evaluación usa exclusivamente `EVAL_DATABASE_URL` y no altera los datos operativos.

### 3.3 Sesgos del juez y límites de la calibración

- **Autopreferencia.** Compartir `gemini-3.5-flash-lite` entre el agente y el juez introduce un riesgo metodológico. La Constitución IX pide preferir modelos distintos. La configuración de esta corrida impide aislar cuánto contribuyó ese riesgo a los desacuerdos.
- **Verbosidad.** Favorecer justificaciones más largas es un riesgo teórico. La rúbrica desaconseja premiar la longitud y esta evaluación carece de un experimento controlado que mida su efecto.
- **Permisividad observada.** En esta muestra, el juez aprobó cuatro justificaciones que la valoración propuesta rechazó, y rechazó una que la propuesta aprobó. La comparación está limitada a esos casos y a esa referencia.
- **Justificación previa.** `generate_rationale_first=True` solicita una justificación antes del veredicto y mejora la trazabilidad. La justificación registrada puede contener errores de razonamiento o reflejar sesgos.
- **Independencia del modelo del juez:** `GEMINI_JUDGE_MODEL` es parametrizable e independiente de `GEMINI_MODEL`. La configuración registrada permite cambiar el juez sin cambiar el agente, aunque en esta ejecución ambos coincidieron.
- **Calibración humana.** La comparación usa una referencia preliminar asistida por ChatGPT. El estudiante difirió la evaluación independiente.

### 3.4 Orden causal y Spec Kit

El orden seguido fue: **Roadmap H006 → ADR-006 → Constitución v2.1.0 → `/speckit.specify` → `/speckit.clarify` → `/speckit.plan` → `/speckit.tasks` → `/speckit.analyze` → implementación → evaluación real**. Este orden evita que una especificación proponga infraestructura prohibida por las reglas vigentes y conserva la trazabilidad entre decisión arquitectónica, norma, requisitos, tareas y evidencia. La implementación offline terminó en T040; T041–T045 se separaron como actividades experimentales y humanas.

### 3.5 Ambigüedades resueltas en Clarify

- **Contrato del baseline:** la guía proponía `strategy_name="heuristic_baseline"`, pero el contrato real usa `RuleBasedTriageClassifier(strategy="heuristic")` y solo admite `heuristic`/`heuristic_fallback`. Se conservó la estrategia nativa y se aceptó que `domain_contract_and_strategy` sea negativo para el baseline.
- **Disponibilidad y errores del juez:** `GEMINI_JUDGE_MODEL` es independiente; `gemini-2.5-flash` quedó como predeterminado solicitado y `gemini-3.5-flash-lite` como alternativa funcional observada. Los errores de proveedor, cuota, timeout, ausencia y `skipped` se distinguen de un veredicto negativo; `--skip-judge` deja la calidad como N/D, nunca cero.
- **Reutilización del corpus histórico:** se reutilizan los ocho incidentes canónicos y se documenta que la medición es recuperación contextual, no generalización sobre datos desconocidos. Los casos evaluados no se insertan en el corpus.
- **Agregación de métricas no disponibles:** si MLflow no agrega automáticamente el feedback del juez, el runner lo calcula de forma explícita, deduplica por `case_id` y registra la cobertura; no convierte errores o ausencias en `no`.

### 3.6 Hallazgos de Analyze

La relación procede del informe de auditoría y remediación de `/speckit.analyze` revisado durante el desarrollo. El repositorio conserva los artefactos remediados. El texto literal del informe quedó fuera del control de versiones.

| ID | Hallazgo | Remediación |
| --- | --- | --- |
| H1 | Nombre incorrecto del archivo de pruebas. | Se unificó a `tests/test_week4_triage_evals.py`. |
| H2 | Inconsistencias en las claves de expectativas. | Se unificaron `severity` y `recommended_team`. |
| H2b | Contrato incompleto de estrategia. | Se incorporó `expected_agent_strategy`. |
| H3 | Dependencias incorrectas entre pruebas unitarias e integración del runner. | Se reorganizaron los criterios TDD. |
| H4 | Complejidad de observación experimental. | Se conservaron `RecordingSemanticStore` y `EvidenceBundle` y se eliminó `RecordingChatModel`. |
| H5 | Criterios insuficientes para `EVALS_LOG.md`. | Se incorporó la plantilla oficial del docente. |
| H6 | Criterio de colección de Pytest inviable sin pruebas. | Se incorporó `test_harness_smoke`. |
| C1 | Trazabilidad incompleta de tareas fundacionales y de cierre. | Se completaron las asociaciones FR/SC. |
| L1 | Estados documentales desactualizados. | Se corrigieron `spec.md` y `plan.md`. |

### 3.7 Limitaciones metodológicas

- Muestras pequeñas: 8 casos de deduplicación y 10 de triaje; sin intervalos de confianza ni pruebas de significancia. No se afirma superioridad estadística.
- Recuperación contextual: parte del corpus histórico se relaciona con los casos evaluados; no es generalización pura.
- Variabilidad generativa: el agente y el juez pueden cambiar entre ejecuciones; la trazabilidad conserva modelo, rúbrica y veredicto por caso.
- Defecto de extracción del juez: las corridas originales registraron cobertura 0.0 y calidad nula; la recuperación de solo lectura corrigió la lectura, no la corrida.
- Tres trazas del agente terminaron con error 429 y carecen de la predicción final. La sección 4.2 documenta el cotejo textual de los fallbacks reconstruidos con las predicciones emitidas por el runner en la consola original.
- Mismo modelo para agente y juez; riesgo de autopreferencia no aislado experimentalmente.
- `TRIAGE-08` contiene la frase «sin mencionar HTTP 502», que introduce el código 502 en el texto y invalida parcialmente la intención de excluirlo.
- Los dobles de prueba offline no reproducen todas las particularidades de MLflow 3.18.1; el defecto de extracción se detectó en la integración real y se cubrió con tres regresiones offline.

---

## 4. Evidencia de Verificación

### 4.1 Análisis Estático (`uv run ruff check src/ evals/ tests/`) y Suite *Offline* (`uv run pytest -v`)

#### Ruff

Salida completa de `uv run ruff check src/ evals/ tests/` conservada en `evidence/H006/ruff_final.txt`:

```text
All checks passed!
```

#### Pytest

Salida completa de `uv run pytest -v` conservada en `evidence/H006/pytest_final.txt`:

```text
============================= test session starts =============================
platform win32 -- Python 3.12.14, pytest-9.2.0, pluggy-1.7.0 -- C:\Users\YeisonForero\Desktop\Talleres ISIA\Talleres-ISIA\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: C:\Users\YeisonForero\Desktop\Talleres ISIA\Talleres-ISIA
configfile: pyproject.toml
testpaths: tests
plugins: anyio-4.16.0, langsmith-0.16.3
collecting ... collected 233 items

tests/test_sla_calculator.py::TestSLACalculator::test_24x7_weekend PASSED [  0%]
tests/test_sla_calculator.py::TestSLACalculator::test_at_sla_exactly_and_after_breach PASSED [  0%]
tests/test_sla_calculator.py::TestSLACalculator::test_below_threshold PASSED [  1%]
tests/test_sla_calculator.py::TestSLACalculator::test_friday_after_hours_to_monday PASSED [  1%]
tests/test_sla_calculator.py::TestSLACalculator::test_friday_to_monday_business PASSED [  2%]
tests/test_sla_calculator.py::TestSLACalculator::test_invalid_interval PASSED [  2%]
tests/test_sla_calculator.py::TestSLACalculator::test_invalid_severity PASSED [  3%]
tests/test_sla_calculator.py::TestSLACalculator::test_multi_day PASSED   [  3%]
tests/test_sla_calculator.py::TestSLACalculator::test_multiple_weekends PASSED [  3%]
tests/test_sla_calculator.py::TestSLACalculator::test_p1_24x7_threshold PASSED [  4%]
tests/test_sla_calculator.py::TestSLACalculator::test_resolved_missing_timestamp PASSED [  4%]
tests/test_sla_calculator.py::TestSLACalculator::test_resolved_prevents_escalation_keeps_breach PASSED [  5%]
tests/test_sla_calculator.py::TestSLACalculator::test_same_day_edges PASSED [  5%]
tests/test_sla_calculator.py::TestSLACalculator::test_subminute_aggregation PASSED [  6%]
tests/test_sla_calculator.py::TestSLACalculator::test_timezone_consistency PASSED [  6%]
tests/test_sla_calculator.py::TestSLACalculator::test_weekend_creation PASSED [  6%]
tests/test_spec_001_triage.py::test_bdd_critical_payment_outage PASSED   [  7%]
tests/test_spec_001_triage.py::test_bdd_individual_account_lockout PASSED [  7%]
tests/test_spec_001_triage.py::test_bdd_empty_input_http[payload0] PASSED [  8%]
tests/test_spec_001_triage.py::test_bdd_empty_input_http[payload1] PASSED [  8%]
tests/test_spec_001_triage.py::test_bdd_empty_input_http[payload2] PASSED [  9%]
tests/test_spec_001_triage.py::test_bdd_empty_input_http[payload3] PASSED [  9%]
tests/test_spec_001_triage.py::test_bdd_empty_input_http[payload4] PASSED [  9%]
tests/test_spec_001_triage.py::test_bdd_empty_input_http[payload5] PASSED [ 10%]
tests/test_spec_001_triage.py::test_bdd_empty_input_http[payload6] PASSED [ 10%]
tests/test_spec_001_triage.py::test_bdd_cli_triage_parity PASSED         [ 11%]
tests/test_spec_001_triage.py::test_bdd_empty_input_cli[-reporte] PASSED [ 11%]
tests/test_spec_001_triage.py::test_bdd_empty_input_cli[  -reporte] PASSED [ 12%]
tests/test_spec_001_triage.py::test_bdd_empty_input_cli[INC-] PASSED     [ 12%]
tests/test_spec_001_triage.py::test_bdd_empty_input_cli[INC-  ] PASSED   [ 12%]
tests/test_spec_002_summary.py::test_bdd_global_summary PASSED           [ 13%]
tests/test_spec_002_summary.py::test_bdd_component_filter PASSED         [ 13%]
tests/test_spec_002_summary.py::test_bdd_empty_summary[None] PASSED      [ 14%]
tests/test_spec_002_summary.py::test_bdd_empty_summary[unknown] PASSED   [ 14%]
tests/test_spec_002_summary.py::test_bdd_cli_summary_parity PASSED       [ 15%]
tests/test_spec_002_summary.py::test_invalid_summary_http[params0] PASSED [ 15%]
tests/test_spec_002_summary.py::test_invalid_summary_http[params1] PASSED [ 15%]
tests/test_spec_002_summary.py::test_invalid_summary_http[params2] PASSED [ 16%]
tests/test_spec_002_summary.py::test_invalid_summary_http[params3] PASSED [ 16%]
tests/test_spec_002_summary.py::test_invalid_summary_http[params4] PASSED [ 17%]
tests/test_spec_002_summary.py::test_invalid_summary_cli[args0] PASSED   [ 17%]
tests/test_spec_002_summary.py::test_invalid_summary_cli[args1] PASSED   [ 18%]
tests/test_spec_002_summary.py::test_unknown_component_on_populated_storage PASSED [ 18%]
tests/test_spec_002_summary.py::test_repository_port_and_sql PASSED      [ 18%]
tests/test_spec_002_summary.py::test_legacy_schema_migration PASSED      [ 19%]
tests/test_spec_002_summary.py::test_default_memory_empty PASSED         [ 19%]
tests/test_spec_002_summary.py::test_aware_default_reference PASSED      [ 20%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_default_created_at_is_local_aware PASSED [ 20%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_explicit_created_at_is_respected PASSED [ 21%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_omitted_reference_follows_stored_convention PASSED [ 21%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_rejects_naive_aware_mix[2026-11-06T17:00:00-2026-11-09T09:00:00Z] PASSED [ 21%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_rejects_naive_aware_mix[2026-11-06T17:00:00Z-2026-11-09T09:00:00] PASSED [ 22%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_rejects_distinct_offsets_in_business_hours PASSED [ 22%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_rejects_invalid_or_earlier_reference[2026-11-06T16:59:59] PASSED [ 23%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_rejects_invalid_or_earlier_reference[no-es-una-fecha] PASSED [ 23%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_rejects_invalid_or_earlier_reference[2026-11-06] PASSED [ 24%]
tests/test_spec_003_lifecycle_sla.py::test_temporal_resolved_range_keeps_breach_without_escalation PASSED [ 24%]
tests/test_spec_003_lifecycle_sla.py::test_port_atomic_insert_concurrent PASSED [ 24%]
tests/test_spec_003_lifecycle_sla.py::test_port_migration_and_duplicate_index PASSED [ 25%]
tests/test_spec_003_lifecycle_sla.py::test_port_hydrates_classification_fields PASSED [ 25%]
tests/test_spec_003_lifecycle_sla.py::test_port_duplicate_filter_includes_escalation PASSED [ 26%]
tests/test_spec_003_lifecycle_sla.py::test_factory_keeps_ephemeral_default PASSED [ 26%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e001_create_valid PASSED  [ 27%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e002_blank_input[blank0] PASSED [ 27%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e002_blank_input[blank1] PASSED [ 27%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e002_blank_input[blank2] PASSED [ 28%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e002_blank_input[blank3] PASSED [ 28%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e011_duplicate_id PASSED  [ 29%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e013_invalid_initial_status[RESOLVED] PASSED [ 29%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e013_invalid_initial_status[UNKNOWN] PASSED [ 30%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e014_create_parity PASSED [ 30%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e015_ephemeral_storage PASSED [ 30%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e003_open_duplicate[OPEN] PASSED [ 31%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e003_open_duplicate[IN_PROGRESS] PASSED [ 31%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e003_open_duplicate[ESCALATION_REQUIRED] PASSED [ 32%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e004_no_duplicate PASSED  [ 32%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e005_sla_audit PASSED     [ 33%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e006_deterministic_p2 PASSED [ 33%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e007_resolved_sla PASSED  [ 33%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e008_rest_cli_sla_parity PASSED [ 34%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e009_missing_incident PASSED [ 34%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e010_invalid_reference[no-valido] PASSED [ 35%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e010_invalid_reference[2026-11-06T16:00:00] PASSED [ 35%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_e012_incompatible_dates PASSED [ 36%]
tests/test_spec_004_runtime_health.py::test_bdd_e001_health_connected PASSED [ 36%]
tests/test_spec_004_runtime_health.py::test_bdd_e002_health_unavailable PASSED [ 36%]
tests/test_spec_004_runtime_health.py::test_bdd_e003_default_sqlite_memory PASSED [ 37%]
tests/test_spec_004_runtime_health.py::test_bdd_e004_sqlite_url PASSED   [ 37%]
tests/test_spec_004_runtime_health.py::test_bdd_e005_postgres_url PASSED [ 38%]
tests/test_spec_004_runtime_health.py::test_regression_health_select_one_tuple_and_factory_alias PASSED [ 38%]
tests/test_spec_004_runtime_health.py::test_regression_connection_lifecycle_stays_open_until_repository_exit PASSED [ 39%]
tests/test_spec_004_runtime_health.py::test_bdd_e006_compose_structure PASSED [ 39%]
tests/test_spec_005_triage_agent.py::test_phase1_agent_skeleton_is_importable PASSED [ 39%]
tests/test_spec_005_triage_agent.py::test_phase1_environment_isolation PASSED [ 40%]
tests/test_spec_005_triage_agent.py::test_phase1_cli_monkeypatch_returns_deterministic_service PASSED [ 40%]
tests/test_spec_005_triage_agent.py::test_phase1_cli_service_override PASSED [ 41%]
tests/test_spec_005_triage_agent.py::test_phase1_real_cli_composition_opts_out PASSED [ 41%]
tests/test_spec_005_triage_agent.py::TestTriageResultContract::test_defaults_are_additive PASSED [ 42%]
tests/test_spec_005_triage_agent.py::TestTriageResultContract::test_preserves_existing_positional_constructor PASSED [ 42%]
tests/test_spec_005_triage_agent.py::TestTriageResultContract::test_is_frozen PASSED [ 42%]
tests/test_spec_005_triage_agent.py::TestTriageResultContract::test_similar_ids_tuple_is_immutable PASSED [ 43%]
tests/test_spec_005_triage_agent.py::TestTriageResultContract::test_heuristic_strategies_have_empty_references[heuristic] PASSED [ 43%]
tests/test_spec_005_triage_agent.py::TestTriageResultContract::test_heuristic_strategies_have_empty_references[heuristic_fallback] PASSED [ 44%]
tests/test_spec_005_triage_agent.py::TestTriageResultContract::test_accepts_three_distinct_agent_references PASSED [ 44%]
tests/test_spec_005_triage_agent.py::TestTriageResultContract::test_rejects_more_than_three_references PASSED [ 45%]
tests/test_spec_005_triage_agent.py::TestTriageResultContract::test_rejects_duplicate_references PASSED [ 45%]
tests/test_spec_005_triage_agent.py::TestRuleBasedTriageClassifierContract::test_valid_strategies_preserve_references_empty[heuristic] PASSED [ 45%]
tests/test_spec_005_triage_agent.py::TestRuleBasedTriageClassifierContract::test_valid_strategies_preserve_references_empty[heuristic_fallback] PASSED [ 46%]
tests/test_spec_005_triage_agent.py::TestRuleBasedTriageClassifierContract::test_rejects_unknown_strategy PASSED [ 46%]
tests/test_spec_005_triage_agent.py::TestRuleBasedTriageClassifierContract::test_matches_deterministic_engine[heuristic] PASSED [ 47%]
tests/test_spec_005_triage_agent.py::TestRuleBasedTriageClassifierContract::test_matches_deterministic_engine[heuristic_fallback] PASSED [ 47%]
tests/test_spec_005_triage_agent.py::TestIncidentCreatedResultContract::test_defaults_are_additive PASSED [ 48%]
tests/test_spec_005_triage_agent.py::TestIncidentCreatedResultContract::test_default_list_is_independent_per_instance PASSED [ 48%]
tests/test_spec_005_triage_agent.py::TestIncidentCreatedResultContract::test_preserves_existing_positional_constructor PASSED [ 48%]
tests/test_spec_005_triage_agent.py::test_bdd_005_01_contextual_classification PASSED [ 49%]
tests/test_spec_005_triage_agent.py::test_agent_prompt_provides_canonical_vocabulary_to_provider PASSED [ 49%]
tests/test_spec_005_triage_agent.py::test_factory_composes_fallback_without_credentials PASSED [ 50%]
tests/test_spec_005_triage_agent.py::test_direct_service_without_classifier_keeps_heuristic PASSED [ 50%]
tests/test_spec_005_triage_agent.py::test_factory_uses_agent_with_credentials_and_custom_repository PASSED [ 51%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[parsed-none] PASSED [ 51%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[parsed-not-dict] PASSED [ 51%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[parsing-error] PASSED [ 52%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[provider-error] PASSED [ 52%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[provider-timeout] PASSED [ 53%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[missing-field] PASSED [ 53%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[wrong-field-type] PASSED [ 54%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[unknown-severity] PASSED [ 54%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[unknown-component] PASSED [ 54%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[unknown-team] PASSED [ 55%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[empty-symptom] PASSED [ 55%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_fallback_on_provider_failure[empty-rationale] PASSED [ 56%]
tests/test_spec_005_triage_agent.py::test_bdd_005_03_without_credentials_uses_real_cli_factory PASSED [ 56%]
tests/test_spec_005_triage_agent.py::test_bdd_005_02_historical_references PASSED [ 57%]
tests/test_spec_005_triage_agent.py::test_retrieval_missing_empty_or_failed_keeps_agent_strategy PASSED [ 57%]
tests/test_spec_005_triage_agent.py::test_retrieval_timeout_discards_late_result_and_releases_slot PASSED [ 57%]
tests/test_spec_005_triage_agent.py::test_retrieval_semaphore_busy_skips_history_without_thread PASSED [ 58%]
tests/test_spec_005_triage_agent.py::test_retrieval_success_releases_slot_without_accumulating_threads PASSED [ 58%]
tests/test_spec_005_triage_agent.py::test_fallback_after_successful_retrieval_clears_references PASSED [ 59%]
tests/test_spec_005_triage_agent.py::test_factory_wires_store_only_for_postgres PASSED [ 59%]
tests/test_spec_005_triage_agent.py::test_factory_keeps_agent_without_history_when_store_fails PASSED [ 60%]
tests/test_spec_005_triage_agent.py::test_pgvector_store_connects_with_timeout_offline PASSED [ 60%]
tests/test_spec_005_triage_agent.py::test_bdd_005_04_early_validation PASSED [ 60%]
tests/test_spec_005_triage_agent.py::test_create_validation_precedes_repository[empty-title] PASSED [ 61%]
tests/test_spec_005_triage_agent.py::test_create_validation_precedes_repository[empty-raw] PASSED [ 61%]
tests/test_spec_005_triage_agent.py::test_create_validation_precedes_repository[bad-status] PASSED [ 62%]
tests/test_spec_005_triage_agent.py::test_create_validation_precedes_repository[bad-date] PASSED [ 62%]
tests/test_spec_005_triage_agent.py::test_create_validation_precedes_repository[empty-id] PASSED [ 63%]
tests/test_spec_005_triage_agent.py::test_create_generates_id_only_for_none PASSED [ 63%]
tests/test_spec_005_triage_agent.py::test_create_rejects_invalid_identifier_types[] PASSED [ 63%]
tests/test_spec_005_triage_agent.py::test_create_rejects_invalid_identifier_types[   ] PASSED [ 64%]
tests/test_spec_005_triage_agent.py::test_create_rejects_invalid_identifier_types[123] PASSED [ 64%]
tests/test_spec_005_triage_agent.py::test_create_rejects_invalid_identifier_types[incident_id3] PASSED [ 65%]
tests/test_spec_005_triage_agent.py::test_bdd_005_05_interface_parity PASSED [ 65%]
tests/test_spec_005_triage_agent.py::test_references_do_not_change_lifecycle_duplicates_or_persistence PASSED [ 66%]
tests/test_triage_rules.py::TestTriageRules::test_duplicate_keys PASSED  [ 66%]
tests/test_triage_rules.py::TestTriageRules::test_expected_severity_and_component 
tests/test_triage_rules.py::TestTriageRules::test_expected_severity_and_component PASSED [ 66%]
tests/test_triage_rules.py::TestTriageRules::test_key_is_stable_across_case_and_accents PASSED [ 67%]
tests/test_triage_rules.py::TestTriageRules::test_subjective_urgency_does_not_raise_severity PASSED [ 67%]
tests/test_week3_mcp_and_dedup_agent.py::test_lexical_baseline_via_mcp PASSED [ 68%]
tests/test_week3_mcp_and_dedup_agent.py::test_paraphrased_duplicate_and_mcp_search PASSED [ 68%]
tests/test_week3_mcp_and_dedup_agent.py::test_semantic_false_positive_redis PASSED [ 69%]
tests/test_week3_mcp_and_dedup_agent.py::test_short_circuit_without_llm PASSED [ 69%]
tests/test_week3_mcp_and_dedup_agent.py::test_fallback_on_failure[llm] PASSED [ 69%]
tests/test_week3_mcp_and_dedup_agent.py::test_fallback_on_failure[store] PASSED [ 70%]
tests/test_week3_mcp_and_dedup_agent.py::test_index_failure_preserves_incident PASSED [ 70%]
tests/test_week3_mcp_and_dedup_agent.py::test_search_validation[-5] PASSED [ 71%]
tests/test_week3_mcp_and_dedup_agent.py::test_search_validation[Redis-0] PASSED [ 71%]
tests/test_week3_mcp_and_dedup_agent.py::test_search_without_store PASSED [ 72%]
tests/test_week4_dedup_evals.py::test_load_seed_corpus PASSED            [ 72%]
tests/test_week4_dedup_evals.py::test_seed_with_memory_doubles PASSED    [ 72%]
tests/test_week4_dedup_evals.py::test_valid_eval_url PASSED              [ 73%]
tests/test_week4_dedup_evals.py::test_reject_unsafe_eval_url[] PASSED    [ 73%]
tests/test_week4_dedup_evals.py::test_reject_unsafe_eval_url[sqlite:///:memory:] PASSED [ 74%]
tests/test_week4_dedup_evals.py::test_reject_unsafe_eval_url[postgresql://localhost:5432/incidentops] PASSED [ 74%]
tests/test_week4_dedup_evals.py::test_reject_unsafe_eval_url[postgresql://localhost:5433/incidentops] PASSED [ 75%]
tests/test_week4_dedup_evals.py::test_reject_unsafe_eval_url[postgresql://localhost:5432/incidentops_eval] PASSED [ 75%]
tests/test_week4_dedup_evals.py::test_reject_unsafe_eval_url[postgresql://localhost:5433/incidentops_eval?dbname=incidentops] PASSED [ 75%]
tests/test_week4_dedup_evals.py::test_reject_same_database_alias PASSED  [ 76%]
tests/test_week4_dedup_evals.py::test_reset_guards_before_connect PASSED [ 76%]
tests/test_week4_dedup_evals.py::test_golden_dataset_balance_and_schema PASSED [ 77%]
tests/test_week4_dedup_evals.py::test_exact_scorer[actual0-expected0-yes] PASSED [ 77%]
tests/test_week4_dedup_evals.py::test_exact_scorer[actual1-expected1-no] PASSED [ 78%]
tests/test_week4_dedup_evals.py::test_exact_scorer[actual2-expected2-yes] PASSED [ 78%]
tests/test_week4_dedup_evals.py::test_exact_scorer[actual3-expected3-no] PASSED [ 78%]
tests/test_week4_dedup_evals.py::test_strategy_scorer[semantic_short_circuit-semantic_short_circuit-yes] PASSED [ 79%]
tests/test_week4_dedup_evals.py::test_strategy_scorer[langgraph_semantic_agent-langgraph_semantic_agent-yes] PASSED [ 79%]
tests/test_week4_dedup_evals.py::test_strategy_scorer[heuristic_fallback-langgraph_semantic_agent-no] PASSED [ 80%]
tests/test_week4_dedup_evals.py::test_strategy_scorer[langgraph_semantic_agent-semantic_short_circuit-no] PASSED [ 80%]
tests/test_week4_dedup_evals.py::test_judge_configuration_without_network PASSED [ 81%]
tests/test_week4_dedup_evals.py::test_predict_fn_preserves_native_strategy PASSED [ 81%]
tests/test_week4_dedup_evals.py::test_render_experiment_markdown PASSED  [ 81%]
tests/test_week4_triage_evals.py::test_harness_smoke PASSED              [ 82%]
tests/test_week4_triage_evals.py::test_offline_guard PASSED              [ 82%]
tests/test_week4_triage_evals.py::test_shared_builders_align_with_data_model PASSED [ 83%]
tests/test_week4_triage_evals.py::test_bdd_006_01_golden_dataset_structure_and_coverage PASSED [ 83%]
tests/test_week4_triage_evals.py::test_golden_dataset_reference_labels_are_immutable PASSED [ 84%]
tests/test_week4_triage_evals.py::test_golden_dataset_rejects_invalid_variants[nine_cases] PASSED [ 84%]
tests/test_week4_triage_evals.py::test_golden_dataset_rejects_invalid_variants[extra_case] PASSED [ 84%]
tests/test_week4_triage_evals.py::test_golden_dataset_rejects_invalid_variants[duplicate_ids] PASSED [ 85%]
tests/test_week4_triage_evals.py::test_golden_dataset_rejects_invalid_variants[empty_raw_text] PASSED [ 85%]
tests/test_week4_triage_evals.py::test_golden_dataset_rejects_invalid_variants[empty_severity] PASSED [ 86%]
tests/test_week4_triage_evals.py::test_golden_dataset_rejects_invalid_variants[invalid_severity] PASSED [ 86%]
tests/test_week4_triage_evals.py::test_golden_dataset_rejects_invalid_variants[invalid_team] PASSED [ 87%]
tests/test_week4_triage_evals.py::test_golden_dataset_rejects_invalid_variants[invalid_strategy] PASSED [ 87%]
tests/test_week4_triage_evals.py::test_golden_dataset_rejects_invalid_variants[expected_severity_variant] PASSED [ 87%]
tests/test_week4_triage_evals.py::test_golden_dataset_rejects_invalid_variants[expected_team_variant] PASSED [ 88%]
tests/test_week4_triage_evals.py::test_golden_dataset_rejects_invalid_variants[incomplete_coverage] PASSED [ 88%]
tests/test_week4_triage_evals.py::test_golden_dataset_rejects_invalid_variants[incident_id_mismatch] PASSED [ 89%]
tests/test_week4_triage_evals.py::test_golden_dataset_rejects_invalid_variants[unexpected_case_key] PASSED [ 89%]
tests/test_week4_triage_evals.py::test_golden_dataset_rejects_invalid_variants[unexpected_input_key] PASSED [ 90%]
tests/test_week4_triage_evals.py::test_golden_dataset_rejects_invalid_variants[wrong_type] PASSED [ 90%]
tests/test_week4_triage_evals.py::test_bdd_006_02_severity_and_team_exact_match PASSED [ 90%]
tests/test_week4_triage_evals.py::test_bdd_006_03_domain_contract_and_strategy PASSED [ 91%]
tests/test_week4_triage_evals.py::test_bdd_006_04_judge_configuration_without_network PASSED [ 91%]
tests/test_week4_triage_evals.py::test_bdd_006_05_skip_judge_uses_only_deterministic PASSED [ 92%]
tests/test_week4_triage_evals.py::test_bdd_006_07_judge_uses_referenced_evidence PASSED [ 92%]
tests/test_week4_triage_evals.py::test_recording_semantic_store_delegates_exactly PASSED [ 93%]
tests/test_week4_triage_evals.py::test_recording_semantic_store_propagates_exceptions PASSED [ 93%]
tests/test_week4_triage_evals.py::test_recording_semantic_store_rejects_self_reference PASSED [ 93%]
tests/test_week4_triage_evals.py::test_recording_semantic_store_isolates_late_retrievals PASSED [ 94%]
tests/test_week4_triage_evals.py::test_recording_semantic_store_no_secondary_search_and_sequential_isolation PASSED [ 94%]
tests/test_week4_triage_evals.py::test_evidence_bundle_excludes_unreferenced_candidates PASSED [ 95%]
tests/test_week4_triage_evals.py::test_judge_statuses_distinct_from_fallback_and_errors PASSED [ 95%]
tests/test_week4_triage_evals.py::test_bdd_006_06_same_inputs_corpus_isolation PASSED [ 96%]
tests/test_week4_triage_evals.py::test_bdd_006_07_runner_evidence_integration PASSED [ 96%]
tests/test_week4_triage_evals.py::test_bdd_006_05_skip_judge_runner_integration PASSED [ 96%]
tests/test_week4_triage_evals.py::test_judge_aggregation_dedup_coverage PASSED [ 97%]
tests/test_week4_triage_evals.py::test_run_metadata_and_calibration_template PASSED [ 97%]
tests/test_week4_triage_evals.py::test_isolation_post_checks_and_explicit_failures PASSED [ 98%]
tests/test_week4_triage_evals.py::test_predict_fn_preserves_native_strategies_and_receives_only_inputs PASSED [ 98%]
tests/test_week4_triage_evals.py::test_judge_extraction_recovers_persisted_trace_assessments PASSED [ 99%]
tests/test_week4_triage_evals.py::test_judge_extraction_uses_traces_when_result_df_lacks_judge_columns PASSED [ 99%]
tests/test_week4_triage_evals.py::test_runner_recovers_judge_from_persisted_traces PASSED [100%]

============================== warnings summary ===============================
tests/test_week4_dedup_evals.py::test_exact_scorer[actual0-expected0-yes]
  C:\Users\YeisonForero\Desktop\Talleres ISIA\Talleres-ISIA\.venv\Lib\site-packages\mlflow\store\tracking\sqlalchemy_store.py:357: SADeprecationWarning: The ``noload`` loader strategy is deprecated and will be removed in a future release.  This option produces incorrect results by returning ``None`` for related items. (deprecated since: 2.1)
    sqlalchemy.orm.configure_mappers()

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
============= 233 passed, 1 warning, 10 subtests passed in 15.88s =============
```

Resultado: **233 passed, 1 warning, 10 subtests passed**. La suite conserva las 191 pruebas heredadas y añade 42 pruebas nuevas de H006 (39 iniciales + 3 regresiones del defecto de extracción del juez).

Se conservan también las capturas anteriores `evidence/H006/ruff.txt` y `evidence/H006/pytest.txt` como parte del historial de verificación.

### 4.2 Salidas de Consola de las Corridas en MLflow (`run_dedup_eval` y `run_triage_eval`)

#### Deduplicación mediante el inspector de MLflow

Los registros revisados carecen de la salida original de consola de `run_dedup_eval` para el par seleccionado. El siguiente extracto proviene de la inspección de solo lectura de las corridas persistidas, conservada en `evals/dedup_report.md`. La tercera ejecución en `docs/WEEK4_GUIDED.md` registra los mismos valores.

```markdown
| Métrica | dedup_langgraph_agent | dedup_heuristic_baseline |
| --- | --- | --- |
| duplicate_decision_exact/mean | 1.0000 | 0.8750 |
| short_circuit_strategy/mean | 0.3750 | 0.0000 |
```

El cálculo documentado de groundedness usa seis veredictos `yes` y dos `no` por corrida, recuperados de las trazas.

#### Consola original de triaje

Fragmentos del JSON que el runner imprimió en `evidence/H006/triage_run.txt`. Cada bloque conserva las métricas originales de la corrida indicada.

`triage_rules_baseline` (`c5d3f469d29249769d792b5608454a81`)

```text
    "metrics": {
      "severity_exact_match/mean": 0.7,
      "team_exact_match/mean": 0.8,
      "domain_contract_and_strategy/mean": 0.0,
      "triage_rationale_quality/mean": null,
      "triage_rationale_quality/coverage": 0.0
    },
```

`triage_langgraph_agent` (`6b443828f711419cb9832813a17d08d9`)

```text
    "metrics": {
      "severity_exact_match/mean": 0.7,
      "team_exact_match/mean": 0.9,
      "domain_contract_and_strategy/mean": 0.7,
      "triage_rationale_quality/mean": null,
      "triage_rationale_quality/coverage": 0.0
    },
```

#### Recuperación de solo lectura de métricas del juez

`evidence/H006/triage_eval_recovery.md` documenta la consulta real a MLflow y los resultados recuperados. El registro conserva el patrón de consulta y las métricas en una tabla. La captura original de consola de esa recuperación no está disponible en los registros revisados.

```python
mlflow.search_traces(locations=[experiment_id], run_id=run_id, return_type="list")
```

La consulta permitió leer `trace.info.assessments` y recuperar 10 veredictos válidos por corrida. La calidad y la cobertura recuperadas se muestran en el resumen siguiente junto a los valores originales.

#### Cotejo textual de las justificaciones de fallback

La consola original de `triage_langgraph_agent` contiene las tres predicciones con `strategy: heuristic_fallback` y `prediction_status: fallback_unobserved`. Se cotejó el campo `rationale` con las justificaciones reconstruidas en `evidence/H006/triage_human_blind.md`.

| Caso | Texto en la captura de consola | Texto reconstruido | Resultado |
| --- | --- | --- | --- |
| `TRIAGE-02` | Bloqueo de acceso individual. | Bloqueo de acceso individual. | Coincidencia literal. |
| `TRIAGE-08` | Fallo HTTP 502 en servicio crφtico de pagos: P0 preventivo; alcance global por confirmar. | Fallo HTTP 502 en servicio crítico de pagos: P0 preventivo; alcance global por confirmar. | Coincide al corregir el carácter de consola `φ` a `í`. |
| `TRIAGE-10` | Sin evidencia de impacto suficiente para elevar severidad; requiere revisi≤n. | Sin evidencia de impacto suficiente para elevar severidad; requiere revisión. | Coincide al corregir el carácter de consola `≤` a `ó`. |

El cotejo verifica el texto que emitió el runner. Las tres trazas con error 429 siguen careciendo de la predicción final persistida.

#### Resúmenes de las corridas

**Deduplicación**

| Elemento | Baseline | Agente |
| --- | --- | --- |
| Nombre de corrida | `dedup_heuristic_baseline` | `dedup_langgraph_agent` |
| Run ID | `b645faab8c1f47cfb903717f926027e4` | `52f1d9b9b105468d8cac294a2c13a0c6` |
| `duplicate_decision_exact/mean` | 0.875 | 1.000 |
| `short_circuit_strategy/mean` | 0.000 | 0.375 |
| `dedup_rationale_groundedness/mean` | 0.750 (6/8) | 0.750 (6/8) |
| Detector | `HeuristicDuplicateDetector` | `LangGraphDuplicateDetector` |
| Dataset SHA-256 | `b8667919…f4284` | `b8667919…f4284` |

**Triaje**

| Elemento | Baseline | Agente |
| --- | --- | --- |
| Nombre de corrida | `triage_rules_baseline` | `triage_langgraph_agent` |
| Run ID | `c5d3f469d29249769d792b5608454a81` | `6b443828f711419cb9832813a17d08d9` |
| `severity_exact_match/mean` | 0.700 | 0.700 |
| `team_exact_match/mean` | 0.800 | 0.900 |
| `domain_contract_and_strategy/mean` | 0.000 | 0.700 |
| `triage_rationale_quality/mean` | 0.900 recuperada | 0.800 recuperada |
| `triage_rationale_quality/coverage` | 1.000 recuperada (original 0.0) | 1.000 recuperada (original 0.0) |
| Dataset SHA-256 | `8b79ef61…fae7` | `8b79ef61…fae7` |
| Juez | `gemini:/gemini-3.5-flash-lite` | `gemini:/gemini-3.5-flash-lite` |
| Rúbrica | `h006-v1` | `h006-v1` |

#### Inspección en MLflow

La inspección se realizó en el servidor local `http://localhost:5000` y con el inspector `evals/inspect_eval.py`. El experimento `incidentops-dedup-evals` contiene las corridas de referencia y sus repeticiones; el experimento `incidentops-triage-evals` contiene las dos corridas de triaje. Se verificaron:

- 8 trazas de baseline y 16 trazas del agente en deduplicación (8 casos + 8 trazas internas de embeddings/Gemini);
- 10 trazas de baseline y 10 trazas del agente en triaje;
- assessments por caso para `duplicate_decision_exact`, `short_circuit_strategy` y `dedup_rationale_groundedness`;
- assessments por caso para `severity_exact_match`, `team_exact_match`, `domain_contract_and_strategy` y `triage_rationale_quality`;
- asociación por `case_id`/`incident_id`, deduplicación de trazas internas y un veredicto por caso;
- recuperación de veredictos del juez desde `trace.info.assessments` con `mlflow.search_traces(locations=[experiment_id], run_id=..., return_type="list")`, sin reinvocar al proveedor.

`docker compose --profile eval ps` mostró `incidentops-db-eval` y `incidentops-mlflow` en estado `Up (healthy)` y `docker compose --profile eval config -q` terminó sin errores.

#### Aislamiento y verificación de producción

- Base experimental: `incidentops_eval` en `127.0.0.1:5433`, sin uso de `DATABASE_URL` operativa.
- Corpus canónico: ocho incidentes y ocho registros de embeddings; cero IDs `TRIAGE-*` en `incidents` o `incident_embeddings`.
- Mismo SHA-256 de dataset en ambas corridas de cada experimento.
- Exclusión del propio incidente verificada en la recuperación semántica.
- `git diff --name-only 66dd8f4 -- src/` produjo salida vacía; `git status --short src/` también quedó vacío.
- Ruff TID251 conserva la prohibición de `mlflow` y `evals` en `src/domain/`, `src/application/` y `src/adapters/inbound/`.

#### Limitaciones y pendientes de evidencia

- Las assessments persistidas de las tres trazas con error 429 permitieron contrastar severidad, equipo y estrategia. El cotejo textual se hizo con la consola del runner porque las trazas carecen de predicción final.
- La recuperación de veredictos fue de solo lectura; no se repitieron corridas ni se volvió a invocar a Gemini. Las métricas recuperadas deben citarse como recuperadas, no como métricas históricas originales.
- El juez y el agente comparten modelo; el riesgo de autopreferencia queda documentado y no se atribuye causalmente.
- La muestra es pequeña (8 y 10 casos); no hay inferencia estadística ni afirmación de superioridad.
- `TRIAGE-08` contiene el literal «sin mencionar HTTP 502», que introduce el código 502 y parcialmente invalida la intención del caso.
- La propuesta `h006-v2` no está implementada ni validada; la rúbrica `h006-v1` y los resultados observados no se modificaron.
- T043 queda abierta por el aplazamiento de la calibración humana independiente. T044 y T045 conservan sus dependencias y quedan abiertas hasta incorporar esa calibración y archivar la entrega completa.

#### Continuidad del trabajo

- El runner original buscaba los veredictos solo en `result.result_df`. La corrección incorpora las evaluaciones guardadas en `trace.info.assessments` y está cubierta por tres pruebas de regresión. La recuperación de solo lectura obtuvo veinte veredictos válidos de las dos corridas de triaje sin consumo adicional de Gemini.
- Al agotarse la cuota gratuita de DeepSeek V4.1 Flash Free, las correcciones documentales y la consolidación pasaron de OpenCode a Codex. La especificación, el plan, las tareas, la bitácora y las evidencias del repositorio permitieron retomar el trabajo desde el estado registrado.
- Las tres justificaciones de fallback reconstruidas coinciden con el texto emitido por el runner, tras corregir caracteres de la captura en dos casos. Las tres trazas con error 429 carecen de la predicción final persistida.
