# ADR-006: Plataforma de evaluación sistemática de agentes con MLflow 3 autohospedado

- **Estado**: Aceptado
- **Fecha**: 2026-12-10
- **Autor(es)**: Yeison Forero
- **Reemplaza a**: —
- **Reemplazado por**: —

---

## 1. Contexto y Problema

IncidentOps ya incorpora clasificadores deterministas y agentes basados en LangGraph detrás de puertos hexagonales. La práctica guiada implementó y verificó la infraestructura experimental de evaluación con MLflow 3 autohospedado, comparando ambos enfoques sobre un entorno aislado. Este ADR formaliza esa decisión arquitectónica y establece sus consecuencias: consolidar, como decisión estructural y difícil de revertir, la plataforma que ya registra corridas, datasets, parámetros, métricas exactas y juicios de calidad de justificación, de modo que la comparación cuantitativa entre clasificadores heredados y agentes sea reproducible y permanezca aislada de producción.

La única decisión arquitectónica estructural y difícil de revertir que aborda este ADR es **qué plataforma de evaluación sistemática de agentes se adopta y cómo se integra sin erosionar las fronteras existentes**. Las restricciones vigentes condicionan la elección:

- **Evaluación sistemática de agentes LangGraph**: se requiere ejecutar un mismo dataset contra múltiples predictores, con scorers deterministas (métricas exactas) y scorers asistidos por modelo (calidad de justificación), comparando resultados entre corridas de forma reproducible.
- **Preservación de la arquitectura hexagonal**: el dominio y la aplicación no pueden depender de infraestructura de evaluación, del SDK de MLflow ni de LangGraph. Los adaptadores de entrada tampoco importan adaptadores concretos ni herramientas experimentales. Esta es la política arquitectónica general de aislamiento del código de evaluación, distinta del mecanismo estático que la verifica: las reglas jerárquicas de Ruff (TID251 vía `flake8-tidy-imports`) prohíben `mlflow` y `evals` en `src/domain/`, `src/application/` y `src/adapters/inbound/`. Ruff es la comprobación estática de la frontera, no la política en sí.
- **Independencia respecto de la base de datos operativa**: la evaluación no debe mezclarse con los datos de producción. El entorno experimental mantiene su propia base aislada, con volumen y puerto propios, y la base operativa `db` permanece intacta y sin perfil de evaluación.
- **Preferencia por una plataforma local autohospedada**: se prioriza el tracking de evaluaciones en contenedores locales, sin licencias pagas ni cuentas externas, para conservar control sobre datos y trazas.
- **Reconocimiento del proveedor generativo externo**: Gemini continúa siendo un proveedor externo para la inferencia (agente, embeddings y juez). La plataforma no sustituye al proveedor; solo registra y compara sus resultados.

El paquete experimental `evals/` ya contiene infraestructura de evaluación en evals/ (`mlflow.genai.evaluate()`, scorers deterministas y un juez vía `make_judge` con `gemini:/`), junto con los contenedores `db-eval` y `mlflow` definidos bajo `profiles: ["eval"]` y volúmenes independientes. Este ADR formaliza la decisión estructural que subyace a esa infraestructura; no define su especificación, sus criterios de aceptación ni sus tareas.

---

## 2. Opciones Consideradas

1. **Opción A — MLflow 3 autohospedado**:
   - *Ventajas*: licencia Apache 2.0 sin cuentas ni licencias pagas; imagen oficial `ghcr.io/mlflow/mlflow:v3.18.0` ejecutable localmente en un perfil `eval` con backend SQLite sobre volumen propio; SDK unificado (`mlflow.genai.evaluate()`, `@scorer` y `make_judge`) que permite mezclar scorers deterministas con jueces asistidos por modelo declarados como `gemini:/...`; tracking de corridas, parámetros, métricas y trazas sin dependencia de servicios externos; ya integrado en el paquete experimental aislado y compatible con la separación hexagonal.
   - *Desventajas*: el servidor y su backend requieren mantenimiento local; consumen recursos del equipo anfitrión; no ofrece la profundidad de evaluación específica de agentes de plataformas dedicadas; la modalidad autohospedada no incorpora la gestión y el soporte de una nube gestionada.

