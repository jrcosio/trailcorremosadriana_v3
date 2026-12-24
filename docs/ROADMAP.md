# Roadmap

Cada feature sigue el ciclo SDD de Spec Kit y cierra BD + API + admin + pública cuando
corresponde. Estado: ⏳ pendiente · 🔄 activa · ✅ terminada.

| # | Feature | Depende de | Estado | Rama / spec |
|---|---|---|---|---|
| 0 | Preparación: fuentes protegidas, referencia, constitución, roadmap | — | ✅ | `main` |
| 1 | Base del proyecto: frontend reutilizado, FastAPI, PostgreSQL, Alembic, Compose, salud | 0 | ✅ | `001-base-proyecto` |
| 2 | Administrador: usuario inicial seguro, login, sesión, logout, permisos, intentos, CSRF | 1 | ✅ | `002-administrador` |
| 3 | Archivos: almacenamiento local/S3, subida, validación, entrega de imágenes y GPX | 2 | ✅ | `003-archivos` |
| 4 | Evento y carreras: ediciones, fecha Europe/Madrid, contador, recorridos | 2, 3 | ✅ | `004-evento-carreras` |
| 5 | Inscripciones y Dorsal Solidario: apertura/cierre, enlaces por carrera y pago solidario | 4 | ✅ | `005-inscripciones-dorsal` |
| 6 | Clasificaciones CSV: importación, mapeo, vista previa, transacción, consulta pública | 4 | ✅ | `006-clasificaciones-csv` |
| 7 | Noticias: borradores, publicación, imágenes, detalle | 3 | ✅ | `007-noticias` |
| 8 | Galería: álbumes, fotografías, orden, enlaces históricos | 3 | ✅ | `008-galeria` |
| 9 | Patrocinadores y colaboradores | 3 | ✅ | `009-patrocinadores-colaboradores` |
| 10 | Reglamento y contacto | 4 | ✅ | `010-reglamento-contacto` |
| 11 | Cierre: accesibilidad, móvil, rendimiento, 404/metadatos, copias, despliegue independiente | 1–10 | ✅ | `011-cierre` |
| 12 | Ajustes de la revisión del propietario (P6: fotos siempre completas; se irán añadiendo los demás) | 11 | 🔄 activa: US1 ✅ (fotos completas); US2 ✅ (despliegue en la MV de la v2: `www`, HSTS, dominio con «ñ», guía de migración y acceso al panel; ensayo de producción con HTTPS correcto); US3 ✅ (P7: logotipo nuevo en la cabecera; geometría con 0 px de diferencia en 90 vistas, axe 0, capturas); US4 ✅ (P8: logotipo también en el pie, en negativo; cabecera con 0 px de diferencia y columnas del pie en su sitio en 90 vistas, contraste 5,5:1 y 16,2:1, axe 0, capturas); US5 ✅ (P9: frase del pie «Hecho por la Escuela Hacker Cosío», sin enlace; vitest en 13 rutas, 90 vistas, axe 0, capturas: solo cambia esa línea); US6 ✅ (P10: podio en oro, plata y bronce en las clasificaciones; filas y tablas con 0 px de diferencia, contraste ≥ 5,7:1, axe 0, capturas: solo cambian las de clasificaciones); US7 ✅ (barra lateral del panel con desplazamiento: todo se alcanza en 8 ventanas, sin desbordamientos); US8 ✅ (P11: logotipo oficial en la barra lateral y en el acceso del panel; web pública sin cambios); US9 ✅ (P4 en el panel con la sesión iniciada: de 222 incumplimientos AA a 0 en 69 vistas, sin escrituras reales); US10 ✅ (P12: podio masculino, femenino y por categoría calculado en el servidor, con etiqueta junto al nombre; pytest, vitest y verificación contra un oráculo independiente); US11 ✅ (P13: título «TRAIL PEÑASAGRA» con Ñ en la misma caja, constitución 1.0.1; revisión ortográfica de 56 vistas y de los mensajes del código, con 6 tipos de error corregidos; capturas: solo cambian el título y el contacto); US12 ✅ (`deploy.sh`: instala o actualiza la MV con una orden, sustituye a la web anterior con vuelta atrás automática, copia diaria; `.env.produccion` fuera de Git; ensayo local completo); correcciones pendientes ✅ (2026-12-23, T066–T070: `HEAD` y `POST` sobre páginas, verificadores sin fallos conocidos y sin restos, OpenAPI sin avisos) | `012-ajustes-revision` |

