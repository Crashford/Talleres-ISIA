# Contrato del golden dataset — H006

**Feature**: `006-triage-agent-evals`
**Archivo**: `evals/datasets/triage_golden.json`

---

## 1. Forma

Lista JSON de exactamente diez objetos:

```json
[
  {
    "case_id": "TRIAGE-01",
    "inputs": {
      "incident_id": "TRIAGE-01",
      "raw_text": "HTTP 502 en gateway de pagos con tarjeta"
    },
    "expectations": {
      "severity": "P0",
      "recommended_team": "Backend-Core",
      "expected_agent_strategy": "langgraph_agent"
    }
  }
]
```

## 2. Esquema

| Campo | Tipo | Obligatorio | Regla |
|---|---|---|---|
| `case_id` | `string` | Sí | Único; `TRIAGE-01`..`TRIAGE-10`. |
| `inputs` | `object` | Sí | Solo `incident_id` y `raw_text`. |
| `inputs.incident_id` | `string` | Sí | Igual a `case_id`; no vacío. |
| `inputs.raw_text` | `string` | Sí | Descripción literal; no vacía. |
| `expectations` | `object` | Sí | Solo `severity`, `recommended_team` y `expected_agent_strategy`. |
| `expectations.severity` | `string` | Sí | `P0`, `P1`, `P2` o `P3`. |
| `expectations.recommended_team` | `string` | Sí | `Backend-Core`, `Platform-SRE`, `Data-DBA` o `Security-IAM`. |
| `expectations.expected_agent_strategy` | `string` | Sí | Exactamente `langgraph_agent` en los diez casos. |

No se admiten claves adicionales en `inputs` ni en `expectations`.
`expected_severity` y `expected_team` son variantes prohibidas.

## 3. Validación previa

La validación se ejecuta antes de preparar el entorno experimental o invocar
MLflow. Debe comprobar:

1. Exactamente diez casos.
2. `case_id` únicos y en el rango `TRIAGE-01`..`TRIAGE-10`.
3. `inputs.incident_id == case_id`.
4. `raw_text`, `severity`, `recommended_team` y `expected_agent_strategy` no
   vacíos.
5. Cobertura de las cuatro severidades y los cuatro equipos.
6. `expected_agent_strategy == "langgraph_agent"` en los diez casos.
7. Sin campos faltantes, tipos incorrectos, IDs duplicados ni casos extra; las
   variantes `expected_severity` y `expected_team` se rechazan.
8. `sha256` del archivo para trazabilidad.

Si falla, se aborta sin métricas parciales.

## 4. Inmutabilidad

Las descripciones, severidades y equipos provienen del docente y no se modifican
para favorecer resultados observados. Cualquier cambio de referencia requiere una
decisión humana explícita y trazable; no es un ajuste del experimento.

## 5. Uso en MLflow

- El dataset que recibe `mlflow.genai.evaluate()` contiene `inputs` y
  `expectations`.
- El `predict_fn` de cada corrida recibe únicamente `inputs`:
  `incident_id` y `raw_text`.
- Las expectativas se usan solo por los scorers; nunca se pasan al baseline, al
  agente ni al juez.
- El juez no recibe `{{ expectations }}` en su rúbrica.

## 6. Relación con el corpus

Los IDs `TRIAGE-01`..`TRIAGE-10` son distintos de los ocho canónicos
`INC-1001`, `INC-1002`, `INC-1003`, `INC-1004`, `INC-1005`, `INC-1007`,
`INC-1009` e `INC-1010`. Los casos evaluados no se insertan en `incidents` ni en
`incident_embeddings`.

## 7. Criterios de aceptación

- Diez casos, cuatro severidades, cuatro equipos y `langgraph_agent` cubiertos.
- Huella `sha256` registrada en cada corrida.
- Sin expectativas filtradas al clasificador ni al juez.
- Sin modificación del archivo después de observar resultados.