2. **Opción B — LangSmith**:
   - *Ventajas*: integración nativa con LangChain y LangGraph; ecosistema de evaluación de agentes maduro mediante `openevals` y `agentevals`; modalidad gratuita en la nube que reduce el esfuerzo operativo; opción de autohospedaje en la edición Enterprise.
   - *Desventajas*: el uso cómodo y completo tiende a la nube del proveedor con cuenta externa; el autohospedaje queda sujeto a las condiciones de la edición Enterprise descritas en la guía; introduce acoplamiento con el ecosistema LangChain para una plataforma que debe evaluar también clasificadores deterministas ajenos a ese ecosistema.

3. **Opción C — Arize Phoenix**:
   - *Ventajas*: infraestructura liviana y de arranque sencillo; se apoya en OpenTelemetry, estándar abierto de observabilidad; buena experiencia para trazas y evaluación de LLM/agentes.
   - *Desventajas*: se distribuye bajo Elastic License 2.0, con condiciones distintas a una licencia permisiva pura; su ecosistema se compone de múltiples paquetes que hay que versionar y coordinar; la integración de scorers deterministas y jueces exige más piezas que un SDK unificado.

4. **Opción D — Langfuse autohospedado**:
   - *Ventajas*: núcleo con licencia MIT; interfaz de gestión completa y orientada a producto; autohospedaje con control de datos.
   - *Desventajas*: la topología autohospedada es operativamente más pesada, al combinar servicios como ClickHouse, Redis y MinIO además del propio servidor; mayor superficie de configuración y mantenimiento local que una plataforma con backend SQLite.

---

## 3. Decisión Arquitectónica

Se adopta la **Opción A: MLflow 3 autohospedado** como plataforma de evaluación sistemática de agentes de IncidentOps. La elección se justifica frente a las demás alternativas sin descartarlas en términos absolutos:

- Frente a **LangSmith**, MLflow evita atar la evaluación al ecosistema LangChain y permite evaluar en pie de igualdad los clasificadores deterministas heredados y los agentes LangGraph con un único SDK; además, mantiene el tracking en local sin depender de una cuenta en la nube ni de las condiciones de una edición Enterprise para el autohospedaje. LangSmith sigue siendo una alternativa razonable cuando se busca máxima integración con LangChain y se acepta su modelo de nube o Enterprise.
- Frente a **Arize Phoenix**, MLflow ofrece una licencia permisiva (Apache 2.0) y un SDK unificado con scorers deterministas y jueces declarativos, sin coordinar un ecosistema de múltiples paquetes. Phoenix sigue siendo una opción válida cuando se prioriza una infraestructura liviana centrada en OpenTelemetry y se aceptan las condiciones de su licencia.
- Frente a **Langfuse autohospedado**, MLflow reduce la complejidad operativa al operar con un backend SQLite en un solo contenedor, en lugar de una topología con ClickHouse, Redis y MinIO. Langfuse sigue siendo preferible cuando se necesita una interfaz de producto completa y se está dispuesto a asumir su mayor costo operativo.

La integración respeta la arquitectura hexagonal: la evaluación vive exclusivamente en el paquete experimental `evals/`, separado de `src/`; consume los adaptadores de salida existentes y el SDK de MLflow, pero ninguna capa de producción importa `evals` ni `mlflow`. La política arquitectónica general es el aislamiento del código de evaluación respecto de producción; su mecanismo de protección estática son las reglas jerárquicas de Ruff (TID251 vía `flake8-tidy-imports`), que prohíben `mlflow` y `evals` específicamente en `src/domain/`, `src/application/` y `src/adapters/inbound/`. Ruff verifica la frontera, pero la política de aislamiento es independiente de esa comprobación. Los agentes dependen de los puertos de la aplicación y usan adaptadores de persistencia y recuperación semántica configurados de forma independiente por composición: la operativa apunta a `db` y la experimental apunta a `db-eval`. La infraestructura experimental se aísla en contenedores bajo `profiles: ["eval"]`: `db-eval` con su propio volumen y puerto, y `mlflow` con backend SQLite en volumen propio; la base operativa `db` y su volumen permanecen independientes, y la evaluación utiliza exclusivamente `db-eval`.

