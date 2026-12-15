---
name: qa-test-auditor
description: Auditar pruebas TDD por contratos y cobertura real del núcleo sin reward hacking.
---

# Calidad de pruebas

- Partir de contratos y casos límite/invalidaciones, escribir RED antes de cambiar comportamiento.
- Rechazar aserciones vacías (assert result is not None), mocks que sustituyen la lógica evaluada, ausencia de bordes y pruebas que pasarían al invertir una regla.
- Dobles únicamente en fronteras de infraestructura; comprobar estados, efectos persistidos y errores.
- Ejecutar cobertura de src/domain y src/application con umbral 80%; no afirmar cobertura sin evidencia.
- Conservar regresiones y documentar líneas faltantes y limitaciones.
