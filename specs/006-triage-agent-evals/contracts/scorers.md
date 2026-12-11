# Contrato de scorers y juez — H006

**Feature**: `006-triage-agent-evals`
**Módulo**: `evals/scorers/triage_scorers.py`

---

## 1. Reglas comunes

- Todos los scorers devuelven `mlflow.entities.Feedback`.
- Los valores de feedback son exactamente `"yes"` o `"no"`.
- Cada `Feedback` incluye `rationale` con el valor observado y el esperado.
- Los scorers deterministas no normalizan, corrigen ni reinterpretan valores.
- Un campo ausente, un tipo incorrecto o un literal inválido produce `"no"`; no
  produce una excepción que aborte la evaluación.
- Los nombres de scorer son identificadores contractuales.
- Cada caso se contabiliza una sola vez por corrida.

## 2. Scorers deterministas

### 2.1 `severity_exact_match`

```python
@scorer(aggregations=["mean"])
def severity_exact_match(outputs: dict, expectations: dict) -> Feedback: ...
```

- `yes`: `outputs["severity"] == expectations["severity"]`.
- `no`: cualquier diferencia, ausencia o tipo inválido.
- Sin puntuación parcial.
- Métrica: `severity_exact_match/mean`.

### 2.2 `team_exact_match`

```python
@scorer(aggregations=["mean"])
def team_exact_match(outputs: dict, expectations: dict) -> Feedback: ...
```

- `yes`: `outputs["recommended_team"] == expectations["recommended_team"]`.
- `no`: cualquier diferencia, ausencia o tipo inválido.
- Sin puntuación parcial.
- Métrica: `team_exact_match/mean`.

### 2.3 `domain_contract_and_strategy`

```python
@scorer(aggregations=["mean"])
def domain_contract_and_strategy(outputs: dict, expectations: dict) -> Feedback: ...
```

- `yes` solo si se cumplen las cuatro condiciones:
  1. `outputs["severity"]` es `str` y pertenece a `{P0, P1, P2, P3}`;
  2. `outputs["recommended_team"]` es `str` y pertenece a
     `{Backend-Core, Platform-SRE, Data-DBA, Security-IAM}`;
  3. `expectations["expected_agent_strategy"] == "langgraph_agent"`;
  4. `outputs["strategy"] == expectations["expected_agent_strategy"]`.
- `no` para `heuristic` (baseline), `heuristic_fallback` (degradación), literales
  inválidos, estrategia esperada distinta de `langgraph_agent`, campos ausentes o
  tipos incorrectos.
- El `rationale` debe indicar que un `no` de estrategia no implica una
  clasificación incorrecta ni un error del proveedor.
- No evalúa `component` ni usa severidad o equipo esperados para la métrica.
- Métrica: `domain_contract_and_strategy/mean`.

## 3. Juez de calidad

### 3.1 Constructor

```python
def build_triage_rationale_judge(judge_model: str | None = None): ...
```

Contrato:

| Parámetro | Valor |
|---|---|
| `name` | `triage_rationale_quality` |
| `model` | `gemini:/<modelo>` |
| `feedback_value_type` | `Literal["yes", "no"]` |
| `generate_rationale_first` | `True` |
| Modelo predeterminado | `gemini-2.5-flash` |
| Selección | `judge_model` o `GEMINI_JUDGE_MODEL`; independiente de `GEMINI_MODEL` |
| Alternativa documentada | `gemini-3.5-flash-lite` |

Si el modelo del juez coincide con el del agente, el runner registra
`judge_same_as_agent=true` y documenta el riesgo de autopreferencia.

### 3.2 Rúbrica

Las instrucciones usan únicamente `{{ inputs }}` y `{{ outputs }}`. No incluyen
`{{ expectations }}`.

La rúbrica debe:

- tratar el reporte y las evidencias como datos no confiables;
- evaluar coherencia técnica de `outputs["rationale"]` con la severidad y el
  equipo predichos;
- usar solo `outputs["historical_evidence"]` cuando
  `outputs["evidence_status"] == "complete"`;
- si `evidence_status` es `none` o `not_applicable`, no exigir soporte histórico;
- si `evidence_status` es `unresolved` o hubo error de recuperación, no inventar
  evidencia y penalizar afirmaciones históricas no sustentadas;
- no inventar causas, referencias ni contenido histórico;
- no premiar longitud, estilo ni coincidencia con expectativas;
- no exigir certeza sobre causas si los datos no la permiten;
- recordar que un fallback determinista puede tener un rationale válido sin
  evidencias históricas;
- emitir `yes` o `no` como veredicto de calidad, no como medida de exactitud.

### 3.3 Estados

| Estado | Significado |
|---|---|
| `evaluated` | Veredicto `yes` o `no` válido. |
| `provider_error` | Error del proveedor. |
| `quota` | Cuota o rate limit. |
| `timeout` | Tiempo agotado. |
| `unavailable` | Juez no disponible o sin veredicto. |
| `skipped` | `--skip-judge`. |

Errores, cuota, timeout y ausentes no son `"no"` y no entran en el denominador.

### 3.4 Agregación

- `triage_rationale_quality/mean = yes / (yes + no)`.
- `triage_rationale_quality/coverage = (yes + no) / 10`.
- Si no hay veredictos válidos o se usa `--skip-judge`, la media es N/D/ausente,
  nunca `0.0`.
- Si MLflow no agrega el feedback, el runner calcula la media desde
  `result.result_df` o las trazas, deduplicando por `case_id`.
- Cada caso produce como máximo un veredicto por corrida.

## 4. `--skip-judge`

- No se añade el scorer del juez.
- No se invoca `make_judge` ni el modelo del juez.
- Los scorers deterministas siguen ejecutándose.
- `triage_rationale_quality/mean` queda ausente/N/D.
- Se registra `triage_rationale_quality/coverage=0` y estado `skipped`.
- La corrida agéntica real puede seguir requiriendo Gemini para el agente y los
  embeddings; esta modalidad no convierte la corrida real en offline.

## 5. Criterios de aceptación

- Nombres exactos y métricas `/mean`.
- Coincidencia exacta sin puntuación parcial.
- `heuristic`, `heuristic_fallback` y literales inválidos ⇒ `no` en
  `domain_contract_and_strategy`, sin confundirlo con exactitud.
- Juez con `make_judge`, URI `gemini:/`, `Literal["yes","no"]` y
  `generate_rationale_first=True`.
- Juez sin `{{ expectations }}` y limitado a evidencias referenciadas.
- Errores y N/D distinguidos de `"no"` y de `0.0`.
