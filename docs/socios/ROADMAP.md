# Roadmap del Área Peñasagra

El Área Peñasagra es el sistema de socios de la web: cuentas de corredor, cuota anual con Stripe,
carnet con QR, ventajas, Pasaporte deportivo, quedadas, artículos exclusivos y transparencia de
la asociación. Se construye en **trece features** (013–025), cada una con su ciclo completo de
Spec Kit en una sesión propia.

Documentos:

| Documento | Para qué |
|---|---|
| [Especificación funcional](Area_Penasagra.md) | Lo que pidió el propietario: personas, pantallas y recorridos. |
| [Especificación técnica](Area_Penasagra_Especificacion_Tecnica_React_FastAPI.md) | Stripe, modelo de datos, contratos y pruebas, con nombres «lógicos». |
| [Láminas](imagen_mockup/) | Doce composiciones de referencia. Ilustran el recorrido; no son el diseño. |
| [BASE_COMUN.md](BASE_COMUN.md) | Lo que todas las features respetan: nombres, rutas, sesiones, servicios compartidos, definición de terminado. |
| [features/](features/) | Una ficha por feature, lista para lanzar su ciclo. |

Estado: ⏳ pendiente · 🔄 activa · ✅ terminada.

## 1. Features

| # | Feature | Entrega | Depende de | Láminas | Estado |
|---|---|---|---|---|---|
| 013 | [`area-cuentas`](features/013-area-cuentas.md) — Cuentas de corredor, acceso y armazón del área | 1 | 012 | 01, 02 | ✅ |
| 014 | [`membresia-carnet`](features/014-membresia-carnet.md) — Planes, anualidades, carnet y verificador | 1 | 013 | 02, 04, 09, 12 | ✅ |
| 015 | [`pagos-stripe`](features/015-pagos-stripe.md) — Cuota con pago único en Stripe | 1 | 014 | 03, 09 | ✅ |
| 016 | [`renovacion-automatica`](features/016-renovacion-automatica.md) — Suscripción anual, portal y conciliación | 1 | 015 | 03, 12 | ✅ |
| 017 | [`avisos-vencimiento`](features/017-avisos-vencimiento.md) — Recordatorios y proceso periódico | 1 | 016 | 09, 10 | ✅ |
| 018 | [`ventajas-colaboradores`](features/018-ventajas-colaboradores.md) — Empresas y ventajas para socios | 1 | 014 | 02, 10, 12 | ✅ |
| 019 | [`pasaporte`](features/019-pasaporte.md) — Vinculación revisada, historial y diploma | 2 | 013 | 05, 11 | ✅ |
| 020 | [`quedadas`](features/020-quedadas.md) — Entrenamientos, inscripción y archivos privados | 3 | 014 | 06, 11 | ✅ |
| 021 | [`rutas`](features/021-rutas.md) — Biblioteca de rutas (P17) | 3 | 020 | 06 | ✅ |
| 022 | [`articulos-exclusivos`](features/022-articulos-exclusivos.md) — Campañas, pedidos y entrega | 4 | 015 | 07, 11, 12 | ✅ |
| 023 | [`asociacion`](features/023-asociacion.md) — Boletín, documentos y transparencia | 5 | 014, 020 | 08, 11 | ✅ |
| 024 | [`comunicaciones`](features/024-comunicaciones.md) — Envíos masivos de correo (P17) | 5 | 013, 014, 017 | 10 | ✅ |
| 025 | [`cierre-area`](features/025-cierre-area.md) — Regresión, seguridad, operación y paso a cobros reales | Cierre | 013–024 | — | ✅ |

```mermaid
flowchart LR
    F013[013 cuentas] --> F014[014 membresía y carnet]
    F013 --> F019[019 pasaporte]
    F014 --> F015[015 pagos Stripe]
    F014 --> F018[018 ventajas]
    F014 --> F020[020 quedadas]
    F015 --> F016[016 renovación automática]
    F015 --> F022[022 artículos]
    F016 --> F017[017 avisos]
    F020 --> F021[021 rutas]
    F020 --> F023[023 asociación]
    F017 --> F024[024 comunicaciones]
    F023 -.-> F024
    F024 --> F025[025 cierre]
```

**Orden recomendado**: el numérico. Tres atajos posibles sin romper dependencias:

- la **019 (Pasaporte)** solo necesita la 013: puede adelantarse para enseñar pronto algo que
  sirve a cualquier corredor;
- la **018 (ventajas)** y la **020 (quedadas)** solo necesitan la 014: no dependen de Stripe y
  pueden hacerse mientras llegan las credenciales;
- si un bloqueo externo detiene la validación con Stripe, la 015 y la 016 quedan «a falta de la
  prueba en modo de pruebas» y se sigue con otra rama del grafo.

Si se altera el orden, los números de las migraciones de las fichas (`0011`…`0022`) son
orientativos: cada feature toma el siguiente sobre la cabeza vigente.

Por qué trece y no las cinco entregas de la especificación: la entrega 1 reunía cuentas, correo,
planes, Stripe, suscripciones, QR, verificador, avisos, panel y ventajas, demasiado para un
solo ciclo revisable. Se parte en seis, cada una con un recorrido completo y comprobable. Las
entregas 3 y 5 ganan una feature cada una por la decisión P17.

## 2. Decisiones del propietario

Registradas en [`docs/referencia/DISCREPANCIAS.md`](../referencia/DISCREPANCIAS.md).

| # | Decisión |
|---|---|
| P14 | El Área Peñasagra entra en alcance (constitución 1.1.0): cuentas de corredor, pagos propios con Stripe, correo transaccional y proceso periódico. Inscripciones y Dorsal Solidario siguen en su circuito externo. |
| P15 | Stripe + alta manual: el administrador registra anualidades cobradas fuera de Stripe o de cortesía, con origen propio, motivo y auditoría. |
| P16 | Se empieza de cero: sin importación de socios; numeración desde 0001. |
| P17 | De las láminas entran los envíos masivos de correo (024) y la biblioteca de rutas (021). No entran los planes de pago para empresas. |

## 3. Cómo lanzar el ciclo de una feature

Cada feature se trabaja en una **sesión nueva** (el propietario las lanza con Opus 5.5), con una
sola feature activa cada vez (constitución VI).

1. **Partir de `main` limpio**, con la feature anterior fusionada (`merge --no-ff`).
2. **Mensaje de arranque** de la sesión:

   ```text
   Vamos a desarrollar la feature NNN del Área Peñasagra con el ciclo SDD de Spec Kit.
   Lee, en este orden: CLAUDE.md, el punto de continuidad de docs/ESTADO_PROYECTO.md,
   docs/socios/ROADMAP.md, docs/socios/BASE_COMUN.md y docs/socios/features/NNN-nombre.md
   (más las fichas que esta cite como lectura obligatoria).
   Sigue el ciclo completo: specify → clarify → plan → checklist → tasks → analyze → implement
   → pruebas → converge. No preguntes «¿continúo?» entre fases.
   ```

3. **`/speckit-specify`** con el texto del apartado 14 de la ficha. Crea la rama `NNN-nombre`,
   `specs/NNN-nombre/` y actualiza `.specify/feature.json`.
