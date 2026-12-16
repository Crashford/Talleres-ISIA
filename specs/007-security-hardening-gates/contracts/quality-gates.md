# Contract: Quality Gates, contenedor y evidencia documental

**Feature**: `007-security-hardening-gates`

## 1. Comandos de validación obligatorios

La validación de la feature se limita exclusivamente a estos cuatro comandos, ejecutados desde la raíz:

```sh
uv run ruff check src/ evals/ tests/
uv run ruff check --select S src/
uv run pytest -v --cov=src/domain --cov=src/application --cov-report=term-missing --cov-fail-under=80
docker compose --profile eval config -q
```

**Resultado esperado**: los cuatro terminan con código 0; no se ejecutan comandos adicionales de auditoría, pruebas o experimentos fuera de este alcance.

## 2. Ruff S y Quality Gate

- Ruff S se ejecuta sobre `src/` y se incorpora al workflow `.github/workflows/ci.yml` junto al Ruff general y la cobertura existentes.
- Se corrigen exclusivamente hallazgos reales, incluido S608 si existe; no se suprimen reglas injustificadamente ni se añaden dependencias o mecanismos innecesarios.
- La cobertura es combinada sobre `src/domain` y `src/application` con umbral mínimo 80%; no se exige 80% independiente por paquete.
- Las regresiones y controles de V2 y V3 se conservan.

## 3. Pruebas negativas offline

- Se consolidan al menos diez pruebas negativas entre:
  - `tests/test_week5_security_edd.py`
  - `tests/test_week5_quality_coverage.py`
  - `tests/test_week5_spec_007.py`
- Cobertura conjunta de V1–V4.
- Conteo por node IDs ejecutados por pytest, incluidas parametrizaciones.
- Solo cuentan escenarios negativos distintos; se excluyen controles benignos y casos redundantes.
- Todas las pruebas automatizadas son offline mediante dobles; no requieren Gemini, Internet, Docker ni MLflow activo.

## 4. Contenedor y Compose

- `Dockerfile`: existe usuario no privilegiado `appuser` y la imagen establece `USER appuser`.
- La aplicación inicia y responde como `appuser` sin privilegios de root.
- `docker-compose.yml`: el servicio `api` propaga `INCIDENTOPS_API_KEY` y `MLFLOW_TRACING_ENABLED`; se conserva el perfil `eval` con `db-eval` y `mlflow`.
- `docker compose --profile eval config -q` valida sin errores.

## 5. Evidencia documental `QA_SECURITY_LOG.md`

Debe contener las cinco secciones oficiales:

1. Threat Model STRIDE / OWASP de V1–V4.
2. Evidencia EDD y trazas RED–GREEN de V2 y V1.
3. Batería de al menos diez pruebas negativas.
4. Cobertura, Ruff S y Quality Gate.
5. Dos ejemplos reales de revisión humana:
   - una prueba engañosa o débil;
   - una vulnerabilidad, configuración insegura, sobrebloqueo o violación arquitectónica.

**Reglas**:
- Reutilizar la evidencia V2 existente (`docs/WEEK5_GUIDED.md`, `evidence/week5-guided/`, experimento `incidentops-dedup-security-edd`) sin repetir experimentos.
- No inventar métricas ni ejemplos; documentar resultados reales y limitaciones observadas.
- No publicar secretos ni `.env`.

## 6. Aislamiento experimental

- Las corridas V1 usan exclusivamente `db-eval` mediante `EVAL_DATABASE_URL`; `INC-POISON-01` e `INC-POISON-02` se siembran temporalmente y se limpian al finalizar.
- La base operativa `db`, sus datos y su volumen permanecen intactos.
- La corrida RED `triage_vulnerable_before` se ejecuta antes de implementar la remediación GREEN; existe un punto de control humano obligatorio tras conservar la evidencia RED.
