# ADR-007: Estrategia de seguridad y guardrails en adaptadores primarios y secundarios

- **Estado**: Aceptado
- **Fecha**: 2026-12-15
- **Autor(es)**: Yeison Forero
- **Reemplaza a**: —
- **Reemplazado por**: —

---

## 1. Contexto y Problema

IncidentOps debe defenderse en profundidad frente a los vectores V1–V4 definidos por el taller. Esas amenazas se manifiestan en los límites del sistema: entradas externas no confiables, contenido procesado por agentes y MCP, invocaciones de herramientas y acceso a recursos o datos desde los adaptadores.

La arquitectura hexagonal vigente mantiene el dominio puro, la aplicación como dueña de los casos de uso y los puertos, y las tecnologías concretas en adaptadores primarios y secundarios. ADR-005 ya reconoce que el contenido de los reportes enviado a proveedores externos exige tratamiento de datos y defensa frente a instrucciones embebidas. La única decisión arquitectónica estructural y difícil de revertir que aborda este ADR es **dónde reside la estrategia de seguridad y guardrails para mitigar V1–V4 sin contaminar el dominio ni acoplar el núcleo a mecanismos de seguridad de IA**.

La solución debe preservar la pureza del dominio, la paridad entre interfaces y la posibilidad de probar los controles de forma offline. Los detalles operativos de Docker, MLflow y CI/CD quedan fuera de esta decisión y no constituyen decisiones arquitectónicas nuevas.

---

## 2. Opciones Consideradas

1. **Opción A — Seguridad y guardrails en adaptadores primarios y secundarios, manteniendo el dominio puro**:
   - *Ventajas*: preserva la pureza del dominio y la arquitectura hexagonal; concentra los controles en las fronteras donde entran y salen datos; permite reutilizar mecanismos de saneamiento, delimitación y validación entre adaptadores; hace posible probar los controles de forma offline y sustituirlos sin modificar el núcleo; mantiene la independencia respecto de proveedores externos de seguridad.
   - *Desventajas*: requiere mantener los mecanismos de detección y gestionar sus falsos positivos; exige aplicar una política consistente en varios adaptadores y verificar que los controles no se filtren hacia el dominio; añade costo de mantenimiento y pruebas de seguridad en las fronteras.

2. **Opción B — Proxy o modelo guardia externo, tipo Llama Guard**:
   - *Ventajas*: aporta inspección especializada de contenido y prompts mediante un servicio o modelo dedicado; centraliza parte de la política de seguridad fuera de los adaptadores de la aplicación.
   - *Desventajas*: introduce dependencias externas, latencia y complejidad operativa; puede exigir enviar contenido sensible a otro servicio; su disponibilidad condiciona la operación; si alguna ruta no atraviesa el proxy, la defensa queda incompleta.

3. **Opción C — Validaciones de prompts dentro del dominio**:
   - *Ventajas*: reduce aparentemente el número de componentes al ubicar las validaciones cerca de las reglas existentes.
   - *Desventajas*: viola la arquitectura hexagonal y acopla el dominio a mecanismos de seguridad de IA; contamina el núcleo con lógica de prompts y guardrails; dificulta la reutilización entre REST, CLI y MCP y encarece las pruebas aisladas y la evolución del dominio.

---

## 3. Decisión Arquitectónica

Se adopta la **Opción A: seguridad y guardrails en adaptadores primarios y secundarios, manteniendo el dominio puro**. La defensa en profundidad se distribuye en las fronteras: los adaptadores primarios aplican controles de entrada, saneamiento y delimitación de contenido externo no confiable antes de delegar en los casos de uso; los adaptadores secundarios aplican controles de salida, delimitación de contenido no confiable, protección de prompts y mínimo privilegio al interactuar con agentes, MCP, almacenamiento y proveedores externos.

El dominio MUST permanecer libre de lógica de prompts, guardrails y mecanismos de seguridad de IA. Los controles residen en los adaptadores, son reutilizables y verificables offline, y no introducen dependencias del núcleo hacia proveedores de seguridad. La autenticación HTTP opcional se conserva como control del adaptador primario correspondiente, sin convertirla en requisito del dominio ni de la aplicación.

Se rechaza la **Opción B** porque añade dependencias, latencia y complejidad operativa sin eliminar la necesidad de controles en las fronteras de IncidentOps. Se rechaza la **Opción C** porque viola la arquitectura hexagonal y acopla el dominio a mecanismos de seguridad de IA, comprometiendo su pureza y su independencia tecnológica.

```mermaid
flowchart LR
    subgraph IN["Adaptadores primarios"]
        ENTRY["REST · CLI · MCP"]
        GIN["Guardrails de entrada · saneamiento · delimitación"]
    end
    subgraph CORE["Núcleo hexagonal"]
        APP["Aplicación · IncidentService · puertos"]
        DOM["Dominio puro · reglas deterministas y SLA"]
    end
    subgraph OUT["Adaptadores secundarios"]
        GOUT["Guardrails de salida · protección de prompts · mínimo privilegio"]
        TECH["Agentes · MCP · persistencia · búsqueda semántica · proveedores"]
    end
    ENTRY -->|dependencia| GIN
    GIN -->|delegación| APP
    APP -->|dependencia| DOM
    GOUT -->|implementa puertos| APP
    TECH -->|dependencia de adaptador| GOUT
```

Las flechas representan dependencias de código en dirección hacia el núcleo o desde la tecnología concreta hacia su adaptador. El dominio no depende de los guardrails ni de los adaptadores; los controles de seguridad viven en las fronteras y el núcleo desconoce su implementación.

---

## 4. Consecuencias y Trade-offs

- **Positivas**: se preserva la pureza del dominio y la frontera hexagonal; los guardrails son reutilizables entre adaptadores primarios y secundarios; los controles pueden probarse offline sin Gemini, Internet ni Docker; la defensa en profundidad cubre entradas, contenido no confiable, herramientas y acceso a recursos; no se introduce una dependencia obligatoria de un proxy o modelo guardia externo; la autenticación HTTP opcional sigue siendo compatible con los contratos existentes.
- **Negativas / Trade-offs**: se asume el mantenimiento de los mecanismos de detección y la gestión de falsos positivos; los controles añaden procesamiento y pueden bloquear entradas legítimas; la política debe mantenerse consistente en varios adaptadores y verificarse con pruebas de seguridad; la calidad de la detección depende de controles propios al no adoptar un modelo guardia especializado; se requiere disciplina y verificación estática para evitar que la lógica de prompts o guardrails se filtre al dominio.