4. **`/speckit-clarify`**: se resuelven las decisiones del apartado 13 de la ficha. Las que son
   de producto se preguntan al propietario, con la recomendación de la ficha; las demás se
   cierran con esa recomendación y se anotan como supuestos. En la 021 y la 024 es obligatorio.
5. **`/speckit-plan`**: Constitution Check, `research.md`, `data-model.md` y `contracts/` a
   partir de los apartados 5 a 9 de la ficha y de `BASE_COMUN.md`. Si el plan necesita desviarse
   de la base común, se cambia la base común en el mismo commit y se justifica.
6. **`/speckit-checklist`** (seguridad y privacidad en todas; pagos en 015, 016 y 022),
   **`/speckit-tasks`** y **`/speckit-analyze`**.
7. **`/speckit-implement`**, pruebas y **`/speckit-converge`**, hasta cumplir la definición de
   terminado de `BASE_COMUN.md` §10 y el apartado 11 de la ficha.
8. **Seguimiento en cada fase**: estado de la tabla de §1 y detalle de §7 de este documento,
   `docs/ROADMAP.md` y el punto de continuidad de `docs/ESTADO_PROYECTO.md`, con las pruebas
   ejecutadas y sus resultados. Decisiones nuevas del propietario → P# en `DISCREPANCIAS.md`.
9. **Cierre**: commits `feat(NNN): …` en la rama y merge `--no-ff` a `main`. Sin push ni
   despliegue hasta que el propietario lo pida.

La feature 012 sigue siendo el cajón de ajustes de la web y del panel aprobados. Para volver a
ella hay que restaurar `.specify/feature.json` a `specs/012-ajustes-revision`. Un ajuste del área
ya construida se añade como historia nueva en la spec de **su** feature.

Qué hacer si falta un dato de la asociación: detener solo el paso bloqueado, continuar con el
resto y dejarlo escrito en «Bloqueos» de `docs/ESTADO_PROYECTO.md`. Nunca se inventa.

## 4. Trazabilidad

### 4.1. Especificación funcional → features

| Apartado | Feature |
|---|---|
| §1 Entrada, identidad y acceso | 013 |
| §1 Tabla de personas y permisos | BASE_COMUN §2; cada ficha §3 |
| §1 Pasaporte gratuito | 019 |
| §1 Audiencia de socios por defecto | 020, 023 |
| §2 Pantallas y referencias visuales | Cada ficha §8 (divergencias resueltas) |
| §2 Cinco destinos estables | 013 (armazón) |
| §3 Mi perfil | 013 |
| §3 Carnet y verificación en comercio | 014 |
| §3 Ventajas | 018 |
| §3 Alta, renovación y justificantes | 015 (pago único), 016 (automática, baja, reembolsos), 017 (avisos) |
| §3 Pasaporte y diplomas | 019 |
| §3 Entrenamientos y quedadas | 020 |
| §3 Artículos exclusivos | 022 |
| §3 Asociación y transparencia | 023 |
| §4 Recorridos de entrega 1 a 5 | 013–018, 019, 020, 022, 023; repetidos en la 025 |
| §4 Estados, teclado y 360 px | BASE_COMUN §8 y §10; 025 |
| §4 Decisiones previas a abrir cada módulo | §5 de este documento |

### 4.2. Especificación técnica → features

| Apartado | Feature |
|---|---|
| §1 Integración con el repositorio | BASE_COMUN §8, §9 y §11; 013 |
| §2 Alcance y reglas de negocio | 014–018 |
| §3 Arquitectura (servicios, cola, frontend) | BASE_COMUN §7 y §8; 013, 015 |
| §4.1 Usuarios y perfiles | 013 (la designación de organizador, 020) |
| §4.2 Planes · §4.3 Membresías · §4.4 Periodos | 014 (campos de suscripción, 016) |
| §4.5 Pagos · §4.6 Eventos de Stripe | 015 |
| §4.7 Empresas y ofertas | 018 |
| §4.8 Tokens del carnet | 014 |
| §4.9 Notificaciones y auditoría | 017 (avisos), 013 (auditoría) |
| §4.10 Participaciones y reimportación | 019 |
| §4.11 Quedadas · Archivo privado | 020 |
| §4.11 Campaña, pedido, confirmación, cierre | 022 |
| §4.11 Contenido de asociación | 023 |
| §5 Ciclo de vida de una membresía | 014 |
| §6.1–§6.3 Stripe: configuración, Checkout, modalidad manual | 015 |
| §6.4–§6.5 Modalidad automática y cambio de modo | 016 |
| §7 Webhooks e idempotencia | 015 (pago único), 016 (facturas, suscripción, reembolsos) |
| §7 Reconciliación | 016 (programación, 017) |
| §8 Correos y tareas programadas | 013 (transporte y cola), 017 |
| §9.1 Dashboard | 013 (base), 014, 015, 017, 018 |
| §9.2 Usuarios y socios | 013 (cuentas), 014 (socios), 016 (resincronizar), 017 (reenviar aviso) |
| §9.3 Cuotas y pagos | 015 |
| §9.4 Planes y configuración | 014, 016 (Price recurrente), 017 (días de aviso) |
| §9.5–§9.6 Empresas, ofertas y ventajas | 018 |
| §9.7 Otras funcionalidades administrativas | 019, 020, 022, 023 |
| §10.1 Rutas del frontend | BASE_COMUN §4.1 |
| §10.2 Endpoints y contratos por recorrido | Apartado 7 de cada ficha |
| §10.3 Comportamiento visual y verificador | 014 |
| §11 Seguridad, integridad y permisos | BASE_COMUN §5; 025 |
| §12 Pruebas y criterios de aceptación | §4.3 de este documento |
| §13 Plan de ejecución | §1 de este documento; 025 |
| §14 Decisiones y datos pendientes | §5 de este documento |
| §15 Referencias oficiales | 015, 016 |

### 4.3. Casos de aceptación de la técnica §12 → features

| Caso | Feature |
|---|---|
| Usuario registrado sin pago | 014 (sin ventajas), 019 (historial deportivo) |
| Primer pago manual confirmado | 015 |
| Primer pago automático confirmado | 016 |
| Checkout cancelado, pendiente o rechazado | 015 |
| Retorno de éxito falsificado | 015 |
| Webhook sin firma válida | 015 |
| Duplicados y eventos desordenados | 015, 016 |
| Importe o propietario no coincidente | 015 |
| Renovación manual anticipada | 015 (regla de fechas en 014) |
| Renovación automática pagada | 016 |
| Cobro automático fallido | 016 (aviso programado en 017) |
| Cancelación de renovación | 016 |
| Cambio de modo | 016 |
| Vencimiento exacto | 014 |
| Recordatorios | 017 |
| Renovación antes de aviso encolado | 017 |
| Reembolso o disputa | 016 |
| Oferta publicada | 018 |
| Oferta desactivada o caducada, o empresa inactiva | 018 |
| Acceso a otro pago o al panel por un socio | 015 (pago), 013 (panel) |
| QR revocado, inválido o caducado | 014 |
| Panel del administrador con totales reales | 014, 015, 017 |
| Credenciales ausentes | 015 |
| Sesiones simultáneas de administrador y socio | 013 |
| Recuperación y enlaces | 013 |
| Histórico, sustitución y retirada de CSV | 019 |
| Dos solicitudes para la última plaza | 020 |
| Pedido duplicado o confirmación tardía | 022 |
| Archivo privado y audiencia | 020 (mecanismo y GPX), 023 (acta) |
| Regresión de URLs y contenidos | 013, 025 |
| Fin de mes y años bisiestos | 014 |
| Concurrencia | 014, 015, 016, 019, 020, 022 |
| Caída de Stripe | 015, 016 |
| Reintentos tras un fallo del `worker` | 013, 017 |
| Recuperación tras una caída del proceso periódico | 017 |
| Extremo a extremo con Stripe en modo de pruebas | 015, 016, 022 |

