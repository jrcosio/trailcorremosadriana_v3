# Specification Quality Checklist: Cuentas de corredor, acceso y armazón del Área Peñasagra

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-12-20
**Feature**: [spec.md](../spec.md)

## Content Quality

- [x] No implementation details (languages, frameworks, APIs)
- [x] Focused on user value and business needs
- [x] Written for non-technical stakeholders
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [x] Success criteria are technology-agnostic (no implementation details)
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified
- [x] Scope is clearly bounded
- [x] Dependencies and assumptions identified

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria
- [x] User scenarios cover primary flows
- [x] Feature meets measurable outcomes defined in Success Criteria
- [x] No implementation details leak into specification

## Notes

- Revisión del 2026-12-20, primera iteración:
  - La spec nombra **rutas de la web** (`/area-penasagra/...`), que son parte de lo que ve el
    usuario y de las URLs que se conservan (constitución I y IV). No son detalles de
    implementación.
  - «Token», «servicio de envío» y «cola» describen el comportamiento observable (un enlace de un
    solo uso, un envío que sobrevive a reinicios), sin fijar la tecnología.
- Sin marcas [NEEDS CLARIFICATION]. Las decisiones del §13 de la ficha se cerraron con el
  propietario (P18–P21) o como supuestos documentados en «Assumptions». Se recogen en `clarify`.
- Conflicto entre la ficha §7 (cambio de correo solo verificado) y BASE_COMUN §2 (la cuenta sin
  verificar puede cambiar el correo): resuelto a favor de BASE_COMUN, de mayor autoridad dentro
  del área (FR-010, US6-7). Se justifica en `research.md`.
- Revisión tras `/speckit-checklist` (2026-12-20). La lista de seguridad y privacidad añadió a la
  spec:
  - FR-051: secretos fuera de registros, errores, respuestas y auditoría;
  - en FR-013, los atributos de las cookies de corredor;
  - dos supuestos: la excepción de la cuenta suspendida y la conservación provisional de los
    datos.

  Los 16 puntos siguen cumpliéndose.
- Revisión tras `/speckit-analyze` (2026-12-20): 0 críticos, 2 altos y 12 medios o bajos, todos
  corregidos antes de implementar. En la spec:
  - FR-050 pasa a 320–1440 px, como SC-007;
  - el correo en cola incluye el estado «cancelado».

  En `research.md`, R6 usa las claves de límite de R23. En `tasks.md`:
  - medida de tiempos (SC-002, FR-009);
  - citas de claves y fechas del modelo de datos;
  - el 404 del área apagada sobre rutas reales;
  - los cinco estados, axe de Recuperar, Perfil y diálogo de baja, y recursos externos;
  - plantillas con nombre y hora peninsular;
  - ortografía del área.

  Los 16 puntos siguen cumpliéndose.
