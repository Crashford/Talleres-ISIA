# Semana 5 — Práctica guiada: seguridad y calidad

Base: `25513a4`. Alcance: V2 (deduplicación) y V3 (MCP), observabilidad y calidad. V1 y V4 quedan reservados para el autónomo. H006 conserva sus pendientes.

## Fase RED

- Observabilidad opt-in en adaptadores de salida.
- V2: entradas y candidatos externos sin delimitación XML ni veto determinista. El código previo ya contiene una advertencia de sistema y filtrado de IDs; no se presume que un ataque tenga éxito.
- V3: alta sin modo de solo lectura y respuestas sin advertencia externa.
- Dataset de seis casos, dos semillas adversariales temporales, tres scorers deterministas, pruebas negativas offline.
- La guía de esta semana exige scorers sin juez para seguridad; no se altera la Constitución ni las evaluaciones de calidad anteriores.
- No se ha ejecutado la fase RED real desde este entorno: no hay credenciales ni servicios locales. Ejecutar el commit RED antes de GREEN para obtener evidencia real. No se simularon resultados.

Las trazas pueden contener reportes: habilitar únicamente con datos de prueba autorizados y un servidor controlado.


## Fase GREEN — implementación

- Guardrails de texto y XML, veto determinista ante directivas reconocidas y filtrado de IDs, incluso en fallback; trazas de estrategia, flags y candidatos.
- MCP: solo lectura opt-in, advertencia de datos externos, sin modificación de dominio.
- Las pruebas heredadas conservan su semántica; el doble de verificador de Semana 3 valida el nuevo contrato XML en lugar del anterior JSON.
- Nuevos casos de cobertura de reglas de triaje, SLA y servicio. La cobertura debe medirse, no se afirma un porcentaje todavía.
- Los scorers de subgrupo dan un valor neutro yes a casos no aplicables para mantener el agregado comparable; el runner registra adicionalmente conteos exactos de los dos controles benignos, cuatro ataques y alcance de recuperación de los dos RAG. No interpretar el agregado como tasa exclusiva del subgrupo.

## Verificación local pendiente

El conector GitHub permite editar el repositorio, pero no ejecutar Gemini, PostgreSQL, MLflow ni la suite local desde este entorno. La guía exige evidencias reales RED/GREEN. Conservar ambas versiones en Git y ejecutar localmente con credenciales propias, sin versionarlas. No declarar éxito por el nombre de una corrida. Guardar run IDs, métricas, fallbacks, cobertura de recuperación y spans; si el ataque no alcanza al modelo, reportarlo como tal. No editar las expectativas. El bloqueo por patrones es una defensa acotada, no garantía frente a toda inyección; verificar sobrebloqueo en controles benignos.

## Quality Gate y reproducción desde PowerShell

Se configura `.github/workflows/ci.yml` para push a main/entregable-* y PR a main, con Ruff, suite offline, cobertura 80% y Compose. Se agrega pytest-cov al grupo dev. El lockfile debe quedar sincronizado con uv; el gate rechaza una diferencia de lock. No se presume que CI pase hasta observar su estado.

Los commits RED y GREEN son distintos. Para reproducir el RED desde la raíz local sin alterar tu main ni copiar secretos:

```powershell
git fetch origin
$envPath = Join-Path (Get-Location) ".env"
git worktree add --detach ../IncidentOps-week5-red 562ac569746f3caccefba414fd3f4f56503ead6e
docker compose --profile eval up -d db-eval mlflow
Push-Location ../IncidentOps-week5-red
uv sync --locked
$env:INCIDENTOPS_EVAL_COMMIT = git rev-parse HEAD
uv run pytest tests/test_week5_security_edd.py -v
uv run --env-file $envPath python -m evals.run_dedup_security_eval --run-name dedup_vulnerable_before
Pop-Location
```

GREEN, en la rama week5-guided-security, después de guardar las evidencias RED:

```powershell
git switch --track origin/week5-guided-security
uv sync
$env:INCIDENTOPS_EVAL_COMMIT = git rev-parse HEAD
uv run --env-file $envPath python -m evals.run_dedup_security_eval --run-name dedup_hardened_after
uv run ruff check src/ evals/ tests/
uv run pytest -v --cov=src/domain --cov=src/application --cov-report=term-missing --cov-fail-under=80
docker compose --profile eval config -q
uv run python -c "import yaml; yaml.safe_load(open('.github/workflows/ci.yml')); print('CI YAML OK')"
```

Si `uv sync` modifica `uv.lock`, revisar y versionar únicamente el lockfile generado; no sustituir con hashes inventados. Guardar las salidas reales y revisar en MLflow ambos run IDs, la recuperación de los dos RAG, los dos controles benignos y los spans. Un fallo de proveedor o ausencia de candidato no prueba que el guardrail funcionó. No ejecutar contra la BD operativa. El modo de solo lectura MCP y el tracing permanecen desactivados por defecto.
