<!--
Sync Impact Report
- Version change: 2.1.0 → 2.2.0
- Modified principles: no existing principle removed or incompatibly redefined;
  I–IX are preserved intact. New principle added: X. Seguridad en adaptadores,
  guardrails y mínimo privilegio (ADR-007).
- Added sections: cláusulas de pureza del dominio, saneamiento y delimitación de
  contenido externo no confiable, defensa en profundidad y mínimo privilegio en
  los principios y en "Restricciones técnicas"; quality gates de seguridad con
  Ruff S y cobertura mínima del 80% sobre dominio y aplicación en "Flujo de
  desarrollo y puertas de calidad".
- Removed sections: none.
- Templates reviewed: constitution-template (resolved layer: core, via
  resolve-template.sh); dependent templates read the constitution at runtime and
  require no edits here.
- Follow-up TODOs: none. Ratification date preserved (2026-11-24).
-->

# Constitución de IncidentOps

## Core Principles

### I. Dominio determinista como núcleo y respaldo
Las entidades, el cálculo SLA y las reglas de triaje deterministas residen en el
dominio (modelos, triaje y calculadora). `classify_incident_report` MUST
permanecer como función pura de respaldo determinista. El dominio MUST NOT
depender de SDK de IA, LangGraph, MCP, pgvector, HTTP, CLI, drivers ni
infraestructura, y MUST importar únicamente stdlib y módulos propios. Ninguna
capa externa duplica las reglas deterministas. La urgencia subjetiva no eleva por
sí sola la severidad. Las claves de correlación identifican candidatos a
duplicados, no confirman causa raíz. Los equipos válidos son Backend-Core,
Platform-SRE, Data-DBA y Security-IAM.

### II. Arquitectura hexagonal estricta (ADR-003, ADR-004, ADR-005)
El dominio y la aplicación importan únicamente stdlib y módulos propios: no
dependen de HTTP, CLI, drivers ni de infraestructura. La aplicación define los
casos de uso en IncidentService y los puertos secundarios con typing.Protocol,
incluidos IncidentRepositoryPort, IncidentSemanticSearchPort y
TriageClassifierPort. Los clasificadores basados en IA MUST residir
exclusivamente en los adaptadores de salida e implementar TriageClassifierPort;
la recuperación semántica MUST realizarse mediante IncidentSemanticSearchPort,
sin dependencias directas del núcleo hacia tecnologías de almacenamiento
vectorial. Los adaptadores de entrada REST, CLI y MCP delegan en el mismo caso de
uso y no importan repositorios ni adaptadores concretos. La composición
selecciona los adaptadores de salida. MCP es un adaptador de entrada implementado
durante la práctica guiada que no altera el núcleo. El núcleo desconoce
LangGraph, Gemini, pgvector y el SDK de MCP.

### III. Políticas de SLA y estados
P0: 60 min; P1: 240 min, ambos 24/7. P2: 480 min; P3: 1440 min, ambos
L-V [08:00, 18:00), sin festivos configurados. Incumplimiento si los minutos
completos exceden el límite; escalamiento desde el 75% exacto, incluso después
del vencimiento mientras no se resuelva. RESOLVED usa resolved_at, conserva el
incumplimiento histórico y no escala. Se respetan las reglas de fechas de ADR-002.
Estados: OPEN, IN_PROGRESS, ESCALATION_REQUIRED y RESOLVED; H002 consulta
exclusivamente OPEN e IN_PROGRESS.

### IV. Paridad y aceptación verificable
REST, CLI y MCP MUST compartir el mismo IncidentService y producir resultados
equivalentes sin duplicar lógica de negocio. Cada especificación MUST expresar
escenarios Given / When / Then en lenguaje de negocio, con pruebas de aceptación
pytest trazables y almacenamiento aislado cuando corresponda. Las pruebas
automatizadas MUST ser completamente offline mediante dobles de prueba del modelo
generativo y de la recuperación semántica; MUST NOT requerir Gemini, Internet ni
Docker. Se conservan las regresiones de hitos anteriores.

### V. Calidad y simplicidad
Python >=3.10 gestionado con uv. REST usa FastAPI y Pydantic v2; CLI usa Typer.
El sistema no usa ORM: SQLite3 estándar para desarrollo local y pruebas, y
PostgreSQL con el driver psycopg[binary] en el adaptador de salida (ADR-004).
Ruff MUST validar las fronteras de imports; pytest MUST verificar aceptación y
regresiones. No incorporar funcionalidades de hitos futuros sin aprobación.

