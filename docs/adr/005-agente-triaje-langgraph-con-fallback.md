# ADR-005: Agente de triaje LangGraph con respaldo determinista tras un puerto de clasificación

- **Estado**: Aceptado
- **Fecha**: 2026-12-01
- **Autor(es)**: Equipo IncidentOps (decisión aprobada por el usuario; redacción asistida por IA)
- **Reemplaza a**: ADR-003 (parcialmente: únicamente la restricción de triaje exclusivamente determinista; se conservan intactos los principios de arquitectura hexagonal) y la cláusula equivalente de la Constitución vigente v1.1.0 (Principio I y Restricciones técnicas) relativa a que el triaje reside solo en el dominio como regla determinista.
- **Reemplazado por**: —

---

## 1. Contexto y Problema

IncidentOps debe clasificar severidad, componente, equipo responsable y clave de correlación con mayor fidelidad que el motor actual. La única decisión arquitectónica estructural y difícil de revertir en este ADR es **cómo incorporar un clasificador agéntico sin que LangGraph ni Gemini entren al dominio**, preservando un respaldo determinista.

El motor actual, `classify_incident_report` en el dominio, normaliza el texto (`_normalize`) y decide mediante coincidencia literal de subcadenas con tuplas fijas de frases (`_has`) y expresiones regulares puntuales. De esa implementación real se derivan limitaciones concretas, no mediciones experimentales:

- **Paráfrasis**: la clasificación depende de tokens literales. Por ejemplo, la rama de pagos reconoce la severidad P0 solo si el texto contiene exactamente `502` o `bad gateway`; una descripción equivalente de una puerta de enlace con error 5xx que no use esos términos cae en la rama genérica de pago sin elevación.
- **Interpretación contextual**: `_classify` aplica reglas en un orden fijo y exige co-ocurrencia de tokens. La detección de acceso cruzado entre organizaciones solo se activa cuando coinciden simultáneamente una frase de `cross_tenant` y otra de `access_bypass`; reportes de seguridad redactados con otro vocabulario quedan fuera de esa rama.
- **Reportes de seguridad**: al depender de listas cerradas de frases, un reporte que describa, por ejemplo, acceso a información de otro cliente sin usar los tokens predefinidos no se eleva a P0 y puede terminar en el fallback.
- **Fallback conservador**: cualquier reporte no reconocido retorna el valor `P3` con la clave `unclassified-request`, de modo que un caso grave mal redactado se degrada a baja severidad en lugar de ser marcado como ambiguo.
- **Ausencia de historial**: el triaje no consulta incidentes similares; `IncidentService.triage_incident` invoca directamente `classify_incident_report` y el almacén semántico solo se cablea para duplicados, no para clasificar.
- **Sin señal de ambigüedad**: `classify_incident_report` no calcula `consistency_ratio`, por lo que el resultado conserva el valor por defecto `1.0` del modelo `TriageResult`, sin reflejar incertidumbre.
- **Evidencia previa (INC-3102)**: la evidencia experimental de la práctica guiada (`RESULTADOS.md`) registra INC-3102 con severidad P2 y sin duplicados; de forma coherente con el motor literal, cuando el texto no contiene las expresiones `HTTP 502` ni `Bad Gateway` no se aplica la elevación a P0 de la rama de pago. No se extrapolan tasas de precisión o recall a partir de este caso aislado.
- **Aclaración sobre «hoy»**: la guía menciona un falso positivo histórico asociado a la palabra `hoy`, pero el código actual no contiene una regla explícita que eleve la severidad por esa palabra; la clasificación real de ese escenario se verificará en una evaluación posterior y no se presupone aquí.

La Constitución v1.1.0 exige que el dominio importe únicamente stdlib y módulos propios, y que las reglas de triaje permanezcan en el dominio. Cualquier solución debe respetar la frontera hexagonal y no puede afirmar mejoras de precisión sin evidencia medida.

---

## 2. Opciones Consideradas

1. **Opción A — Incorporar LangGraph y Gemini directamente en el motor de triaje del dominio**:
   - *Ventajas*: un único camino de clasificación, sin una capa de indirección adicional; el motor agéntico queda accesible desde cualquier caso de uso sin componer adaptadores.
   - *Desventajas*: el dominio pasaría a importar LangGraph, el cliente de Gemini y dependencias de red, violando el Principio II y las Restricciones técnicas; el núcleo dejaría de ser determinista y reproducible en pruebas aisladas; se acoplaría el dominio a un proveedor externo con costo, latencia y fallos propios; podría incorporar un respaldo determinista, pero aun así comprometería la independencia tecnológica del dominio.