## Área Peñasagra (features 013–025)

El sistema de socios entra en alcance por la decisión P14 (constitución 1.1.0). Su roadmap, con
las dependencias, la trazabilidad, los datos pendientes de la asociación y el protocolo para
lanzar cada ciclo, está en [`docs/socios/ROADMAP.md`](socios/ROADMAP.md). Las reglas comunes
están en [`docs/socios/BASE_COMUN.md`](socios/BASE_COMUN.md) y hay una ficha por feature en
`docs/socios/features/`.

| # | Feature | Depende de | Estado | Rama / spec |
|---|---|---|---|---|
| 13 | Cuentas de corredor, acceso y armazón del área; correo transaccional y cola | 12 | ✅ terminada el 2026-12-21: `specify` (US1–US10), `clarify` (P18–P21), `plan` (R1–R25, 6 tablas, contratos), `checklist` (seguridad y privacidad, 35 preguntas), `tasks` (106 tareas), `analyze` (0 críticos; 14 hallazgos corregidos), `implement` (base, US1–US10 y pulido) y `converge` (sin tareas nuevas). Pruebas: pytest 614, vitest 366, navegador 57/57, `worker` en Compose 5/5, axe 0 en 23 rutas y 81 vistas del panel; con el área apagada, cabecera y pie con 0 px y capturas idénticas. Fusionada en `main` (`--no-ff`) y subida a `origin` a petición del propietario | `013-area-cuentas` |
| 14 | Planes, anualidades, carnet con QR y verificador; alta manual (P15) | 13 | ✅ terminada el 2026-12-21: `specify` (US1–US10), `clarify` (P22–P24), `plan` (R1–R24, 5 tablas, contratos), `checklist` (seguridad y privacidad, 36 preguntas), `tasks` (98 tareas), `analyze` (1 crítico y 16 hallazgos más, corregidos), `implement` (base, US1–US10 y pulido) y `converge` (sin tareas nuevas). Pruebas: pytest 913, vitest 606, navegador 51/51 y 57/57, `worker` 5/5, axe 0 en 25 rutas y 90 vistas del panel; cabecera y pie con 0 px y capturas 44/44 idénticas; con el área apagada, todo lo nuevo en 404 y la web y el panel como antes de la 013. Fusionada en `main` (`--no-ff`) y subida a `origin` a petición del propietario | `014-membresia-carnet` |
| 15 | Cuota con pago único en Stripe: Checkout, webhook, Mis pagos | 14 | ✅ terminada el 2026-12-22: `specify` ✅ (US1–US9), `clarify` ✅ (P25–P27), `plan` ✅ (R1–R25, migración `0013_pagos`), `checklist` ✅ (seguridad y privacidad 41/41, pagos 38/38), `tasks` ✅ (104 tareas, T001–T004 hechas), `analyze` ✅ (1 crítico, 1 alto, 4 medios y 4 bajos, corregidos), `implement` 🔄 (base ✅ T005–T027: pytest 998, vitest 650; US1 ✅ T028–T037: pytest 1041, vitest 700; US2 ✅ T038–T044: pytest 1073; US3 ✅ T045–T051: pytest 1097, vitest 740; US4 ✅ T052–T057 y MVP comprobado: pytest 1102, vitest 741; US5 ✅ T058–T063: pytest 1112, vitest 760; US6 ✅ T064–T072: pytest 1158, vitest 781; US7 ✅ T073–T079: pytest 1222, vitest 812; US8 ✅ T080–T084: pytest 1243, vitest 823, navegador 50/50; US9 ✅ T085–T091: pytest 1269, vitest 831, navegador 53/53; pulido ✅ T092–T100 y `converge` ✅ con 6 ajustes T105–T110: pytest 1277, vitest 831, navegador 53/53, regresión y área apagada sin cambios; validación con Stripe en modo de pruebas ✅ T101–T103: 21/21 con la tarjeta 4242 en el *sandbox*, con un parámetro de Checkout corregido; cierre ✅ T104). Fusionada en `main` (`--no-ff`), sin push | `015-pagos-stripe` |
| 16 | Renovación automática: suscripción, portal, reembolsos y conciliación | 15 | ✅ terminada el 2026-12-22: `specify` (US1–US10), `clarify` (P28–P30), `plan` (R1–R24, migración `0014_suscripciones`), `checklist` (seguridad y privacidad 24, pagos 31), `tasks` (70 tareas), `analyze` (0 críticos), `implement`, revisión del código (6 hallazgos corregidos) y `converge` (T070, corregido). Pruebas: pytest 1578, vitest 970, navegador 25/25 sin Stripe y 16/16 con Stripe en modo de pruebas, 0 cargos reales | `016-renovacion-automatica` |
| 17 | Recordatorios de vencimiento y proceso periódico | 16 | ✅ terminada el 2026-12-22: `specify` (US1–US10), `clarify` (P31, P32), `plan` (R1–R20, migración `0015_avisos`), `checklist` (24), `tasks` (61), `analyze` (0 críticos), `implement`, revisión del código (3 hallazgos corregidos), regresión (1 fallo corregido) y `converge` (sin tareas nuevas). Pruebas: pytest 1858, vitest 1002, navegador sin fallos con axe 0 en 65 vistas | `017-avisos-vencimiento` |
| 18 | Empresas colaboradoras y ventajas para socios | 14 | ✅ terminada el 2026-12-22: `specify` (US1–US7), `clarify` (sin preguntas), `plan` (R1–R20, migración `0016_ventajas`), `checklist` (24), `tasks` (46), `analyze` (0 críticos), `implement`, regresión, revisión del código (4 hallazgos corregidos) y `converge` (sin tareas nuevas). Pruebas: pytest 2016, vitest 1051, navegador sin fallos con axe 0 en 85 vistas | `018-ventajas-colaboradores` |
| 19 | Pasaporte: vinculación revisada, historial y diploma | 13 | ✅ terminada el 2026-12-22: `specify` (US1–US9), `clarify` (sin preguntas), `plan` (R1–R22, migración `0017_pasaporte`), `checklist` (24), `tasks` (54), `analyze` (0 críticos), `implement`, regresión, revisión del código (3 hallazgos corregidos) y `converge` (T055, resuelta). Nace cerrado: se abre en Ajustes. Pruebas: pytest 2267, vitest 1214, navegador sin fallos con axe 0 en 108 vistas | `019-pasaporte` |
| 20 | Quedadas, inscripción con aforo y archivos privados | 14 | ✅ terminada el 2026-12-22: `specify` (US1–US10), `clarify` (sin preguntas), `plan` (R1–R21, migración `0018_quedadas`), `checklist`, `tasks` (56), `analyze`, `implement`, regresión, revisión del código (6 hallazgos corregidos) y `converge` (sin tareas nuevas). Nadie organiza hasta que el panel lo designe. Pruebas: pytest 2459, vitest 1477, navegador sin fallos con axe 0 en 156 vistas | `020-quedadas` |
| 21 | Biblioteca de rutas (P17) | 20 | ✅ terminada el 2026-12-23: `specify` (US1–US6), `clarify` (P35–P38), `plan` (R1–R18, migración `0019_rutas`), `checklist`, `tasks` (38), `analyze`, `implement`, regresión, revisión del código (4 hallazgos corregidos) y `converge` (sin tareas nuevas). La biblioteca arranca vacía. Pruebas: pytest 2696, vitest 1685, navegador sin fallos con axe 0 en 136 vistas | `021-rutas` |
| 22 | Artículos exclusivos: campañas, pedidos y entrega | 15 | ✅ terminada el 2026-12-23: `specify` (US1–US10), `clarify` (P39–P42), `plan` (R1–R23, migración `0020_articulos`), `checklist` (seguridad y privacidad, y pagos), `tasks` (41), `analyze`, `implement`, regresión, revisión del código (1 hallazgo corregido) y `converge`. No hay campañas: las crea la administración. Pruebas: pytest 2943, vitest 1883, navegador sin fallos con axe 0 en 164 vistas y Stripe en modo de pruebas | `022-articulos-exclusivos` |
| 23 | Asociación: boletín, documentos y transparencia | 14, 20 | ✅ terminada el 2026-12-23: `specify` (US1–US8), `clarify`, `plan` (R1–R16, migración `0021_asociacion`), `checklist` de seguridad y privacidad, `tasks` (29), `analyze`, `implement`, regresión, revisión del código (1 hallazgo corregido) y `converge`. No hay publicaciones: las crea la administración. Pruebas: pytest 3153, vitest 2006 y navegador sin fallos con axe 0 en 116 vistas | `023-asociacion` |
| 24 | Envíos masivos de correo (P17) | 13, 14, 17 | ✅ terminada el 2026-12-24: `specify` (US1–US10), `clarify` (P43–P45), `plan` (R1–R18, migración `0022_envios`), `checklist` de seguridad y privacidad, `tasks` (32), `analyze`, `implement`, regresión, revisión del código (6 defectos menores, corregidos) y `converge`. Arranca sin envíos. Pruebas: pytest 3441, vitest 2120 y navegador sin fallos con axe 0 en 156 vistas | `024-comunicaciones` |
| 25 | Cierre del área: regresión, seguridad, operación y paso a cobros reales | 13–24 | 🔄 activa desde el 2026-12-24: `specify` (US1–US10), `clarify` (P46–P48), `plan` (R1–R19), listas, `tasks` (43) y `analyze`; `implement` en curso: US6, el estado de cada módulo ✅; US10, inventario y limpieza diaria ✅; US7, mis datos y la baja completa ✅; US5, recuperar una copia ✅; US4, instalar, volver atrás e incidencias ✅; US8, qué falta para cobrar de verdad ✅; US3, permisos y revisión de seguridad ✅; US9, el peso de la portada ✅; US1, los cinco recorridos completos ✅; y US2, todas las pantallas con teclado y a los cuatro anchos ✅ | `025-cierre-area` |