### VI. Persistencia dual y paridad temporal (ADR-004)
La persistencia MUST implementar IncidentRepositoryPort con dos adaptadores:
sqlite3 para desarrollo local y pruebas, y psycopg[binary] para PostgreSQL.
DATABASE_URL MUST seleccionar el adaptador; si está ausente, MUST resolver a
SQLite en memoria `sqlite:///:memory:`. Los timestamps MUST almacenarse como
TEXT en ISO 8601 en ambos motores para garantizar paridad temporal. El filtrado
SQL parametrizado, el JOIN y el índice compuesto de ADR-001 se conservan en el
adaptador SQLite.

### VII. Despliegue reproducible en contenedores (ADR-004)
Docker Compose MUST definir los servicios `api` y `db`; `db` MUST usar la imagen
`pgvector/pgvector:pg16`, basada en PostgreSQL 16 e incorporada durante la
práctica guiada para soportar pgvector. La misma aplicación MUST operar con
SQLite local o con PostgreSQL según DATABASE_URL, sin ramas de lógica de negocio
por entorno. La persistencia dual de ADR-004 se conserva. Este ajuste normativo
reconcilia la norma con la imagen realmente usada por docker-compose.yml y no
elimina ninguno de los principios de persistencia.

### VIII. Triaje agéntico con respaldo determinista (ADR-005)
El triaje agéntico MUST ejecutarse a través de TriageClassifierPort inyectado
desde la composición. El sistema MUST activar automáticamente el respaldo
determinista (`classify_incident_report`) ante ausencia de credenciales del
proveedor, errores del proveedor, tiempos agotados o resultados agénticos
inválidos. La ausencia de resultados históricos o un fallo de recuperación
semántica MUST NOT impedir la clasificación agéntica cuando el proveedor
generativo siga disponible. Toda respuesta agéntica se valida contra el contrato
de TriageResult antes de aceptarse; si no lo cumple, se aplica el respaldo
determinista.

### IX. Evaluación sistemática de agentes y calibración humana (ADR-006)
Todo código de evaluación experimental MUST residir en `evals/`, fuera del código
de producción y del núcleo hexagonal. El dominio, la aplicación y los adaptadores
de entrada MUST NOT depender de mlflow ni de evals; las fronteras MUST
verificarse mediante Ruff TID251 en src/domain/, src/application/ y
src/adapters/inbound/. Las evaluaciones MUST utilizar infraestructura
experimental dedicada mediante `profiles: ["eval"]` de Docker Compose, con los
servicios `db-eval` y `mlflow`, puertos y volúmenes independientes. Las
evaluaciones MUST NOT alterar los datos de la base operativa `db`; la
configuración y la siembra experimental MUST usar exclusivamente
EVAL_DATABASE_URL y conservar las guardas de seguridad existentes. Toda
evaluación sistemática de agentes MUST combinar scorers deterministas sobre
contratos estructurados y evaluadores LLM-as-a-Judge sobre la calidad de las
justificaciones. El modelo del juez MUST ser parametrizable mediante
GEMINI_JUDGE_MODEL, independientemente de GEMINI_MODEL; se MUST preferir un
modelo distinto al evaluado cuando esté disponible y documentar los posibles
sesgos cuando se utilice el mismo. Las pruebas automatizadas de datasets,
scorers, jueces y runners MUST ser completamente offline mediante dobles de
prueba, sin requerir Gemini, Docker, Internet ni un servidor MLflow activo. Los
jueces LLM MUST someterse periódicamente a auditoría mediante veredictos
humanos, matriz de confusión y análisis de acuerdos y desacuerdos. Las métricas
MUST corresponder a resultados experimentales reales; se MUST distinguir errores
del proveedor, resultados no disponibles y evaluaciones negativas, y MUST NOT
modificarse las expectativas del golden dataset para favorecer resultados
observados. La evaluación de agentes MUST conservar la separación entre
exactitud funcional, cumplimiento del contrato, estrategia de ejecución y
calidad de justificación.

### X. Seguridad en adaptadores, guardrails y mínimo privilegio (ADR-007)
El dominio MUST permanecer puro frente a lógica de prompts y guardrails: MUST NOT
contener validaciones de prompts, saneamiento de contenido, detección de
inyección ni controles de seguridad de IA, y MUST NOT depender de proveedores o
SDK de guardrails. La defensa en profundidad MUST aplicarse en adaptadores
primarios y secundarios: los primarios MUST validar y sanear entradas y delimitar
contenido externo no confiable antes de invocar los casos de uso; los secundarios
MUST controlar prompts, respuestas, herramientas y acceso a recursos. Todo
contenido externo no confiable proveniente de reportes, historiales, búsqueda
semántica, MCP o proveedores generativos MUST sanearse y delimitarse como datos,
MUST NOT interpretarse como instrucciones y MUST conservar la advertencia de
contenido no confiable en las respuestas de agentes y MCP. Los adaptadores,
agentes, herramientas MCP y procesos MUST operar bajo mínimo privilegio por
defecto: permisos, credenciales, escritura y acceso a red o datos MUST limitarse a
lo necesario, con modo de solo lectura cuando no se requiera mutación. La
autenticación HTTP permanece opcional conforme a los contratos del taller y,
cuando se configure, MUST aplicarse en el adaptador primario sin exigirla al
dominio ni a la aplicación.

