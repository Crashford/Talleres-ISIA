# Contrato de calibración Humano-vs-Juez — H006

**Feature**: `006-triage-agent-evals`
**Evidencia futura**: `evals/calibration/human_vs_judge.json` y su informe Markdown.

---

## 1. Objetivo

Auditar el juez LLM con veredictos humanos independientes sobre una corrida
identificada de diez casos, reducir el sesgo de anclaje y dejar evidencia de
acuerdos y desacuerdos. La calibración no sustituye la evaluación automatizada ni
viceversa.

## 2. Proceso

1. Seleccionar una corrida real e identificada por `run_id` y `run_name`.
2. Exportar los diez casos `TRIAGE-01`..`TRIAGE-10` con reporte, severidad y
   equipo obtenidos, predicción, rationale y evidencias referenciadas.
3. Ocultar el veredicto del juez al revisor humano.
4. El revisor asigna `yes`/`no` y un comentario crítico por caso, antes de ver el
   juez.
5. Unir por `case_id` los veredictos humanos y automáticos.
6. Calcular matriz de confusión 2×2 (TP, TN, FP, FN), acuerdo simple, Kappa de
   Cohen opcional y lista de acuerdos y desacuerdos con comentarios.
7. Formular una propuesta concreta de mejora de la rúbrica.
8. Registrar modelo, URI y versión de rúbrica del juez.
9. Guardar la evidencia sin secretos y sin resultados inventados.

## 3. Registro

Cada registro contiene:

| Campo | Tipo | Obligatorio |
|---|---|---|
| `run_id` | `str` | Sí |
| `run_name` | `str` | Sí |
| `judge_model` | `str` | Sí |
| `judge_uri` | `str` | Sí |
| `judge_rubric_version` | `str` | Sí |
| `case_id` | `str` | Sí |
| `judge_verdict` | `yes`/`no`/`null` | Sí |
| `human_verdict` | `yes`/`no` | Sí |
| `human_notes` | `str` | Sí |
| `reviewer` | `str` | Sí |
| `reviewed_at` | ISO 8601 | Sí |
| `blind_to_judge` | `bool` | Sí |

`blind_to_judge` debe ser `true` si el veredicto humano se asignó antes de ver el
del juez.

## 4. Matriz de confusión

|  | Juez `yes` | Juez `no` |
|---|---|---|
| Humano `yes` | TP | FN |
| Humano `no` | FP | TN |

Se conservan además:

- acuerdo simple;
- Kappa de Cohen opcional, si los diez casos tienen veredictos válidos;
- cantidad de casos comparables y cobertura;
- lista de acuerdos y desacuerdos con comentarios;
- propuesta concreta de mejora de la rúbrica;
- veredictos no disponibles o errores del juez, excluidos de la matriz y
  reportados aparte.

Si faltan veredictos válidos, no se calcula un acuerdo definitivo sobre diez
casos. Los errores o resultados ausentes no se convierten en `no`.

## 5. Reglas

- El veredicto humano es independiente del veredicto del juez.
- No se ajusta el golden dataset para aumentar la concordancia.
- No se reemplazan veredictos humanos por métricas inventadas.
- No se publican claves, DSNs ni datos sensibles.
- Los errores del juez no se cuentan como `no`.
- La calibración se realiza antes de revelar los veredictos del juez.
- No se declara un acuerdo definitivo sobre diez casos si faltan veredictos
  válidos; se reporta la cobertura y la limitación.
- La calibración se realiza sobre una corrida real y trazable; no se simulan
  resultados.

## 6. Criterios de aceptación

- Al menos una ronda sobre una corrida identificada de diez casos.
- Veredictos humanos asignados con independencia y evidencia de cegamiento.
- Matriz de confusión 2×2, acuerdo simple y Kappa opcional presentes cuando hay
  veredictos válidos.
- Propuesta concreta de mejora de la rúbrica.
- Modelo, URI y rúbrica del juez trazables.
- Sin resultados inventados, sin errores convertidos en `no` y sin modificación
  de expectativas.
