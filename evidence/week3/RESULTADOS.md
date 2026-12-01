\# Evidencias experimentales — Semana 3



\## 1. Información general



\- Asignatura: Ingeniería de Software Asistida por Inteligencia Artificial (ISIA).

\- Universidad Nacional de Colombia.

\- Proyecto: IncidentOps.

\- Actividad: Práctica guiada — MCP, búsqueda semántica y agentes.

\- Fecha de ejecución local: 1 de diciembre de 2026.

\- Entorno: Windows, PowerShell, Docker Desktop, OpenCode y Python.



\## 2. Infraestructura validada



| Componente | Resultado |

|---|---|

| OpenCode | 1.19.6 |

| Docker CLI | 29.9.3 |

| Docker Compose | 5.7.1 |

| PostgreSQL | Imagen pgvector/pgvector:pg16 |

| Extensión pgvector | 0.8.7 |

| Embeddings | Gemini, 768 dimensiones |

| Almacén semántico | PgVectorIncidentSemanticStore |

| Detector | LangGraphDuplicateDetector |

| Conectividad | Exitosa |



\## 3. Línea base heurística



Se registraron diez incidentes iniciales en SQLite y posteriormente se ejecutaron los escenarios de detección de duplicados.



| Incidente | Severidad | Duplicado | Referencias |

|---|---|---|---|

| INC-3101 | P0 | Sí | INC-1001, INC-1006 |

| INC-3102 | P2 | No | Ninguna |



Se evidenció un falso negativo en el escenario parafraseado debido a las limitaciones de la coincidencia literal de claves de agrupación.



\## 4. Detección semántica mediante LangGraph



| Incidente | Resultado observado |

|---|---|

| INC-3201 | Registrado e indexado con 768 dimensiones. |

| INC-3202 | Identificado como duplicado de INC-3201. |

| INC-3203 | No identificado como duplicado. |



El escenario INC-3202 permitió demostrar la detección de un duplicado parafraseado que la estrategia heurística no reconocía.



INC-3203 evidenció que el detector de duplicados puede diferenciar incidentes independientes, aunque el motor de triaje conserve limitaciones de interpretación contextual.



\## 5. Búsqueda semántica



Consulta: no pasan los pagos con tarjeta en checkout.



| Posición | Incidente | Similitud coseno |

|---|---|---:|

| 1 | INC-3202 | 0.7555721055519964 |

| 2 | INC-3201 | 0.7067798976318826 |

| 3 | INC-3203 | 0.6702822727847566 |



La recuperación de INC-3203 demuestra que la similitud semántica no implica necesariamente duplicidad.



\## 6. Incidentes técnicos durante la práctica



\### IT-01 — Docker Engine no disponible



\- Síntoma: imposibilidad de establecer conexión con el motor Linux de Docker Desktop.

\- Impacto: bloqueo inicial de la infraestructura PostgreSQL.

\- Resolución: recuperación de la disponibilidad de Docker Engine.

\- Estado: resuelto.



\### IT-02 — Persistencia inicial en SQLite



\- Síntoma: los incidentes registrados inicialmente no aparecían en el resumen.

\- Impacto: imposibilidad de establecer la línea base experimental.

\- Resolución: revisión de DATABASE\_URL, utilización de una ruta absoluta y registro secuencial de incidentes.

\- Estado: resuelto.

\- Limitación: no se aisló de forma concluyente la causa original.



\### IT-03 — Credencial Gemini sin configurar



\- Síntoma: GEMINI\_API\_KEY devolvía False.

\- Resolución: configuración de la credencial en .env y recarga de las variables de entorno.

\- Verificación: generación exitosa de un embedding de 768 dimensiones en 0.42 segundos.

\- Estado: resuelto.



\### IT-04 — Timeout del servidor MCP



\- Error: MCP error -32001: Request timed out.

\- Impacto: ausencia de respuesta al registrar y consultar incidentes.

\- Diagnóstico: verificación de persistencia, almacenamiento vectorial, ejecución independiente y perfilado mediante cProfile.

\- Hallazgo: la conexión mediante Psycopg consumía 130.027 de los 130.495 segundos perfilados.

\- Corrección: sustitución de localhost por 127.0.0.1 en DATABASE\_URL.

\- Ajuste complementario: timeout de 120000 milisegundos en opencode.json.

\- Verificación: búsqueda semántica exitosa desde Python y OpenCode.

\- Estado: resuelto.



\### IT-05 — Infracciones de Ruff



\- Regla: F401.

\- Archivos afectados:

&#x20; - tests/test\_spec\_004\_runtime\_health.py

&#x20; - tests/test\_triage\_rules.py

\- Resolución: eliminación de dos importaciones no utilizadas.

\- Verificación: All checks passed!

\- Estado: resuelto.



\## 7. Evaluación de rendimiento



| Métrica | Antes | Después |

|---|---:|---:|

| Búsqueda semántica directa | 130.75 s | 0.52 s |

| Similitud coseno | 0.835085583875394 | 0.835085583875394 |



\- Reducción del tiempo: 99.60%.

\- Factor de aceleración: 251.44.

\- El resultado de recuperación permaneció inalterado.



La demora se asoció experimentalmente al uso de localhost. No se confirmó de manera concluyente si su causa específica correspondía a IPv6 u otro mecanismo de resolución o conexión.



\## 8. Pruebas automatizadas



\### Ruff



Comando: uv run ruff check .



Resultado: All checks passed!



\### Pytest



Comando: uv run pytest -q



Resultado: 106 passed, 10 subtests passed in 4.98s.



No se reportaron pruebas fallidas.



\## 9. Deuda técnica identificada



El motor de triaje continúa utilizando reglas deterministas if/elif.



INC-3203 fue clasificado como payments-gateway, aunque su descripción indicaba que el gateway funcionaba normalmente y que el problema correspondía a Redis.



La incorporación de IA mejoró la detección de duplicados, pero no modificó las reglas de clasificación de componentes, severidad y equipos responsables.



\## 10. Limitaciones experimentales



\- No se confirmó el mecanismo exacto de la demora asociada a localhost.

\- No se capturaron trazas internas del agente durante el registro de INC-3203.

\- No se provocó deliberadamente un fallo de Gemini durante la demostración en vivo para verificar el fallback.

\- Los escenarios ejecutados constituyen una demostración funcional y no una evaluación estadística de precisión o recall.



\## 11. Conclusión



La práctica guiada permitió incorporar MCP como tercer adaptador primario de IncidentOps e integrar capacidades de recuperación semántica y detección de duplicados mediante pgvector, Gemini y LangGraph.



Los resultados experimentales respaldan la utilidad de combinar recuperación vectorial y verificación contextual, conservando la separación de responsabilidades de la arquitectura hexagonal.



La validación funcional, las pruebas automatizadas y la resolución de incidentes técnicos permiten establecer una