## Detalle de la feature 011-cierre (terminada)

Especificación, plan y tareas: `specs/011-cierre/` (21 tareas). Decisiones del propietario P4
(contraste AA) y P5 (`/pantallas` retirada en producción) en `docs/referencia/DISCREPANCIAS.md`.

| Historia | Contenido | Estado |
|---|---|---|
| US1 (P1) | 404 reales y metadatos de detalle en el HTML inicial | ✅ T001–T006: `/api/meta`, `plantilla.html`/`404.html`, Caddy; `verificar-cierre` 5/5; rutas 42/42 |
| US2 (P1) | Accesibilidad AA (P4) y cabecera a 320/340 px | ✅ T007–T009: axe 0 incumplimientos (17 rutas, 360/1440), 0 desbordamientos a 6 anchos; capturas: solo cambian los elementos de P4 |
| US3 (P1) | Copia y restauración verificadas, ensayo de despliegue independiente, `docs/operacion.md` | ✅ T010–T013: `verificar-copia.sh` (16 tablas y 42 archivos idénticos); `compose.produccion.yaml` y `SITE_ADDRESS`; ensayo en `trail-ensayo` desde un clon limpio, correcto y retirado |
| US4 (P2) | CSP y `/pantallas` retirada en producción | ✅ T014–T015: CSP por defecto (0 violaciones en 16 páginas y 7 del panel con subida; `/media` conserva la suya); `/pantallas` 404 con `PANTALLAS=no` y el SPA muestra «no encontrada» |
| US5 (P2) | Fuentes en WOFF2 real (−40 %) | ✅ T016: WOFF2 real, 743 KB → 251 KB (−66 %), `font/woff2`; capturas idénticas píxel a píxel |
| US6 (P3) | Limpieza de archivos huérfanos, código sin uso, `httpx2` | ✅ T017–T019: `limpiar-archivos` (lista; borra solo con «BORRAR»; respeta referencias y antigüedad; local y S3); sin código muerto; `httpx2`; 379 pytest sin avisos |
| Cierre | Regresión completa, documentación, convergencia, merge | ✅ T020–T023: regresión completa en verde, documentación, convergencia y merge local a `main` |

## Fuera de alcance (salvo nueva instrucción)

Inscripción deportiva propia y pago de inscripciones o del Dorsal Solidario en la web,
cronometraje en directo, varias cuentas de administrador con roles, publicación en producción y
cambio de dominio.

Desde la decisión P14, la pasarela de pago y el correo desde el servidor están en alcance **solo
para el Área Peñasagra** (cuotas de socio, artículos exclusivos y sus avisos). Las ampliaciones
aplazadas del área (Wallet, insignias, calendario personal, aportaciones voluntarias y planes de
pago para empresas) están en `docs/socios/ROADMAP.md` §6.