### 4.4. Láminas → features

| Lámina | Feature |
|---|---|
| 01 · Cuenta | 013 |
| 02 · Carnet | 013 (perfil), 014 (carnet), 018 (ventajas) |
| 03 · Cuotas | 015, 016 |
| 04 · Verificación | 014 |
| 05 · Pasaporte | 019 |
| 06 · Quedadas | 020, 021 |
| 07 · Artículos exclusivos | 022 |
| 08 · Asociación | 023 |
| 09 · Gestión de socios | 014 (resumen, socios, ficha), 015 (cuotas y pagos), 017 (avisos y salud) |
| 10 · Configuración | 014 (planes), 017 (avisos), 018 (empresas y ventajas), 024 (envíos) |
| 11 · Operaciones | 019 (vinculaciones), 020 (participantes), 022 (campañas), 023 (publicaciones) |
| 12 · Editores | 014 y 016 (plan), 018 (empresa), 022 (campaña y pedido) |

## 5. Datos y decisiones pendientes de la asociación

Ninguno bloquea el arranque. Cada uno detiene solo el paso indicado. No se piden secretos por el
repositorio ni se escriben en ningún documento.

| Dato o decisión | Lo necesita | Qué detiene |
|---|---|---|
| Textos legales: política de privacidad y condiciones del área | 013 | La apertura del registro en producción |
| Remitente y servicio de correo de producción | 013, 017, 024 | Los correos reales (en desarrollo se usa un buzón local) |
| Cuotas de Base y Colaborador, y qué diferencia a cada modalidad | 014, 015 | Que los planes sean contratables |
| Identificadores de Price de pago único | 015 | La prueba real de Checkout |
| Clave restringida y secreto del webhook de **pruebas** (por canal seguro) | 015 | La validación con Stripe en modo de pruebas |
| Identificadores de Price recurrente | 016 | La prueba real de la suscripción |
| Política de reembolso, fraude y revocación | 016 | Las revocaciones automáticas (quedan desactivadas) |
| Cambios de plan y altas anticipadas automáticas | 016 | Esas combinaciones (no se habilitan) |
| Condiciones de baja | 016 | El texto de la baja |
| Empresas y ventajas reales; requisitos de descuento por modalidad | 018 | Nada del desarrollo: son contenido |
| Confirmar el Pasaporte gratuito; criterios de vinculación; quién revisa | 019 | La apertura del Pasaporte |
| Plantilla oficial del diploma | 019 | Nada: se usa la institucional común |
| Quiénes son organizadores; audiencia por defecto de las actividades | 020 | La apertura de las quedadas |
| Por campaña: artículos, modalidad, variantes, plazos, entrega, cancelación y devolución | 022 | Cada campaña concreta |
| Responsable de revisar adjuntos e importes; audiencias de los documentos | 023 | La apertura de la sección Asociación |
| Validación legal de los envíos y dominio de correo preparado para envíos numerosos | 024 | Los envíos reales |
| Credenciales de **producción** y autorización para habilitar cobros | 025 | El paso a cobros reales |
| Cuánto conservar lo económico y la auditoría, quién contesta las peticiones de datos y la validación legal de los plazos (`DATOS_PERSONALES.md`) | 025 | Nada del desarrollo: son decisiones de la asociación |

Ya decidido: días de aviso, 30, 7 y 1 más el de caducidad (P31), y horario de envío (P32); renovación manual y automática, ambas (no se vuelve a preguntar); alta manual y de
cortesía (P15); sin socios previos (P16); plazos del borrado diario: 30 días y 13 meses (P47), y las cuentas sin confirmar, 30 días (P48).

## 6. Ampliaciones aplazadas

No están en ninguna feature. Requieren una decisión nueva del propietario:

- incorporación del carnet a Wallet;
- insignias;
- calendario personal de quedadas y avisos generales de cambios;
- aportaciones voluntarias independientes de la cuota;
- planes de pago para empresas colaboradoras (descartado en P17);
- varias cuentas de administrador con roles.

## 7. Seguimiento

Se rellena al avanzar cada feature, con sus historias, tareas, pruebas ejecutadas y resultados,
como en `docs/ROADMAP.md`.