## Restricciones técnicas

La frontera hexagonal es obligatoria: el núcleo no conoce SQLite, PostgreSQL,
HTTP, CLI, ORMs, SDK de IA, LangGraph, MCP ni pgvector. Las reglas de triaje
deterministas y las políticas de SLA permanecen en el dominio; los clasificadores
basados en IA y la recuperación semántica residen en adaptadores de salida que
implementan sus puertos. Ruff MUST verificar las fronteras de importación mediante
las reglas jerárquicas de pyproject.toml y los ruff.toml de src/domain,
src/application y src/adapters/inbound. Las pruebas MUST ser completamente
offline: usan SQLite en memoria, repositorio aislado y dobles del modelo
generativo y de la recuperación semántica; no dependen de Gemini, Internet ni
Docker. Un cambio de motor o de driver requiere un ADR previo; ADR-001 se conserva
para SQLite y ADR-004 rige el despliegue dual.

El código de evaluación experimental MUST permanecer aislado en `evals/`; el
dominio, la aplicación y los adaptadores de entrada MUST NOT depender de mlflow
ni de evals, y Ruff TID251 MUST verificar esas fronteras en src/domain/,
src/application/ y src/adapters/inbound/. La infraestructura experimental MUST
ejecutarse exclusivamente mediante `profiles: ["eval"]` con los servicios
`db-eval` y `mlflow`, puertos y volúmenes independientes, usando
EVAL_DATABASE_URL y sin alterar los datos de la base operativa `db`. Esta
separación preserva las decisiones de ADR-001 a ADR-005 y la independencia del
núcleo respecto de las tecnologías de evaluación.

La defensa en profundidad MUST residir en adaptadores primarios y secundarios; el
dominio MUST NOT incorporar lógica de prompts, guardrails ni mecanismos de
seguridad de IA. El contenido externo no confiable MUST sanearse y delimitarse en
agentes y MCP, y los adaptadores MUST aplicar mínimo privilegio por defecto. La
autenticación HTTP permanece opcional según los contratos del taller. El análisis
estático de seguridad MUST incluir Ruff S en las compuertas de calidad, junto con
la verificación de fronteras de importación existente. Estas reglas desarrollan
ADR-007 y preservan ADR-001 a ADR-006.

## Flujo de desarrollo y puertas de calidad

Antes de implementar: especificar, clarificar, planificar, desglosar tareas,
analizar consistencia y obtener aprobación humana. Cada especificación MUST
expresar escenarios Given / When / Then y pruebas pytest trazables, con paridad
REST/CLI/MCP y almacenamiento aislado. La verificación MUST incluir
`uv run ruff check src/ evals/ tests/` y `uv run pytest -v`, con pruebas
completamente offline y la evaluación experimental ejecutada de forma
independiente sobre infraestructura dedicada. Cada evaluación MUST preservar la
trazabilidad de resultados (corridas, datasets y modelos) y la calibración
humana de los jueces mediante veredictos humanos, matriz de confusión y análisis
de acuerdos y desacuerdos. Se conservan las regresiones de hitos anteriores. Las
compuertas de calidad y seguridad MUST incluir Ruff S para el análisis estático de
seguridad y una cobertura mínima del 80% sobre dominio y aplicación, verificada
con pruebas offline. El cumplimiento de los guardrails y controles en adaptadores
MUST verificarse sin requerir Gemini, Internet ni Docker. La autenticación HTTP
opcional MUST permanecer opcional conforme a los contratos del taller y, cuando se
configure, MUST validarse en el adaptador primario. AGENTS.md mantiene el manual
operativo; ROADMAP.md expresa visión de producto; los ADR registran decisiones
estructurales inmutables. No afirmar resultados sin evidencia.

## Governance

Esta Constitución rige los hitos a partir de su ratificación. Las enmiendas
requieren revisión humana, justificación, fecha y versión semántica: MAJOR para
eliminación o redefinición incompatible de principios; MINOR para principios o
secciones nuevas y ampliaciones materiales; PATCH para aclaraciones y ajustes no
semánticos. La sustitución parcial de una restricción previa mediante un ADR que
deje de ser compatible con el texto del principio afectado MUST registrarse como
MAJOR. Los ADR aceptados se preservan; si una decisión cambia, se emite otro
ADR. Cada plan y revisión MUST comprobar el cumplimiento de estos principios; una
desviación requiere aprobación y registro explícitos.

**Version**: 2.2.0 | **Ratified**: 2026-11-24 | **Last Amended**: 2026-12-15