2. **Opción B — Puerto de clasificación con adaptador LangGraph y respaldo determinista**:
   - *Ventajas*: se introduce `TriageClassifierPort` en la aplicación (typing.Protocol); `LangGraphTriageAgent` se implementa en los adaptadores de salida; se reutiliza `IncidentSemanticSearchPort` existente, junto con `PgVectorIncidentSemanticStore`, para aportar historial de incidentes similares; se conserva `classify_incident_report` encapsulado en un `RuleBasedTriageClassifier` ubicado en los adaptadores de salida como implementación del puerto y respaldo determinista; el dominio sigue importando solo stdlib y la frontera hexagonal permanece intacta; el adaptador es inyectable y sustituible en pruebas.
   - *Desventajas*: mayor composición explícita y dos rutas de evaluación que verificar (agéntica y determinista); la ruta agéntica añade latencia, costo y no determinismo dependiente del proveedor; exige disciplina para mantener la paridad de contrato entre ambas rutas.

---

## 3. Decisión Arquitectónica

Se adopta la **Opción B**. La frontera se respeta definiendo `TriageClassifierPort` e `IncidentSemanticSearchPort` en la capa de aplicación como contratos hexagonales. En los adaptadores de salida se ubican sus implementaciones: `LangGraphTriageAgent` y `RuleBasedTriageClassifier` para el puerto de clasificación, y `PgVectorIncidentSemanticStore` para el puerto de búsqueda semántica. `IncidentService` depende de `TriageClassifierPort` y no de un adaptador concreto; cuando no se inyecta un clasificador, delega conceptualmente en la función pura `classify_incident_report` del dominio como comportamiento por defecto. El agente reutiliza `IncidentSemanticSearchPort` para recuperar incidentes similares como contexto y colabora con `RuleBasedTriageClassifier` —que encapsula la función pura `classify_incident_report` del dominio— como respaldo determinista. El dominio conserva intactas sus reglas de triaje y no conoce LangGraph, Gemini ni red alguna. Se rechaza la Opción A porque trasladar LangGraph y Gemini al dominio rompería la frontera hexagonal e independencia tecnológica del núcleo, incluso si incorporara un respaldo determinista.

El alcance es una sola decisión estructural: la forma de incorporar el clasificador agéntico detrás de un puerto con respaldo determinista. Los detalles de contrato, criterios de aceptación y tareas corresponden a especificaciones y planes posteriores, que aquí no se definen.

```mermaid
flowchart LR
    subgraph IN[Adaptadores de entrada]
        REST[REST / FastAPI]
        CLI[CLI / Typer]
        MCP[MCP]
    end
    subgraph APP[Aplicación]
        SVC[IncidentService]
        TPORT[TriageClassifierPort]
        SPORT[IncidentSemanticSearchPort]
    end
    subgraph DOM[Dominio puro]
        CTR[classify_incident_report]
        MODEL[Modelos / TriageResult]
    end
    subgraph OUT[Adaptadores de salida]
        LGA[LangGraphTriageAgent]
        RULE[RuleBasedTriageClassifier]
        PGV[PgVectorIncidentSemanticStore]
        LLM[Gemini vía proveedor externo]
    end
    REST --> SVC
    CLI --> SVC
    MCP --> SVC
    SVC --> TPORT
    SVC -.->|sin clasificador inyectado| CTR
    LGA --> TPORT
    RULE --> TPORT
    PGV --> SPORT
    LGA --> SPORT
    LGA --> RULE
    LGA --> LLM
    RULE --> CTR
    CTR --> MODEL
```

Las flechas representan dependencia de código en dirección hacia el núcleo. Los adaptadores de salida implementan los puertos de la aplicación (`RULE -> TPORT`, `LGA -> TPORT`, `PGV -> SPORT`) y consumen el dominio (`RULE -> CTR`); `LangGraphTriageAgent` depende del puerto semántico, colabora con el respaldo determinista y usa Gemini como dependencia tecnológica externa del adaptador. `IncidentService` depende solo de `TriageClassifierPort` y, sin clasificador inyectado, puede delegar directamente en la función pura `classify_incident_report` del dominio (flecha punteada). El dominio no depende de ninguna capa externa.

---

## 4. Consecuencias y Trade-offs

- **Positivas**: la frontera hexagonal y el Principio II se mantienen; el dominio sigue siendo puro y determinista, verificable mediante pruebas aisladas; el respaldo `RuleBasedTriageClassifier` garantiza un resultado predecible ante fallos del proveedor; se reutiliza el `IncidentSemanticSearchPort` existente y su implementación `PgVectorIncidentSemanticStore` en lugar de duplicar recuperación semántica; los puertos hacen el clasificador y la búsqueda inyectables y sustituibles en pruebas aisladas; la capacidad agéntica puede usar historial de incidentes similares que el motor literal hoy no considera.
- **Negativas / Trade-offs**: se asume la composición explícita del puerto y su adaptador, además de mantener dos rutas de evaluación cuya paridad de contrato debe verificarse; la ruta agéntica introduce latencia, costo y resultados no deterministas dependientes de Gemini, y su indisponibilidad obliga a activar el respaldo; el contenido de los reportes se envía a un proveedor externo, lo que exige tratamiento de datos y defensa frente a instrucciones embebidas; la sustitución es **parcial**: ADR-003 se conserva íntegro en su decisión hexagonal y solo deja de ser excluyente la restricción de triaje exclusivamente determinista, de modo que la enmienda correspondiente de la Constitución requiere aprobación humana posterior y no se realiza en este ADR.