```mermaid
flowchart LR
    subgraph SRC["src/ — producción"]
        subgraph IN["Adaptadores de entrada"]
            ENTRY["REST · CLI · MCP"]
        end
        subgraph APP["Aplicación"]
            SVC["IncidentService"]
            PORTS["Puertos: clasificación · persistencia · búsqueda semántica"]
        end
        subgraph DOM["Dominio puro"]
            CORE["Reglas deterministas · SLA"]
        end
        subgraph OUT["Adaptadores de salida"]
            AGENTS["Agente LangGraph · detección de duplicados"]
            PERS["Adaptadores de persistencia y recuperación semántica"]
        end
        ENTRY --> SVC
        SVC --> PORTS
        SVC --> CORE
        AGENTS --> PORTS
        PERS --> PORTS
    end

    subgraph EVALPKG["evals/ — paquete experimental aislado"]
        HARNESS["Harness mlflow.genai.evaluate · scorers · jueces gemini:/"]
    end

    subgraph OPCOMP["Composición operativa"]
        DBOPS["db — operativa, sin perfil"]
        VOLOPS[("postgres_data")]
        DBOPS --- VOLOPS
    end

    subgraph EXCOMP["Composición experimental"]
        subgraph PROF["profiles: eval"]
            DBEVAL["db-eval"]
            MLFLOW["mlflow"]
        end
        VOLBEVAL[("postgres_eval_data")]
        VOLML[("mlflow_data")]
        DBEVAL --- VOLBEVAL
        MLFLOW --- VOLML
    end

    PERS -.->|composición operativa| DBOPS
    PERS -.->|composición experimental| DBEVAL
    HARNESS -->|instancia agentes sobre puertos| AGENTS
    HARNESS -->|usa exclusivamente| DBEVAL
    HARNESS -->|tracking| MLFLOW

    RUFF{{"Ruff TID251 (estático): prohíbe mlflow y evals en src/domain, src/application, src/adapters/inbound"}} -.->|verifica frontera| SRC
```

Las flechas continuas representan dependencias de código o de ejecución y las punteadas, configuración o verificación. `evals/` depende de los adaptadores de salida y de MLflow, nunca al revés; `src/` (dominio, aplicación y adaptadores de entrada) no conoce `evals` ni `mlflow`. Los agentes dependen de los puertos de la aplicación y usan adaptadores de persistencia y recuperación semántica que se configuran de forma independiente según la composición: la operativa apunta a `db` y la experimental apunta a `db-eval`. La evaluación utiliza exclusivamente `db-eval`; `db` permanece en la composición operativa y no es una dependencia requerida por el entorno experimental. Ruff TID251 es el mecanismo de protección estática que prohíbe `mlflow` y `evals` en `src/domain/`, `src/application/` y `src/adapters/inbound/`; se distingue de la política arquitectónica general de aislamiento del código de evaluación, que Ruff verifica pero no define. Gemini permanece como proveedor externo de inferencia para el agente, los embeddings y el juez; MLflow no lo sustituye, solo registra y compara sus resultados.

---

## 4. Consecuencias y Trade-offs

- **Positivas**: se adopta un tracking reproducible de corridas, datasets, parámetros, métricas exactas y juicios de justificación con un SDK unificado; se habilita la comparación cuantitativa entre clasificadores deterministas heredados y agentes LangGraph; se preserva la arquitectura hexagonal porque la evaluación reside en `evals/` y el aislamiento del código de evaluación se verifica con Ruff TID251; la infraestructura experimental queda aislada de la base operativa mediante contenedores, puertos y volúmenes independientes; se evitan licencias pagas y cuentas externas para el tracking por el uso de una plataforma local autohospedada con licencia Apache 2.0.
- **Negativas / Trade-offs**: se asume el mantenimiento local del servidor MLflow y de su backend SQLite, junto con su consumo de recursos del equipo anfitrión; persiste la dependencia de Gemini como proveedor externo de inferencia, de modo que cuotas, latencia y disponibilidad del proveedor condicionan las corridas; los jueces asistidos por modelo introducen variabilidad entre ejecuciones y riesgo de sesgo, por lo que requieren calibración humana y revisión crítica de sus veredictos; la exactitud de las métricas depende de la calidad y estabilidad del dataset de referencia; y el autohospedaje no aporta la gestión, el soporte ni la profundidad específica de evaluación de agentes de una plataforma gestionada dedicada.