| Feature | Historias | Evidencia |
|---|---|---|
| 013 | US1–US10 especificadas (`specs/013-area-cuentas/spec.md`) | 2026-12-20: `specify`, `clarify` (P18–P21), `plan` (R1–R25) y `checklist` de seguridad y privacidad (35 preguntas; 3 huecos corregidos en la spec). Línea base: pytest 399 y vitest 121. Referencias previas de la cabecera (90 vistas) y del panel. `tasks`: 106 tareas (T001–T004 hechas). `analyze`: 0 críticos; 2 altos y 12 medios o bajos corregidos. `implement`: base ✅ (T005–T033; área apagada → 404; worker y Mailpit en marcha); US1 ✅ (registro uniforme, SC-001 en 4,0 s, SC-002 < 100 ms); US2 ✅ (enlaces de un solo uso y reenvío uniforme; pytest 464, vitest 251); US3 ✅ (acceso con mensaje genérico, inicio, cierre y páginas privadas protegidas); punto de control del MVP ✅ (pytest 502, vitest 283, navegador 22/22, área apagada → 404); US4 ✅ (recuperación con enlace de 1 h que cierra todas las sesiones; pytest 518, vitest 305, navegador 27/27); US5 ✅ (perfil con versión y consentimientos fechados; pytest 533, vitest 322, navegador 31/31); US6 ✅ (cambio de correo con enlace a la nueva, también sin verificar, y de contraseña que conserva la sesión actual; el cambio de correo cuenta en los límites de envío; pytest 551, vitest 338, navegador 37/37); US7 ✅ (acceso en la cabecera, P18 y A-010: forma compacta en 1001–1089 y 1201–1251 px; cabecera con 0 px con el área apagada; vitest 344, navegador 40/40); US8 ✅ (panel: resumen, cuentas paginadas, ficha, suspender y reactivar con motivo y versión, reenviar la verificación y auditoría; grupo «ÁREA PEÑASAGRA» con A-011; pytest 600, vitest 354, navegador 51/51, axe 0 en 81 vistas del panel; barra lateral igual con el área apagada); US9 ✅ (baja inmediata con contraseña, P21: fila conservada y anonimizada, sesiones y tokens fuera, cola sin datos ni destinatario real, también sin verificar; pytest 606, vitest 366, navegador 57/57); US10 ✅ (`correo-prueba`, cierre ordenado con SIGTERM, `ultimo_error` sin datos y `deploy.sh` que comprueba el `worker` y las variables del área; pytest 614; en Compose, el correo sale una vez con el `worker` parado y arrancado y tras una caída del servidor, 5/5); pulido ✅ (los 404 de Caddy llevan ya las cabeceras de seguridad, `/area-penasagra/index.html` da 404 y `verificar-cierre` deja el área como estaba; documentación de arquitectura, desarrollo, operación y mapa de pantallas); regresión con el área encendida (pytest 614, ruff, vitest 366, typecheck y build; rutas 55/57 con los 2 fallos conocidos de `proxima-edicion`; axe 0 en 23 rutas públicas y en 81 vistas del panel; navegador 57/57; `verificar-cierre` 7/7) y apagada (cabecera y pie con 0 px en 90 vistas; capturas 44/44 idénticas); `converge` sin tareas nuevas. **Terminada el 2026-12-21** y fusionada en `main` con `--no-ff` y subida a `origin` a petición del propietario. 2026-12-23: con la contraseña del correo rechazada, los correos se reintentan (T107, P33). |
| 014 | US1–US10 especificadas (`specs/014-membresia-carnet/spec.md`) | 2026-12-21: rama desde `main` limpio. Línea base: pytest 614, vitest 366, ruff, typecheck y build (fragmento principal 302,27 kB). Referencias previas: `capturas/antes-014` (44, sin desbordamiento), cabecera y pie (90 vistas), panel (barra lateral en 8 ventanas), axe del panel 0 en 81 vistas e inicio del área y Resumen del panel a 4 anchos (`capturas/antes-014-area`). `specify` (US1–US10, FR-001–FR-055, SC-001–SC-012) y `clarify` (P22 crear cuenta e invitar, P23 alta manual sin inicio anterior, P24 «Ana V.» en el verificador). `plan` (R1–R24): migración `0012_membresia` (5 tablas, exclusión con `btree_gist`, contador sin huecos, propósito `invitacion` y condiciones nulas solo para la cuenta invitada), `conceder_anualidad` como único punto, token del carnet derivado con HMAC de `CARNET_SECRETO`, QR con `segno` como trazado SVG, verificador siempre 200 con respuesta idéntica en los casos no activos, contratos (`area-membresia`, `admin-socios`, `rutas-web`) y BASE_COMUN §2, §3, §4.1, §5, §6 y §9 actualizada. `checklist` de seguridad y privacidad (36 preguntas; 9 huecos corregidos en la spec: tiempo del verificador en SC-004, límite durante el bloqueo, clave de 32 caracteres, efecto de cambiarla, motivos acotados, columnas del CSV y auditoría sin el texto buscado, invitación indistinguible y protegida en la URL). `tasks`: 98 tareas (T001–T004 hechas): base T005–T027, MVP US1–US4 T028–T054 con punto de control, US5–US10 T055–T091 y pulido T092–T098. `analyze`: 1 crítico (revisión a cuatro anchos de Planes, los diálogos de la ficha del socio y el Resumen; constitución I), 3 altos (citas del modelo, invitada con `invitada_*` rellenas y umbral de tiempo de FR-044) y 13 medios o bajos, corregidos antes de implementar; cobertura 97 % (SC-002 y SC-008 se miden ahora en T048 y T035). `implement`, base T005–T027 ✅: `segno` 1.6.6, `CARNET_SECRETO`, migración 0012 y modelos, servicios `membresia`, `carnets` y `planes`, filtro `OcultarTokens`, esquemas, `requiere_socio`, routers, ayudantes de pruebas, Compose, `deploy.sh`, Caddy (`/verificar` en un `handle` propio), `RUTAS_NOINDEX`, `robots.txt`, formato y tipos, y Socios y Planes en la barra lateral. Punto de control: pytest 669, ruff, vitest 395, typecheck y build (fragmento principal 303,19 kB, +0,92 kB por la barra lateral), rutas y cabeceras con `curl`, todo en 404 con el área apagada y token fuera del registro de uvicorn. US1 ✅ (T028–T036): `conceder_anualidad` (cuenta bloqueada, número del contador, carnet, renovación encadenada, 409 por `inicio_previsto` y por exclusión), alta desde la ficha de la cuenta con confirmación del inicio y ficha inicial del socio; pytest 710 (alta y concurrencia con 20 rondas), vitest 409 y `verificar-area-membresia.mjs` con axe 0 a 4 anchos y el alta en 1,0 s (SC-008). US2 ✅ (T037–T043): `membresia` en `/yo`, `GET /api/area/planes` y `GET /api/area/yo/carnet` (regenera con otra clave, auditado como sistema); carnet de la lámina 02 con «Ampliar QR», «Hazte socio» sin importes, «Renovar» y aviso de suspensión; pytest 731, vitest 443, carnet legible entero y axe 0 a 4 anchos, mismo QR en dos sesiones, `verificar-area-cuentas.mjs` adaptado (57 OK). US3 ✅ (T044–T050): `GET /api/area/verificar/{token}` (límite antes de consultar, siete casos no activos indistinguibles en cuerpo, cabeceras y tiempo, SC-004) y página `/verificar/<token>` de la lámina 04 en su propio fragmento, sin cabecera ni pie; pytest 752, vitest 468, resultado en 819 ms (SC-002), axe 0 a 4 anchos y token fuera del registro de la API. US4 ✅ (T051–T054): el estado no se guarda ni se cachea; la baja revoca el carnet en la misma transacción (`carnet.revocado`, causa `baja`) y conserva número y anualidades. Punto de control del MVP (US1–US4): pytest 758 (vencimiento exacto en el servicio y en tiempo real, renovación anticipada, suspensión y baja), ruff, vitest 468, typecheck y build (fragmento principal 303,67 kB); `verificar-area-membresia.mjs` 22/22 (con el fin a 15 s, «Socio activo» → «Membresía no activa» y «Renovar» sin ningún proceso) y `verificar-area-cuentas.mjs` 57/57; con `AREA_ACTIVA=no`, `/verificar/<token>`, `/area-penasagra/invitacion` y las rutas nuevas de la API dan 404 y la web y el panel, 200. US5 ✅ (T055–T061): `GET /api/admin/area/socios` (búsqueda por texto o número, once filtros, total y orden por número en la base) y `GET /api/admin/area/socios/exportar` (CSV con BOM, `;` y CRLF, once columnas, fórmulas neutralizadas y un `socios.exportados` con los filtros, `busqueda: true` y las filas); sección «Socios» del panel con los filtros en la dirección y exportación con confirmación; la ficha dice quién revocó. pytest 785 (cada filtro igual que un recuento en Python), vitest 484 y `verificar-area-membresia.mjs` 26/26 (búsqueda, filtros con el total de la API, dirección que se conserva, CSV descargado y leído, lista y ficha con axe 0 a 4 anchos). US6 ✅ (T062–T068): suspender y reactivar con motivo y `version` (409 sin tocar nada), regenerar el carnet (causa `panel`) y las tres rechazadas con la cuenta de baja; diálogos en la ficha con el efecto avisado y recarga ante el conflicto. pytest 813, vitest 508 y `verificar-area-membresia.mjs` 31/31 (verificador e inicio tras suspender, conflicto con dos pestañas, reactivar sin anualidades nuevas, QR anterior no activo y nuevo activo, diálogos con axe 0 a 4 anchos). US7 ✅ (T069–T074): `GET/PATCH /api/admin/area/planes` con `version` (409), campos de la 015 y la 016 rechazados con 400, sin alta ni borrado (405) y auditoría solo de lo que cambia; «Planes» con dos tarjetas y editor con el importe en euros y el pago en línea desactivado. pytest 854, vitest 527 y `verificar-area-membresia.mjs` 38/38 («Hazte socio» con «20,00 €» sin contratar, conflicto con dos pestañas, lista y editor con axe 0 a 4 anchos y planes restaurados). US10 ✅ (T075–T081, P22): `POST /api/admin/area/cuentas/invitar` (409 con el `cuenta_id` si el correo existe), reenviar la invitación y `POST /api/area/invitacion/aceptar` (contraseña P20, condiciones y sesión abierta); la invitada no entra antes de aceptar (tiempo igual que una cuenta inexistente) y registrarse, pedir verificación o recuperar reenvían la invitación con la respuesta uniforme; anualidad sin esperar y carnet al aceptar; «Crear cuenta e invitar», «Invitación pendiente» y «Reenviar invitación» en el panel. pytest 892, vitest 573 y `verificar-area-membresia.mjs` 44/44 (carnet a la vista 3,2 s después de abrir el enlace, SC-012; axe 0 a 4 anchos), `verificar-area-cuentas.mjs` 57/57. US8 ✅ (T082–T087): `GET /api/admin/area/resumen` (ahora en `admin_area_socios.py`) añade el bloque `socios` (vigentes, caducan en 7 y 30 días, caducados, suspendidos y altas del periodo por origen), cada indicador con el `filtro` exacto del listado y los totales en una sola consulta con sus mismas condiciones; periodo por defecto de 30 días y 400 si está al revés. Panel: cinco tarjetas de socios y «Altas de socios del periodo» con dos fechas, cada número enlazado a su listado. pytest 899, vitest 591, `verificar-area-membresia.mjs` 47/47 (cada enlace abre un listado con el mismo total, SC-006; axe 0 a 4 anchos) y `verificar-area-cuentas.mjs` 57/57; capturas: el contenido anterior intacto bajo el bloque nuevo. US9 ✅ (T088–T091): `POST /api/admin/area/anualidades/{id}/revocar` (motivo de 3 a 500, socio bloqueado, 409 si ya está revocada, 404 si no existe, rechazada con la cuenta de baja; la anualidad se conserva con fecha, motivo y quién, y se audita `anualidad.revocada`); «Revocar» en cada anualidad no revocada de la ficha con su diálogo, y si se revoca la vigente con otra a continuación, la ficha dice cuándo empieza la siguiente y el «Renovar» del área no muestra una fecha vacía. pytest 913, vitest 606, `verificar-area-membresia.mjs` 51/51 (revocar la vigente, conflicto con dos pestañas, todas revocadas con el número conservado; ficha y diálogo con axe 0 a 4 anchos) y `verificar-area-cuentas.mjs` 57/57. Pulido ✅ (T092–T096): arquitectura, desarrollo, operación (§16: `CARNET_SECRETO` y su rotación, verificador y socios desde el panel) y mapa de pantallas; `verificar-rutas.mjs` y `verificar-accesibilidad.mjs` con el verificador (200 con `noindex`, `no-referrer` y `no-store`; seis variantes de `/verificar*` con 404) y la invitación, borrando las claves de límite que abren; `verificar-panel.mjs` admite Socios y Planes dentro del grupo. Regresión con el área encendida: rutas 70/72 (los 2 fallos conocidos de `proxima-edicion`), axe 0 en 25 rutas públicas y en 90 vistas del panel, barra lateral en 8 ventanas sin mover las opciones anteriores, cabecera y pie con 0 px en 90 vistas, `worker` 5/5, cierre 7/7, capturas 44/44 idénticas y shellcheck. Apagada: todas las rutas nuevas de la web y la API con 404, y cabecera, pie, barra lateral y 44 capturas iguales que antes de la 013. `converge` sin tareas nuevas (FR-001–FR-055, SC-001–SC-012, los 14 casos límite, BASE_COMUN §10 y ficha §11 con evidencia); cuenta temporal `verificacion014` retirada. **Terminada el 2026-12-21** y fusionada en `main` con `--no-ff` y subida a `origin` a petición del propietario. |
| 015 | US1–US9 especificadas (`specs/015-pagos-stripe/spec.md`) | 2026-12-21: rama desde `main` limpio (`2954815`). Línea base: pytest 913, vitest 606, ruff (158 archivos), typecheck y build (fragmento principal 303,72 kB). Referencias previas: `capturas/antes-015` (44, sin desbordamiento), cabecera y pie (90 vistas), panel (barra lateral en 8 ventanas), axe del panel 0 en 90 vistas, e inicio del área, Resumen, Planes y editor del plan a 4 anchos (`capturas/antes-015-area`). `specify` (US1–US9, FR-001–FR-061, SC-001–SC-012) y `clarify` (P25 solo tarjeta, P26 retomar o anular el pago abierto, P27 hechos del sistema y condiciones del área antes de pagar). El propietario configurará Stripe en modo de pruebas para la validación obligatoria. `plan` (R1–R25): SDK `stripe` 17.2 con la API `2026-12-16.endive`, interfaz `Pasarela` y doble solo en `backend/tests/`, migración `0013_pagos` (pagos, avisos e incidencias), webhook en línea con 2xx tras el commit, `aplicar_cobro` idempotente sobre `conceder_anualidad`, «Verificando el pago» con consulta espaciada, anulación (P26), `revisar-pagos`, panel «Cuotas y pagos» e «Incidencias», precio comprobado en Stripe y `PAGOS_ACTIVOS`/`STRIPE_*`; BASE_COMUN §5–§7 y §9 actualizados. `checklist`: `seguridad-privacidad.md` (41/41) y `pagos.md` (38/38), con treinta requisitos precisados en la spec antes de marcar (firma con tolerancia y tamaño máximo, límite de 10 inicios por hora, destino cerrado tras el acceso, metadatos cerrados, fallo de negocio al conceder que no se repite sin fin, una incidencia por pago y tipo, cobros situados por la fecha de confirmación…). `tasks`: 104 tareas (T001–T004 hechas): base T005–T027, MVP US1–US4 T028–T057 con punto de control, US5–US9 T058–T091, pulido T092–T100, validación con Stripe en modo de pruebas T101–T103 (bloqueada hasta que el propietario la prepare) y cierre T104. `analyze`: 1 crítico (revisión a cuatro anchos de pantallas y diálogos que cambian; constitución I), 1 alto (el recibo que falte lo completa `revisar-pagos`, sin depender de la memoria del proceso) y 8 medios o bajos (filtro por cuenta de la ficha §7, cinco estados en el resultado y el panel, `/pagos/{id:int}`, justificación de la consulta a Stripe en el Check VII, errores definitivos de Stripe al anular y al comprobar el precio, datos de tarjeta del cobro expandido), corregidos antes de implementar; cobertura 100 %. `implement` base ✅ (T005–T027): SDK `stripe` 17.2.0, configuración con `SecretStr` solo en `api`, migración `0013_pagos`, `app/pagos/` con la implementación de Stripe y el doble fuera de `app`, esqueleto del servicio, esquemas, routers vacíos, `deploy.sh`, Caddy, rutas de dos segmentos del área y secciones del panel; pytest 998, vitest 650, rutas 78/80 (los 2 fallos conocidos de `proxima-edicion`). US1 ✅ (T028–T037): Mi membresía con las modalidades en un grupo de radio, el resumen de FR-002 con sus seis datos y «Continuar al pago»; `contratable(plan, ajustes)` con el motivo; estado `pendiente` solo en `membresia.estado()`; inicio en dos transacciones con Stripe en medio (reutiliza el pago sin sesión con la misma clave, sustituye el de otro plan y da por fallido el de 23 h); límite de 10 inicios por hora; el inicio enlaza a Mi membresía y muestra «Pendiente de pago»; pytest 1041, vitest 700, `verificar-area-pagos.mjs` de US1 correcto (con la clave ficticia, Stripe la rechaza y el pago queda fallido) y la verificación de la 014 sigue en 51/51. US2 ✅ (T038–T044): `POST /api/stripe/webhook` sin sesión, Origin ni CSRF, con la firma sobre el cuerpo en bruto (400 sin efecto), 413 por encima de 256 KiB y 503 sin configuración; el aviso se registra una vez y se procesa en una transacción (2xx tras el commit; ante un fallo, deshace, queda en `error` y responde 500); `aplicar_cobro` registra siempre el dinero y concede con `conceder_anualidad` o abre incidencias; correos `cuota_alta` y `cuota_renovacion`; pytest 1073 (diez avisos iguales en serie y a la vez: una anualidad y un correo) y 15/15 en el navegador con avisos firmados a través de Caddy. US3 ✅ (T045–T051): `GET /api/area/yo/pagos/{id}` con el estado confirmado por el servidor (404 para un pago ajeno, como si no existiera); con el pago abierto pregunta a Stripe como mucho cada 5 s por pago y aplica el cobro con las mismas reglas del aviso; el recibo se pide después de responder; «Verificando el pago» con consultas espaciadas (unos 62 s) que se pausan con la pestaña oculta, «Pago confirmado», «Sigue pendiente de confirmar», «Pago no completado» con `cancelado=1` y la vuelta sin sesión al mismo resultado; el inicio ofrece «Consultar el estado» también al renovar (`pago_abierto_id` en `GET /yo`); pytest 1097, vitest 740 y 24/24 en el navegador (confirmado 0,8 s después del aviso). US4 ✅ (T052–T057): la renovación en línea respeta las fechas de la 014 en el instante de la confirmación (encadena en el fin exacto de la vigente o empieza al confirmarse) y conserva el número, con el correo de renovación; el resumen dice cuándo empezaría. **MVP (US1–US4) comprobado**: pytest 1102, vitest 741, 26/26 en el navegador, 014 51/51, 013 57/57 y rutas 82/84 con el área encendida y apagada (las nuevas y el webhook en 404 al apagarla). US5 ✅ (T058–T063): Mis pagos lista los pagos propios del más reciente al más antiguo, de 20 en 20, con fecha, concepto, importe y estado en palabras (los 13 casos de data-model), «Ver recibo» en otra pestaña y sin la palabra «factura»; también para quien ya no es socio; se llega desde el inicio y desde Mi membresía; pytest 1112 (+13 casos de la tabla), vitest 760 y 30/30 en el navegador, 014 51/51 y 013 57/57. US6 ✅ (T064–T072): un pago sin terminar se continúa en la misma página de Stripe o se anula en dos pulsaciones (Stripe cierra antes la sesión; si ya lo cobró, se confirma; si no responde, 503 y el pago sigue abierto); la baja anula el pago abierto tras su commit; `revisar-pagos [--horas 24]` confirma, caduca o da por fallidos los pendientes antiguos y completa recibos; pytest 1158, vitest 781, 38/38 en el navegador, 014 51/51, 013 57/57 y rutas 84/86. US7 ✅ (T073–T079): «Cuotas y pagos» en el panel con búsqueda y filtros (también los derivados «Cobrados», «Sin terminar» y «en revisión») filtrados en la base, alerta de incidencia y el importe cobrado si difiere; ficha del pago de solo lectura con las referencias de Stripe y «Copiar», la anualidad, los avisos y las incidencias; CSV seguro y auditado sin el texto buscado; «Incidencias» con «Resolver» y nota obligatoria, sin tocar el pago; bloque «Cuotas del periodo» en el resumen con enlaces a su listado; «Ver pago» en la ficha del socio y «Ver pagos» en la de la cuenta; ninguna acción que cree, cobre o cambie un pago; pytest 1222, vitest 812, 45/45 en el navegador, panel 3/3 y 96 vistas AA, 014 51/51, 013 57/57 y rutas 89/91. US8 ✅ (T080–T084): cada discrepancia registra el dinero sin conceder nada y abre su incidencia con lo esperado y lo recibido; pago cerrado concedido con `pago_cerrado`; «en revisión» y «revisado» para la persona y el panel; pytest 1243, vitest 823, 50/50 en el navegador, panel 3/3, 96 vistas AA y rutas 89/91. US9 ✅ (T085–T091): el panel dice el estado de los pagos en línea sin secretos; la referencia de precio único se edita y se comprueba en Stripe al guardar (409 con el motivo, 503 si no responde); sin pagos configurados el alta se ve indisponible sin crear nada, el alta manual sigue y los avisos de un pago ya abierto se aplican; pytest 1269, vitest 831, 53/53 en el navegador, 014 51/51, panel 3/3, 96 vistas AA y rutas 89/91. Pulido ✅ (T092–T100): el registrador del SDK de Stripe queda en WARNING (a nivel INFO/DEBUG escribía las respuestas enteras, con el titular y la tarjeta enmascarada), privacidad comprobada con la pasarela real y un HTTP falso; documentación de desarrollo, operación (§17: clave restringida, webhook y `revisar-pagos`), arquitectura y mapa de pantallas; regresión completa (axe 0, panel y logotipo sin cambios, 44/44 capturas públicas idénticas, área y panel solo con los bloques previstos), área apagada con todo en 404 (también el webhook) y sin claves en registros, Git ni la imagen. `converge` ✅: 6 hallazgos (T105–T110), resueltos con pruebas; el más serio, bloqueos del pago que no releían la fila (la consulta o la anulación podían reaplicar un cobro ya aplicado por el aviso). pytest 1277 sin avisos, vitest 831, navegador 53/53. Validación con Stripe en modo de pruebas ✅ (T101–T103, 2026-12-22): en el *sandbox* de la asociación, con importes de prueba del propietario (10,00 € y 12,00 €) y una clave restringida, `verificar-area-pagos.mjs --stripe` 21/21 con la tarjeta 4242 (precios desde el panel, alta, aviso repetido, renovación anticipada, anulación, caducidad, aviso perdido con `revisar-pagos`, privacidad y versiones). Encontró que la API fijada ya no admite `payment_method_types`, ahora `allowed_payment_method_types`. Todo quedó como estaba. Cierre ✅ (T104): `verificacion015` retirada con sus sesiones; fusionada en `main` con `--no-ff` el 2026-12-22, sin push. |
| 016 | US1–US10 especificadas (`specs/016-renovacion-automatica/spec.md`) | 2026-12-22: rama desde `main` limpio (`15e792d`). Línea base: pytest 1277, vitest 831, ruff (181 archivos), typecheck y build (fragmento principal 304,99 kB). Referencias previas: `capturas/antes-016` (44, sin desbordamiento), cabecera y pie (90 vistas), panel (barra lateral en 8 ventanas), axe del panel 0 en 96 vistas y once pantallas del área y del panel que cambian a 4 anchos (`capturas/antes-016-area`). `specify` (US1–US10, FR-001–FR-056, SC-001–SC-012) y `clarify` (P28 la suspensión desactiva la renovación, P29 el cambio de cuota la desactiva y se avisa, P30 el reembolso total revoca). `plan` ✅ (R1–R24, con las dudas de Stripe probadas antes con relojes; tabla propia `suscripciones`, migración `0014`; BASE_COMUN §3, §5, §6 y §7 al día). `checklist` ✅ (24 + 31), `tasks` ✅ (69) y `analyze` ✅ (0 críticos). `implement` ✅: servidor y pantallas de US1–US10, verificación sin Stripe, regresión, revisión del código (6 hallazgos corregidos) y `converge` ✅ (T070, corregido). pytest 1578, vitest 970, `verificar-area-renovacion` 25/25 y axe 0 en 175 vistas. Validación con Stripe en modo de pruebas ✅ (T064, T065): 16/16 con relojes, 0 cargos reales. Cierre ✅ (T069), merge a `main` y subida a `origin`. 2026-12-23: dos avisos de Stripe a la vez ya no abren una incidencia falsa (T071–T073): 18 fallos de 48 antes y 0 de 112 después. |
| 017 | US1–US10 ✅ (`specs/017-avisos-vencimiento/spec.md`) | 2026-12-22: rama desde `main` limpio (`9b2f398`). Línea base: pytest 1578, vitest 970, ruff (202 archivos), typecheck y build (fragmento principal 304,54 kB). Referencias previas: `capturas/antes-017` (44, sin desbordamiento), cabecera y pie (90 vistas), panel (barra lateral en 8 ventanas), axe del panel 0 en 96 vistas y 44 capturas del área y del panel (`capturas/antes-017-area`). `specify` (US1–US10, FR-001–FR-046, SC-001–SC-012) y `clarify` (P31 días de aviso, P32 horario). `plan` ✅ (R1–R20): migración `0015_avisos` (`avisos` y `ajustes_area`), clave de negocio única, comprobación antes de cada envío, tareas del servidor con `cron` y BASE_COMUN §3, §6, §7 y §9 al día. `checklist` ✅ (seguridad y privacidad, 24; 8 huecos corregidos en la spec), `tasks` ✅ (61) y `analyze` ✅ (0 críticos; 4 huecos de cobertura corregidos). `implement`: base y US1–US5 ✅ (recordatorios, próximo cargo, comprobación antes de enviar, caducidad y tareas del servidor); pytest 1721, `probar-tareas.sh` 17 de 17 y shellcheck. US6–US10 ✅: pytest 1849, vitest 1002 y `verificar-area-avisos.mjs` sin fallos (65 vistas, axe 0). Regresión de la 013 a la 016 ✅ (un fallo corregido), revisión del código ✅ (3 hallazgos corregidos) y `converge` ✅. Final: pytest 1858 y vitest 1002. Cierre ✅ (T061), merge a `main` y subida a `origin`. |
| 018 | US1–US7 ✅ (`specs/018-ventajas-colaboradores/spec.md`) | 2026-12-22: rama desde `main` limpio (`d4bfb40`). Línea base: pytest 1858, vitest 1002, ruff (229 archivos). `specify` (US1–US7, FR-001–FR-038, SC-001–SC-010) y `clarify` sin preguntas: las cuatro decisiones de la ficha §13, con su recomendación. `plan` ✅ (R1–R20): migración `0016_ventajas` (`fichas_colaborador` y `ventajas`), una sola regla de visibilidad y BASE_COMUN §3, §6 y §7 al día. `checklist` ✅ (24), `tasks` ✅ (46) y `analyze` ✅ (0 críticos). `implement` ✅: `verificar-area-ventajas.mjs` sin fallos (85 vistas, axe 0). Regresión ✅, revisión del código ✅ (4 hallazgos corregidos) y `converge` ✅. Final: pytest 2016 y vitest 1051. Cierre ✅ (T046), merge a `main` y subida a `origin`. |
| 019 | US1–US9 ✅ (`specs/019-pasaporte/spec.md`) | 2026-12-22: rama desde `main` limpio (`a5ac48c`). Línea base: pytest 2016, vitest 1051, ruff (245 archivos). Referencias previas: `capturas/antes-019` (44), `antes-019-area` (48), `logo-antes-019.json`, `panel-antes-019.json`; axe del panel 0 en 111 vistas. `specify` (US1–US9, FR-001–FR-050, SC-001–SC-011) y `clarify` sin preguntas: las seis decisiones de la ficha §13 se cierran con su recomendación y el Pasaporte nace cerrado. `plan` ✅ (R1–R22): migración `0017_pasaporte` y BASE_COMUN §3, §5, §6 y §7 al día. `checklist` ✅ (24), `tasks` ✅ (54) y `analyze` ✅ (0 críticos). `implement` ✅: `verificar-area-pasaporte.mjs` sin fallos (108 vistas, axe 0) y puestos de categoría iguales en las 492 filas reales de 2026. Regresión ✅, revisión del código ✅ (3 hallazgos corregidos) y `converge` ✅ (T055, resuelta). Final: pytest 2267 y vitest 1214. Cierre ✅ (T054), merge a `main` y subida a `origin`. |
| 020 | US1–US10 ✅ (`specs/020-quedadas/spec.md`) | 2026-12-22: rama desde `main` limpio (`58f8464`). Línea base: pytest 2267, vitest 1214, ruff (263 archivos). Referencias previas: `capturas/antes-020` (44), `antes-020-area` (48), `logo-antes-020.json`, `panel-antes-020.json`; axe del panel 0 en 114 vistas. `specify` (US1–US10) y `clarify` sin preguntas: las seis decisiones de la ficha §13 se cierran con su recomendación. `plan` ✅ (R1–R21): migración `0018_quedadas` (archivos privados, designaciones, quedadas e inscripciones) y BASE_COMUN §5, §6, §7 y §11 al día. `checklist` ✅, `tasks` ✅ (56) y `analyze` ✅. `implement` ✅: `verificar-area-quedadas.mjs` sin fallos (156 vistas, axe 0), copia restaurada con los tracks idénticos y 37 ms como máximo con 500 quedadas. Regresión ✅, revisión del código ✅ (6 hallazgos corregidos) y `converge` ✅ (sin tareas nuevas). Final: pytest 2459 y vitest 1477. Cierre ✅ (T056) y merge a `main`; subida a `origin` el 2026-12-23. 2026-12-23: decisiones confirmadas por el propietario (P34) y lista de seguridad cerrada (26/26). |
| 021 | US1–US6 ✅ (`specs/021-rutas/spec.md`) | 2026-12-23: rama desde `main` limpio (`ecde774`). Línea base: pytest 2462, vitest 1477, ruff (284 archivos). Referencias previas: `capturas/antes-021` (44), `antes-021-area` (80), `logo-antes-021.json`, `panel-antes-021.json`; axe del panel 0 en 123 vistas. `clarify`: P35–P38. `plan` (R1–R18, migración `0019_rutas`), `checklist` de seguridad y privacidad (24/24; ocho huecos corregidos en la spec), `tasks` (38) y `analyze`. `implement` ✅: `verificar-area-rutas.mjs` sin fallos (136 vistas, axe 0). Regresión ✅, revisión del código ✅ (4 hallazgos corregidos) y `converge` ✅ (sin tareas nuevas). Final: pytest 2696 y vitest 1685. Cierre ✅ (T038) y merge a `main` y subida a `origin`. |
| 022 | US1–US10 ✅ (`specs/022-articulos-exclusivos/spec.md`) | 2026-12-23: rama desde `main` limpio (`acd3868`). Línea base: pytest 2696, vitest 1685, ruff (300 archivos). Referencias previas: `capturas/antes-022` (44), `antes-022-area` (96), `logo-antes-022.json`, `panel-antes-022.json`; axe del panel 0 en 129 vistas. `clarify`: P39–P42. `plan` (R1–R23, migración `0020_articulos`), `checklist` de seguridad y privacidad (22/22; cuatro huecos corregidos en la spec) y de pagos (21/21; dos huecos), `tasks` (40) y `analyze`. `implement` ✅: `verificar-area-articulos.mjs` sin fallos (164 vistas, axe 0), también con Stripe en modo de pruebas. Regresión ✅, revisión del código ✅ (1 hallazgo corregido) y `converge` ✅ (una prueba añadida, T041). Final: pytest 2943 y vitest 1883. Cierre ✅ (T040), merge a `main` y subida a `origin` el 2026-12-23. |
| 023 | US1–US8 ✅ (`specs/023-asociacion/spec.md`) | 2026-12-23: rama desde `main` limpio (`ec30410`). Línea base: pytest 2943, vitest 1883, ruff (320 archivos). Referencias previas: `capturas/antes-023` (44), `antes-023-area` (116), `logo-antes-023.json`, `panel-antes-023.json`; axe del panel 0 en 138 vistas. `specify` (US1–US8, FR-001–FR-037, SC-001–SC-010) y `clarify` sin preguntas: las cinco decisiones de la ficha §13 se cierran con su recomendación. `plan` (R1–R16, migración `0021_asociacion`), `checklist` de seguridad y privacidad (27/27; un hueco corregido en la spec), `tasks` (29) y `analyze`. Servidor (T005–T015): migración, fotos privadas, publicaciones y las dos API; pytest 3153, ruff (335 archivos). Interfaz (T017–T021): «Asociación» en el área y «Publicaciones» en el panel; vitest 2004. `verificar-area-asociacion.mjs`: 16 comprobaciones sin fallos, axe 0 en 116 vistas. Regresión ✅, revisión del código ✅ (1 hallazgo corregido, y otro anterior de la 020) y `converge` ✅. Final: pytest 3153 y vitest 2006. Cierre ✅ (T029), merge a `main` y subida a `origin` el 2026-12-23. |
| 024 | US1–US10 ✅ (`specs/024-comunicaciones/spec.md`) | 2026-12-23: rama desde `main` limpio (`63c5200`). Línea base: pytest 3153, vitest 2006, ruff (335 archivos). Referencias previas: `capturas/antes-024` (44), `antes-024-area` (128), `logo-antes-024.json`, `panel-antes-024.json`; axe del panel 0 en 144 vistas. `specify` (US1–US10, FR-001–FR-040, SC-001–SC-010) y `clarify`: P43–P45. `plan` (R1–R18, migración `0022_envios`), `checklist` de seguridad y privacidad (29/29; tres huecos corregidos en la spec), `tasks` (32) y `analyze`. Servidor, interfaz y `verificar-area-comunicaciones.mjs` ✅ (axe 0 en 156 vistas). Regresión ✅, revisión del código ✅ (6 defectos menores, corregidos) y `converge` ✅. Final (2026-12-24): pytest 3441 y vitest 2120. Cierre ✅ (T032), merge a `main` y subida a `origin` el 2026-12-24. |
| 025 | US1–US10 ✅ (`specs/025-cierre-area/spec.md`) | 2026-12-24: rama desde `main` limpio (`70f8479`). Línea base: pytest 3441, vitest 2120, ruff (355 archivos). Referencias previas: `capturas/antes-025` (44), `antes-025-area` (128), `logo-antes-025.json`, `panel-antes-025.json`; axe del panel 0 en 150 vistas. `specify` (US1–US10, FR-001–FR-047, SC-001–SC-011) y `clarify`: P46–P48. `plan` (R1–R19), lista de seguridad y privacidad (30/30), `tasks` (43) y `analyze` (47 FR y 11 SC con tarea). **US6** ✅ (2026-12-24, T005–T014): estado de cada módulo en «Ajustes del área», migración `0023_modulos`; pytest 3508, vitest 2260, `verificar-area-modulos` 11 OK y ocho verificadores del área sin fallos. **US10** ✅ (2026-12-24, T015–T019): inventario de datos personales, `DATOS_PERSONALES.md` y limpieza diaria (P47, P48); pytest 3580, vitest 2263, `probar-tareas.sh` 19 de 19. **US7** ✅ (2026-12-24, T020–T023): descarga de los datos propios, `exportar-datos` y huella de la baja; pytest 3603, vitest 2275, `verificar-area-modulos` 12 OK y cuentas 57. **US5** ✅ (2026-12-24, T024–T026): copia, restauración comprobada y con vuelta atrás, y `tras-restaurar`; pytest 3628, vitest 2275 y ensayo aparte con copias actuales, antiguas, dañadas y más nuevas. **US4** ✅ (2026-12-24, T027–T030): `deploy.sh --volver`, `estado-area`, procedimiento de incidencia y `ensayo-area.sh`, 49 de 49. **US8** ✅ (2026-12-24, T031–T032): `comprobar-stripe` y `COBROS_REALES.md`; pytest 3659 y los recorridos contra Stripe en modo de pruebas. **US3** ✅ (2026-12-24, T033–T035): matriz de permisos y dos revisiones de seguridad, once hallazgos corregidos; pytest 4049, vitest 2280 y `ensayo-area.sh`, 62 de 62. **US9** ✅ (2026-12-24, T036): el panel, en carga diferida, y límite de peso en cada construcción (92,5 kB). US1 ✅: los cinco recorridos completos, sin fallos y con la base idéntica al terminar. **US2** ✅ (2026-12-24, T038): 76 pantallas y 36 diálogos a los cuatro anchos y con teclado; dos fallos corregidos (A-013 y «Registrar anualidad»). Revisión del código de toda la rama ✅ (2026-12-24): siete hallazgos corregidos; `ensayo-area.sh`, 73 de 73. Regresión ✅ (T041): 44 capturas públicas idénticas y todos los `verificar-*.mjs` sin fallos. `converge` ✅. Final: pytest 4060 y vitest 2282. Cierre ✅ (T043) y merge a `main` el 2026-12-24, sin subir a `origin`. |
