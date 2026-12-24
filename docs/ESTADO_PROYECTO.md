# Estado del proyecto

Última actualización: 2026-12-24

## Punto de continuidad

- **Estado**: features 001–011 y 013–025 terminadas y fusionadas en `main`. La 013 y la 014 se
  fusionaron el 2026-12-21; de la 015 a la 020, el 2026-12-22; de la 021 a la 023, el 2026-12-23; la 024 y la 025, el 2026-12-24. Repositorio publicado en `origin`
  (GitHub) a petición del propietario: `main` y las ramas de feature, el 2026-11-20; `main`,
  `013-area-cuentas` y `014-membresia-carnet`, el 2026-12-21; `main`, `015-pagos-stripe`,
  `016-renovacion-automatica`, `017-avisos-vencimiento`, `018-ventajas-colaboradores` y `019-pasaporte`, el 2026-12-22;
  `main`, `020-quedadas`, `016-avisos-simultaneos`, `012-fallos-anotados`, `021-rutas`,
  `022-articulos-exclusivos` y `023-asociacion`, el 2026-12-23; `main`, `024-comunicaciones` y
  `025-cierre-area`, el 2026-12-24.
- **Feature activa**: ninguna. Las trece del Área Peñasagra (013–025) están terminadas; el área sigue apagada en producción.
- **025-cierre-area ✅** (rama `025-cierre-area`, fusionada en `main` con `--no-ff` y subida a `origin` el 2026-12-24): el
  cierre del Área Peñasagra. No despliega ni activa cobros.
  - Preparación ✅: rama desde `main` limpio (`70f8479`). Línea base, la de `main` del 2026-12-24: pytest 3441, vitest 2120
    y ruff (355 archivos). Referencias previas en `frontend/capturas/`: `antes-025` (44), `antes-025-area` (128),
    `logo-antes-025.json` y `panel-antes-025.json`; axe del panel, 0 en 150 vistas.
  - `specify` ✅ (US1–US10, FR-001–FR-047, SC-001–SC-011) y `clarify` ✅ con tres decisiones del propietario: al instalar solo
    se abren cuenta, cuota, carnet y ventajas (P46); 30 días para sesiones y enlaces, y 13 meses para direcciones de correo y
    avisos de Stripe (P47); las cuentas sin confirmar se borran a los 30 días (P48).
  - `plan` ✅ (R1–R19, migración `0023_modulos`), `checklist` ✅ (seguridad y privacidad, 30/30; cinco huecos cerrados en el
    diseño), `tasks` ✅ (43) y `analyze` ✅ (47 requisitos y 11 criterios con tarea).
  - `implement` ✅:
    - **US6, el estado de cada módulo** ✅ (T005–T014): «Ajustes del área» abre, pone en pausa o cierra cada sección, con
      confirmación, auditoría y efecto en la siguiente petición. Cerrado se anuncia como «Disponible próximamente»; en pausa
      se consulta y solo admite salidas. Con la cuota cerrada, los pagos ya empezados se confirman igual. Cada escritura
      nueva tiene que declararse en `services/modulos.py` o las pruebas fallan. Al actualizar, lo que ya tiene contenido
      sigue abierto.
      Pruebas: pytest 3508, vitest 2260, `tsc` y ruff (360 archivos). `verificar-area-modulos.mjs`: 11 OK, axe 0 en 64
      vistas. Cuentas (57), Pasaporte (17), quedadas (16), rutas (11), artículos (19), asociación (16), comunicaciones (15)
      y avisos (5), sin fallos. Fallo encontrado y corregido: la nueva regla de `correos` rechazaba los de un envío masivo.
    - **US10, qué se guarda y hasta cuándo** ✅ (T015–T019, decisiones P47 y P48): el inventario dice de cada tabla qué guarda,
      por qué, cuánto tiempo y qué pasa con la baja, y una tabla nueva sin entrada hace fallar las pruebas. La asociación lo
      lee en `docs/socios/DATOS_PERSONALES.md`. `limpiar-datos` borra cada día a las 05:20 lo que ha cumplido su plazo, en
      siete partes independientes; con `--simular` solo lo cuenta. Si deja de funcionar, avisa el resumen del panel.
      Pruebas: pytest 3580, vitest 2263, `tsc` y ruff; `probar-tareas.sh`, 19 de 19. Fallos encontrados y corregidos: entrar
      justo cuando se borra la cuenta daba un error del servidor, y una fila ocupada podía parar la limpieza sin fin.
    - **US7, mis datos y la baja completa** ✅ (T020–T023): cada persona descarga desde su perfil un archivo con todo lo que
      el área guarda de ella, sin datos de nadie más; el operador saca el mismo con `exportar-datos`. Una prueba busca en
      todas las tablas lo que queda de una persona tras su baja.
      Pruebas: pytest 3603, vitest 2275, `tsc` y ruff (369 archivos). `verificar-area-modulos.mjs`: 12 OK, axe 0 en 72
      vistas; cuentas, 57. Fallo encontrado y corregido: los motivos que escribe la administración se copiaban en la
      auditoría y podían decir el nombre; ahora se vacían con la baja. El de la baja se conserva y el formulario lo avisa.
    - **US5, recuperar una copia** ✅ (T024–T026): la copia se prepara y se comprueba aparte antes de sustituir nada; si algo
      falla, todo queda como estaba, y `restore.sh --deshacer` arregla un corte a mitad. Después, `tras-restaurar` repite
      las bajas y los permisos retirados desde la copia, concilia con Stripe y vacía la cola para no repetir correos. Una
      base más nueva que el código ya no deja la web fuera de servicio.
      Pruebas: pytest 3628, vitest 2275, `tsc`, ruff (372 archivos) y `shellcheck`. Ensayo en un proyecto de Compose aparte:
      `verificar-copia.sh` con 50 tablas y 4 archivos idénticos; copia actual, de las revisiones 0010 y 0018, cortada,
      falsa y más nueva; web que no responde, Ctrl+C y `kill -9`. Fallos encontrados y corregidos: tras restaurar se
      repetían los números de cuenta y de carnet; volvían los datos de quien se había dado de baja; `backup.sh` no copiaba
      los archivos con la API parada, y las copias antiguas se borraban aunque la del día fallara.
    - **US4, instalar, volver atrás y atender una incidencia** ✅ (T027–T030): `deploy.sh --volver` deja la versión anterior
      sin tocar los datos; antes había que restaurar una copia y se perdía lo ocurrido desde entonces. `estado-area` dice en
      la terminal si algo necesita atención. La guía explica qué hacer si algo va mal (`docs/operacion.md` §28).
      Pruebas: `infra/scripts/ensayo-area.sh`, 49 de 49 en una instalación aparte con HTTPS: instala la versión anterior al
      área, actualiza, crea actividad, vuelve, actualiza, prueba una versión que no arranca, copia, restaura cuatro copias y
      lo retira. `test_estado_area` 14, `probar-tareas.sh` 19 de 19 y `shellcheck`. Fallo encontrado y corregido: un cambio
      solo en el Caddyfile no llegaba a la web hasta reiniciarla a mano.
    - **US8, qué falta para cobrar de verdad** ✅ (T031–T032): `comprobar-stripe` dice si las claves, los avisos y el
      precio de cada modalidad cuadran, sin cobrar ni cambiar nada. `docs/socios/COBROS_REALES.md` reúne lo que
      hay que decidir y autorizar antes de activar los cobros. No se ha desplegado ni activado nada.
      Pruebas: `test_comprobacion_stripe` 17, pytest 3659 y los recorridos contra Stripe en modo de pruebas:
      renovación 16 de 16 y artículos 6 de 6. El de pagos se cortó una vez al volver de Stripe con «Atrás» y pasó
      entero al repetirlo (21 de 21), igual que otras 20 vueltas seguidas; la causa del corte no se ha encontrado.
    - **US3, permisos y revisión de seguridad** ✅ (T033–T035): cada operación del servidor está clasificada y probada con
      cada tipo de sesión, y una nueva sin clasificar hace fallar las pruebas. Dos revisiones: del área completa y de los
      cambios de la rama. Ningún hallazgo crítico; los once encontrados están corregidos (`specs/025-cierre-area/research.md`
      R12). Los tres que más importaban: un enlace pendiente para cambiar el correo seguía valiendo después de recuperar la
      contraseña; una petición enorme podía agotar la memoria, y repetir una restauración cortada podía perder los archivos.
      Vite sube a 8.1.7 por un aviso de seguridad que solo afectaba al desarrollo.
      Pruebas: pytest 4049, ruff (378 archivos), vitest 2280, `shellcheck`, `verificar-limites.mjs` y `ensayo-area.sh`,
      62 de 62.
    - **US9, la web pública, ligera** ✅ (T036): la portada ya no descarga el panel y pesa 92,5 kB comprimida, menos que
      antes del área (101,9). La construcción falla si engorda un 2 % o si le entra algo del panel o del área.
      Pruebas: `peso-portada.test.ts`, vitest 2280, `tsc` y build.
    - **US1, los cinco recorridos completos** ✅ (T037): cinco `verificar-recorrido-*.mjs` cuentan la historia entera de
      una persona, solo por la pantalla: del registro al carnet (con un pago en Stripe, en modo de pruebas), el Pasaporte,
      una quedada de la comunidad, una pulsera y una sudadera, y un acta de la asociación. Cada pantalla pasa además por
      vacío, carga, error con «Reintentar», sesión caducada y acceso denegado. Los cinco seguidos, sin fallos (unos dos
      minutos y medio), y las 49 tablas y los archivos quedan con el mismo contenido. Van de uno en uno: comparan toda la base.
    - **US2, todas las pantallas** ✅ (T038): `verificar-area-pantallas.mjs` saca la lista del propio código y falla si
      aparece una pantalla, un diálogo o un formulario que no sabe abrir. 76 pantallas y 36 diálogos a los cuatro anchos,
      sin incumplimientos de axe ni desbordamiento; todos los controles alcanzables con el teclado y con el foco a la
      vista; y cada error, unido a su campo. Encontró y quedan corregidos dos fallos: en el móvil, el menú cerrado del
      panel seguía recibiendo el foco (A-013), y en «Registrar anualidad» las opciones de origen salían cortadas.
      Pruebas: el guion, completo en 51 s y con la base igual al terminar; vitest 2280 y `tsc`.
    - **Trazabilidad y documentación** ✅ (T039–T040): `docs/socios/TRAZABILIDAD.md` dice qué prueba demuestra cada uno de
      los casos de aceptación del área, y una prueba comprueba que no falta ninguno y que todas existen. Al día,
      además, arquitectura, desarrollo, operación, mapa de pantallas, `BASE_COMUN.md`, `.env.example`, `README.md` y `CLAUDE.md`.
    - **Revisión del código de toda la rama** ✅: siete hallazgos, todos corregidos (`research.md` R12 y R14). Los más
      serios, al restaurar una copia: recuperaban el acceso las personas suspendidas después y salían envíos ya
      cancelados. `ensayo-area.sh`, 73 de 73.
    - **Regresión** ✅ (T041): las 44 capturas de la web pública, idénticas a las de antes, y todos los `verificar-*.mjs`,
      sin fallos (20 de la web y el panel, 15 del área y los cinco recorridos). En el área y en su panel solo cambia lo que
      pide esta feature: la copia de los datos propios, los módulos, la alerta de la limpieza y la página de una sección
      cerrada; en dos vistas del panel, la barra lateral queda 1 px más arriba. Contra Stripe en modo de pruebas: pagos 21,
      artículos 6 y renovación 16, sin repetirse el corte de «Atrás». Cuatro verificadores no recogían cambios de esta feature
      o leían antes de tiempo, y se han ajustado: panel, cuentas, avisos y quedadas.
  - `converge` ✅: nada pendiente. Suite final sobre el código definitivo: pytest 4060, vitest 2282, `tsc`, build, ruff
    (379 archivos) y `shellcheck`, sin fallos.
    - La suite del servidor se reparte en 8 grupos. Con 16 a la vez, PostgreSQL agota la memoria de bloqueos
      (`max_locks_per_transaction`) y salen errores que no son del código.
    - Una pasada anterior, en 12 grupos, dio un error al preparar `test_cancelar_es_definitivo`. No se ha repetido ni en
      ocho pasadas simultáneas de ese archivo ni en la final. No fueron los bloqueos: el registro de PostgreSQL no tiene
      ninguno en aquella pasada. Lo más probable es que el portátil se suspendiera a mitad; no está demostrado.
  - Cierre ✅ (T043): retirados la cuenta temporal del panel, el proyecto de Compose del ensayo y las bases de prueba del día;
    la base local queda idéntica a la foto inicial. Fusionada en `main` con `--no-ff` y subida después a `origin`, a petición
    del propietario.
  - Lo que queda en manos del propietario: abrir el Pasaporte, los entrenamientos, los artículos y la asociación cuando
    quiera (P46), y lo que recoge `docs/socios/COBROS_REALES.md` antes de cobrar de verdad.
- **024-comunicaciones ✅** (rama `024-comunicaciones`, fusionada en `main` con `--no-ff` y subida a `origin` el
  2026-12-24): envíos masivos de correo desde el panel. Ciclo SDD completo:
  - Preparación ✅: rama desde `main` limpio (`63c5200`). Línea base, la de `main` del 2026-12-23: pytest 3153, vitest 2006
    y ruff (335 archivos). Referencias previas en `frontend/capturas/`: `antes-024` (44), `antes-024-area` (128),
    `logo-antes-024.json` y `panel-antes-024.json`; axe del panel, 0 en 144 vistas.
  - `specify` ✅ (US1–US10, FR-001–FR-040, SC-001–SC-010) y `clarify` ✅ con tres decisiones del propietario: información a los
    socios con un ajuste que nace apagado (P43), horario de 9:00 a 21:00 (P44) y «Detener» (P45).
  - `plan` ✅ (R1–R18, migración `0022_envios`), `checklist` ✅ (seguridad y privacidad, 29/29; tres huecos corregidos en la
    spec), `tasks` ✅ (32) y `analyze` ✅ (40 requisitos y 10 criterios con tarea).
  - `implement` ✅:
    - La administración redacta un envío, elige a quién va, ve cuántas personas lo recibirán y cuántas no, y por qué, lo
      prueba y lo confirma, para ahora o para una fecha. Puede detenerlo, cancelarlo, duplicarlo y reintentar los fallidos.
    - Cada persona recibe un único correo. Justo antes de cada uno se comprueba otra vez que sigue procediendo.
    - Salen de 9:00 a 21:00, a un ritmo máximo (`CORREO_MAX_POR_MINUTO`) y siempre después de los demás correos del área.
    - Desde cualquier novedad se dejan de recibir con dos toques, sin contraseña.
    - `verificar-area-comunicaciones.mjs` ✅: 15 bloques OK, con axe 0 y sin desbordamiento en 156 vistas; crear, probar y
      confirmar un envío con el teclado, 2,2 s sin contar lo que se tarda en escribir (SC-001), y dejar de recibir
      novedades, 0,7 s y dos toques (SC-002).
  - Regresión ✅ (T027): los verificadores, sin fallos. La web pública, idéntica; en el área y el panel, solo lo previsto
    (detalle en «Pruebas ejecutadas»).
  - Revisión del código ✅ (T029), hecha por un agente independiente: 6 defectos menores y una observación, corregidos con su
    prueba. Uno venía de antes y afectaba también a las fichas de quedadas, rutas, campañas, publicaciones, planes y
    ajustes: lo tecleado mientras se guardaba se perdía. Otro, al código del carnet, que Caddy podía anotar en un fallo.
  - `converge` ✅ (T030): 20 operaciones del contrato y 40 requisitos, con código y prueba. Sin tareas nuevas.
  - **Cierre ✅** (T032): `verificacion024` retirada con sus sesiones; la base local queda como antes, con la migración
    `0022_envios` aplicada y sin envíos.
  - Pruebas finales: pytest 3441, vitest 2120, ruff (355 archivos), typecheck y build. Detalle en «Pruebas ejecutadas».
  - Antes del primer envío real, la asociación tiene que cerrar la validación legal (consentimiento, base para escribir a
    todos los socios y texto del pie), el límite de su proveedor de correo y el dominio (SPF, DKIM y DMARC):
    `docs/operacion.md` §26.
- **023-asociacion ✅** (rama `023-asociacion`, fusionada en `main` con `--no-ff` y subida a `origin` el 2026-12-23):
  boletín interno, documentos y resúmenes económicos para los socios. Ciclo SDD completo:
  - Preparación ✅: rama desde `main` limpio (`ec30410`). Línea base, la de `main` del 2026-12-23: pytest 2943, vitest 1883
    y ruff (320 archivos). Referencias previas en `frontend/capturas/`: `antes-023` (44), `antes-023-area` (116),
    `logo-antes-023.json` y `panel-antes-023.json`; axe del panel, 0 en 138 vistas.
  - `specify` ✅ (US1–US8, FR-001–FR-037, SC-001–SC-010) y `clarify` ✅ sin preguntas: las cinco decisiones de la ficha §13
    se cierran con su recomendación.
  - `plan` ✅ (R1–R16, migración `0021_asociacion`), `checklist` ✅ (seguridad y privacidad, 27/27; un hueco corregido en la
    spec), `tasks` ✅ (29) y `analyze` ✅.
  - `implement` ✅:
    - La administración prepara entradas del boletín, documentos y resúmenes económicos en borrador, los ve como los verá
      su audiencia, los publica, los corrige, los retira con un motivo y los borra.
    - El socio lee, por ejercicios, el destino de las aportaciones, con su tabla y su anillo, el boletín y los documentos, y
      descarga cada PDF. Quien no es socio ve solo lo abierto a todas las cuentas.
    - Los archivos son privados: se comprueba el permiso en cada descarga. La foto se guarda sin los datos de la original.
    - `verificar-area-asociacion.mjs` ✅: 16 comprobaciones sin fallos, axe 0 en 116 vistas y datos y disco como estaban.
      SC-007 (500 publicaciones): 47 ms como máximo.
  - Regresión ✅ (T024): los verificadores, sin fallos. La web pública, idéntica en las 44 capturas; en las 116 del área y
    del panel, solo lo previsto (detalle en «Pruebas ejecutadas»).
  - Revisión del código ✅ (T026): 1 hallazgo de la 023, corregido con su prueba («Ver más» podía quedarse sin efecto si se
    publicaba algo entre tanto). Al buscar el mismo patrón apareció uno anterior, de la 020, también corregido: con más de 100
    filas, el listado de participantes podía saltarse a un confirmado.
  - `converge` ✅ (T027): 13 operaciones del contrato y 37 requisitos, con código y prueba. Sin tareas nuevas.
  - **Cierre ✅** (T029): `verificacion023` retirada con sus sesiones; la base local queda como antes, con la migración
    `0021_asociacion` aplicada y sin publicaciones.
  - Pruebas finales: pytest 3153, vitest 2006, ruff (335 archivos), typecheck y build. Detalle en «Pruebas ejecutadas».
  - No hay publicaciones: las crea la administración (`docs/operacion.md` §25). Antes, la asociación tiene que decidir quién
    revisa los adjuntos y los importes, y qué documentos se abren a todas las cuentas.
- **022-articulos-exclusivos ✅** (rama `022-articulos-exclusivos`, fusionada en `main` con `--no-ff` y subida a
  `origin` el 2026-12-23): campañas de artículos para socios, pedidos y entrega. Ciclo SDD completo:
  - Preparación ✅: rama desde `main` limpio (`acd3868`). Línea base, la de `main` del 2026-12-23: pytest 2696, vitest 1685
    y ruff (300 archivos). Referencias previas en `frontend/capturas/`: `antes-022` (44), `antes-022-area` (96),
    `logo-antes-022.json` y `panel-antes-022.json`; axe del panel, 0 en 129 vistas.
  - `specify` ✅ (US1–US10, FR-001–FR-047, SC-001–SC-011) y `clarify` ✅ con cuatro decisiones del propietario: el socio
    anula solo los gratuitos, en plazo (P39); correo cuando se puede recoger (P40); una devolución total anula el pedido no
    entregado (P41); una unidad de cada artículo por socio (P42).
  - `plan` ✅ (R1–R23, migración `0020_articulos`), `checklist` ✅ (seguridad y privacidad, 22/22; pagos, 21/21; seis huecos
    corregidos en la spec), `tasks` ✅ (40) y `analyze` ✅.
  - `implement` ✅:
    - La administración prepara una campaña con sus artículos, gratuitos o de pago, su plazo y su entrega, y la publica.
    - El socio pide una unidad de cada artículo desde el móvil. Los de pago se cobran en Stripe y solo el servidor
      confirma el pedido, con el cobro verificado.
    - Al terminar el plazo, la campaña se cierra con las unidades exactas de cada variante y su fichero para el proveedor.
    - El panel lleva la preparación, el aviso de recogida, la entrega, las devoluciones y las incidencias.
    - `verificar-area-articulos.mjs` ✅: 19 comprobaciones sin fallos, axe 0 en 164 vistas y datos y disco como estaban;
      con `--stripe`, 6 sin fallos en el modo de pruebas (compra, devolución parcial y total, y cierre con la página de pago
      abierta). SC-001 y SC-002: 1 s. SC-008 (20 campañas, 100 artículos y 5.000 pedidos): 55 ms como máximo.
  - Regresión ✅ (T035): la web pública, idéntica en las 44 capturas; en las 96 del área y del panel, solo lo previsto
    (la tarjeta «Artículos exclusivos», «Campañas», «Pedidos», su bloque del Resumen, los dos correos nuevos y los
    enlaces a los pedidos), además del QR, los números y las horas de cada carga. Al mirarlas se corrigió un defecto que
    venía de antes: en las fichas de cuenta, socio y pago, y en las tablas de auditoría e incidencias, los enlaces
    parecían texto corriente.
  - Revisión del código ✅ (T037): 1 hallazgo, corregido con su prueba. Un pedido admitido de nuevo tras una devolución
    fallida conservaba la fecha del aviso de recogida anterior.
  - `converge` ✅ (T038): 22 operaciones del contrato y 47 requisitos, con código y prueba. Una tarea nueva, resuelta: la
    prueba de que un cobro confirma el pedido aunque la cuota caduque entre medias (T041).
  - **Cierre ✅** (T040): `verificacion022` retirada con sus sesiones; la base local queda como antes, con la migración
    `0020_articulos` aplicada y sin campañas.
  - Pruebas finales: pytest 2943, vitest 1883, ruff (320 archivos), typecheck y build. Detalle en «Pruebas ejecutadas».
  - No hay campañas: las crea la administración (`docs/operacion.md` §24). Los artículos de pago necesitan los pagos
    encendidos.
- **021-rutas ✅** (rama `021-rutas`, fusionada en `main` con `--no-ff` y subida a `origin` el 2026-12-23): biblioteca
  de rutas para los socios y para crear quedadas. Ciclo SDD completo:
  - Preparación ✅: rama desde `main` limpio (`ecde774`). Línea base, la de `main` del 2026-12-23: pytest 2462, vitest
    1477 y ruff (284 archivos). Referencias previas en `frontend/capturas/`: `antes-021` (44), `antes-021-area` (80),
    `logo-antes-021.json` y `panel-antes-021.json`; axe del panel, 0 en 123 vistas.
  - `specify` ✅ (US1–US6, FR-001–FR-036, SC-001–SC-010) y `clarify` ✅ con cuatro decisiones del propietario: la
    consultan los socios vigentes y los organizadores (P35); del track salen una propuesta de distancia y desnivel y un
    perfil de altitud (P36); sin foto (P37); enlace opcional a Wikiloc (P38).
  - `plan` ✅ (R1–R18, migración `0019_rutas`), `checklist` ✅ (seguridad y privacidad, 24/24; ocho huecos corregidos en
    la spec), `tasks` ✅ (38) y `analyze` ✅.
  - `implement` ✅:
    - US1 y US6: se crea una ruta desde el móvil. Al subir el GPX se proponen distancia y desnivel, sin pisar lo ya
      escrito, y la ficha dibuja el perfil.
    - US2: biblioteca con filtros de dificultad y distancia, ficha y descarga privada del track.
    - US3 y US4: una quedada se rellena con una ruta y se puede ajustar. Recibe su propia copia del track, así que
      cambiar o retirar la ruta no la altera. Las dos fichas se enlazan.
    - US5: editar, retirar y volver a publicar, desde el área y desde la sección «Rutas» del panel.
    - `verificar-area-rutas.mjs` ✅: 11 comprobaciones sin fallos en 54 s, axe 0 en 136 vistas y datos y disco como
      estaban. SC-001: 1 s; SC-002: 2 s. SC-007 (500 rutas y 500 quedadas, menos de 1 s) se comprueba en pytest.
  - Regresión ✅ (T033): la web pública, idéntica en las 44 capturas; en el área y el panel, solo lo previsto. Dos fallos
    ajenos a la 021, corregidos en esta rama: el directorio de ventajas ponía al final las empresas con tilde o «ñ»
    (018), y `verificar-fotos` daba por marco cambiado una noticia retirada (012).
  - Revisión del código ✅ (T035): 4 hallazgos, corregidos con su prueba. Los de más alcance: una ruta que tardaba en
    cargar sustituía lo escrito en la quedada sin preguntar, y retirar una ruta en el panel descartaba los cambios sin
    guardar.
  - `converge` ✅ (T036): sin tareas nuevas.
  - **Cierre ✅** (T038): `verificacion021` retirada con sus sesiones; la base local queda como antes, con la migración
    `0019_rutas` aplicada y sin rutas.
  - Pruebas finales: pytest 2696, vitest 1685, ruff (300 archivos), typecheck y build. Detalle en «Pruebas ejecutadas».
  - La biblioteca arranca vacía: las rutas las crean los organizadores designados o la administración
    (`docs/operacion.md` §23).
- **Correcciones pendientes ✅** (2026-12-23, ramas `016-avisos-simultaneos` y `012-fallos-anotados`, fusionadas en `main`
  y subidas a `origin` el mismo día). El propietario pidió que ningún fallo conocido quede sin reparar:
  - 016 (T071–T073): dos avisos de Stripe a la vez podían abrir una incidencia falsa que aconsejaba cancelar una
    renovación legítima.
  - 013 (T107, decisión P33): con la contraseña del correo rechazada, los correos se reintentan en vez de perderse.
  - 012 (T066–T070): `HEAD` y `POST` sobre páginas, noticias retiradas en los verificadores, archivos que estos dejaban,
    avisos de OpenAPI y la petición que `Site.tsx` dejaba abierta sin la API.
  - 020: el propietario confirma las seis decisiones (P34) y encarga a Claude cerrar la lista de seguridad y privacidad
    (26/26).
- **020-quedadas ✅** (rama `020-quedadas`, fusionada en `main` con `--no-ff` el 2026-12-22 y subida a
  `origin` el 2026-12-23): entrenamientos y quedadas, inscripción con aforo y archivos privados. Ciclo SDD completo:
  - Preparación ✅: rama desde `main` limpio (`58f8464`). Línea base, la del cierre de la 019. Referencias previas en
    `frontend/capturas/`: `antes-020` (44), `antes-020-area` (48), `logo-antes-020.json` y `panel-antes-020.json`;
    axe del panel, 0 en 114 vistas.
  - `specify` ✅ (US1–US10, FR-001–FR-053, SC-001–SC-011) y `clarify` ✅ sin preguntas. Las seis decisiones de la
    ficha §13 se cierran con su recomendación, confirmada por el propietario el 2026-12-23 (P34): cancelar una
    quedada avisa por correo; no hay foto; el organizador no ve teléfonos ni correos; la plaza se puede cancelar
    hasta la salida; no hay borradores, y apuntarse exige ser socio vigente.
  - `plan` ✅ (R1–R21, migración `0018_quedadas`), `checklist` ✅ (seguridad y privacidad,
    26/26 el 2026-12-23), `tasks` ✅ (56) y `analyze` ✅.
  - `implement` ✅:
    - US1 y US10: secciones «Organizadores» y «Quedadas» del panel, con las que se quedan sin organizador en el
      Resumen. Desde el panel también se libera la plaza de quien no puede hacerlo.
    - US2 y US9: el organizador publica y corrige desde el móvil, con su track GPX.
    - US3, US4 y US8: agenda, ficha y plaza. La última es de una sola persona, también con altas simultáneas.
    - US5: los tracks son privados. Se comprueba el permiso en cada descarga y nunca salen por `/media`. Es el
      mecanismo que usarán la 021 y la 023.
    - US6 y US7: listado operativo, cancelación con un correo por plaza, y nombres solo con consentimiento.
    - `verificar-area-quedadas.mjs` ✅: 16 comprobaciones sin fallos en 55 s, axe 0 en 156 vistas y datos y disco
      como estaban. SC-001: 1 s y dos toques; SC-002: 4 s, con sus errores.
    - SC-007 ✅: copia y restauración en un clon aparte, con los tracks idénticos. SC-009 ✅: con 500 quedadas y
      10.180 inscripciones, 37 ms como máximo.
  - Regresión ✅ (T051): la web pública, idéntica en las 44 capturas; en el área y el panel, solo lo previsto. Al
    mirarlas se corrigió un margen de la quedada que alcanzaba a las tarjetas de Ajustes, cuenta y socio.
  - Revisión del código ✅ (T054): 6 hallazgos, corregidos con su prueba. Los de más alcance: un año a medio escribir
    en el límite dejaba la ficha en blanco; tras un conflicto no se podía cancelar la quedada; con la sesión caducada
    no se ofrecía volver a entrar, y desde el panel se podía publicar dos veces.
  - `converge` ✅ (T055): sin tareas nuevas.
  - **Cierre ✅** (T056): `verificacion020` retirada con sus sesiones; la base local queda como antes, con la
    migración `0018_quedadas` aplicada, sin quedadas ni organizadores.
  - Pruebas finales: pytest 2459, vitest 1477, ruff (284 archivos), typecheck y build. Detalle en «Pruebas
    ejecutadas».
  - Pendiente de la asociación: quiénes serán organizadores y confirmar que la audiencia por defecto es «solo
    socios». Se designan en el panel (`docs/operacion.md` §22); hasta entonces la agenda dice que no hay quedadas.
- **019-pasaporte ✅** (rama `019-pasaporte`, fusionada en `main` con `--no-ff` y subida a `origin` el
  2026-12-22):
  vinculación revisada de resultados, historial deportivo y diploma. Ciclo SDD completo:
  - Preparación ✅: rama desde `main` limpio (`a5ac48c`). Línea base, la del cierre de la 018: pytest 2016,
    vitest 1051, ruff (245 archivos), typecheck y build. Referencias previas en `frontend/capturas/`:
    - `antes-019`: 44 capturas públicas, sin desbordamiento;
    - `logo-antes-019.json`: 90 vistas de la cabecera y el pie;
    - `panel-antes-019.json`: acceso a 7 anchos y barra lateral en 8 ventanas;
    - `antes-019-area`: 48 capturas del área y del panel a 360, 768, 1024 y 1440 px;
    - axe del panel: 0 incumplimientos en 111 vistas.

    Las verificaciones del panel usaron una cuenta temporal `verificacion019`, retirada en el cierre
    (T054).
  - `specify` ✅: US1–US9, FR-001–FR-050 y SC-001–SC-011. MVP: US1–US6.
  - `clarify` ✅: sin preguntas. Las seis decisiones de la ficha §13 se cierran con su recomendación. El
    Pasaporte **nace cerrado** hasta que la asociación confirme quién lo usa y cómo se revisa; se abre desde
    Ajustes. El propietario puede cambiarlas.
  - `plan` ✅: `research.md` (R1–R22), `data-model.md`, dos contratos, `quickstart.md` y `plan.md`, con el
    Constitution Check sin violaciones. Una dependencia nueva: `reportlab`, para el diploma.
  - `checklist` ✅: seguridad y privacidad (24). La revisión del autor corrigió antes en la spec 4 huecos.
  - `tasks` ✅ (54 tareas en 12 fases) y `analyze` ✅ (0 críticos; los 50 FR y los 11 SC tienen tarea; se
    añadieron las pruebas que faltaban de FR-003, FR-013, FR-037 y SC-007).
  - `implement` ✅:
    - Base ✅: migración `0017_pasaporte` (solicitudes, aclaraciones y vinculaciones) y el ajuste «Quién puede
      usar el Pasaporte».
    - US1 y US8 ✅: solicitar una participación, seguir su estado y contestar a la organización.
    - US2, US3 y US7 ✅: sección «Vinculaciones» del panel, con la fila oficial delante. Nada se aprueba sin
      elegir la fila y marcar que se ha contrastado, y una fila es de una sola cuenta también con decisiones
      simultáneas.
    - US4 y US5 ✅: historial, estadísticas, marcas y diploma en PDF, calculados y comprobados en el servidor.
    - US6 ✅: sustituir, cambiar de prueba o borrar una clasificación deja en revisión lo vinculado, en la
      misma operación, por el panel o por la orden del operador, con el área encendida o apagada.
    - US9 ✅: enlace desde las clasificaciones, solo con el Pasaporte abierto.
    - `verificar-area-pasaporte.mjs` ✅: los quince puntos del quickstart sin fallos en 58 s, axe 0 en 108
      vistas y datos como estaban.
    - SC-006 ✅ con los datos reales: el puesto de categoría coincide con un cálculo aparte en las 492 filas de
      las tres clasificaciones de 2026.
    - Regresión ✅ (T049): la web pública, idéntica en las 44 capturas; en el área y el panel, solo lo previsto.
      De paso se corrige A-012: el editor de una clasificación medía 812 px de ancho en un móvil de 360.
    - Revisión del código ✅ (T052): 3 hallazgos, corregidos con su prueba. Un estado como «Descalificado
      (art. 7)» con puesto contaba como terminada; un tiempo «00:00:00» salía como mejor marca, y tras un
      conflicto la ficha conservaba filas buscadas que ya no existían.
  - `converge` ✅ (T053): una tarea nueva (T055, la prueba del expediente con la prueba borrada), resuelta.
  - **Cierre ✅** (T054): `verificacion019` retirada con sus sesiones; la base local queda como antes, con la
    migración `0017_pasaporte` aplicada, sin solicitudes y con el Pasaporte cerrado.
  - Pruebas finales: pytest 2267, vitest 1214, ruff (263 archivos), typecheck y build. Detalle en «Pruebas
    ejecutadas».
  - Pendiente de la asociación, para abrirlo: confirmar que es gratuito, con qué datos se comprueba una
    participación y quién revisa. La plantilla oficial del diploma no lo detiene. Se abre en Ajustes
    (`docs/operacion.md` §21).
- **018-ventajas-colaboradores ✅** (rama `018-ventajas-colaboradores`, fusionada en `main` con `--no-ff` y
  subida a `origin` el 2026-12-22): empresas colaboradoras y ventajas para socios. Ciclo SDD completo:
  - Preparación ✅: rama desde `main` limpio (`d4bfb40`). Línea base, la del cierre de la 017: pytest 1858,
    vitest 1002, ruff (229 archivos), typecheck y build. Referencias previas en `frontend/capturas/`:
    - `antes-018`: 44 capturas públicas, sin desbordamiento;
    - `logo-antes-018.json`: 90 vistas de la cabecera y el pie;
    - `panel-antes-018.json`: acceso a 7 anchos y barra lateral en 8 ventanas;
    - `antes-018-area`: 44 capturas del área y del panel a 360, 768, 1024 y 1440 px;
    - axe del panel: 0 incumplimientos en 105 vistas.

    Las verificaciones del panel usaron una cuenta temporal `verificacion018`, retirada en el cierre
    (T046).
  - `specify` ✅: US1–US7, FR-001–FR-038 y SC-001–SC-010. MVP: US1–US4.
  - `clarify` ✅: sin preguntas. Las cuatro decisiones de la ficha §13 se cierran con su recomendación (qué
    ve quien no es socio, imagen opcional, código tras «Ver código» y sin aviso al publicar). El
    propietario puede cambiarlas.
  - `plan` ✅: `research.md` (R1–R20), `data-model.md`, dos contratos, `quickstart.md` y `plan.md`, con el
    Constitution Check sin violaciones.
  - `checklist` ✅: seguridad y privacidad (24). La revisión del autor corrigió antes en la spec 5 huecos.
  - `tasks` ✅ (46 tareas en 10 fases) y `analyze` ✅ (0 críticos; una contradicción y 3 huecos corregidos).
  - `implement` ✅:
    - Base ✅: migración `0016_ventajas` (`fichas_colaborador` y `ventajas`), la regla de visibilidad en un
      solo sitio y el servicio.
    - US1 y US2 ✅: sección «Empresas y ventajas» del panel, con alta, ficha, dos interruptores
      independientes (logotipo en la web y habilitada en el área), editor de ventajas y vista previa.
    - US3 y US5 ✅: las ventajas debajo del carnet, solo para socios vigentes y de su modalidad; invitación
      para quien no lo es, sin datos.
    - US4 y US6 ✅: retirada en la consulta siguiente por las cuatro vías; `/api/content` no cambia.
    - US7 ✅: listados con búsqueda, filtros y páginas; números en el resumen; un colaborador con ficha no se
      borra desde «Colaboradores» y se explica.
    - `verificar-area-ventajas.mjs` ✅: los trece puntos del quickstart sin fallos en 37 s, axe 0 en 85
      vistas y datos como estaban.
    - Regresión ✅ (T041): lo aprobado no cambia; en el área, solo lo previsto (el bloque de ventajas, el
      Resumen y una opción más en la barra lateral). Al no poder borrar algo, el diálogo del panel se cierra:
      antes tapaba el aviso.
    - Revisión del código ✅ (T044): 4 hallazgos, corregidos con su prueba. Se perdía lo escrito mientras
      subía una imagen y mientras se guardaba, se podía guardar con la imagen a medio subir y un teléfono
      «(+34)…» se marcaba sin el «+».
  - `converge` ✅ (T045): sin tareas nuevas.
  - **Cierre ✅** (T046): `verificacion018` retirada con sus sesiones; la base local queda como antes, con la
    migración `0016_ventajas` aplicada y sin empresas ni ventajas.
  - Pruebas finales: pytest 2016, vitest 1051, ruff (245 archivos), typecheck y build. Detalle en «Pruebas
    ejecutadas».
  - Pendiente del propietario: las empresas y ventajas reales, que se ponen desde el panel
    (`docs/operacion.md` §20), y confirmar las cuatro decisiones cerradas con su recomendación.
- **017-avisos-vencimiento ✅** (rama `017-avisos-vencimiento`, fusionada en `main` con `--no-ff` y
  subida a `origin` el 2026-12-22): recordatorios de la cuota, su histórico y las tareas programadas del
  servidor. Ciclo SDD completo:
  - Preparación ✅: rama desde `main` limpio (`9b2f398`). Línea base: pytest 1578, vitest 970, ruff (202
    archivos), typecheck y build (fragmento principal 304,54 kB). Referencias previas:
    - `capturas/antes-017`: 44 capturas, sin desbordamiento;
    - `capturas/logo-antes-017.json`: 90 vistas de la cabecera y el pie;
    - `capturas/panel-antes-017.json`: acceso a 7 anchos y barra lateral en 8 ventanas;
    - axe del panel: 0 incumplimientos en 96 vistas;
    - `capturas/antes-017-area`: 44 capturas del área y del panel a 360, 768, 1024 y 1440 px.

    Las verificaciones del panel usaron una cuenta temporal `verificacion017`, retirada en el cierre
    (T061).
  - `specify` ✅: US1–US10, FR-001–FR-046 y SC-001–SC-012. MVP: US1–US4.
  - `clarify` ✅: P31 (30, 7 y 1 día antes, y al caducar) y P32 (de 9:00 a 21:00, hora peninsular).
  - `plan` ✅: `research.md` (R1–R20), `data-model.md`, dos contratos, `quickstart.md` y `plan.md`, con el
    Constitution Check sin violaciones.
  - `checklist` ✅: seguridad y privacidad (24). La revisión del autor corrigió antes en la spec 8 huecos;
    uno existía ya: el registro de acceso de la API guarda lo que se busca en el panel.
  - `tasks` ✅ (61 tareas en 13 fases) y `analyze` ✅ (0 críticos; 4 huecos de cobertura corregidos).
  - `implement` ✅:
    - **base y US1–US4 ✅** (T005–T026): migración `0015_avisos`, `services/avisos.py`, `horario.py`,
      `ajustes_area.py`, la orden `procesar-avisos`, tres plantillas y la comprobación del `worker` antes
      de cada envío;
    - **US5 ✅** (T027–T032): `services/lotes.py` (una orden a la vez y registro en `procesos`),
      `infra/scripts/tareas.sh` y su llamada desde `deploy.sh`. 300 avisos de 1.000 socios en 1,9 s;
    - pruebas: pytest 1721, ruff, `probar-tareas.sh` 17 de 17 y shellcheck.
    - **US10 y US9 ✅** (T033–T039): la confirmación de toda cuota (también la registrada a mano y la de
      cortesía) y los correos de la renovación pasan por `services/avisos.py`, sin cambiar los textos de
      la 015 y la 016;
    - **servidor de US6, US7 y US8 ✅** (T040–T042, T047, T048 y T051): `services/avisos_panel.py`,
      `api/admin_area_avisos.py`, ajustes con versión, plantillas con ejemplos y salud de los procesos.
      pytest 1844 y ruff.
    - **pantallas de US6, US7 y US8 ✅** (T043–T046, T049, T050, T052 y T053): `Avisos.tsx`,
      `BloqueAvisos.tsx` en la ficha del socio, `Ajustes.tsx`, `Plantilla.tsx` y las alertas y «Avisos y
      procesos» del resumen;
    - **verificación** (T054 y T056): `verificar-area-avisos.mjs` sin fallos (65 vistas, axe 0),
      `test_avisos_privacidad.py`, pytest 1849, vitest 1002 y ruff.
    - **regresión (T055)**: los recorridos de la 013 a la 016 encontraron un fallo de la 017: al revocar la
      cuota vigente con la siguiente sin empezar, la ficha del socio respondía 500. Corregido con su
      prueba. Tres comprobaciones antiguas se han puesto al día (barra lateral, clave del correo de
      confirmación y tarjetas de cuotas);
    - **revisión del código (T059)**: 3 hallazgos, corregidos con su prueba: un aviso omitido no volvía si
      la situación se daba otra vez (reactivar al socio, revocar la renovación); una baja simultánea podía
      dejar su dirección en la cola; y reenviar el alta podía decir «renovación».
  - `converge` ✅ (T060): sin tareas nuevas.
  - **Cierre ✅** (T061): `verificacion017` retirada con sus sesiones y su contraseña borrada; la base local
    queda como antes, con la migración `0015_avisos` aplicada y sus ajustes iniciales. `main` y la rama, subidas a
    `origin` después, a petición del propietario.
  - Pruebas finales: pytest 1858, vitest 1002, ruff (229 archivos), typecheck, build, `probar-tareas.sh` 17
    de 17 y shellcheck. Detalle en «Pruebas ejecutadas».
  - **En local, el resumen del área muestra la alerta «Avisos de la cuota»**: es lo previsto, porque en
    desarrollo no hay `cron` (`docs/desarrollo.md`).
  - Pendiente del propietario para producción: `docs/operacion.md` §19 (las tareas las instala
    `deploy.sh`) y, desde la 013, el remitente y el servicio de correo reales. Hecha la 017, la
    renovación automática ya avisa antes de cada cargo.
- **016-renovacion-automatica ✅** (rama `016-renovacion-automatica`, fusionada en `main` con
  `--no-ff` y subida a `origin` el 2026-12-22): suscripción anual, portal de Stripe, reembolsos y
  conciliación.
  Ciclo SDD completo:
  - Preparación ✅: rama desde `main` limpio (`15e792d`). Línea base: pytest 1277, vitest 831, ruff
    (181 archivos), typecheck y build (fragmento principal 304,99 kB). Referencias previas:
    - `capturas/antes-016`: 44 capturas, sin desbordamiento;
    - `capturas/logo-antes-016.json`: 90 vistas de la cabecera y el pie;
    - `capturas/panel-antes-016.json`: acceso a 7 anchos y barra lateral en 8 ventanas;
    - axe del panel: 0 incumplimientos en 96 vistas;
    - `capturas/antes-016-area`: las once pantallas del área y del panel que cambian, a 360, 768,
      1024 y 1440 px.

    Las verificaciones del panel usaron una cuenta temporal `verificacion016`, retirada en el
    cierre (T069).
  - `specify` ✅: US1–US10, FR-001–FR-056 y SC-001–SC-012. MVP: US1–US4 (contratar con aceptación,
    conceder con la factura, desactivar y portal).
  - `clarify` ✅: tres decisiones del propietario, preguntadas antes de especificar (P28–P30 en
    `DISCREPANCIAS.md`):
    - P28: suspender la membresía desactiva la siguiente renovación;
    - P29: si cambia la cuota, se desactiva la renovación de quien aceptó el importe anterior, se le
      avisa y renueva como la primera vez;
    - P30: un reembolso total revoca la anualidad; el parcial y la disputa solo abren incidencia.
  - `plan` ✅: `research.md` (R1–R24), `data-model.md`, tres contratos, `quickstart.md` y `plan.md`,
    con el Constitution Check sin violaciones. Lo dudoso se probó antes en el entorno de pruebas de
    Stripe, con relojes: la activación diferida se ancla al fin de lo pagado (hoy 0 €), la renovación
    se cobra alrededor de una hora después y una suscripción cancelada deja su factura abierta.
  - `checklist` ✅: seguridad y privacidad (24) y pagos (31). La revisión del autor corrigió antes en la
    spec 23 huecos (márgenes, factura abierta al cancelar, dirección del portal, neto con disputas…).
  - `tasks` ✅ (69 tareas en 15 fases) y `analyze` ✅ (0 críticos; 4 hallazgos de cobertura
    corregidos).
  - `implement` ✅:
    - **servidor (US1–US10)**: migración `0014_suscripciones`, pasarela ampliada,
      `services/renovacion.py`, `economia.py` y `conciliacion.py`, rutas del área y del panel, webhook,
      correos y la orden `conciliar-pagos`;
    - **pantallas (US1–US8 y US10)**: en el área, la elección y aceptación, el bloque Renovación,
      Inicio, Mis pagos, el resultado y Mi perfil; en el panel, el editor del plan con el aviso de los
      socios afectados, el filtro por renovación, la ficha del pago, las incidencias nuevas y la
      suscripción con «Resincronizar» en la ficha del socio;
    - **verificación sin Stripe (T060–T063)**: `verificar-area-renovacion.mjs`, regresión de la web, el
      panel y el área, área apagada y privacidad. Un arreglo: el aviso de la casilla salía al lado en el
      diálogo «Volver a activarla»;
    - **revisión del código (T067)**: 6 hallazgos, los 6 corregidos con su prueba. El principal: una
      renovación desactivada se podía reanudar con otro pago de la cuota a medias.
  - `converge` ✅: un hallazgo (T070): con la membresía caducada, el portal funcionaba pero la pantalla
    no ofrecía «Gestionar el método de pago». Corregido.
  - **Validación con Stripe en modo de pruebas ✅** (T064 y T065), con la clave ya ampliada por el
    propietario: los nueve pasos de `quickstart.md` a la primera, sin tocar el código y con 0 cargos
    reales. Los 8 relojes se borraron con sus clientes y suscripciones.
  - **Cierre ✅** (T069):
    - cuenta temporal `verificacion016` retirada de la base local, con sus sesiones, y su contraseña
      borrada del *scratchpad*;
    - la base queda sin cuentas del área, socios, pagos ni suscripciones, como antes de la feature;
    - 016 ✅ en los dos roadmaps y merge `--no-ff` a `main`; subidas a `origin` después, a petición
      del propietario.
  - Pendiente del propietario para producción: la cuota real, los precios recurrentes de cada
    modalidad y lo que lista `docs/operacion.md` §18. Se recomienda no abrir la renovación automática
    hasta que la 017 avise antes de cada cargo.
- **015-pagos-stripe ✅** (rama `015-pagos-stripe`, fusionada en `main` con `--no-ff` y subida a
  `origin` el 2026-12-22): cuota anual con pago único en Stripe (Checkout, webhook, Mis pagos,
  Cuotas y pagos e incidencias en el panel). Ciclo SDD completo:
  - Preparación: rama creada desde `main` limpio (`2954815`). Línea base: pytest 913, vitest 606,
    ruff (158 archivos), typecheck y build (fragmento principal 303,72 kB). La primera pasada de
    pytest dio 2 errores porque un `docker compose run` sin `compose.dev.yaml` recreó la base a
    mitad de la ejecución; repetida con la base restaurada, 913 correctas. Referencias previas,
    antes de tocar nada:
    - `capturas/antes-015`: 44 capturas, sin desbordamiento;
    - `capturas/logo-antes-015.json`: 90 vistas de la cabecera y el pie;
    - `capturas/panel-antes-015.json`: acceso a 7 anchos y barra lateral en 8 ventanas;
    - axe del panel: 0 incumplimientos en 90 vistas (29 rutas);
    - `capturas/antes-015-area`: inicio del área con sesión, Resumen, Planes y editor del plan a
      360, 768, 1024 y 1440 px (las pantallas existentes que cambian).

    Las verificaciones del panel usaron una cuenta temporal `verificacion015`, retirada en el
    cierre (T104).
  - `specify` ✅: `spec.md` con US1–US9, FR-001–FR-061 y SC-001–SC-012. MVP: US1–US4 (pagar,
    conceder una sola vez, «Verificando el pago» y renovar sin perder días).
  - `clarify` ✅: tres decisiones del propietario, preguntadas antes de especificar y registradas
    como P25–P27 en `DISCREPANCIAS.md`:
    - P25: solo tarjeta, sin métodos de pago diferidos;
    - P26: un pago sin terminar se puede continuar o anular (se cierra antes en Stripe);
    - P27: antes de pagar, los hechos que el sistema garantiza y la referencia a las condiciones
      del área, sin textos de reembolso inventados.

    Cerradas con la recomendación de la ficha: avisos de Stripe procesados en línea y respondidos
    tras el commit, caducidad de Stripe con revisión de pendientes antiguos y un minuto de espera
    en «Verificando el pago». El propietario configurará una cuenta de Stripe en modo de pruebas
    para la validación obligatoria (la clave y los precios, en un archivo local fuera de Git).
  - `plan` ✅: `plan.md` (Constitution Check I–VII sin violaciones), `research.md` (R1–R25),
    `data-model.md`, contratos `area-pagos.openapi.yaml` (corredor y webhook),
    `admin-pagos.openapi.yaml` y `rutas-web.md`, y `quickstart.md` (sin Stripe y con Stripe en
    modo de pruebas). Decisiones principales:
    - SDK `stripe` 17.2 con la API `2026-12-16.endive` fijada, 10 s por llamada y 2 reintentos;
    - interfaz `Pasarela` en `app/pagos/`; el doble vive en `backend/tests/` y no entra en la
      imagen de producción (FR-052);
    - migración `0013_pagos`: `pagos` (importe esperado y cobrado, un solo pago de cuota abierto
      por cuenta), `eventos_stripe`, `incidencias_pago`, `cuentas.stripe_customer_id` y la clave
      ajena de `anualidades.pago_id`;
    - iniciar en dos transacciones con Stripe entre ellas; webhook en línea con firma sobre el
      cuerpo en bruto y 2xx tras el commit; `aplicar_cobro` registra siempre el dinero y concede
      con `conceder_anualidad` o abre una incidencia;
    - consulta a Stripe desde el resultado como mucho cada 5 s por pago; anular cierra antes en
      Stripe (P26); `revisar-pagos` para los pendientes antiguos;
    - precio único editable y comprobado en Stripe al guardar el plan;
    - `PAGOS_ACTIVOS`, `STRIPE_SECRET_KEY` y `STRIPE_WEBHOOK_SECRET` (como `SecretStr`); para
      la validación, `.env.stripe-pruebas` (ignorado por Git y Docker).

    BASE_COMUN §5–§7 y §9 actualizados en el mismo commit.
  - `checklist` ✅: revisión de autor antes de `tasks`, con dos checklists (ROADMAP del área
    §3.6):
    - `seguridad-privacidad.md`, 41/41: veinte huecos corregidos en la spec (tolerancia de cinco
      minutos y 256 KiB en los avisos, 503 sin el secreto, límite de 10 inicios por hora, 404 de
      lo ajeno también al anular, destino cerrado tras el acceso, metadatos cerrados con el
      código de la modalidad, CSV y auditoría sin datos de más, clave restringida…);
    - `pagos.md`, 38/38: diez huecos corregidos, entre ellos un conflicto en FR-018 (un fallo de
      negocio al conceder se registra con incidencia en vez de repetirse sin fin), el rechazo de
      Stripe al iniciar («No se pudo iniciar»), una incidencia abierta por pago y tipo y los
      cobros situados en el periodo por la fecha de confirmación.

    Una deducción que conviene que el propietario conozca: un pago cobrado y en revisión se
    resuelve fuera del sistema; si procede dar la anualidad, se registra como cortesía (importe 0
    y el número del pago en el motivo) para no contar dos veces el dinero.
  - `tasks` ✅: `tasks.md` con 104 tareas (T001–T004, la preparación, hechas):
    - base T005–T027, con su punto de control;
    - MVP US1–US4 T028–T057, con punto de control en T056;
    - US5–US9 T058–T091;
    - pulido T092–T100;
    - validación con Stripe en modo de pruebas T101–T103, en su propia fase y bloqueada hasta
      que el propietario la prepare;
    - cierre T104.

    Cada historia lleva pytest, vitest y su parte de `verificar-area-pagos.mjs`. Sin Stripe real,
    el script recrea la API con credenciales ficticias y firma él mismo los avisos que envía al
    webhook a través de Caddy (R23). Ajustes de coherencia en el mismo commit:
    - el estado `pendiente` solo cambia `membresia.estado()`, no `estados_sql` (R9 y
      data-model);
    - `test_pagos_pasarela.py` entra en el plan y en R23.
  - `analyze` ✅ (cobertura 100 % de FR-001–FR-061 y SC-001–SC-012; todas las columnas con
    restricciones citadas), con lo hallado corregido antes de implementar:
    - crítico (constitución I): faltaba revisar a cuatro anchos el inicio con el pago abierto, los
      bloqueos de Mi membresía, los diálogos «Anularlo» y «Resolver», el bloque «Cuotas», «Ver
      pago» y el editor del plan con el precio; añadido a T036, T050, T071, T078, T090 y T095;
    - alto: el recibo pedido en segundo plano vive en la memoria del proceso; `revisar-pagos`
      completa ahora el que falte (R10, R12, T065, T069);
    - medios y bajos: filtro `cuenta` y «Ver pagos» en la ficha de la cuenta (ficha §7, US7.4),
      los cinco estados en el resultado y el panel, `/pagos/{id:int}`, la consulta a Stripe
      justificada en el Check VII, `OperacionRechazada` al anular y al comprobar el precio, y el
      cobro expandido sin datos de tarjeta.
  - `implement` ✅, con la validación con Stripe en modo de pruebas (T101–T103) hecha, por fases:
    - base ✅ (T005–T027): SDK `stripe` 17.2.0 (API `2026-12-16.endive`); `PAGOS_ACTIVOS` y las
      dos credenciales como `SecretStr`, solo en `api`, con el validador de producción;
      migración `0013_pagos` con sus restricciones; `app/pagos/` (interfaz, implementación de
      Stripe con los errores traducidos y resumidos sin secretos, y `obtener_pasarela`, que sin
      configuración devuelve `None`); el doble en `backend/tests/`; esqueleto del servicio,
      esquemas por audiencia, routers vacíos y etiquetas; `deploy.sh` comprueba las credenciales
      por su prefijo sin mostrarlas; Caddy y el área con las rutas de dos segmentos y el destino
      cerrado del resultado; «Cuotas y pagos» e «Incidencias» en la barra lateral del panel.
      Una prueba de la 014 (`test_anualidades_validas_y_pago_unico`) inserta ahora un pago real,
      porque `anualidades.pago_id` ya es clave ajena. Comprobado: pytest 998, ruff, vitest 650,
      typecheck, build (`index` +1,26 kB solo por las dos opciones del panel) y rutas 78/80 con
      el área encendida y apagada (los 2 fallos conocidos de `proxima-edicion`).
    - US1 ✅ (T028–T037), elegir la modalidad e iniciar el pago:
      - Mi membresía (`/area-penasagra/membresia`): los cinco estados del área; los bloqueos
        (sin verificar con el reenvío, cuenta no activa, suspendida y cuota ya pagada por
        delante, con su fecha); las modalidades en un grupo de radio; el resumen de FR-002 con
        sus seis datos, sin textos de reembolso (P27); «Continuar al pago» sin dobles envíos y
        el error con «Reintentar»;
      - `planes.contratable(plan, ajustes)` sustituye a `PAGO_EN_LINEA`, con el motivo de
        R14; la 014 pasa a decir «El alta en línea está temporalmente indisponible.»;
      - estado `pendiente` solo en `membresia.estado()` (una cuenta sin socio con un pago de
        cuota abierto); `estados_sql` no cambia;
      - `POST /api/area/yo/checkout`: comprobaciones en el orden de data-model, pago local con
        commit, cliente y sesión de Stripe fuera de toda transacción, y la sesión guardada solo
        si el pago sigue pendiente. El pago sin sesión se reutiliza con la misma clave, se
        sustituye si cambia el plan o se da por fallido a las 23 h; si Stripe rechaza, queda
        `fallido`; límite de 10 inicios por hora;
      - un campo de más en `/api/area/` se nombra en el 400 (FR-003);
      - el inicio enlaza a Mi membresía desde «Hazte socio» y «Renovar» y muestra «Pendiente de
        pago».

      Comprobado:
      - pytest **1041** (+43: 40 casos del inicio del pago y 3 del estado `pendiente`), ruff;
      - vitest **700** (+50), typecheck y build (`index` sin cambios, `Area` 63,03 kB);
      - `verificar-area-pagos.mjs` de US1 correcto (detalle en «Pruebas ejecutadas»);
      - `verificar-area-membresia.mjs` de la 014 como regresión, 51/51.
    - US2 ✅ (T038–T044), conceder la anualidad una sola vez al confirmarse el cobro:
      - `POST /api/stripe/webhook`: sin sesión, Origin ni CSRF; cuerpo de 256 KiB como máximo
        (413); 503 sin configuración, para que Stripe repita; firma sobre el cuerpo en bruto con
        5 minutos de tolerancia (400 «Firma no válida.», sin registrar nada);
      - el aviso se registra una vez (`INSERT … ON CONFLICT` y `FOR UPDATE`): los repetidos
        esperan al primero y no hacen nada; los tipos no usados quedan `ignorado`; uno del otro
        entorno, `ignorado` con la incidencia `entorno`. Solo responde 2xx tras el commit; ante
        un fallo deshace todo, deja el aviso en `error` (sin secretos) y responde 500;
      - `aplicar_cobro`: registra siempre el dinero; concede con `conceder_anualidad` (origen
        `stripe`, dentro de un `SAVEPOINT`) solo si todo coincide y la cuenta está activa, y si
        no abre su incidencia; un cobro de un pago anulado se aplica con `pago_cerrado`;
      - correos «Ya eres socio de la Asociación Peñasagra» y «Hemos renovado tu cuota», con el
        número, la modalidad, la vigencia, el importe y los enlaces al carnet y a Mis pagos.

      Comprobado: pytest **1073** (+32: 24 casos del webhook y 8 de las plantillas), ruff; en el
      navegador, 15/15 con avisos firmados por el script a través de Caddy.
    - US3 ✅ (T045–T051), volver de Stripe y ver «Verificando el pago»:
      - `GET /api/area/yo/pagos/{id}`: el estado que ha confirmado el servidor, con el número de
        socio y la vigencia si se concedió; un pago ajeno o inexistente da el mismo 404 y un
        identificador no válido, 400;
      - con el pago abierto, el servidor pregunta a Stripe como mucho una vez cada 5 s por pago
        (`UPDATE … RETURNING` sobre `consultado_en`, también con varias pestañas) y aplica el
        cobro o la caducidad con las mismas reglas del aviso; si Stripe no responde, devuelve
        el estado guardado;
      - el recibo (solo `https://`) se pide después de responder, desde la consulta y desde el
        aviso; si falla, lo completa la siguiente consulta;
      - `ResultadoPago.tsx`: «Verificando el pago» en una región `aria-live="polite"` con
        consultas espaciadas (unos 62 s), que se pausan con la pestaña oculta y se reanudan al
        volver; «Pago confirmado», «Pago recibido y en revisión» (nunca como alta), «Pago no
        completado» (`cancelado=1` o cerrado), «Sigue pendiente de confirmar» y «No encontramos
        ese pago»; sin sesión, entrar y volver al mismo resultado;
      - `GET /yo` lleva `membresia.pago_abierto_id`, y el inicio ofrece «Consultar el estado»
        también al renovar (activa o caducada), junto al carnet o a «Renovar» (FR-030).

      Comprobado:
      - pytest **1097** (+24: los casos de la consulta y del pago abierto en el inicio), ruff;
      - vitest **740** (+40: 14 del resultado y del inicio, 26 textos en la ortografía),
        typecheck y build (`index` 304,97 kB, `Area` 71,51 kB);
      - `verificar-area-pagos.mjs`, 24/24 (detalle en «Pruebas ejecutadas»);
      - regresión: `verificar-area-membresia.mjs` 51/51 y `verificar-area-cuentas.mjs` 57/57
        (su barra lateral esperada se actualiza con «Cuotas y pagos» e «Incidencias», R18).
    - US4 ✅ (T052–T057), renovar sin perder días: el código de US2 ya cumplía R8 (las fechas
      se calculan al confirmarse, sin el inicio mostrado, y el correo depende de si la cuenta
      ya era socia). Se prueba: la vigente encadena con 0 s de diferencia y el mismo número;
      tras caducar, o con la vigente revocada antes de confirmar, empieza en la confirmación;
      un alta que llega tras un alta manual es una renovación; quien ya fue socio paga una
      renovación aunque no tenga ninguna vigente.
    - **Punto de control del MVP (US1–US4) ✅** (T056): pytest **1102**, ruff, vitest **741**,
      typecheck y build; `verificar-area-pagos.mjs` 26/26, `verificar-area-membresia.mjs`
      51/51, `verificar-area-cuentas.mjs` 57/57 y `verificar-rutas.mjs` 82/84 con el área
      encendida y apagada (los 2 fallos conocidos de `/noticias`); al apagarla, las rutas
      nuevas de la API y el webhook dan 404.
    - US5 ✅ (T058–T063), Mis pagos: `GET /api/area/yo/pagos` pagina en la base (20 por
      defecto, hasta 100) los pagos propios, del más reciente al más antiguo, con el estado en
      palabras de data-model (los 13 casos probados) y sin datos de Stripe ni de tarjeta; la
      pantalla tiene los cinco estados, el estado vacío y «Más recientes»/«Más antiguos» con el
      foco en el título de la lista; «Ver recibo» se abre en otra pestaña con
      `noopener noreferrer` (también en el resultado) y nunca se llama «factura». Se llega desde
      el resumen del inicio y desde Mi membresía; quien ya no es socio conserva su historial.
    - US6 ✅ (T064–T072), pago sin terminar (P26): «Continuar el pago» vuelve a la misma
      página de Stripe (solo `https`, sin crear otro pago) y «Anularlo», con el diálogo del
      área, cierra antes la sesión en Stripe y solo entonces marca el pago como anulado. Si
      Stripe ya lo había cobrado, se confirma en lugar de anularse; si ya lo había cerrado,
      queda caducado; si no responde, 503 «No se ha podido anular el pago» y el pago sigue
      abierto. Las acciones están en Mi membresía, en el inicio y en «Pago no completado», y el
      resultado se anuncia con el foco. La baja de la cuenta anula el pago abierto después de su
      commit: si Stripe falla, la baja se completa igual y un cobro posterior abre
      `cuenta_no_activa`. La orden `revisar-pagos [--horas 24]` confirma, caduca o da por
      fallidos los pagos abiertos antiguos (una transacción por pago), completa los recibos que
      falten de los últimos 30 días y guarda el resultado en `procesos`, sin datos personales.
    - US7 ✅ (T073–T079), cuotas y pagos en el panel: «Cuotas y pagos» lista todos los pagos,
      del más reciente al más antiguo y paginados en la API, con la persona y su número, la
      modalidad, el concepto, la renovación, el importe esperado (y el cobrado si difiere), las
      fechas, el estado en palabras, lo reembolsado y una alerta si hay una incidencia abierta.
      Los filtros (texto, estado con los derivados, concepto, modalidad, incidencia, fechas de
      creación y de cobro, y la cuenta desde «Ver pagos») viven en la dirección y se calculan en
      la base. La ficha del pago es de solo lectura: referencias de Stripe con «Copiar», la
      anualidad enlazada al socio, los avisos y las incidencias. El CSV lleva el importe esperado
      y el cobrado, neutraliza fórmulas y se audita sin el texto buscado. «Incidencias» muestra
      primero las abiertas y «Resolver» pide una nota (3–500); resolverla no cambia el pago. El
      resumen añade «Cuotas del periodo» (cobradas e importe bruto, reembolsado y neto,
      registradas por administración, sin terminar e incidencias abiertas), cada número enlazado
      a su listado, y el estado de los pagos en línea. No hay ninguna acción que cree, cobre o
      cambie un pago.
    - US8 ✅ (T080–T084), discrepancias e incidencias sin activar nada: un cobro cuyo importe,
      moneda, modalidad, concepto, titular u operación no coinciden, que no corresponde a ningún
      pago, que llega del otro entorno, para una cuenta suspendida o dada de baja, que repite un
      cobro ya aplicado o cuya anualidad no se puede conceder registra el dinero (salvo el del
      otro entorno, que se ignora) y abre su incidencia con lo esperado, lo recibido y la
      operación, una sola por pago y tipo aunque el aviso se repita. Un cobro de un pago anulado,
      caducado o no iniciado se concede si todo lo demás coincide y abre `pago_cerrado`; la
      suspensión de la membresía no impide conceder. La persona ve «Pago recibido y en revisión»
      y, resuelta la incidencia, «Pago revisado por la asociación», nunca que es socia por ese
      pago, y puede empezar otro. El campo `en_revision` sigue ahora la definición de data-model
      (falso una vez revisado) y va también en la lista del panel; «Incidencias» y la ficha del
      pago muestran lo esperado y lo recibido, sin el cliente de Stripe.
    - US9 ✅ (T085–T091), pagos sin configurar y precio único comprobado: el panel lee
      `GET /api/admin/area/pagos/configuracion` y dice «Pagos en línea: Desactivados», «Sin
      configurar», «Activos · modo de pruebas» o «Activos · modo real», en el resumen y en el
      editor del plan, sin la clave ni el secreto. La referencia de precio único se edita: al
      guardar, el servidor la comprueba en Stripe antes de la transacción (existe, activa, de pago
      único, en euros, del mismo modo, con importe fijo e igual al del plan) y responde 409 con el
      motivo, o 503 si Stripe no responde; sin la clave, «Sin la clave de Stripe no se puede
      comprobar el precio.». Quitar el precio o editar otros campos no consulta a Stripe; cambiar
      el importe de un plan con precio lo vuelve a comprobar. Un pago abierto se cobra con el
      importe y el precio con que se inició. Con los pagos desactivados el alta se ve
      indisponible sin crear nada, el alta manual funciona y el aviso de un pago ya abierto se
      aplica. El precio recurrente y la renovación automática siguen desactivados hasta la 016.
    - Pulido ✅ (T092–T100):
      - privacidad (T092): `test_pagos_privacidad.py` recorre el pago con la pasarela real y un
        HTTP falso que responde como Stripe. **Hallazgo corregido**: a nivel INFO/DEBUG el SDK
        registraba las respuestas enteras (titular, tarjeta enmascarada y el mensaje con la
        clave); su registrador queda fijo en WARNING (R21);
      - documentación (T093): `docs/desarrollo.md` (Stripe en local y en modo de pruebas),
        `docs/operacion.md` §17 (variables, clave restringida, webhook, precios y
        `revisar-pagos`), `docs/arquitectura.md` y el mapa de pantallas;
      - navegador (T094–T096): pagos 53/53, membresía 51/51, cuentas 57/57; regresión con axe 0
        en 25 rutas y 96 vistas del panel, barra lateral y logotipo sin cambios (0 px),
        `despues-015` 44/44 idéntica a `antes-015` y, en el área, solo los bloques previstos.
        Con `AREA_ACTIVA=no`, todo lo de pagos en 404 (también el webhook) y la web y el panel
        como antes de la 013 (44/44);
      - secretos (T097): ninguna clave en el registro de los 5 contenedores `api` de la pasada
        (los errores de Stripe salen con `[oculto]`), ni en Git ni en la imagen, que no lleva
        `tests/`;
      - pruebas finales (T098): pytest 1277 sin avisos, ruff, vitest 831, typecheck y build
        (`index` 304,99 kB). Las pruebas concurrentes preparan antes sus rutas, para evitar un
        aviso de Pydantic que salía una de cada seis vueltas (R23).
    - `converge` ✅ (T099): seis hallazgos reales, añadidos como T105–T110 y resueltos con
      pruebas:
      - T105: los bloqueos del pago no releían la fila (`expire_on_commit=False`). La consulta o
        la anulación podían reaplicar un cobro que el aviso ya había aplicado (500), y una
        segunda pestaña, guardar su sesión en un pago sustituido. Las tres pruebas nuevas fallan
        sin el ajuste;
      - T106: las incidencias del panel salen sin el cliente de Stripe;
      - T107: el pago sin terminar se ve, y se puede continuar o anular, con los pagos
        desactivados o con la membresía suspendida;
      - T108: sin ninguna modalidad con precio, Mi membresía dice que el alta está indisponible;
      - T109: la página de resultado dice alta o renovación según lo que pasó al confirmarse, como
        el correo;
      - T110: la ayuda de la nota de una incidencia dice lo que se guarda.
    - Validación con Stripe en modo de pruebas ✅ (T101–T103, 2026-12-22):
      - **Preparación**: el *sandbox* de la asociación, con Stripe CLI 1.57.0 y una clave
        restringida de pruebas. Los precios llevan los importes de prueba que dio el propietario
        (Base 10,00 € y Colaborador 12,00 €). `.env.stripe-pruebas` tiene permisos 600 y está
        fuera de Git; nada pasó por el chat. Una primera clave `rk_live_` se detectó por su
        prefijo y el propietario la cambió.
      - **Resultado**: `verificar-area-pagos.mjs --stripe` 21/21 con la tarjeta 4242. Pasan los
        precios desde el panel, el alta, el aviso repetido, la renovación anticipada, el
        abandono y la anulación, la caducidad, el aviso perdido con `revisar-pagos`, la
        privacidad en Stripe y las versiones.
      - **Hallazgo corregido**: con la API fijada, Stripe ya no admite `payment_method_types`;
        ahora se usa `allowed_payment_method_types`. Las pruebas con el doble no podían verlo.
      - **Lo aprendido**:
        - los avisos llegan con la versión del endpoint;
        - Stripe guarda en su cliente el correo que la persona escribe en su página;
        - la página ofrece Apple Pay, Google Pay y Link.

        Está anotado en research R1 y R24 y en `docs/operacion.md` §17.
      - Todo quedó como estaba. En Stripe solo quedan los datos del *sandbox*.
  - **Cierre ✅** (T104):
    - cuenta temporal `verificacion015` retirada de la base local, con sus 155 sesiones en
      cascada (1 archivo de prueba queda con `subido_por` vacío), y su contraseña borrada del
      *scratchpad*;
    - la base queda sin cuentas del área, socios ni pagos, como antes de la feature;
    - 015 ✅ en los dos roadmaps y merge `--no-ff` a `main`. `main` y la rama se subieron a
      `origin` el mismo día, a petición del propietario.
- **014-membresia-carnet ✅** (rama `014-membresia-carnet`, fusionada en `main` con `--no-ff` el
  2026-12-21, y subida a `origin` el mismo día): planes, anualidades, carnet y verificador. Ciclo
  SDD completo:
  - Preparación: rama creada desde `main` limpio (`ba04b49`). Línea base: pytest 614, vitest 366,
    ruff, typecheck y build (fragmento principal 302,27 kB). Referencias previas, antes de tocar
    nada:
    - `capturas/antes-014`: 44 capturas, sin desbordamiento;
    - `capturas/logo-antes-014.json`: 90 vistas de la cabecera y el pie, con el área encendida;
    - `capturas/panel-antes-014.json`: acceso a 7 anchos y barra lateral en 8 ventanas;
    - axe del panel: 0 incumplimientos en 81 vistas;
    - `capturas/antes-014-area`: inicio del área con sesión y Resumen del panel a 360, 768, 1024
      y 1440 px (las dos pantallas existentes que cambian).

    Las verificaciones del panel usaron una cuenta temporal `verificacion014`, retirada en el
    cierre (T098).
  - `specify` ✅: `spec.md` con US1–US10 (US10, «Crear cuenta e invitar», por P22), FR-001–FR-055
    y SC-001–SC-012. MVP: US1–US4 (alta manual, carnet, verificador y vencimiento exacto).
  - `clarify` ✅: tres decisiones del propietario, registradas como P22–P24 en `DISCREPANCIAS.md`:
    - P22: el panel puede crear la cuenta de un vecino e invitarlo a activarla;
    - P23: el alta manual no admite un inicio anterior; la fecha del cobro se anota;
    - P24: el comercio ve el nombre y la inicial del primer apellido («Ana V.»).

    Cerradas con la recomendación de la ficha: código del carnet derivado de una clave del
    servidor, QR generado en el servidor y número con cuatro cifras (P16).
  - `plan` ✅: `plan.md`, `research.md` (R1–R24), `data-model.md`, contratos
    (`area-membresia.openapi.yaml`, `admin-socios.openapi.yaml` y `rutas-web.md`) y
    `quickstart.md`. Claves del diseño:
    - migración `0012_membresia`: cinco tablas, exclusión de solapes con `btree_gist`, contador
      sin huecos, propósito `invitacion` y condiciones nulas solo para la cuenta invitada;
    - `conceder_anualidad`, el único punto que crea anualidades, con la cuenta bloqueada;
    - estado de la membresía calculado en cada petición, en Python y en SQL;
    - token del carnet derivado con HMAC de `CARNET_SECRETO` (≥ 32 caracteres en producción) y
      QR generado con `segno` como trazado SVG (dependencia nueva);
    - verificador siempre 200, con respuesta idéntica en los casos no activos, límite
      `area:verificar-carnet` y el token fuera del registro de uvicorn.

    BASE_COMUN actualizada en el mismo commit (§2, §3, §4.1, §5, §6 y §9).
  - `checklist` ✅: `checklists/seguridad-privacidad.md`, 36 preguntas revisadas por el autor.
    Nueve huecos corregidos en la spec antes de marcar:
    - SC-004: el tiempo del verificador (menos de 100 ms en 20 comprobaciones de cada caso);
    - FR-028: qué cuenta en el límite y que el bloqueo frena también un código vigente;
    - FR-051: la clave del carnet con 32 caracteres o más; «Assumptions»: cambiarla invalida los
      QR al instante;
    - FR-035 y FR-036: motivos de 3 a 500 caracteres;
    - FR-033: columnas mínimas del CSV y auditoría sin el texto buscado;
    - FR-042–FR-044: la invitación, indistinguible en el acceso (también en el tiempo) y
      protegida en la URL.
  - `tasks` ✅: `tasks.md` con 98 tareas (T001–T004, la preparación, ya hechas):
    - base bloqueante T005–T027;
    - MVP US1–US4 en T028–T054, con punto de control al final;
    - US5, US6, US7, US10, US8 y US9 en T055–T091;
    - pulido T092–T098: documentación, verificación en navegador, regresión, capturas
      «después», área apagada, `converge` y cierre.
  - `analyze` ✅: 17 hallazgos, todos corregidos antes de implementar:
    - crítico (constitución I): Planes, los diálogos de la ficha del socio y el Resumen se
      revisan también a 360, 768, 1024 y 1440 px con axe 0 (T067, T073, T086 y T091);
    - altos: campos del modelo sin citar (T007), la cuenta invitada con `invitada_*` rellenas
      (T075) y el tiempo del acceso de una invitada cuantificado (FR-044: menos de 100 ms en
      20 intentos, como en la 013);
    - medios y bajos: los cinco estados en las vistas nuevas, las vistas de demostración sin
      API, los 2 s del verificador (SC-002) y el minuto del alta (SC-008), el origen del alta en
      el listado (FR-031), `no-referrer` en la invitación y casos límite del alta.

    Cobertura: 65 de 67 requisitos con tareas antes de corregir; ahora, todos.
  - `implement` ✅ · **base (T005–T027) ✅**:
    - backend:
      - `segno` 1.6.6 fijado;
      - `CARNET_SECRETO` en `Settings`: obligatorio con 32 caracteres o más en producción con el
        área encendida; fuera de producción, una clave de desarrollo;
      - migración `0012_membresia` y modelos (`PlanSocio`, `Socio`, `Anualidad`, `Carnet`,
        `Contador`; propósito `invitacion` y `cuentas.invitada_*`);
      - servicios `membresia` (fechas y estado en Python y en SQL), `carnets` (token HMAC, QR
        como trazado SVG, titular «Ana V.» y verificación con una consulta y siempre un HMAC) y
        `planes` (nunca contratables en la 014);
      - filtro `OcultarTokens` instalado desde `create_app`;
      - esquemas por audiencia, `requiere_socio` y cuatro routers vacíos;
      - ayudantes `conceder`, `socio_vigente` y `token_carnet` en `conftest.py`.
    - infraestructura:
      - `CARNET_SECRETO` en `compose.yaml`, `compose.produccion.yaml` y `.env.example`;
      - `deploy.sh` lo exige con el área encendida (shellcheck sin avisos; probado con bash 3.2);
      - Caddyfile con un bloque `handle` propio para `/verificar*`, excluyente con el general.
        Así no hacen falta `orig_uri` ni excluirlo de `@plantilla`: solo
        `/verificar/<43 caracteres>` con el área encendida sirve el HTML.
    - frontend:
      - `/verificar` en `RUTAS_NOINDEX` y `robots.txt`;
      - `area/lib/formato.ts`;
      - tipos de membresía, plan, carnet y verificación;
      - «Socios» y «Planes» en la barra lateral, con vistas provisionales;
      - `tests/area-membresia.test.tsx`.
    - Pruebas del punto de control (T026):
      - pytest **669 passed** (614 + 55); ruff sin avisos (152 archivos);
      - vitest **395 passed** (366 + 29); typecheck y build sin errores;
      - fragmento principal 303,19 kB (+0,92 kB: las dos secciones nuevas de la barra lateral y
        sus iconos, porque `Admin.tsx` va en el fragmento principal); `Area` sin cambios
        (44,51 kB);
      - `dist/verificar/index.html` con `noindex, nofollow`;
      - con `curl`, `/verificar/<43>` da 200 con `no-referrer`, `noindex`, `no-store` y la CSP;
      - `/verificar`, `/verificar/`, `/verificar/abc`, `/verificar/index.html`, `…/<43>/x`, 44
        caracteres y caracteres no válidos dan 404, todos con `no-referrer`;
      - `/area-penasagra/invitacion` da 200 con `no-referrer`;
      - con `AREA_ACTIVA=no`, todo el área, `/verificar` y las rutas de API nuevas dan 404 y la
        web pública sigue con 200;
      - el registro real de uvicorn escribe `GET /api/area/verificar/… HTTP/1.1`, sin el token.
  - **US1 ✅ · alta manual o de cortesía (T028–T036)**:
    - `conceder_anualidad`, el único punto que crea anualidades:
      - bloquea la cuenta y exige que esté activa (409 «La cuenta está suspendida.» o «… dada
        de baja.»);
      - la primera vez crea el socio con el número del contador y su carnet;
      - encadena la renovación al final de la última no revocada;
      - con `inicio_previsto` distinto del calculado, 409 sin crear nada (un doble envío crea
        una sola);
      - traduce el `23P01` de la exclusión a 409;
      - audita `socio.creado` y `anualidad.registrada`.
    - API: `POST /api/admin/area/cuentas/{id}/anualidades` (201 con la ficha del socio) y
      `GET /api/admin/area/socios/{id}`; la ficha de la cuenta gana el bloque `membresia` con
      `inicio_siguiente`; etiquetas «modalidad», «origen», «medio de pago», «importe», «fecha de
      cobro» y «fecha de inicio».
    - Panel: bloque «Membresía» en la ficha de la cuenta, diálogo «Registrar anualidad» (modalidad,
      origen, medio, importe en euros, motivo, fecha de cobro y «Empezará ahora / el …») que ante
      un 409 recarga la ficha y pide confirmar de nuevo, y ficha inicial del socio con las
      anualidades y su origen en palabras («Registrada por administración · Efectivo»,
      «Cortesía»; nunca «Pago en línea»).
    - Pruebas:
      - pytest completo **710 passed** (+41) y ruff sin avisos (154 archivos);
      - `test_admin_socios.py` (alta, 18 casos de 400 con el campo, 409, aislamiento y área
        apagada) y `test_membresia_concurrencia.py` (20 rondas de dos altas simultáneas de la
        misma cuenta: un socio y dos anualidades encadenadas; 8 cuentas a la vez: números 1–8 sin
        huecos; transacción deshecha sin consumir número; `INSERT` solapado → `23P01`);
      - vitest **409 passed** (+14: formulario, validación, cuerpo, bloque de la cuenta y ficha
        del socio); typecheck y build sin cambios en el fragmento principal (303,19 kB);
      - `verificar-area-membresia.mjs` (nuevo): validación y foco, alta 0001 «Empezará ahora»,
        segunda alta con 409 provocado por otra pestaña, recarga y nueva confirmación, ficha del
        socio y axe 0 sin desbordamiento en 4 vistas a 360, 768, 1024 y 1440 px; el alta desde
        la ficha hasta la confirmación tarda 1,0 s con el recorrido automático (SC-008 < 60 s);
        deja los datos y el contador como estaban.
  - **US2 ✅ · el carnet en el inicio del área (T037–T043)**:
    - API:
      - `GET /api/area/yo` rellena `membresia` (estado, número, modalidad, renovación,
        `vigente_hasta` y `caducada_en`), calculada en la petición;
      - `GET /api/area/planes` da las modalidades visibles sin referencias de precio, con
        `contratable: false` y su motivo;
      - `GET /api/area/yo/carnet` (`requiere_socio`) bloquea el socio, vuelve a calcular el
        estado, emite el carnet si falta y lo regenera si la huella no es de la clave actual
        (`carnet.regenerado` con actor `sistema` y `causa: secreto`). El token solo viaja dentro
        del QR.
    - Área:
      - `Carnet.tsx` sigue la lámina 02: logotipo, «N.º de socio 0042», nombre, modalidad,
        «Activa», «Válida hasta» con fecha y hora peninsulares, QR en un `<svg>` propio,
        «Corremos por Adriana» y montañas decorativas. «Ampliar QR» abre el `Dialogo` de la 013;
      - el inicio cambia «Hazte socio» por `BloqueMembresia`, con cuatro estados:
        - activa: el carnet y «Aún no hay ventajas publicadas»;
        - sin membresía: «Hazte socio» con las modalidades («Importe pendiente de aprobación»);
        - caducada: «Renovar» con «Caducó el …»;
        - suspendida: un aviso.
      - las tres pantallas sin carnet explican que la cuota se registra a mano y enlazan a
        `/contacto`; cada petición tiene sus cinco variantes (FR-052).
    - Pruebas:
      - pytest completo **731 passed** (+21: `test_carnet.py`) y ruff sin avisos (155 archivos);
      - vitest **443 passed**, typecheck y build;
      - el fragmento principal pasa de 303,19 a 303,21 kB: solo cambian los nombres de los
        fragmentos compartidos y se exporta `LogoImg` al área, sin código nuevo dentro (comparado
        con un build de US1);
      - `verificar-area-membresia.mjs` amplía el recorrido con:
        - el carnet legible entero (ningún elemento sale de la tarjeta) a 360, 768, 1024 y
          1440 px;
        - «Ampliar QR» con el teclado: QR de 260 px a 360, foco atrapado, Esc y foco devuelto;
        - el mismo QR en dos sesiones;
        - «Hazte socio», «Renovar» (caducada por SQL) y suspensión (por SQL), los tres con axe
          0 y sin desbordamiento a los 4 anchos;
      - `verificar-area-cuentas.mjs` adaptado: «Hazte socio» con sus dos modalidades y la barra
        lateral con Socios y Planes; da 57 OK;
      - capturas en `capturas/despues-014-area`, comparadas al píxel con `antes-014-area`:
        - en el inicio del área solo cambia el bloque de membresía;
        - en el Resumen del panel, la barra lateral (Socios y Planes) y las horas del servicio
          de envío.
  - **US3 ✅ · verificador público (T044–T050)**:
    - API `GET /api/area/verificar/{token}`:
      - el límite (30 no activos cada 15 minutos por IP) se comprueba antes de consultar: durante
        el bloqueo, también un carnet vigente da 429, con «Demasiadas comprobaciones. Prueba de
        nuevo en N minutos.»;
      - un código mal formado da 404 y cuenta en el límite;
      - activo da `{resultado, titular, valido_hasta}`; cualquier otro caso, `{resultado:
        "no_activo"}`, que también cuenta;
      - `noindex` y `no-referrer` en 200, 404 (también con el área apagada) y 429.
    - Página `/verificar/<token>` (`Verificador.tsx`, lámina 04):
      - fragmento propio de 4,05 kB, sin la cabecera ni el pie y sin pedir `/api/content`;
      - la petición sale sin cookies, sin `Referer` y sin caché;
      - estados: carga, «Socio activo — Asociación Peñasagra» con titular y «Válida hasta»,
        «Membresía no activa», «No se ha podido verificar» con «Reintentar» y el límite;
      - el resultado va en `role="status"`, con el enlace «trailpeñasagra.com» a `/`.
    - Pruebas:
      - pytest completo **752 passed** (+21, `test_verificador.py`):
        - titular P24;
        - siete casos no activos con cuerpo y cabeceras idénticos;
        - SC-004: 20 comprobaciones de cada caso, con una diferencia de medias inferior a 100 ms;
        - límite, códigos mal formados, cookies cualesquiera y área apagada;
        - `/api/content` sin nada del área;
      - ruff sin avisos (156 archivos);
      - vitest **468 passed** (marcado de los cinco estados, petición y ortografía de
        `TEXTOS_VERIFICADOR`);
      - el fragmento principal pasa de 303,21 a 303,67 kB solo por el cargador dinámico (la
        llamada diferida, sus dependencias y el texto de espera);
      - `verificar-area-membresia.mjs` amplía el recorrido con:
        - «Socio activo», «Lucía P.» y la vigencia a los 4 anchos, con axe 0, en 819 ms como
          máximo (SC-002 < 2 s);
        - peticiones solo al mismo origen y ninguna a `/api/content`;
        - cabeceras de la página y de la API;
        - un código alterado da «Membresía no activa» sin datos, y `/verificar/abc` da 404;
        - con la API interceptada con un 500, «No se ha podido verificar»; «Reintentar» lo
          resuelve;
        - T049: `docker compose logs api` escribe `/api/area/verificar/…` (6 líneas) y ninguna
          con el token;
      - capturas `verificador-*` en `capturas/despues-014-area`.
  - **US4 ✅ · vencimiento exacto y baja que revoca el carnet (T051–T054)**:
    - `dar_de_baja` revoca el carnet vigente en la misma transacción y audita `carnet.revocado`
      (actor la cuenta, entidad el socio, `{"carnet", "causa": "baja"}`). El número y las
      anualidades se conservan (FR-047).
    - R1 comprobado: el estado se calcula en cada petición; la única caché del backend
      (`revisiones_cabeza`, las migraciones) no toca la membresía.
    - Pruebas (+6):
      - en el servicio, activo 1 ms antes del `fin` y no activo en el `fin` (verificador y
        estado); la renovación anticipada sigue activa al cruzar el primer `fin`;
      - en tiempo real, con el `fin` a 2 s por SQL, `/yo`, `/yo/carnet` y el verificador
        cambian dentro del segundo siguiente (SC-003);
      - suspender la cuenta desde el panel da «no activo» en la comprobación siguiente y
        reactivarla lo devuelve (el carnet no se revoca);
      - la baja por la API revoca el carnet con la misma hora que `baja_en`, audita exactamente
        y deja el token anterior en «no activo»; sin socio, no audita nada del carnet.
    - `verificar-area-membresia.mjs`: con el `fin` a 15 s por SQL, «Socio activo» y el carnet
      «Activa» antes; después, «Membresía no activa» sin datos, «Renovar» con «Caducó el …» y
      el carnet en 403, sin ejecutar nada; la baja por la API revoca el carnet (número y
      anualidad conservados). Las cuentas dadas de baja se limpian por su id.
    - **Punto de control del MVP (US1–US4)**:
      - pytest completo **758 passed**; ruff sin avisos (156 archivos);
      - vitest **468 passed**; typecheck y build (fragmento principal 303,67 kB, sin cambios);
      - `verificar-area-membresia.mjs` **22/22** y `verificar-area-cuentas.mjs` **57/57**, con
        los datos como estaban;
      - con `AREA_ACTIVA=no`: `/verificar/<token>`, `/area-penasagra`,
        `/area-penasagra/invitacion`, `/api/area/planes`, `/api/area/yo/carnet`,
        `/api/area/verificar/<token>` (con `noindex`, `no-referrer` y `no-store`),
        `/api/admin/area/socios/1` y `POST /api/admin/area/cuentas/1/anualidades` dan 404; `/` y
        `/admin`, 200. El área se vuelve a encender después (`AREA_ACTIVA=si`).
  - **US5 ✅ · listado, ficha y exportación de socios (T055–T061)**:
    - API:
      - `GET /api/admin/area/socios`: búsqueda por nombre, apellidos o correo (sin comodines)
        y, si son cifras, también por número; filtros por estado, estado de la cuenta,
        modalidad mostrada, renovación, origen del alta, fechas de alta y de vencimiento (días
        peninsulares) y `caducan_en_dias`; total, página y orden por número en la base;
      - `GET /api/admin/area/socios/exportar`: los mismos filtros sin paginar; CSV UTF-8 con BOM,
        `;` y CRLF, `socios-AAAA-MM-DD.csv`, once columnas sin teléfono ni tallas, estados en
        palabras y fechas dd/mm/aaaa; las celdas que empiezan por `=`, `+`, `-`, `@`, tabulador
        o retorno llevan un apóstrofo; un `socios.exportados` por petición (entidad
        `exportacion`) con los filtros, `busqueda: true` sin el texto y el número de filas;
      - 400 nombrando el campo (etiquetas nuevas en `ETIQUETAS_AREA`).
    - Panel: `Socios.tsx` con búsqueda, nueve filtros con etiqueta, intervalos al revés avisados
      sin pedir nada, la dirección con los filtros aplicados (`replaceState`, enlazable desde el
      resumen), tabla paginada (número con cuatro cifras, estado y origen en palabras, «Cuenta
      dada de baja») y «Exportar CSV» con un diálogo que dice cuántas filas lleva. La ficha del
      socio dice además quién revocó cada anualidad.
    - Pruebas:
      - pytest completo **785 passed** (+27): cada filtro da el mismo total y las mismas filas
        que un recuento hecho con `calcular` en Python; comodines como texto; orden estable entre
        páginas; 13 casos de 400; ficha con la anualidad revocada; CSV seguro y auditoría exacta;
        las rutas nuevas, 401 con la cookie del corredor y 404 con el área apagada;
      - ruff sin avisos; vitest **484 passed** (+16: filtros en la dirección de ida y vuelta,
        valores desconocidos descartados, tabla, diálogo y ortografía);
      - build: fragmento principal 303,68 kB (Socios va en el fragmento del área del panel);
      - `verificar-area-membresia.mjs` **26/26**: búsqueda por número y por correo, filtros con
        el total de la API, la dirección que conserva los filtros al recargar, CSV descargado y
        leído (BOM, cabecera, filas y la celda «=HIPERVINCULO…» con apóstrofo), auditoría única
        sin el texto buscado y lista y ficha con axe 0 a 4 anchos; `verificar-area-cuentas.mjs`
        **57/57**.
  - **US6 ✅ · suspender, reactivar y regenerar el carnet (T062–T068)**:
    - API: `POST /api/admin/area/socios/{id}/suspender` y `/reactivar` con `{motivo, version}`
      (motivo de 3 a 500 caracteres; fila bloqueada; versión distinta → 409 sin tocar nada;
      suspender una suspendida o reactivar una sin suspender → 409), y
      `POST /socios/{id}/carnet/regenerar` con `{motivo}` (`carnets.regenerar`, causa `panel`).
      Una cuenta dada de baja rechaza las tres con 409 «La cuenta está dada de baja.». Cada
      acción se audita (`socio.suspendido`, `socio.reactivado`, `carnet.regenerado`) con su
      motivo, y la respuesta es la ficha completa con la versión nueva.
    - Panel: la ficha del socio ofrece «Suspender membresía» o «Reactivar membresía» y «Regenerar
      carnet» en el lateral, cada una con su diálogo: efecto avisado («El carnet dejará de valer
      al instante…»; reactivar «no crea ninguna anualidad ni equivale a un pago»), motivo
      obligatorio con el error junto al campo y el aviso del resultado con el foco. Ante un 409,
      el diálogo se cierra, la ficha se recarga y se avisa de que otra persona la ha cambiado.
    - Pruebas:
      - pytest completo **813 passed**: la suspensión y la reactivación cambian la siguiente
        comprobación (verificador y `/yo`) sin crear anualidades; los conflictos no cambian nada;
        regenerar invalida el QR anterior y el nuevo vale; cuenta de baja → 409; motivos de 2 y
        501 caracteres, sin `version` o con campos de más → 400; socio inexistente → 404; sin
        CSRF → 403;
      - ruff sin avisos; vitest **508 passed** (+24: botones según el estado, diálogos con el
        motivo obligatorio y el efecto, error asociado al campo, doble envío, conflicto, rutas y
        ortografía); typecheck; build con el fragmento principal en 303,68 kB (sin cambios);
      - `verificar-area-membresia.mjs` **31/31**: suspender (motivo obligatorio, «Membresía no
        activa» en el verificador, aviso en el inicio y carnet en 403, anualidades intactas),
        conflicto con dos pestañas sin sobrescribir, reactivar («Socio activo» sin anualidades
        nuevas), regenerar (QR anterior no activo, nuevo activo y otro QR en el área) y los tres
        diálogos con axe 0 y sin desbordamiento a 360, 768, 1024 y 1440 px;
        `verificar-area-cuentas.mjs` **57/57 (dos pasadas)**.
  - **US7 ✅ · configurar los planes (T069–T074)**:
    - API: `GET /api/admin/area/planes` (Base y Colaborador, en ese orden, visibles u ocultos),
      `GET /planes/{id}` y `PATCH /planes/{id}` con los campos recibidos y `version`: nombre
      (1–60), descripción (0–1000), importe (nulo o de 1 a 100 000 000 céntimos, entero
      estricto), visibilidad y renovación manual. Versión distinta → 409 sin tocar nada;
      `codigo`, `moneda`, `renovacion_automatica` y `stripe_price_*` → 400 nombrando el campo
      (llegan con la 015 y la 016); sin `POST`, `PUT` ni `DELETE` (405). Solo sube la versión y
      audita `plan.actualizado` (con el valor anterior y el nuevo de cada campo) si algo cambia.
      Cambiar el importe no toca las anualidades; ningún plan es contratable en línea.
    - Panel: «Planes» con dos tarjetas (lámina 10 sin «Nuevo plan» ni importes inventados):
      importe o «Importe pendiente de aprobación», visibilidad, renovación manual y por qué no se
      contrata en línea. Editor (lámina 12, patrón `admin-editor`): importe en euros enviado en
      céntimos, errores junto a su campo con el foco en el primero, referencias de precio y
      renovación automática desactivadas con «Llegan con el pago en línea…», y ante el 409 un
      aviso con «Recargar el plan». Estilos nuevos solo en `area.css`.
    - Pruebas:
      - pytest completo **854 passed** (+41 en `test_admin_planes.py`: lectura, edición y
        auditoría de los cambios, guardar sin cambios, 409, 20 casos de 400, 404, 403 sin CSRF,
        405 sin alta ni borrado, anualidades intactas, plan oculto fuera del área, importe sin
        contratar, 401 con la cookie del corredor y 404 con el área apagada); ruff sin avisos;
      - vitest **527 passed** (+19: tarjetas, importe nunca como 0 €, editor con los campos
        desactivados, validación igual que la API, cuerpo en céntimos, errores asociados,
        conflicto y ortografía); typecheck; build con el fragmento principal en 303,70 kB y el
        del área del panel en 62,03 kB;
      - `verificar-area-membresia.mjs` **38/38**: dos tarjetas sin «Nuevo plan», lista y
        editor con axe 0 y sin desbordamiento a 4 anchos, campos del pago en línea
        desactivados, importe no válido avisado con el foco, importe «20» y descripción
        guardados y auditados, «Hazte socio» de una cuenta sin membresía con «20,00 €» y sin
        opción de contratar, conflicto con dos pestañas y «Recargar el plan», y los planes
        restaurados como estaban (también en la limpieza final);
      - `verificar-area-cuentas.mjs` **57/57**. Con pytest en paralelo falló una vez la
        comprobación del foco del registro (la leía antes de que llegara); ahora la espera, y
        sin carga da 57/57 en tres pasadas.
    - Revisión visual de la lista y del editor a 360 y 1440 px: se corrigieron la separación
      de los títulos de las tarjetas, la alineación de las etiquetas y el texto repetido del
      lateral.
  - **US10 ✅ · crear cuenta e invitar, decisión P22 (T075–T081)**:
    - API: `POST /api/admin/area/cuentas/invitar` (nombre, apellidos y correo; 201 con la ficha
      de la cuenta; correo ya usado → 409 con el `cuenta_id` para abrir su ficha), `POST
      /api/admin/area/cuentas/{id}/reenviar-invitacion` y `POST /api/area/invitacion/aceptar`
      (Origin obligatorio, límite de enlaces no válidos antes de consultar, contraseña P20 y
      condiciones obligatorias; cuenta verificada y sesión abierta). La cuenta invitada nace sin
      contraseña utilizable ni condiciones aceptadas, con `invitada_en` e `invitada_por`, y no
      puede entrar (mismo tiempo que una cuenta inexistente, < 100 ms de diferencia, FR-044).
      Registrarse, pedir otra verificación o recuperar la contraseña con su correo reenvía la
      invitación con la misma respuesta uniforme; una invitada suspendida no recibe nada. Se
      puede registrar la anualidad sin esperar y el carnet sale en cuanto acepta. Correo
      `invitacion` con enlace de 7 días, caducidad en hora peninsular y «Pedir un enlace nuevo».
    - Área: `/area-penasagra/invitacion` con el token retirado de la URL, «Mostrar contraseña»,
      condiciones, errores junto a su campo y, si el enlace no sirve, cómo pedir otro.
    - Panel: «Crear cuenta e invitar» en Cuentas (diálogo con la confirmación «Cuenta creada» y
      «Abrir la ficha»; si el correo existe, enlace a su ficha), «Invitación pendiente» en la
      lista y en la ficha, «Reenviar invitación» y «creada desde el panel por …» en el alta.
      Estilos nuevos solo en `area.css` (píldora con contraste 6,5:1).
    - Pruebas:
      - pytest completo **892 passed** (+38 en `test_invitacion.py`; la prueba de la 013 con el
        conjunto exacto de claves del listado incluye el campo aditivo `invitacion_pendiente`);
        ruff sin avisos (158 archivos);
      - vitest **573 passed** (+46: formulario y estados de la invitación, diálogo del panel con
        su validación y el 409, píldora y acciones de la ficha, ortografía); typecheck; build
        con el fragmento principal en 303,70 kB (sin cambios), el del panel del área en
        67,61 kB y el del área en 53,37 kB;
      - `verificar-area-membresia.mjs` **44/44**: invitación desde el panel, correo en Mailpit,
        acceso imposible antes de aceptar, anualidad registrada sin esperar, activación con la
        sesión abierta y el carnet a la vista en 3,2 s (SC-012, < 180 s), enlace ya usado,
        diálogo e invitación con axe 0 y sin desbordamiento a 360, 768, 1024 y 1440 px, y datos
        y Mailpit como estaban; `verificar-area-cuentas.mjs` **57/57**.
    - Revisión visual (Cuentas, diálogo, 409, ficha, reenviar, invitación, errores y enlaces que
      no sirven, a 360 y 1440 px): sin recortes; se subrayó el enlace del error del diálogo.
  - **US8 ✅ · resumen del área con los socios (T082–T087)**:
    - API: `GET /api/admin/area/resumen` pasa a `admin_area_socios.py` y añade, sin tocar lo de
      la 013, el bloque `socios`: vigentes (membresía activa y cuenta activa), caducan en 7 y en
      30 días, caducados, suspendidos y las altas del periodo por el origen de la primera
      anualidad (pago en línea, registradas por administración y cortesía). Cada indicador lleva
      su `total` y el `filtro` exacto de `GET /socios` que lo reproduce: los totales salen de una
      sola consulta con las mismas condiciones que el listado. Periodo por defecto, los últimos
      30 días en hora peninsular; `desde` posterior a `hasta` o una fecha no válida → 400
      nombrando el campo.
    - Panel: cinco tarjetas de socios encima de las de cuentas (en una fila desde 1201 px; por
      debajo, «Socios vigentes» ocupa la fila y las demás van de dos en dos) y la tarjeta «Altas
      de socios del periodo» con «Desde», «Hasta» y «Ver el periodo» (aviso junto a su campo con
      el foco; sin pedir nada si el intervalo está al revés). Cada número abre el listado
      filtrado. El subtítulo dice ahora «Socios, cuentas, correo y servicio de envío…». Estilos
      solo en `area.css`.
    - Pruebas:
      - pytest completo **899 passed** (+7 en `test_admin_socios.py`: lo de la 013 se
        conserva, cada indicador igual a un recuento directo en Python y al total del listado con
        su filtro, periodo por defecto y elegido, y 400 con el periodo al revés o una fecha no
        válida); ruff sin avisos;
      - vitest **591 passed** (+18: tarjetas con sus enlaces, el filtro que el listado lee igual,
        altas por origen, formulario del periodo, su validación y ortografía); typecheck; build
        con el fragmento principal en 303,72 kB (+0,02 kB por el subtítulo de la barra lateral) y
        el del panel del área en 72,56 kB;
      - `verificar-area-membresia.mjs` **47/47**: cada tarjeta coincide con la API, las
        altas con un recuento en la base y su enlace abre un listado con el mismo total; el
        periodo al revés se avisa junto a «Hasta» con el foco y sin pedir nada; del 01/01/2020 a
        ayer las altas se recalculan (las de la pasada quedan fuera) y los vigentes no cambian;
        el resumen, también con el aviso, con axe 0, sin desbordamiento ni recortes a 360, 768,
        1024 y 1440 px; `verificar-area-cuentas.mjs` **57/57** (su comprobación del
        resumen busca ahora las tarjetas de cuentas por su título).
    - Capturas `capturas/despues-014-area/panel-resumen-*` frente a `antes-014-area`: el
      contenido anterior queda intacto debajo del bloque nuevo. A 768 px coincide al píxel con
      un desplazamiento de 1065 px, salvo el subtítulo y las horas del servicio de envío; a 360,
      1024 y 1440 px el desplazamiento es fraccionario (1307,42, 816,47 y 532,48 px) y solo
      difiere además el suavizado de las líneas de texto, sin bordes ni fondos (revisado a la
      vista).
      En la revisión visual se movió cada aviso del periodo debajo de su campo y se alineó el
      botón con los campos de fecha (0 px de diferencia a 1024 y 1440 px).
  - **US9 ✅ · revocar una anualidad (T088–T091)**:
    - API: `POST /api/admin/area/anualidades/{id}/revocar` con `{motivo}` (3 a 500 caracteres;
      campos de más → 400). Bloquea el socio, marca `revocada_en`, `motivo_revocacion` y
      `revocada_por`, audita `anualidad.revocada` con el id de la anualidad y devuelve la ficha.
      Revocarla otra vez → 409 «La anualidad ya está revocada.»; una que no existe → 404; con la
      cuenta dada de baja → 409. La fila nunca se borra ni cambia de fechas: la vigencia, el
      estado y el inicio de la siguiente concesión se recalculan sin ella.
    - Panel: «Revocar» en la columna «Situación» de cada anualidad no revocada, con un nombre
      accesible que dice cuál («Revocar la anualidad del …»), salvo con la cuenta de baja. El
      diálogo dice qué anualidad se revoca, pide el motivo y avisa del efecto; con la vigente,
      también de que el carnet deja de valer. La revocada se queda en el historial con
      «Revocada el … · Por … · Motivo: «…»». Ante el 409, la ficha se recarga y lo explica.
    - Hallazgo corregido: al revocar la vigente con otra registrada a continuación, el socio
      queda «Caducada» sin fecha de caducidad (spec, casos límite). La ficha dice ahora «Sin
      anualidad en vigor: la siguiente empieza el …», y el «Renovar» del área ya no muestra
      «Caducó el .» con la fecha vacía.
    - Pruebas:
      - pytest completo **913 passed** (+14, en `test_admin_socios.py`: revocar la vigente
        conservando la fila, auditada y con el verificador en «no activo»; con una anterior
        terminada queda caducado; revocar una intermedia corta `vigente_hasta` y la concesión
        siguiente empieza tras el mayor fin no revocado; todas revocadas → sin membresía con el
        número conservado; 409 sin cambios; motivo de 2 o 501 caracteres, campos de más y sin
        CSRF → nada cambia; 404; cuenta de baja; y la ruta nueva en el aislamiento y con el
        área apagada); ruff sin avisos;
      - vitest **606 passed** (+15: botones por anualidad, sin manejador o con la cuenta de baja,
        diálogo con el efecto y el aviso de la vigente, dirección de la API, el hueco tras
        revocar la vigente y ortografía); typecheck; build con el fragmento principal sin cambios
        (303,72 kB), el panel del área en 74,20 kB y el área en 53,42 kB;
      - `verificar-area-membresia.mjs` **51/51**: revocar la vigente (motivo obligatorio, aviso
        con el foco, fila marcada sin botón, «Caducada» con la siguiente indicada, verificador
        «Membresía no activa» sin datos, «Renovar» sin fecha vacía y «anualidad.revocada»
        auditada), conflicto con dos pestañas sin una segunda auditoría, todas revocadas con «Sin
        membresía» y el número conservado; ficha con «Revocar» y su diálogo con axe 0 y sin
        desbordamiento a 360, 768, 1024 y 1440 px. El script libera ahora solo la clave del
        límite de registros que abre su propia pasada, porque crea más de diez cuentas;
        `verificar-area-cuentas.mjs` **57/57**.
    - Revisión visual (ficha con dos anualidades y tras revocar la vigente a 360 y 1440 px; el
      diálogo a los cuatro anchos): sin recortes; a 360 px la tabla se desplaza en horizontal,
      como antes.
  - **Pulido ✅ (T092–T096)**:
    - Documentación:
      - `docs/arquitectura.md`: sección de la 014 (datos, estado calculado, un solo punto de
        alta, carnet, verificador, invitación, API y frontend);
      - `docs/desarrollo.md`: la clave del carnet en local, cómo hacer socio a una cuenta y cómo
        obtener el código de un carnet para abrir el verificador;
      - `docs/operacion.md` §16: `CARNET_SECRETO` (obligatoria, cómo generarla y qué pasa si se
        cambia), el verificador sin el código en ningún registro, su límite y los socios desde el
        panel; el paso 1 de `deploy.sh` y la tabla de §15 la citan;
      - `docs/referencia/03_MAPA_PANTALLAS.md`: bloque de membresía, invitación, verificador,
        Socios, ficha, Planes y su editor.
    - Scripts:
      - `verificar-rutas.mjs`: la invitación, el verificador con un código desconocido (200,
        «Membresía no activa», `noindex`, `no-referrer` y `no-store`, sin cabecera ni pie), seis
        variantes de `/verificar*` con 404 y cuatro rutas nuevas de la API;
      - `verificar-accesibilidad.mjs`: la invitación y el verificador;
      - los dos borran al terminar las claves de límite que abren (`limpiezaDeLimites` en
        `comun.mjs`);
      - `verificar-panel.mjs` admite Socios y Planes dentro del grupo del área: las opciones
        anteriores a «Socios» no se mueven y las demás conservan su orden.
    - Regresión con el área encendida (T095):
      - pytest 913, ruff, vitest 606, typecheck y build tras el último cambio de código;
        fragmento principal en 303,72 kB (+1,45 kB sobre la línea base de 302,27 kB; 0,92 de
        ellos, por Socios y Planes en la barra lateral);
      - `verificar-rutas.mjs` 70/72 (los 2 fallos conocidos de `proxima-edicion`);
        `verificar-accesibilidad.mjs`: axe 0 en 25 rutas y sin desbordamiento a 6 anchos;
        `verificar-panel-aa.mjs`: axe 0 en 90 vistas (29 rutas);
      - `verificar-panel.mjs --comparar capturas/panel-antes-014.json`: 8 ventanas con todo
        alcanzable y nada movido; `verificar-logo.mjs --comparar capturas/logo-antes-014.json`:
        0 px en 90 vistas (sin `--area`, porque la referencia ya tiene el botón del área);
      - `verificar-area-membresia.mjs` 51/51, `verificar-area-cuentas.mjs` 57/57,
        `verificar-area-worker.mjs` 5/5 y `verificar-cierre.mjs` 7/7, todos con los datos como
        estaban;
      - `capturas/despues-014`: 44/44 idénticas a `antes-014`; shellcheck de `deploy.sh` y de
        `infra/scripts` sin avisos.
    - Con `AREA_ACTIVA=no` (T096): las rutas nuevas de la web (invitación y todo `/verificar*`) y
      de la API dan 404; cabecera y pie con 0 px en 90 vistas frente a `logo-antes-013.json`;
      barra lateral igual que en `panel-antes-013.json` (7 ventanas con desplazamiento y 1 sin
      él); `capturas/despues-014-apagada`: 44/44 idénticas a `antes-013`. Área encendida de
      nuevo al terminar.
  - **`converge` ✅** (T097): sin tareas nuevas. Se revisaron:
    - US1–US10, FR-001–FR-055, SC-001–SC-012 y los 14 casos límite de la spec;
    - las decisiones del plan (R1–R24) y los contratos (`area-membresia`, `admin-socios` y
      `rutas-web`);
    - la constitución;
    - los criterios de BASE_COMUN §10 y de la ficha §11, todos con evidencia: migración sobre una
      base poblada, concurrencia, estado calculado, verificador indistinguible y `/api/content`
      sin datos privados.

    Comprobado otra vez en vivo: el registro de la API escribe `/api/area/verificar/…` y no el
    código, y la clave de límite que abrió la prueba se borró.
  - **Cierre ✅** (T098):
    - cuenta temporal `verificacion014` retirada de la base local, con sus 173 sesiones en
      cascada (un archivo de prueba queda con `subido_por` vacío), y su contraseña borrada del
      *scratchpad*;
    - la base queda sin cuentas ni socios del área, como antes de la feature;
    - 014 ✅ en los dos roadmaps y merge `--no-ff` a `main`. Después, push de `main` y de la
      rama a petición del propietario.
- **013-area-cuentas ✅** (rama `013-area-cuentas`, fusionada en `main` con `--no-ff` y subida a
  `origin` el 2026-12-21), la primera del Área Peñasagra. Ciclo SDD completo:
  - Preparación: rama creada desde `main` limpio. Línea base: pytest 399 y vitest 121 en verde.
    Referencias previas, antes de tocar nada:
    - `capturas/antes-013`: 44 capturas, sin desbordamiento;
    - `capturas/logo-antes-013.json`: 90 vistas de la cabecera y el pie;
    - `capturas/panel-antes-013.json`;
    - axe del panel: 0 incumplimientos en 69 vistas.

    Las verificaciones del panel usaron una cuenta temporal `verificacion013`, retirada en el
    cierre (T106).
  - `specify` ✅: `spec.md` con US1–US10, FR-001–FR-050 y SC-001–SC-011.
  - `clarify` ✅: cuatro decisiones del propietario, registradas como P18–P21 en
    `DISCREPANCIAS.md`:
    - P18: botón junto a «INSCRIPCIONES» por encima de 1000 px y en el desplegable hasta
      1000 px;
    - P19: sesión de 30 días fijos;
    - P20: contraseña de 10 a 128 caracteres, sin reglas de composición;
    - P21: baja inmediata.
  - `plan` ✅: `plan.md` (Constitution Check correcto antes y después del diseño),
    `research.md` (R1–R25), `data-model.md` (6 tablas), `contracts/` (API del corredor, API del
    panel y rutas web) y `quickstart.md`. BASE_COMUN se actualiza con lo que concreta el plan:
    la cuenta sin verificar también puede darse de baja, la referencia A-010, el campo `area` de
    `/api/session` y las variables. Conflicto resuelto (R10): el cambio de correo se permite sin
    verificar, porque BASE_COMUN prevalece sobre la ficha.
  - `checklist` ✅: `checklists/seguridad-privacidad.md`, con 35 preguntas sobre la calidad de los
    requisitos, revisadas por el autor. La revisión encontró tres huecos, ya corregidos en la
    spec:
    - FR-051: los secretos no pueden aparecer en registros ni en respuestas;
    - en FR-013, los atributos de las cookies;
    - en los supuestos, la conservación de los datos y la excepción de la cuenta suspendida.
  - `tasks` ✅: `tasks.md` con 106 tareas en 13 fases (preparación hecha, base bloqueante,
    US1–US3 como MVP con punto de control, US4–US10 y pulido), con pruebas por historia y
    seguimiento tras cada una. Línea base completada: ruff correcto, typecheck correcto y build
    con el fragmento principal de 296,11 kB (referencia para comprobar que la web no crece).
  - `analyze` ✅: 0 críticos, 2 altos (medida de tiempos de SC-002 y FR-009; citas de claves y
    fechas del modelo) y 12 medios o bajos, todos corregidos en `tasks.md`, la spec (FR-050 a
    320 px; estado «cancelado») y `research.md` (R6).
  - `implement` ✅, **fase 2 (base) ✅** (T005–T033):
    - backend: configuración `AREA_ACTIVA` con su validación de producción, migración
      `0011_area_cuentas` (6 tablas y `pg_trgm`), modelos, auditoría, cola de correo con
      `worker` (`procesar-correos`), transportes SMTP, memoria y ninguno, siete plantillas,
      sesiones de corredor, dependencias del área, routers vacíos y campo `area` en
      `/api/session`;
    - infraestructura: servicio `worker`, Mailpit `v1.35.1` en desarrollo y rutas del área en
      Caddy (admitidas con `noindex` y `Referrer-Policy: no-referrer`, el resto 404);
    - frontend: `apiFetch` por ámbito, `/area-penasagra` en `RUTAS_NOINDEX` y `robots.txt`,
      funciones puras, cliente con resultados con tipo, componentes (campo, contraseña, cinco
      estados, diálogo y cinco destinos), `Area.tsx` cargado bajo demanda y armazón del grupo
      del panel. El área va en su propio fragmento (8,2 kB más 2,2 kB de CSS); el principal
      pasa de 296,11 a 298,66 kB por el cargador dinámico de Vite.
    - Corrección en Caddy: el bloque `header` global se aplica al final (lleva operaciones `?` y
      `-`) y pisaba el `no-referrer` del área; ahora fija `Referrer-Policy` como valor por
      defecto (`?`). El resto de rutas conserva `strict-origin-when-cross-origin`.
  - **US1 (registro) ✅** (T034–T040): `services/cuentas.py` (validación P20, enlaces de un solo
    uso y alta uniforme con Argon2id en las dos ramas), `POST /api/area/cuentas` (201 igual exista
    o no el correo, límite por IP que cuenta todos los intentos), pantalla `Registro.tsx` y
    `verificar-area-cuentas.mjs`. Se adelanta `GET /api/area/sesion` (T052), que el área necesita
    para saber que está encendida. Hallazgo corregido: el acceso correcto al panel limpiaba los
    contadores del área de 60 minutos con su ventana de 15 (R23).
  - **US2 (verificación y reenvío) ✅** (T041–T047): `usar_token` (bloqueo de la fila, un solo
    uso; un enlace caducado, sustituido o de una cuenta no activa se rechaza sin decir por qué),
    `POST /api/area/correo/verificar` (límite de enlaces no válidos por IP) y `POST
    /api/area/correo/reenviar` (con sesión y CSRF, o con correo; respuesta uniforme; límites por
    correo y por IP). Pantalla `Verificacion.tsx`: lee el token una vez, lo retira de la URL antes
    del POST y lo envía una sola vez, también con `StrictMode`.
  - **US3 (acceso, inicio y cierre) ✅** (T048–T055): `cuentas.autenticar` (`HASH_FICTICIO`,
    suspendida → 403 auditado, recálculo del hash), `POST /api/area/sesion` (límite de 8 fallos
    por IP que **no** se reinicia al acertar, anotado en R7), `POST /api/area/sesion/cerrar` y
    `GET /api/area/yo`. Pantallas `Acceso.tsx` (destino de vuelta validado; con la sesión abierta,
    «Ya has entrado») e `Inicio.tsx` (sin sesión: qué es el área, «Acceder» y «Crear cuenta»; con
    sesión: saludo, aviso «Confirma tu correo», resumen del perfil, «Hazte socio» sin precios, los
    cinco destinos y «Cerrar sesión»). `Area.tsx` protege las páginas privadas: sin sesión, al
    acceso con `?destino=`; con la pista de una sesión anterior, «Tu sesión ha caducado»; sin
    verificar, acceso denegado con salida al inicio.
  - **US4 (recuperar la contraseña) ✅** (T057–T063): `solicitar_restablecimiento` (respuesta
    uniforme; solo una cuenta activa recibe el enlace de 1 h; comparte los límites de envío con
    el reenvío) y `restablecer_password` (comprueba el enlace antes que la contraseña, de modo que
    una contraseña fuera de P20 no lo gasta; revoca **todas** las sesiones, verifica el correo,
    audita y avisa por correo). Pantalla `Recuperar.tsx` con los dos pasos de la lámina 01.
  - **US5 (perfil) ✅** (T064–T070): `actualizar_perfil` con bloqueo de la fila y `version` (409
    sin sobrescribir), teléfono laxo con al menos 6 cifras, tallas XS–XXL o ninguna y fecha de
    cada cambio de consentimiento, auditado como `cuenta.consentimiento`; `PATCH
    /api/area/yo/perfil` (verificada, Origin y CSRF). Pantalla `Perfil.tsx` («Tus datos», con
    «Recargar» ante el conflicto y la sesión caducada al guardar). La cuenta sin verificar entra
    al perfil pero no edita sus datos: ve «Confirma tu correo» con «Reenviar» y «Usar otro correo»
    (el correo y la baja llegan en US6 y US9).
  - **US6 (cambio de correo y de contraseña) ✅** (T071–T077): `solicitar_cambio_correo` con la
    contraseña y también sin verificar (R10): enlace `cambiar_correo` de 24 h a la dirección
    nueva, aviso a la antigua solo si estaba verificada y la misma respuesta si la nueva está
    ocupada (no recibe nada). Al confirmar se comprueba otra vez que está libre (409 «Esa
    dirección ya la usa otra cuenta.», con el enlace gastado) y la cuenta queda verificada con
    ella. `cambiar_password` (verificada) revoca las demás sesiones y conserva la actual. Los
    fallos de contraseña cuentan en `area:password:<cuenta_id>`. **Hallazgo**: el cambio de correo
    envía a una dirección que elige quien llama, así que cuenta también en los límites de envío
    (`envios:<correo nuevo>` y `envios-ip`, nota en R23). Perfil con «Correo» (destino de «Usar
    otro correo», que lleva el foco a la dirección nueva) y «Contraseña» en la segunda columna.
  - **US7 (acceso en la cabecera, decisión P18) ✅** (T078–T083): `components/AccesoArea.tsx`
    pinta la pista de `localStorage` al instante y la confirma con `GET /api/area/sesion` (la
    consulta en curso se comparte con la página del área). Botón secundario `.nav-area` por
    encima de 1000 px y enlace al final del desplegable hasta 1000 px; «Mi área» con sesión y
    cambio de rótulo sin recargar, también desde otra pestaña. A-010 en `ajustes.css`: altura de
    «INSCRIPCIONES» (47,1 px); botón de 141,4 px con «Área Peñasagra», 83,3 con «Mi área» y 46
    compacto; forma compacta en 1001–1089 y 1201–1251 px (el texto cabe desde 1082 y 1244 px;
    margen de 8 px). **Hallazgo**: el área se carga aparte y la cabecera actualizaba la pista
    antes de que el área la leyera, con lo que «Tu sesión ha caducado» pasaba a ser «ir al
    acceso»; `pistaInicial()` guarda la de la carga de la página.
  - **US8 (gestión de cuentas en el panel) ✅** (T084–T091): siete rutas bajo `/api/admin/area`
    (resumen, lista, ficha, suspender, reactivar, reenviar la verificación y auditoría), con
    `requiere_admin` para leer y `requiere_escritura` para actuar. Lista paginada (`limite` de 1
    a 100, orden `creado_en DESC, id DESC`) con búsqueda que trata `%` y `_` como texto; suspender
    y reactivar con motivo de 3 a 500 caracteres y versión (409 si cambió o si el estado no lo
    permite); suspender revoca las sesiones del corredor. Vistas Resumen, Cuentas, Ficha y
    Auditoría en el panel, con el diálogo de foco atrapado del área. Grupo «ÁREA PEÑASAGRA» en la
    barra lateral (A-011). **Hallazgos**: con el grupo, la barra lateral ya se desplaza a
    1440×900 (todo alcanzable; las once opciones anteriores no se mueven; con el área apagada no
    cambia nada); axe marcaba a 360 px las tablas que se desplazan sin nada enfocable (la de
    auditoría es ahora una región enfocable y la lista vacía no pinta tabla).
  - **US9 (baja de la cuenta) ✅** (T092–T096, decisión P21): `POST /api/area/yo/baja` con la
    contraseña y un motivo opcional (hasta 500 caracteres), también sin verificar. En una sola
    transacción: estado `baja`, correo `baja-<id>-<hex16>@baja.invalid`, hash `'!'`, nombre,
    apellidos, teléfono y tallas vacíos, consentimientos desactivados con fecha, sesiones
    revocadas, tokens borrados, cola sin destinatario real ni datos y auditoría `cuenta.baja` con
    el motivo. La fila se conserva; el correo queda libre para una cuenta nueva. En el perfil,
    «Darse de baja» con el diálogo de foco atrapado y vuelta a la web. **Hallazgos**: los correos
    ya enviados que el `worker` aún no había vaciado conservaban el nombre y el enlace
    (`cancelar_de_cuenta` vacía ahora todas las filas de la cuenta), y en el panel una cuenta de
    baja dejaba vacíos el enlace y el título («Cuenta n.º <id>»).
  - **US10 (operación del `worker` de correo) ✅** (T097–T100): orden `correo-prueba
    <destinatario> [--ya]` (en la cola o al momento, con el motivo si no sale y sin repetir la
    dirección); el bucle continuo termina el lote en curso con SIGTERM y devuelve los manejadores
    de señal; `deploy.sh` rechaza en el paso 1 un área encendida sin correo ni condiciones y
    comprueba en el paso 9 que el `worker` da vueltas y que el área responde según
    `AREA_ACTIVA`. Verificación en Compose con `verificar-area-worker.mjs`. **Hallazgos**: un
    fallo inesperado del transporte guardaba su texto en `ultimo_error` (ahora solo el tipo), y
    shellcheck 0.12 (SC2337) señaló que, con `pipefail`, la comprobación de valores sin rellenar
    del `.env` podía saltarse (línea de la 012, corregida).
  - **Pulido (T101–T104) ✅**:
    - **Documentación**: `docs/arquitectura.md` (servicios `worker` y `mailpit` y sección del
      área), `docs/desarrollo.md` (el área en local) y `docs/operacion.md` (sección 15: encender
      el área, correo de prueba y cola), más el mapa de pantallas.
    - **Verificaciones**: `verificar-rutas.mjs` revisa las rutas del área en los dos modos y
      `verificar-accesibilidad.mjs`, sus pantallas públicas.
    - **Hallazgos**: los 404 que genera Caddy (`error`) salían sin ninguna cabecera de seguridad,
      también `/pantallas` en producción desde la 011; ahora las lleva un fragmento importado
      también en `handle_errors`. `/area-penasagra/index.html` pedido directamente daba 200 en
      lugar de 404. `verificar-cierre.mjs` apagaba el área local al volver a crear `api` y `web`
      solo con `compose.yaml`: ahora cambia solo `web` y lo deja con sus archivos de Compose.
  - **Punto de control del MVP ✅** (T056): pytest 502, ruff, vitest 283, typecheck y build (el
    fragmento principal sigue en 298,67 kB); `verificar-area-cuentas.mjs` 22/22 con los datos como
    estaban; axe 0 y sin desbordamiento en la web; `verificar-rutas` 40/42, con los dos fallos ya
    conocidos de la noticia `proxima-edicion` despublicada el 2026-11-21 (dato, no código); con
    `AREA_ACTIVA=no`, `/api/area/sesion` y `/area-penasagra/acceso` → 404.
  - **`converge` ✅** (T105): sin tareas nuevas. Revisados US1–US10, FR-001–FR-051 y SC-001–SC-011;
    las 13 rutas del corredor y las 7 del panel frente a `contracts/`; `GET /api/session` con
    `area`; el validador de producción; las auditorías de FR-046; la limpieza de enlaces y
    sesiones; la migración sobre una base poblada, y `/api/content` sin datos privados. Los
    criterios de BASE_COMUN §10 y de la ficha §11 tienen todos evidencia.
  - **Cierre ✅** (T106): cuenta temporal `verificacion013` retirada de la base local (con sus
    sesiones), 013 ✅ en los dos roadmaps y merge `--no-ff` a `main`. Después, push de `main` y
    de la rama a petición del propietario. Dos
    observaciones que no se han cambiado están en «Avisos técnicos menores» (el `HEAD` de una
    ruta inexistente y el error 535 del SMTP).
- **012-ajustes-revision** (rama `012-ajustes-revision`), en pausa desde que empezó la 013. Recoge
  los ajustes que pide el propietario tras revisar la web.
  - Primero, **P6: las fotos se ven siempre completas**. Capturas del propietario en
    `datos_iniciales/` (ignorada por Git): la foto de Adriana sale con la cabeza cortada en la
    portada y en `/solidaridad`.
- **US1 (P6) terminada**:
  - Diagnóstico: 166 de 180 apariciones de fotos se recortaban (8 marcos públicos y 2
    miniaturas del panel, a 5 anchos), con pérdidas de hasta el 55 %.
  - Solución: `lib/fotos.ts` (`fondoFoto`, variable `--foto`) y `ajustes.css` A-004. Marcos
    iguales; foto completa (`contain`); relleno con la propia foto bajo un velo verde. La cabecera
    del detalle de prueba coloca la foto a la derecha, fuera del degradado.
  - Verificación: `verificar-fotos.mjs` (180/180 completas y marcos con 0 px de diferencia;
    logotipos, visor y vista previa sin cambios); axe 0; sin desbordamientos; capturas: solo
    cambian las 6 páginas con fotos; regresión correcta.
  - Fuera de alcance (supuesto de la spec): fondos decorativos de la portada, del banner de la
    galería y del marcador del mapa.
- **US2 terminada** (despliegue en la MV de la web anterior):
  - Situación en la MV (v2): un Caddy propio ocupa 80/443 y redirige `www`.
  - Cambios: redirección `www` solo en producción (`infra/caddy/redireccion-www.caddy`), HSTS y
    orígenes en *punycode* (dominio con «ñ»).
  - Guía (`docs/operacion.md`): migración con vuelta atrás (§12) y acceso al panel (§13).
  - Ensayo de producción con HTTPS desde un clon limpio (`trail-prod-ensayo`, dominio de prueba
    con «ñ»), siguiendo la guía: correcto (ver «Pruebas»).
  - El ensayo encontró y corrigió un fallo de la guía: la variable `$DC` no funciona en zsh; ahora
    se usa la función `dc`.
- **US3 terminada** (decisión P7: logotipo nuevo en la cabecera, desde `datos_iniciales/new_logo.png`):
  - Cambio: la cabecera pública muestra el logotipo del propietario en lugar de la silueta y del
    texto en dos filas.
    - Archivos: `reused/logos/logo_cabecera-{480,720}.webp`, de 25 y 39 KB, recortados y en
      WebP.
    - Código: `LogoCabecera` en `Site.tsx` y `ajustes.css` A-005.
    - La altura de la cabecera no cambia; el enlace conserva el ancho de la marca anterior.
  - Fuera (supuesto de la spec): el pie y la barra lateral del panel, con fondo oscuro, siguen
    con la marca blanca; el favicon no cambia.
  - Verificación:
    - `verificar-logo.mjs` en 90 vistas (6 rutas × 15 anchos): 0 px de diferencia, 0
      desbordamientos y nitidez en densidad 2;
    - axe 0;
    - capturas: solo cambia la cabecera, más un reescalado imperceptible del icono del pie;
    - regresión correcta.
  - Publicada en GitHub a petición del propietario: `main` 22aa4f0.
- **US4 terminada** (decisión P8: «pon también el logo en el pie»):
  - Cambio: el pie muestra el logotipo nuevo en negativo (texto y montañas en blanco, naranja
    intacto), derivado del original sin redibujar.
    - Archivos: `reused/logos/logo_pie-{480,720}.webp`, de 17,6 y 27,3 KB.
    - Código: componente `Logo` (cabecera y pie) en `Site.tsx`; `Brand` eliminado;
      `ajustes.css` A-006.
    - Tamaño: 233 px de ancho, el de la marca anterior (228 a 701 px), y 74,8 px de alto.
    - Efecto: el resto de la primera columna baja 22,8 px; el pie crece 0–22,8 px según el ancho.
  - Fuera (supuesto de la spec): la barra lateral del panel conserva la marca blanca; el favicon
    no cambia.
  - Verificación:
    - `verificar-logo.mjs` en 90 vistas: cabecera con 0 px de diferencia; columnas 2.ª–4.ª del pie
      en su sitio; nada baja más de lo que crece la marca;
    - contraste: naranja 5,52:1 y blanco 16,24:1;
    - nitidez en densidad 2 y panel sin cambios;
    - axe 0; 44 capturas sin desbordamientos;
    - caso en que el logotipo no carga: el hueco se conserva;
    - regresión correcta.
  - Herramientas: `cargarTodo` y `verificar-logo` se desplazan de forma instantánea, porque
    `scroll-behavior: smooth` falseaba las medidas y las capturas del pie.
- **US5 terminada** (decisión P9: frase del pie):
  - Cambio: la línea inferior del pie dice «Hecho por la Escuela Hacker Cosío» en lugar de
    «Hecho con pasión por JR BLANCO · Hackers Cosío».
    - Va como texto, sin enlace: la frase nueva no nombra a JR BLANCO y no hay dirección de la
      Escuela.
    - El aviso de copyright y el estilo de la línea no cambian. La regla A-002 del enlace del pie
      se conserva, sin efecto.
  - Verificación:
    - `tests/pie.test.tsx` en 13 rutas: falla antes del cambio y pasa después;
    - `verificar-logo.mjs`, ampliado con la línea inferior: detecta la frase anterior y pasa con la
      nueva en 90 vistas, con el panel sin cambios;
    - axe 0;
    - 44 capturas: solo cambia esa línea, comparadas píxel a píxel con las de la US4;
    - regresión correcta.
- **US6 terminada** (decisión P10: podio destacado en las clasificaciones):
  - Cambio: las filas del 1.º, 2.º y 3.º llevan un fondo suave de oro, plata y bronce, una franja
    a la izquierda y el número dentro de una medalla del mismo color más intenso.
    - Código: `ClassificationTable.tsx` y `ajustes.css` A-007.
    - Los colores los eligió el equipo, porque el propietario los dejó a su elección.
    - El podio es el puesto publicado: con la búsqueda o los filtros, cada fila conserva el suyo.
      No se calculan podios por sexo ni por categoría (supuesto ampliable).
  - Verificación:
    - `tests/podio.test.tsx`: falla antes del cambio y pasa después;
    - `verificar-podio.mjs` contra una referencia previa: 45 filas del podio en 5 anchos, las demás
      sin cambios, filas y tablas con 0 px de diferencia, contraste mínimo de 11,6:1 en el texto y
      de 5,7:1 en las medallas, búsqueda y filtro correctos;
    - axe 0;
    - 44 capturas: solo cambian las 4 de clasificaciones;
    - regresión correcta.
- **US7 terminada** (fallo del panel: la barra lateral no se desplazaba en ventanas bajas):
  - Causa: la barra es fija y ocupa toda la altura, sin desbordamiento propio. Las últimas
    opciones y «Cerrar sesión» quedaban fuera de alcance.
  - Cambio:
    - desplazamiento vertical de la barra, sin arrastrar la página (`ajustes.css` A-008);
    - la opción de la sección abierta queda a la vista (`Admin.tsx`);
    - con altura suficiente, la barra se ve igual que antes.
  - Fallo previo encontrado al verificar: con el menú de móvil abierto, la página se desbordaba
    78 px a 360 px. Corregido con `overflow-x: clip` mientras el menú está abierto.
- **US8 terminada** (decisión P11: logotipo oficial también en el panel):
  - Logotipo en negativo en la barra lateral (180 px, con «ADMINISTRACIÓN» debajo) y en la
    pantalla de acceso (261 px).
  - Componente compartido `LogoImg` (`components/Logo.tsx`).
  - `logo1.webp` queda solo como favicon.
- **Verificación de la US7 y la US8**:
  - `verificar-panel.mjs`, con una referencia previa:
    - con la versión previa detecta los dos fallos;
    - con la nueva todo se alcanza con el teclado y con la rueda en 8 ventanas, sin
      desbordamientos;
    - barra, contenido y formulario en su sitio y logotipo correcto;
    - axe 0 en la barra lateral.
  - Cabecera y pie públicos con 0 px de diferencia.
  - Acceso, panel, axe, capturas (0 cambios en la web pública) y regresión correctos.
- **US9 terminada** (el propietario pidió corregir el contraste del panel; decisión P4):
  - Auditoría (`verificar-panel-aa.mjs`): axe con la sesión iniciada en 69 vistas. Son 22 rutas
    a 360, 1024 y 1440 px y 3 estados de guardado, con las escrituras interceptadas.
  - Antes: 222 incumplimientos, de solo 2 defectos:
    - las cabeceras de las tablas de listados, a 3,40:1;
    - el pie del panel, a 2,67:1.
  - Cambio (`ajustes.css` A-009): los dos textos pasan a `--muted` (#66716b), con 4,88:1 y
    4,63:1. Tamaños, pesos y fondos no cambian.
  - Después: 0 incumplimientos en las 69 vistas.
  - Ningún dato cambió durante la revisión (comprobado en la API).
  - Capturas: solo cambian esos textos.
  - Regresión correcta.
- **US10 terminada** (decisión P12: podio femenino, masculino y por categoría):
  - Fallo: con «Femenino» no se marcaba a las campeonas. El podio de la US6 era el de la general,
    y en 2026 los tres primeros son hombres.
  - Regla:
    - sin filtros, 3 chicos y 3 chicas;
    - con el filtro de sexo, el de ese sexo; con el de categoría, el de la categoría;
    - la búsqueda no cuenta y los empates comparten puesto.
  - Dónde: lo calcula el servidor (`_podio`, `podium` en la consulta pública), y el panel con
    `rangosPodio`.
  - Presentación, elegida por el propietario: «Pos.» con la posición general y una etiqueta de oro,
    plata o bronce junto al nombre («1.ª mujer»), en lugar de la medalla.
  - Efecto medido: a 1024 y 1440 px la tabla reparte de nuevo los anchos, y 5 filas que no son
    del podio cambian de salto de línea, sin desbordar.
  - Verificación:
    - pytest: 394 en total, 5 de ellas nuevas; vitest: 104;
    - `verificar-podio` contra un oráculo que lee todas las páginas de la API: 18 filas sin
      filtros y 11 casos con filtro o búsqueda;
    - clasificaciones, axe público y del panel, rutas, cierre y fotos, correctos.
- **US11 terminada** (decisión P13: «PEÑASAGRA» con Ñ y textos bien escritos):
  - Título: la portada decía «PENASAGRA», el literal de la referencia aprobada. Ahora dice «TRAIL
    PEÑASAGRA». Barlow Condensed tiene la Ñ, así que no cambian la fuente, el tamaño, el color ni
    la caja (0 px de diferencia en 5 anchos). La virgulilla queda a 0,7–1,4 px de «TRAIL», sin
    tocarla.
  - Constitución 1.0.1 (principio I) y referencia anotada.
  - Revisión ortográfica: 56 vistas (públicas y del panel, sin escrituras) y los mensajes del
    código. Corregido:
    - en el panel, «Buscar galeria…», «Volver a galeria», «Información del noticia» y «Añade
      noticia y publícalo…», ahora con `lib/textosPanel.ts`;
    - las subidas, «Subir Imagen de portada» → «Subir imagen de portada»;
    - el CSV, «“category” admite…» → «“Categoría” admite…», en el navegador y en el servidor;
    - el contacto, «¿Cómo te llamas?» y «¿Sobre qué quieres hablar?»;
    - el álbum, «Fotografías de “Volver a sentir la montaña” (2026).», con comillas.
  - Los contenidos de la organización (noticias, pruebas, reglamento, álbumes y patrocinadores) no
    tienen faltas. Una frase del reglamento se puede mejorar: «Se sancionan […] los residuos»
    (quiere decir abandonarlos). Se le ha sugerido al propietario, que puede cambiarla desde el
    panel.
  - Verificación:
    - vitest: 121 (17 nuevas); pytest: 399 (5 nuevas y 1 ajustada), que fallaban antes;
    - `verificar-titulo` contra la referencia previa;
    - la segunda revisión no encuentra ninguno de los errores;
    - axe público (17 rutas) y del panel (69 vistas): 0;
    - capturas: solo cambian la virgulilla del título y los textos de ayuda del contacto;
    - rutas, cierre, respaldo y evento y pruebas, correctos.
- **US12 terminada** (despliegue automático, a petición del propietario):
  - `deploy.sh` en la raíz. En la MV: `git clone …/trailcorremosadriana_v3.git /srv/trail-v3`,
    copiar el `.env` y `sudo ./deploy.sh`. Cada actualización: `sudo ./deploy.sh`.
  - Hace, en orden:
    - comprobaciones y descarga del código, con relanzado si cambia el propio script;
    - copia previa;
    - construcción y migraciones;
    - datos aprobados y clasificaciones de 2026 desde la carpeta de la v2, solo en una base
      vacía;
    - cuenta `organizacion` si no hay ninguna;
    - parada de la v2 sin borrar nada;
    - arranque con espera por HTTPS y vuelta atrás automática si falla;
    - comprobaciones de §6;
    - copia diaria a las 04:00 (14 días).
  - `.env.produccion` en la raíz local: ignorado por Git, con secretos aleatorios. Se copia a la
    MV como `.env`. Respuestas del propietario: instalación limpia, fotos en disco y usuario
    `organizacion`.
  - Verificación: ensayo local con una v2 simulada en 80/443. Todos los casos correctos
    (primera vez, repetición, actualización con relanzado, fallo con vuelta atrás, cron y poda);
    `shellcheck` sin avisos. Dos fallos encontrados en el ensayo y corregidos (research R12).
- **Dato cambiado fuera de las verificaciones**: la noticia «Peñasagra 2027 ya está en el
  horizonte» (`proxima-edicion`) pasó a no publicada a las 15:52 (hora peninsular) del
  2026-11-21. Fue entre el push y el inicio de la US10, cuando no se ejecutó ningún script de
  escritura. Probablemente se hizo desde el panel. No se ha tocado; se ha informado al
  propietario.
- **Publicación**: las US1–US9 están en GitHub. El 2026-11-21, a petición del propietario, se
  subieron `main` (56ccde5) y `012-ajustes-revision` (446dd14). Para actualizar la MV:
  `cd /srv/trail-v3 && git pull && dc build web && dc up -d web`. Los siguientes push, solo cuando
  el propietario los pida. El 2026-11-22, también a petición del propietario, se subieron las
  US10 y US11: `main` (cf2d395) y `012-ajustes-revision` (3e51b53). La US12 (`deploy.sh`) se subió
  el mismo día: `main` (cb15265) y `012-ajustes-revision` (63e0fa5). En la MV hay que reconstruir
  **api y web**:
  `git pull && dc build api web && dc up -d api web`.
- **`CLAUDE.md`** (2026-11-22, a petición del propietario): guía para Claude Code en la raíz, con
  las reglas de trabajo, el flujo de Spec Kit, los comandos, el mapa del código, las convenciones
  y las trampas conocidas. Se comprobaron sus comandos: CLI, pytest suelto, vitest y ruff. Se
  enlaza desde el README. Subido a GitHub el mismo día, a petición del propietario: `main`
  (9cfcfd8) y `012-ajustes-revision` (3adccc9). No cambia nada de la web, así que en la MV no
  hace falta reconstruir.
- **README renovado** (2026-11-22, a petición del propietario, «para que se vea guay en GitHub»):
  - Contenido:
    - logotipo con su versión para el modo oscuro, insignias y portada con escritorio y móvil;
    - tabla de pruebas con los datos de referencia de 2026;
    - capturas de la web y del panel, y diagrama de arquitectura en Mermaid;
    - arranque, despliegue, calidad, forma de trabajo y documentación.
  - Imágenes en `docs/img/readme/`: 8 JPEG de 2000 px y entre 150 y 240 KB cada uno. Se generan
    con `frontend/scripts/capturas-readme.mjs`, que captura la web local y el panel sin permitir
    escrituras y monta cada captura en un marco de navegador o de móvil.
  - Protección de datos: en las clasificaciones, los nombres y clubes se sustituyen por letras al
    azar antes de difuminarlos, así que las imágenes no contienen ningún nombre real.
  - Verificación: vista previa con el estilo de GitHub en modo claro y oscuro, con todas las
    imágenes cargadas y el diagrama dibujado sin errores. Los datos de las pruebas y los textos
    salen de la API y del código.
- **Área Peñasagra planificada** (2026-12-20, decisión P14: «añadir a la web el sistema de
  socios completo»):
  - Origen: `docs/socios/Area_Penasagra.md` (funcional, con 12 láminas) y
    `docs/socios/Area_Penasagra_Especificacion_Tecnica_React_FastAPI.md` (técnica).
  - Resultado: solo documentación; no se ha tocado `frontend/`, `backend/` ni `infra/`.
    - `docs/socios/ROADMAP.md`: trece features (013–025), dependencias, trazabilidad de los dos
      documentos y de los casos de aceptación, datos pendientes de la asociación y protocolo
      para lanzar cada ciclo.
    - `docs/socios/BASE_COMUN.md`: nombres en español, rutas, sesiones por ámbito, servicios
      compartidos, estructura del frontend, definición de terminado y trampas detectadas.
    - `docs/socios/features/`: una ficha por feature, con el texto listo para
      `/speckit-specify`.
  - Constitución 1.1.0: excepción delimitada del área en el principio VI y principio VII nuevo
    (cuentas de corredor, pagos y datos personales).
  - Decisiones P14–P17 en `docs/referencia/DISCREPANCIAS.md`: el área entra en alcance; Stripe
    más alta manual; numeración desde 0001 sin importar socios; entran los envíos masivos de
    correo y la biblioteca de rutas, y no los planes de pago para empresas.
  - Hallazgos del análisis del código: no hay cuentas de corredor, correo, cola, proceso
    periódico, Stripe, PDF, QR ni archivos privados; `sesiones` y `requiere_admin` están atados a
    `administradores`; `resultados.id` cambia en cada sustitución de CSV; todo `archivos` se
    sirve público por `/media`; el frontend no tiene librería de rutas ni de formularios.
  - Verificación: ver «Pruebas ejecutadas».
- **Siguiente acción concreta**:
  1. Empezar la **025** cuando el propietario la pida, con el ciclo del §3
     de `docs/socios/ROADMAP.md`. Lo que necesita de la asociación figura en ese roadmap, §5.
     Antes de encender los pagos en producción, la asociación ha de aprobar:
     - la cuota real de cada modalidad;
     - en el modo real de Stripe: los precios (únicos y anuales), la clave restringida y el webhook,
       con la versión `2026-12-16.endive` (`docs/operacion.md` §17).
  2. El propietario despliega en la MV con `deploy.sh` (`docs/operacion.md` §0). Copia allí como
     `.env` el `.env.produccion` que se le ha entregado en su copia local. El área sigue
     apagada mientras `AREA_ACTIVA` no valga `si`; para encenderla, `docs/operacion.md` §15.
  3. Los ajustes de la web y del panel aprobados siguen entrando como historias de la 012; para
     volver a ella se restaura `.specify/feature.json`.
- **Pendiente del propietario**: despliegue y datos de lanzamiento (ver «Bloqueos»). Los push
  siguientes, solo cuando el propietario los pida.

## Features

| Estado | Features |
|---|---|
| Terminadas | 0, 001–011 y 013–024 |
| En curso | Ninguna |
| En pausa | 012-ajustes-revision (cajón de ajustes de la web y del panel) |
| Pendientes | 025, Área Peñasagra (`docs/socios/ROADMAP.md`) |

## Decisiones tomadas

| Fecha | Decisión | Origen |
|---|---|---|
| 2026-12-23 | Envíos masivos: además de las novedades, «Información a los socios», que nace apagada; salen de 9:00 a 21:00; se pueden detener | Propietario (P43–P45), 024 |
| 2026-12-23 | Artículos exclusivos: una unidad de cada artículo por socio; anula solo los gratuitos, en plazo; correo al poder recogerlo; una devolución total anula el pedido no entregado | Propietario (P39–P42), 022 |
| 2026-12-23 | Biblioteca de rutas: la ven socios y organizadores; del track salen una propuesta de distancia y desnivel y un perfil; sin foto; enlace opcional a Wikiloc | Propietario (P35–P38), 021 |
| 2026-12-23 | Las seis decisiones de la 020 (quedadas) quedan confirmadas, y Claude cierra su lista de seguridad y privacidad | Propietario (P34), 020 |
| 2026-12-23 | Con la contraseña del servidor de correo rechazada (SMTP 535), los correos se reintentan con las esperas de siempre | Propietario (P33), 013 research R14 |
| 2026-12-20 | El Área Peñasagra entra en alcance (constitución 1.1.0) y se divide en las features 013–025, con una base común y una ficha por feature | Propietario (P14), `docs/socios/ROADMAP.md` |
| 2026-12-20 | Alta manual o de cortesía por el administrador, con origen propio y auditoría, además de Stripe | Propietario (P15) |
| 2026-12-20 | Sin importación de socios previos; numeración desde 0001 | Propietario (P16) |
| 2026-12-20 | Entran los envíos masivos de correo (024) y la biblioteca de rutas (021); no entran los planes de pago para empresas | Propietario (P17) |
| 2026-12-20 | Identificadores, tablas y rutas del área en español; los nombres en inglés de la especificación técnica son orientativos | CLAUDE.md, `docs/socios/BASE_COMUN.md` §3 |
| 2026-11-19 | Próxima edición: 2027 sin fecha | Propietario (P1 en DISCREPANCIAS) |
| 2026-11-19 | Importar los CSV reales de 2026 como clasificaciones publicadas (feature 006) | Propietario (P2) |
| 2026-11-19 | Estructura `frontend/`, `backend/` e `infra/` en la raíz; Dockerfile junto a cada componente | Prompt + `docs/arquitectura.md` |
| 2026-11-19 | Frontend Vite + React SPA con el router interno de la propuesta; sin Vinext/Workers | 001 research R1/R2 |
| 2026-11-19 | Metadatos por ruta generados en el build (HTML por ruta) y servidos por Caddy | 001 research R3 |
| 2026-11-19 | Mismo origen: Caddy sirve la web y hace de proxy de `/api` y `/media` | 001 research R4 |
| 2026-11-19 | Migraciones solo como paso explícito; `/api/ready` informa de las pendientes | 001 research R6 |
| 2026-11-19 | `GET /api/content` como adaptador de solo lectura desde la semilla; sin `PUT /api/content` | DOC 14 + DISCREPANCIAS M1 |
| 2026-11-19 | La semilla es la de la propuesta: la única diferencia con la exportación son D1–D4 | `backend/seed/README.md` |
| 2026-11-19 | `globals.css` se conserva intacta; los arreglos van en `ajustes.css` (A-001: cabecera a 360 px) | 001 revision-visual |
| 2026-11-19 | Fotos, logotipos y silueta sin licencia genérica: uso limitado a la web de la carrera | DOC 11 |
| 2026-11-20 | Sesión opaca de 8 h exactas sin renovación; CSRF de doble envío vinculado a la sesión; orden Origin → sesión → CSRF | 002 research R2/R3 |
| 2026-11-20 | Límite por IP (huella) persistente con `FOR UPDATE`; IP real vía Caddy y uvicorn `--proxy-headers` | 002 research R4/R5 |
| 2026-11-20 | Secciones sin persistencia: `PUT /api/content` y `POST /api/upload` → 501 tras la protección completa | 002 research R8 |
| 2026-11-20 | Caddy devuelve 503 JSON si la API no responde (estado «error de servicio» del acceso) | 002 implementación |
| 2026-11-20 | Política de contraseña: 12–128 caracteres, distinta del usuario | 002 spec FR-003 |
| 2026-11-20 | Archivos públicos por clave aleatoria (también los de borradores); sin borrado físico hasta la 011 | 003 spec Assumptions, research R7 |
| 2026-11-20 | Entrega de `/media` siempre a través de la API (también con R2); CDN directa a valorar en la 011 | 003 research R1 |
| 2026-11-20 | S3 de desarrollo y pruebas con moto (`motoserver/moto:5.2.5`): la imagen pública de MinIO ya no está disponible | 003 research R2 |
| 2026-11-20 | El panel guarda por recursos mediante `lib/persistencia.ts` (sin `PUT` del documento completo) | 004 research R1 |
| 2026-11-20 | Una prueba tiene una ficha por edición; la web muestra la publicada más reciente | 004 research R2 |
| 2026-11-20 | Edición 2026 con fecha oficial 11/07/2026 09:00 (dato de producción) importada como histórico | 004 research R6 |
| 2026-11-20 | Inscripciones por edición; abrir exige un destino válido (dorsal o prueba publicada con enlace); los destinos solo pueden ser https sin credenciales | 005 research R1–R3 |
| 2026-11-20 | Con las inscripciones cerradas, `/inscripciones` muestra su estado aprobado en lugar del bloque del dorsal (spec corregida durante la implementación) | 005 spec Assumptions |
| 2026-11-20 | Dorsal obligatorio solo para clasificados (CSV real de la 27K con una participante «Sin salida» sin dorsal) | Propietario (P3) |
| 2026-11-20 | Vista previa en el cliente y validación autoritativa en el servidor con importación temporal por sesión (30 min, un solo uso) y sustitución transaccional | 006 research R1, DISCREPANCIAS M5 |
| 2026-11-20 | Consulta pública de participantes paginada en el servidor; el contrato público no incluye filas | 006 research R3 |
| 2026-11-20 | Los CSV reales de 2026 no se versionan (datos personales); se importan con el comando de operador | 006 spec Assumptions |
| 2026-11-20 | Noticias ordenadas: sin fecha primero y después por fecha descendente; la noticia de producción se importa sin categoría inventada («Actualidad») | 007 research R2, spec Assumptions |
| 2026-11-20 | Texto alternativo por foto generado desde el título del álbum (`photoAlts`); foco atrapado en el visor | 008 research R2/R5, DISCREPANCIAS M7 |
| 2026-11-20 | Patrocinadores y colaboradores en una tabla `entidades` por tipo; secciones independientes; los 8 patrocinadores sin web | 009 research, DOC 08 |
| 2026-11-20 | Mensajes de validación con el nombre del campo en el formulario de cada sección (`ETIQUETAS_POR_RUTA`) | 009 implementación |
| 2026-11-20 | Reglamento por edición con respaldo a la edición más reciente que lo tenga; la referencia de 2026 se asocia a su edición | 010 research R1/R2 |
| 2026-11-20 | Contacto en una configuración de fila única; «Imanol» y «Plaza de Cosío» siguen fijos; el usuario de Instagram se deriva del enlace | 010 research R4/R7, DISCREPANCIAS C2 |
| 2026-11-20 | Se retira `PUT /api/content`; un cambio sin recurso se rechaza en el cliente | 010 research R6, DISCREPANCIAS M1 |
| 2026-11-22 | `deploy.sh` idempotente para la MV: instalación limpia (datos aprobados + CSV de 2026 de la v2), fotos en disco, cuenta `organizacion`; para la v2 sin `-v` y vuelve a ella si la nueva no responde; `.env.produccion` fuera de Git | Propietario (US12, tres preguntas respondidas), 012 research R12 |
| 2026-11-22 | Título de la portada «TRAIL PEÑASAGRA», con Ñ (constitución 1.0.1); revisión ortográfica de la web y del panel; los contenidos de la organización no se tocan desde el código | Propietario (P13), 012 research R11 |
| 2026-11-21 | Podio por sexo (3 + 3 sin filtros) y por categoría al filtrar, calculado en el servidor sin la búsqueda; etiqueta junto al nombre y «Pos.» con la posición general | Propietario (P12, con las dos preguntas respondidas), 012 research R10 |
| 2026-11-21 | Contraste AA también en el panel con la sesión iniciada: cabeceras de tabla y pie del panel en `--muted` | Propietario (P4, confirmado para el panel), 012 research R9 |
| 2026-11-21 | Logotipo oficial en negativo en la barra lateral del panel (con «ADMINISTRACIÓN») y en el acceso; favicon sin cambios | Propietario (P11), 012 research R8 |
| 2026-11-21 | Barra lateral del panel con desplazamiento vertical propio, sin arrastrar la página; opción abierta a la vista | 012 US7, research R8 |
| 2026-11-21 | Podio de las clasificaciones en oro, plata y bronce suaves (fondo, franja y medalla) por el puesto publicado; sin podios por sexo ni categoría | Propietario (P10), 012 research R7 |
| 2026-11-21 | Frase del pie «Hecho por la Escuela Hacker Cosío», sin enlace (no hay dirección aprobada) | Propietario (P9), 012 research R6 |
| 2026-11-21 | Logotipo también en el pie, en negativo (tinta oscura → blanco, naranja intacto), con el ancho de la marca anterior; el panel conserva la marca blanca | Propietario (P8), 012 research R5 |
| 2026-11-21 | Logotipo nuevo en la cabecera pública; el pie y el panel conservan la marca blanca | Propietario (P7), 012 research R4 |

## Supuestos

- El estado del evento se deriva de la apertura, la fecha y el contador; no hay enum (M3).
- Los datos de carreras son referencia de 2026 y se presentan como tal.
- `/pantallas` se retira en producción y sigue disponible en la revisión local (decisión P5).
- Los ajustes de la cabecera por debajo de 360 px (A-003) quedan fuera de los anchos aprobados y
  solo compactan espaciados y tamaños para que no haya desbordamiento a 320/340 px.
- «Imanol» y «Plaza de Cosío» siguen fijos en la presentación (C2).

## Pruebas ejecutadas

| Fecha | Feature | Prueba | Resultado |
|---|---|---|---|
| 2026-11-19 | 0 | `git check-ignore` sobre `datos_iniciales/` | Ignorada (`/datos_iniciales/`) |
| 2026-11-19 | 001 | pytest en `api-test` contra PostgreSQL 17 real (bases temporales) | **29 passed** |
| 2026-11-19 | 001 | vitest (comprobaciones portadas de solidario y clasificaciones, metadatos) | **38 passed** |
| 2026-11-19 | 001 | `tsc --noEmit` y `vite build` | OK; 14 HTML con metadatos |
| 2026-11-19 | 001 | Quickstart §1: build, `alembic upgrade head` explícito, `up -d` | db y api *healthy*; solo se publica 8080 |
| 2026-11-19 | 001 | Quickstart §2: `/api/ready` antes de migrar | 503 `migraciones_pendientes` |
| 2026-11-19 | 001 | Quickstart §2: base detenida | 503 `base_de_datos_inaccesible` en 1,08 s; `/api/health` 200 |
| 2026-11-19 | 001 | Quickstart §3: `restart` y `down` + `up` (mismo volumen) | Disponible en ≈1 s sin repetir Alembic |
| 2026-11-19 | 001 | `docker inspect` de `db` con `compose.yaml` | Sin `PortBindings` (FR-013) |
| 2026-11-19 | 001 | Quickstart §4–§5 vía Caddy: contenido, 401 admin, sesión, login 503, 11 títulos, `noindex`, `robots.txt`, cabeceras | OK |
| 2026-11-19 | 001 | `verificar-rutas.mjs` (Playwright): 42 rutas al abrir y al recargar | 42/42 OK |
| 2026-11-19 | 001 | `verificar-admin.mjs`: `/admin` sin acceso ni cookies; vista de diseño sin escrituras | OK |
| 2026-11-19 | 001 | `verificar-respaldo.mjs` con la API detenida | Contenido de referencia y aviso en 3/3 rutas |
| 2026-11-19 | 001 | Capturas a 360/768/1024/1440 (44 por sitio) frente a la referencia publicada | 0/44 desbordamientos (referencia: 11/44); diferencias solo D1–D4 |
| 2026-11-19 | 001 | Clon limpio sin `datos_iniciales`, build sin caché | Construido en 17 s; disponible en 25 s; imágenes sin `datos_iniciales` ni `.env` |
| 2026-11-19 | 001 | `infra/scripts/backup.sh` | Copia `pg_dump` creada (restauración completa en la 011) |
| 2026-11-19 | 001 | `/speckit-analyze` | 0 críticos; 1 HIGH y 7 MEDIUM/LOW corregidos antes de implementar |
| 2026-11-19 | 001 | `/speckit-converge` | 1.ª pasada: 4 tareas (T054–T057) implementadas; 2.ª pasada: Converged |
| 2026-11-20 | 002 | Checklist de seguridad (32 ítems) | 1.ª revisión 27/32 → 5 huecos corregidos en la spec → 32/32 con evidencia |
| 2026-11-20 | 002 | `/speckit-analyze` | 0 críticos/HIGH; 1 MEDIUM y 5 LOW corregidos antes de implementar |
| 2026-11-20 | 002 | pytest en `api-test` (PostgreSQL real): CLI, acceso, sesión, protección, límite, revocación | **97 passed** |
| 2026-11-20 | 002 | vitest (incluye `apiFetch`) y typecheck | **44 passed**; OK |
| 2026-11-20 | 002 | `alembic upgrade head` explícito | `/api/ready`: `migraciones_pendientes` → `disponible` |
| 2026-11-20 | 002 | `crear-admin --password-stdin` en Compose | Cuenta creada; hash `$argon2id$` |
| 2026-11-20 | 002 | `verificar-acceso.mjs --bloqueo` a través de Caddy | 8/8 OK (mensaje genérico, resumen en 0,7 s, cookies, recarga, 501 sin éxito simulado, cierre + cookie anterior 401, bloqueo) |
| 2026-11-20 | 002 | Bloqueo tras reiniciar la API y con `X-Forwarded-For` falsificado | 429 (`Retry-After` 891 s); la cabecera falsificada no cambia la clave |
| 2026-11-20 | 002 | Quickstart §3: `admin=1` 200, PUT sin CSRF 403, con CSRF 501, logout con origen ajeno 403 | OK |
| 2026-11-20 | 002 | `docker compose restart` con sesión abierta | Sesión válida tras el reinicio |
| 2026-11-20 | 002 | `revocar-sesiones`, `desactivar` y `activar` sobre una sesión real | 401 tras revocar; acceso rechazado si está inactiva; 200 tras activar |
| 2026-11-20 | 002 | `verificar-acceso.mjs --api-caida` y `verificar-respaldo.mjs` | Error de servicio sin acceso; web pública con respaldo |
| 2026-11-20 | 002 | `verificar-admin.mjs` y `verificar-rutas.mjs` (regresión de la 001) | OK; 42/42 rutas |
| 2026-11-20 | 002 | Revisión visual del acceso y del resumen frente a `/pantallas/admin` | Idénticos (salvo la franja de vista de diseño) |
| 2026-11-20 | 002 | IP real: petición desde otro contenedor (172.21.0.5) a `web` con `X-Forwarded-For: 6.6.6.6` | Clave = sha256(172.21.0.5); no es la de Caddy (172.21.0.2) ni la falsificada |
| 2026-11-20 | 002 | `/speckit-converge` | 1.ª pasada: 2 tareas (T037–T038) resueltas; 2.ª pasada: Converged |
| 2026-11-20 | 003 | Checklists `requirements` 16/16 y `seguridad` 18/18 (con evidencia); `analyze`: 2 LOW corregidos | OK |
| 2026-11-20 | 003 | pytest (PostgreSQL real y S3 real con moto por HTTP) | **173 passed** |
| 2026-11-20 | 003 | `alembic upgrade head` → `0003_archivos` | OK |
| 2026-11-20 | 003 | Subida por Caddy (webp real) y entrega `/media`: cabeceras (inmutable, ETag, CSP sandbox, nosniff), HEAD, 304, bytes idénticos | OK |
| 2026-11-20 | 003 | Rechazos por Caddy: SVG 400, sin CSRF 403, 11 MB 413 (Caddy), 10,5 MB 413 (API) | OK |
| 2026-11-20 | 003 | Subida de 9,9 MB (SC-004) | 0,07 s |
| 2026-11-20 | 003 | `docker compose down` + `up`: archivo subido intacto | Bytes idénticos |
| 2026-11-20 | 003 | Recursos estáticos `/reused`, `/images`, `/fonts`, `/templates`, `robots.txt` | 200 |
| 2026-11-20 | 003 | `backup.sh` con base y archivos (`media-*.tgz`) | OK |
| 2026-11-20 | 003 | `verificar-subida.mjs` (subida desde el panel y rechazo de SVG), `verificar-acceso.mjs`, `verificar-rutas.mjs` | OK; 42/42 |
| 2026-11-20 | 003 | Modo S3 completo con `compose.s3.yaml` (Caddy → API → moto) | Objeto en el bucket, no en el volumen local; entrega con bytes idénticos |
| 2026-11-20 | 003 | `/speckit-converge` | 1.ª pasada: 2 tareas (T020–T021) resueltas; 2.ª pasada: Converged |
| 2026-11-20 | 004 | Checklists `requirements` 16/16 y `datos` 13/13 (1 hueco corregido: regla de cambio horario); `analyze`: 3 LOW corregidos | OK |
| 2026-11-20 | 004 | pytest (PostgreSQL real) | **226 passed** |
| 2026-11-20 | 004 | vitest (incluye `persistencia.ts`) y typecheck | **52 passed**; OK |
| 2026-11-20 | 004 | `alembic upgrade head` → 0004; `importar-inicial` dos veces | Datos creados; 2.ª vez «Sin cambios» |
| 2026-11-20 | 004 | Textos de 44 capturas frente a la 001 (SC-001) y `verificar-rutas` | 0 diferencias; 0 desbordamientos; 42/42 |
| 2026-11-20 | 004 | `verificar-evento-carreras.mjs` (fecha de verano e invierno, sin fecha, km, borrador → publicada → retirada → borrada, conflicto 409, restauración) | 12/12 OK |
| 2026-11-20 | 004 | Cambio de contador y `docker compose restart` (SC-003) | Persiste; restaurado |
| 2026-11-20 | 004 | Regresión: `verificar-acceso` 7/7, `verificar-subida` 2/2, `verificar-admin` 2/2 | OK |
| 2026-11-20 | 004 | Convergencia: descarga GPX en el detalle (attachment) y fecha pasada (contador a cero), restaurados | 16/16 OK en `verificar-evento-carreras.mjs` |
| 2026-11-20 | 004 | `/speckit-converge` | 1.ª pasada: 2 tareas (T018–T019) resueltas; 2.ª pasada: Converged |
| 2026-11-20 | 005 | Checklists `requirements` 16/16 y `seguridad` 10/10; `analyze` sin hallazgos | OK |
| 2026-11-20 | 005 | pytest (PostgreSQL real) | **256 passed** (tras la convergencia) |
| 2026-11-20 | 005 | vitest y typecheck | **54 passed**; OK |
| 2026-11-20 | 005 | `alembic upgrade head` → 0005; `importar-inicial` completa la base existente | Mensaje rellenado sin tocar otros datos |
| 2026-11-20 | 005 | `verificar-inscripciones.mjs`: matriz 4 estados × 3 páginas, tarjetas, panel (abrir sin destinos rechazado; cerrar conserva la URL), restauración | 12/12 en la matriz; 4/4 en el resto |
| 2026-11-20 | 005 | URL del dorsal y `docker compose restart` (SC-005) | Persiste; restaurado |
| 2026-11-20 | 005 | Regresión: `verificar-rutas` 42/42, `verificar-evento-carreras` 16/16, `verificar-acceso` 7/7 | OK |
| 2026-11-20 | 005 | `/speckit-converge` | 1.ª pasada: T010 (URL con espacios recortada) resuelta; 2.ª pasada: Converged |
| 2026-11-20 | 006 | Checklists `requirements` 16/16 y `datos` 15/15; `analyze` sin hallazgos (desviación justificada: lector duplicado) | OK |
| 2026-11-20 | 006 | pytest (PostgreSQL real): lector, vista previa, transacción, fallo simulado, tokens, consulta, 5000 filas en < 1 s | **296 passed** (297 tras la convergencia) |
| 2026-11-20 | 006 | vitest y typecheck | **59 passed**; OK |
| 2026-11-20 | 006 | Migración 0006 (`upgrade`, `downgrade` y `upgrade`) e importación de los CSV reales | 63/205/224 (SC-001) |
| 2026-11-20 | 006 | `verificar-clasificaciones.mjs` (2026 reales, búsqueda sin tildes, paginación, filtro, dorsal repetido, alta, sustitución, prueba clasificada no borrable, limpieza) | 11/11 OK |
| 2026-11-20 | 006 | Capturas de `/clasificaciones/2026` a 1440 y 360 px | Estilo aprobado; sin desbordamiento |
| 2026-11-20 | 006 | Regresión: rutas 42/42, evento y carreras 16/16, inscripciones 16/16, acceso 7/7 | OK |
| 2026-11-20 | 006 | `/speckit-converge` | 1.ª pasada: T014 (limpieza de importaciones caducadas) resuelta, 297 pytest; 2.ª pasada: Converged |
| 2026-11-20 | 007 | `analyze` sin hallazgos; pytest | **310 passed** |
| 2026-11-20 | 007 | vitest y typecheck | **60 passed**; OK |
| 2026-11-20 | 007 | Migración 0007 e `importar-inicial` sobre la base existente | 2 noticias importadas en el orden esperado |
| 2026-11-20 | 007 | `verificar-noticias.mjs` (existentes, borrador, publicación con imagen, HTML como texto, 409, retirada y borrado) | 7/7 OK |
| 2026-11-20 | 007 | `/speckit-converge` (después del merge; corregido en la misma sesión) | 1.ª pasada: T009 (noticia sin imagen → paisaje de reserva) verificada 8/8; 2.ª pasada: Converged |
| 2026-11-20 | 008 | `analyze` sin hallazgos; pytest | **320 passed** |
| 2026-11-20 | 008 | vitest y typecheck | **61 passed**; OK |
| 2026-11-20 | 008 | Migración 0008 e importación de los 3 álbumes | OK |
| 2026-11-20 | 008 | `verificar-galeria.mjs` (históricos, filtro, álbum con 2 fotos, publicación con `alt`, visor con 10 Tab dentro, flechas, Escape y foco devuelto, quitar foto, borrar) | 6/6 OK |
| 2026-11-20 | 008 | Desbordamiento a 4 anchos (`/galeria`, álbum, `/`, `/noticias`) y regresión completa | 0; rutas 42/42; 16/16/11/8/7/2 |
| 2026-11-20 | 008 | `/speckit-converge` | Converged a la primera |
| 2026-11-20 | 009 | `analyze` sin hallazgos; ruff; pytest (PostgreSQL real) | **329 passed** |
| 2026-11-20 | 009 | vitest, typecheck y build | **62 passed**; OK |
| 2026-11-20 | 009 | Migración 0009 e `importar-inicial` sobre la base existente; `restart` de la API | 8 patrocinadores sin web; persisten tras el reinicio |
| 2026-11-20 | 009 | `verificar-entidades.mjs` (8 logos en orden, sin enlace, `object-fit: contain` y ≥150 px a 4 anchos sin desbordamiento; 2 colaboradores con orden, pestaña nueva, cambio de orden, retirada, patrocinadores intactos, borrado) | 10/10 OK |
| 2026-11-20 | 009 | Regresión: rutas 42/42, admin 2/2, acceso 7/7, subida 2/2, evento 16/16, inscripciones 16/16, clasificaciones 11/11, noticias 8/8, galería 6/6, respaldo con la API detenida 3/3 | OK |
| 2026-11-20 | 011 | Decisiones del propietario P4 (contraste AA) y P5 (`/pantallas` retirada en producción); `analyze`: 0 críticos/HIGH, 1 MEDIUM y 2 LOW corregidos | OK |
| 2026-11-20 | 011 | Experimento con caddy:2.11 (`httpInclude`, `httpError` y `file_server { status }`; comportamiento con 404 y con la API caída) | Base del diseño R1 |
| 2026-11-20 | 011 | pytest (PostgreSQL real y S3 con moto): `/api/meta`, errores en español, `limpiar-archivos`, `borrar` en S3; con `httpx2` | **379 passed, 0 avisos** |
| 2026-11-20 | 011 | vitest (plantilla de Caddy, marca 404, metadatos), typecheck, `tsc --noUnusedLocals` y build | **72 passed**; OK |
| 2026-11-20 | 011 | `verificar-cierre.mjs` (estados de 16 rutas, metadatos propios, SPA en 404, `/admin`, API caída, CSP en 16 páginas + 7 del panel con subida, CSP de `/media`, `/pantallas` en los dos modos) | 7/7 OK |
| 2026-11-20 | 011 | `verificar-accesibilidad.mjs` (axe WCAG 2.1 A/AA, 17 rutas a 360/1440; desbordamiento a 320/340/360/768/1024/1440) | 0 incumplimientos; 0 desbordamientos |
| 2026-11-20 | 011 | Capturas antes y después (44): P4 solo cambia botones, el bloque naranja de la portada y el subrayado del pie; fuentes WOFF2 sin diferencias de píxeles | OK |
| 2026-11-20 | 011 | `infra/scripts/verificar-copia.sh` | 16 tablas y 42 archivos idénticos tras restaurar |
| 2026-11-20 | 011 | Ensayo de despliegue independiente (clon limpio, `trail-ensayo`, 8090, restauración sobre una base nueva) | Web, panel, clasificaciones 63/205/224, metadatos y archivos correctos; retirado sin tocar desarrollo |
| 2026-11-20 | 011 | `compose.produccion.yaml config` sin variables / con variables | Falla nombrando la variable / 80, 443, `COOKIE_SECURE=true`, `PANTALLAS=no` |
| 2026-11-20 | 011 | Regresión: rutas 42/42 (`/pantallas` activas y retiradas), admin 2/2 (los dos modos), acceso 7/7, subida 2/2, evento 16/16, inscripciones 16/16, clasificaciones 11/11, noticias 8/8, galería 6/6, entidades 10/10, reglamento y contacto 7/7, respaldo 3/3 | OK |
| 2026-11-20 | 012 | US1 (P6): `verificar-fotos.mjs` contra la referencia previa (180 fotos, 5 anchos, públicas, panel y álbum temporal) | 180/180 completas; marcos idénticos; relleno donde procede; logotipos, visor y vista previa sin cambios |
| 2026-11-20 | 012 | vitest (`fondoFoto`), axe y desbordamiento, capturas y regresión (rutas, cierre, galería, noticias, subida) | 75 passed; 0 incumplimientos; 0 desbordamientos; 42/42, 7/7, 6/6, 8/8, 2/2 |
| 2026-11-20 | 012 | US2: pytest (orígenes IDN; acceso con dominio escrito con «ñ») | 389 passed |
| 2026-11-20 | 012 | US2: ensayo de producción con HTTPS desde un clon limpio siguiendo `docs/operacion.md` §12 (`trail-prod-ensayo`, `SITE_ADDRESS=trailpeñasagra.localhost`) | HTTP→HTTPS 308; `www` 301 (conserva ruta y consulta); certificados para el dominio y `www` en *punycode*; HSTS; CSP; 404 reales; `/pantallas` 404; `/api/docs` 404; clasificaciones 63/205/224 |
| 2026-11-20 | 012 | US2: panel por HTTPS en el ensayo (Chromium) | Acceso con cookies `Secure`/`HttpOnly`/`SameSite=Strict`, guardado real (restaurado), subida, cierre de sesión, 0 violaciones de CSP; la redirección `www` también en el navegador |
| 2026-11-20 | 012 | US2: regresión local tras el cambio del Caddyfile | Rutas 42/42, cierre 7/7, acceso 7/7, fotos 180/180 |
| 2026-11-21 | 012 | US3 (P7): `verificar-logo.mjs` contra la referencia previa (6 rutas × 15 anchos, incluidos los dos lados de cada cambio de diseño, y la barra del panel con `/pantallas` en local) | 90/90: logotipo completo y sin deformar, sin texto de marca; cabecera, navegación, INSCRIPCIONES y menú con 0 px de diferencia; pie y panel iguales; variantes de 25 y 39 KB; densidad 2 con resolución suficiente |
| 2026-11-21 | 012 | US3: axe y desbordamiento; capturas antes y después (44) | 0 incumplimientos; 0 desbordamientos; solo cambia la cabecera. A 1440 px, el icono del pie (mismo `logo1.webp`) se reescala distinto (máximo 36/255 en 55 × 29 px, imperceptible) porque ya no comparte la imagen decodificada con la cabecera |
| 2026-11-21 | 012 | US3: logotipo que no carga (petición abortada, 360 y 1440 px) | Cabecera con la misma altura, INSCRIPCIONES en su sitio, enlace a la portada con su nombre accesible; favicon sin cambios (`logo1.webp`) |
| 2026-11-21 | 012 | US3: regresión (vitest, typecheck, build, rutas, cierre, fotos) | 75 passed; OK; 42/42; 7/7; 100/100 fotos sin el panel |
| 2026-11-21 | 012 | US4 (P8): `verificar-logo.mjs` contra una referencia previa nueva (`pie-antes-012.json`, 6 rutas × 15 anchos y barra del panel con `/pantallas` en local) | Cabecera con 0 px de diferencia; logotipo del pie completo, sin deformar y no más ancho que la marca anterior ni que su columna; columnas 2.ª–4.ª con la misma `x` y el mismo ancho; bajada máxima de 22,8 px (= lo que crece la marca); 0 desbordamientos; variantes de 17,6 y 27,3 KB; densidad 2 correcta; contraste naranja 5,52:1 y blanco 16,24:1; panel sin cambios |
| 2026-11-21 | 012 | US4: axe y desbordamiento; capturas (44) y revisión visual del pie a 360, 768, 1024 y 1440 px | 0 incumplimientos en 17 rutas; 0 desbordamientos; solo cambia el pie |
| 2026-11-21 | 012 | US4: logotipo del pie que no carga (petición abortada, 360 y 1440 px) | Mismo hueco (74,8 px) y párrafo en el mismo sitio; enlace a la portada con su nombre accesible |
| 2026-11-21 | 012 | US4: regresión (vitest, typecheck, build, rutas, cierre, fotos) | 75 passed; OK; 42/42; 7/7; 100/100 fotos sin el panel |
| 2026-11-21 | 012 | US5 (P9): `tests/pie.test.tsx` (13 rutas públicas, incluida una inexistente), antes y después del cambio | Antes: 13 fallos (frase anterior con enlace). Después: 13 passed |
| 2026-11-21 | 012 | US5: `verificar-logo.mjs --comparar` ampliado con la línea inferior del pie (6 rutas × 15 anchos y barra del panel con `/pantallas` en local) | Con la versión previa detecta la frase anterior. Con la nueva: frase correcta, sin enlaces, mismo estilo, sin restos; cabecera con 0 px de diferencia y pie como en la US4; panel sin cambios |
| 2026-11-21 | 012 | US5: axe y desbordamiento; 44 capturas, comparadas píxel a píxel con las de la US4 y revisión visual del pie a 360, 768 y 1440 px | 0 incumplimientos en 17 rutas; 0 desbordamientos; solo cambia la línea inferior del pie y ninguna página cambia de alto |
| 2026-11-21 | 012 | US5: regresión (vitest, typecheck, build, rutas, cierre, fotos) | 88 passed; OK; 42/42; 7/7; 100/100 fotos sin el panel |
| 2026-11-21 | 012 | US6 (P10): `tests/podio.test.tsx` (puestos 1–3, empate, vista previa y sin puestos), antes y después del cambio | Antes: 2 fallos. Después: 3 passed |
| 2026-11-21 | 012 | US6: `verificar-podio.mjs` contra una referencia previa (`podio-antes-012.json`; `/clasificaciones/2026` a 320, 360, 768, 1024 y 1440 px, 8 primeras filas de las 3 tablas) | Con la versión previa, 136 problemas. Con la nueva: 45 filas del podio con su fondo, su franja y su medalla; 75 filas sin cambios; filas y tablas con 0 px de diferencia; contraste mínimo de 11,62:1 (texto) y 5,68:1 (medallas). La búsqueda del ganador conserva el oro; el filtro «Femenino» no colorea las primeras filas |
| 2026-11-21 | 012 | US6: axe y desbordamiento; 44 capturas comparadas píxel a píxel con las de la US5; revisión visual de la tabla a 360 y 1440 px | 0 incumplimientos en 17 rutas; 0 desbordamientos; solo cambian las 4 capturas de clasificaciones, con el mismo alto |
| 2026-11-21 | 012 | US6: regresión (vitest, typecheck, build, rutas, cierre, fotos) | 91 passed; OK; 42/42; 7/7; 100/100 fotos sin el panel |
| 2026-11-21 | 012 | US7 y US8: `verificar-panel.mjs` contra una referencia previa (`panel-antes-012.json`; acceso a 7 anchos; barra lateral en 8 ventanas de 1440×900 a 360×480, con el menú de móvil abierto) | Con la versión previa, 66 problemas: opciones y «Cerrar sesión» inalcanzables, rueda que mueve la página y marca antigua. Con la nueva: 7 ventanas con desplazamiento y todo alcanzable con el teclado y con la rueda, sin mover la página; 1 sin él, como antes; «Ajustes» a la vista; sin desplazamiento horizontal; logotipo oficial con «ADMINISTRACIÓN»; barra, contenido y formulario en su sitio (bajada máxima de 28,8 px); densidad 2 correcta; axe 0 en la barra lateral |
| 2026-11-21 | 012 | US8: `verificar-logo.mjs --comparar` (con `/pantallas` en local) | Cabecera y pie públicos con 0 px de diferencia tras extraer `LogoImg`; barra del panel con el logotipo oficial |
| 2026-11-21 | 012 | US7 y US8: `verificar-acceso.mjs`, `verificar-admin.mjs`, axe (17 rutas) y 44 capturas comparadas con las de la US6 | Todo correcto; 0 incumplimientos; 0 desbordamientos; 0 capturas públicas cambian |
| 2026-11-21 | 012 | US8: logotipo que no carga (petición abortada) en el acceso y en el panel | Enlaces con su nombre accesible; «ADMINISTRACIÓN» visible |
| 2026-11-21 | 012 | US7 y US8: axe con la sesión iniciada en todo el panel (1440×560 y 360×640) | 0 en la barra lateral. En el contenido, contraste previo: cabeceras de «Últimas noticias» a 3,39:1 y pie del panel a 2,66:1 (corregido en la US9) |
| 2026-11-21 | 012 | US7 y US8: regresión (vitest, typecheck, build, rutas, cierre, fotos con el panel) | 91 passed; OK; 42/42; 7/7; 180/180 fotos con el panel |
| 2026-11-21 | 012 | US9: `verificar-panel-aa.mjs` (axe con la sesión iniciada: 22 rutas × 360/1024/1440 px y 3 estados de guardado, con las escrituras interceptadas), antes y después del cambio | Antes: 222 incumplimientos en 69 vistas (2 defectos: cabeceras de tabla a 3,40:1 y pie del panel a 2,67:1). Después: 0 en 69 vistas; 3 escrituras interceptadas; datos sin cambios en la API |
| 2026-11-21 | 012 | US9: capturas del panel antes y después (6 pantallas a 1440 y 360 px) | Solo cambian la fila de cabeceras de la tabla y el pie, sin cambios de tamaño, más 1 píxel de rasterizado del logotipo (2/255) |
| 2026-11-21 | 012 | US9: regresión (`verificar-panel`, axe público, vitest, typecheck, rutas, cierre) | OK; 0 incumplimientos en 17 rutas; 91 passed; OK; 42/42; 7/7 |
| 2026-11-21 | 012 | US10 (P12): pytest de la consulta (5 nuevas: sexo, filtro de sexo, categoría, búsqueda, sin sexo) y vitest `podio.test.tsx` (16), antes y después | Antes: `KeyError: 'podium'` y `rangosPodio` inexistente. Después: pytest 394 passed y vitest 104 passed |
| 2026-11-21 | 012 | US10: `verificar-podio.mjs` contra un oráculo que lee todas las páginas de la API (5 anchos, y a 1440 y 360 px con «Femenino», «Masculino», «Senior F» y la búsqueda de la campeona en las 3 pruebas) | Antes: 326 problemas (sin podio femenino y con la medalla). Después: 18 filas sin filtros (3 + 3 por prueba) y 11 casos con filtro o búsqueda correctos; 144 filas del podio con su etiqueta; contraste mínimo 5,68:1; sin desbordamientos. Información: 5 filas que no son del podio cambian de salto de línea a 1024 y 1440 px |
| 2026-11-21 | 012 | US10: `verificar-clasificaciones`, axe público (17 rutas), `verificar-panel-aa` (69 vistas), capturas, rutas, cierre y fotos | Todo correcto. Capturas: cambian las 4 de clasificaciones (podio) y las 8 de inicio y noticias, por la noticia despublicada a las 15:52, no por el código |
| 2026-11-22 | 012 | US11 (P13): revisión ortográfica de 56 vistas (Playwright, escrituras abortadas) y de los mensajes de `frontend/src` y `backend/app`, con diccionario español y revisión a mano | 6 tipos de error (research R11); contenidos de la organización sin faltas |
| 2026-11-22 | 012 | US11: vitest `ortografia.test.tsx` (17) y pytest (5 nuevas en `test_csv.py` y `test_meta.py` ajustada), antes y después | Antes: módulo inexistente y «category» en el error. Después: vitest 121 passed y pytest 399 passed; ruff correcto |
| 2026-11-22 | 012 | US11: `verificar-titulo.mjs` a 320/360/768/1024/1440 px contra `capturas/titulo-antes-012.json` | Antes: falla (sin Ñ). Después: «TRAIL PEÑASAGRA» en Barlow Condensed, mismo tamaño y color, caja con 0 px de diferencia, sin desbordamiento; virgulilla a 0,7–1,4 px de «TRAIL», sin invadirla |
| 2026-11-22 | 012 | US11: segunda revisión, axe público (17 rutas) y del panel (69 vistas), capturas (44), rutas, cierre, respaldo y evento y pruebas | Ningún error de la lista; axe 0; capturas: solo cambian la virgulilla (dentro de la caja del título) y el contacto. Rutas: 40/42; fallan `/noticias` y `/noticias/proxima-edicion` porque la noticia sigue despublicada (dato, no código) |
| 2026-11-22 | 012 | US12: `deploy.sh` con `bash -n` y `shellcheck` | Sin avisos (dos notas intencionadas, anotadas en el script) |
| 2026-11-22 | 012 | US12: ensayo local (bash 3.2) con un *bare* como origen, un clon limpio, una v2 simulada (Caddy en 80/443 y los CSV) y `xn--trailpeasagra-okb.localhost` | 1.ª ejecución: v2 parada, 63/205/224, login de `organizacion` 200 (otra contraseña 401), 11 comprobaciones OK. 2.ª: copia previa, sin importación ni cuenta. Actualización: relanzado. Fallo forzado (`DEPLOY_ESPERA=0`): la v2 vuelve a responder y la v3 queda parada con sus 3 volúmenes. Cron simulado: otras tareas intactas, una sola línea; la copia se ejecuta y borra las de más de 14 días. Al retirar el ensayo, el Docker de desarrollo sigue intacto |
| 2026-11-20 | 011 | `/speckit-converge` | 1.ª pasada: T022 (cierre en ROADMAP y estado) y T023 (`research` R3 alineado con `verificar-copia.sh`); 2.ª pasada: Converged |
| 2026-11-20 | 010 | `analyze`: 0 críticos/HIGH; 1 MEDIUM (captura de referencia de SC-005) y 2 LOW corregidos antes de implementar | OK |
| 2026-11-20 | 010 | ruff; pytest (PostgreSQL real): reglamento de 200 000 caracteres, CRLF, respaldo, versión compartida, contacto válido/no válido, alta concurrente, importación sin pisar datos, 405 | **355 passed** (tras la convergencia) |
| 2026-11-20 | 010 | vitest (persistencia y usuario de Instagram), typecheck y build | **69 passed**; OK |
| 2026-11-20 | 010 | Migración 0010 e `importar-inicial` sobre la base existente | Reglamento 2026 y contacto importados |
| 2026-11-20 | 010 | SC-005: texto de `/reglamento`, `/contacto`, `/inscripciones` y `/` (contenido, pie y enlaces) antes y después | Idéntico |
| 2026-11-20 | 010 | `verificar-reglamento-contacto.mjs` (referencia 2026, edición en la edición actual sin tocar 2026, validación sin éxito simulado, contacto en todas las ubicaciones, `mailto`, reinicio, restauración) | 7/7 OK |
| 2026-11-20 | 010 | `/speckit-converge` | 1.ª pasada: T019 (respaldo a la semilla sin reglamento en ninguna edición, con prueba y documentado); 2.ª pasada: Converged |
| 2026-11-20 | 010 | `verificar-acceso.mjs` (paso 4: error real del servidor en `/admin/ajustes`) y regresión: rutas 42/42, admin 2/2, subida 2/2, evento 16/16, inscripciones 16/16, clasificaciones 11/11, noticias 8/8, galería 6/6, entidades 10/10, respaldo 3/3 | OK |
| 2026-11-20 | 009 | Revisión durante la verificación: el error de la web de una entidad decía «álbum externo» | Corregido (`logotipo`, `web de la entidad`) con prueba |
| 2026-11-20 | 007 | Desbordamiento a 4 anchos en `/`, `/noticias` y el detalle; captura de la portada | 0 desbordamientos; cuadrícula aprobada para varias noticias |
| 2026-11-20 | 007 | Regresión: rutas 42/42, evento y carreras 16/16, inscripciones 16/16, clasificaciones 11/11, acceso 7/7 | OK (`verificar-acceso` pasa a usar `/admin/reglamento` como sección sin persistencia; se borraron 2 borradores de prueba creados por la versión anterior del script) |
| 2026-12-20 | 013–025 | Planificación del Área Peñasagra: enlaces relativos de `docs/socios/`, `docs/ROADMAP.md` y `CLAUDE.md` (script) | **98 enlaces, 0 rotos** |
| 2026-12-20 | 013–025 | Coherencia: las 31 tablas del glosario de `BASE_COMUN.md` aparecen en la ficha de su feature; las 13 fichas tienen los 14 apartados y el texto para `/speckit-specify` | OK, sin faltas |
| 2026-12-20 | 013–025 | Hechos del código citados en las fichas (`_sustituir` l.143, `borrar`, `CLAVE_SEGURA`, `RUTAS_NOINDEX` l.67, cabeza Alembic `0010`, último ajuste A-009) contrastados con `grep` | Coinciden |
| 2026-12-20 | 013–025 | vitest `ortografia.test.tsx` y `git status` | **17 passed**; solo cambian documentos y la constitución (sin código) |
| 2026-12-20 | 013 | Base (T032): pytest completo contra PostgreSQL | **430 passed** (399 + 31 nuevas: migración, correo, aislamiento) |
| 2026-12-20 | 013 | Base: ruff `check` y `format --check` | Correcto; 131 archivos formateados |
| 2026-12-20 | 013 | Base: vitest, typecheck y build | **218 passed** (121 + 97 del área y su ortografía); fragmento principal 298,66 kB, área aparte (8,21 kB + 2,21 kB CSS) |
| 2026-12-20 | 013 | Base: `alembic upgrade head` en local, `/api/ready` y `worker` | `0011_area_cuentas`; `disponible`; `procesos.correos` con último intento y éxito, sin error |
| 2026-12-20 | 013 | Base: `curl` con `AREA_ACTIVA=si` | `/area-penasagra`, `/`, `/acceso`, `/perfil` → 200 con `noindex` y `Referrer-Policy: no-referrer`; `/xyz` y `/acceso/otro` → 404; `/carreras` conserva `strict-origin-when-cross-origin`; `robots.txt` con `Disallow: /area-penasagra` |
| 2026-12-20 | 013 | Base: `curl` con `AREA_ACTIVA=no` | Las cuatro rutas del área → 404; `/api/session` → `area:false`; `/api/area/sesion` y `/api/admin/area/resumen` → 404 `{"error":"No encontrado."}` |
| 2026-12-20 | 013 | US1: `test_area_registro.py` | **18 passed**: alta sin verificar con su enlace (48 h, solo la huella), correo existente con la misma respuesta y aviso, 9 validaciones en 400 con su campo, Origin y área apagada, 429 al undécimo intento, límite que sobrevive al acceso del panel, la cuenta no entra en `/api/login`, carrera con dos conexiones (una cuenta) y tiempos con diferencia media < 100 ms (SC-002) |
| 2026-12-20 | 013 | US1: pytest completo, ruff, vitest, typecheck y build | **448 passed**; ruff correcto; **227 passed**; área 16,14 kB aparte, fragmento principal 298,67 kB |
| 2026-12-20 | 013 | US1: `verificar-area-cuentas.mjs` | **7/7 OK**: errores por campo con foco en el primero, «Mostrar/Ocultar», alta con correo en Mailpit en 4,0 s (SC-001), alta repetida con la misma respuesta y aviso, cada correo una sola vez, sin peticiones a otros orígenes y datos como estaban (base y Mailpit a 0) |
| 2026-12-20 | 013 | US2: `test_area_tokens.py` | **16 passed**: un solo uso, caducado, cuatro formas de enlace no válido sin error interno, campo «enlace», el reenvío invalida el anterior, cuenta suspendida o de baja, `ya_verificado`, reenvío uniforme (solo la cuenta pendiente recibe), correo obligatorio sin sesión, sesión con CSRF, límites (30 por IP; 5 por correo; 20 por IP) y tiempos con diferencia media < 100 ms (SC-002) |
| 2026-12-20 | 013 | US2: pytest completo, ruff, vitest y build | **464 passed**; ruff correcto; **251 passed**; fragmento principal 298,67 kB (sin cambios) |
| 2026-12-20 | 013 | US2: `verificar-area-cuentas.mjs` (US1 + US2) | **10/10 OK**: el enlace verifica y desaparece de la URL, segundo uso «ya se ha usado» con reenvío, el reenvío invalida el anterior y el nuevo verifica; datos como estaban |
| 2026-12-20 | 013 | Base: Playwright en `/area-penasagra` | Carga el fragmento y su CSS bajo la CSP sin errores (solo el 404 esperado de `/api/area/sesion` hasta US3); `networkidle` alcanzado |
| 2026-12-20 | 013 | US3: `test_area_acceso.py` y `test_area_aislamiento.py` | **45 passed**: cookies con sus atributos (30 días, HttpOnly y SameSite=Strict), el mismo 401 con correo inexistente, contraseña incorrecta, vacía o de 129 caracteres, sin verificar entra (`/yo` con `verificada:false`), suspendida → 403 auditado, el noveno fallo → 429 aunque haya un acierto entre medias, contadores del corredor y del panel separados, sesión de más de 30 días rechazada, cierre que revoca y borra las cookies, CSRF reemitido, hash antiguo recalculado y tiempos con diferencia media < 100 ms (FR-009); cookies cruzadas → 401, las dos sesiones conviven, el CSRF de una no vale para la otra, Origin en las cinco escrituras, `/api/content` sin datos del área y diez rutas → 404 JSON con el área apagada |
| 2026-12-20 | 013 | Punto de control del MVP (T056): pytest completo, ruff, vitest, typecheck y build | **502 passed**; ruff correcto (135 archivos); **283 passed**; área 29,97 kB + 3,74 kB de CSS aparte, fragmento principal 298,67 kB (sin cambios) |
| 2026-12-20 | 013 | T056: `verificar-area-cuentas.mjs` (US1–US3) | **22/22 OK**: perfil sin sesión → acceso → perfil, mensaje genérico con foco en la contraseña, inicio con saludo, resumen, «Hazte socio» y cinco destinos, 6 destinos ajenos → inicio del área, sesión caducada con regreso, «Reintentar», carga, cuenta sin verificar (aviso y perfil denegado), corredor y panel conviven, orden de foco en Acceso y Registro, axe 0 y sin desbordamiento en 7 vistas a 360/768/1024/1440 px, sin peticiones a otros orígenes y datos como estaban |
| 2026-12-20 | 013 | T056: `verificar-rutas.mjs` y `verificar-accesibilidad.mjs` | Rutas 40/42: fallan `/noticias` y `/noticias/proxima-edicion` por la noticia despublicada el 2026-11-21 (dato conocido, no regresión). axe 0 en 17 rutas y sin desbordamiento a 6 anchos |
| 2026-12-20 | 013 | T056: `curl` con `AREA_ACTIVA=no` y vuelta a `si` | Apagada: `/api/area/sesion`, `/area-penasagra`, `/acceso` y `/perfil` → 404, `/api/session` → `area:false`. Encendida de nuevo: 200 |
| 2026-12-20 | 013 | US4: `test_area_tokens.py` (recuperación) | **16 passed** más: respuesta uniforme con cuenta activa, suspendida, de baja o inexistente (solo la activa recibe; enlace de 1 h), restablecer cambia la contraseña, cierra las dos sesiones abiertas, verifica el correo, audita y avisa; enlace usado o caducado sin cambios; solo vale el último; P20 sin gastar el enlace; el enlace sigue a la cuenta aunque cambie su correo; cuenta suspendida o de baja; límites de envío compartidos con el reenvío y de verificación; tiempos con diferencia media < 100 ms (SC-002) |
| 2026-12-20 | 013 | US4: pytest completo, ruff, vitest, typecheck y build | **518 passed**; ruff correcto; **305 passed**; área 35,29 kB + 4,13 kB de CSS aparte, fragmento principal 298,67 kB (sin cambios) |
| 2026-12-20 | 013 | US4: `verificar-area-cuentas.mjs` (US1–US4), dos pasadas | **27/27 OK** en las dos: petición uniforme, enlace en Mailpit, token fuera de la URL, aviso si no coinciden con el foco en la repetición, «Contraseña cambiada» y aviso por correo, la sesión de otro navegador pasa a «caducada», la antigua no entra y la nueva sí, enlace usado con «Pedir otro enlace», axe 0 y sin desbordamiento en los dos pasos a 4 anchos; datos como estaban |
| 2026-12-20 | 013 | US5: `test_area_perfil.py` | **15 passed**: guardar sube la versión y se ve al recargar; versión vieja → 409 sin sobrescribir; dos conexiones a la vez (bloqueo de la fila) → una guarda y la otra recibe el conflicto; fecha y auditoría de cada consentimiento; 9 datos no válidos → 400 con su campo; sin verificar → 403; sin CSRF u otro Origin → 403 y sin sesión → 401 |
| 2026-12-20 | 013 | US5: pytest completo, ruff, vitest, typecheck y build | **533 passed**; ruff correcto (136 archivos); **322 passed**; área 41,37 kB + 4,81 kB de CSS aparte, fragmento principal 298,67 kB (sin cambios) |
| 2026-12-20 | 013 | US5: `verificar-area-cuentas.mjs` (US1–US5), dos pasadas | **31/31 OK** en las dos: casillas desactivadas de partida, «Cambios guardados» y datos al recargar con la fecha del consentimiento, dos pestañas con conflicto y «Recargar», teléfono no válido con el foco en el campo, axe 0 y sin desbordamiento del perfil a 4 anchos; datos como estaban |
| 2026-12-20 | 013 | US6: `test_area_perfil.py` | **33 passed** (18 nuevas): enlace de 24 h a la nueva y aviso a la antigua solo si estaba verificada; el correo no cambia hasta confirmar; al confirmar, correo nuevo verificado y auditoría sin direcciones; otra cuenta la registró entre medias → 409 con el enlace gastado; dirección ocupada → misma respuesta y sin enlace; contraseña incorrecta → 400 sin encolar y 429 al noveno fallo (compartido con el cambio de contraseña); límite de envíos de la dirección (5) sin gastarlo con contraseñas incorrectas; formato e igual al actual → 400; solo vale el último enlace; sin verificar cambia el correo y queda verificada sin avisar a la mal escrita; cambio de contraseña: esta sesión sigue, la otra → 401 y aviso por correo; 4 casos de 400; sin verificar → 403; CSRF |
| 2026-12-20 | 013 | US6: pytest completo, ruff, vitest, typecheck y build | **551 passed**; ruff correcto (136 archivos); **338 passed**; área 46,33 kB + 4,92 kB de CSS aparte, fragmento principal 298,67 kB (sin cambios) |
| 2026-12-20 | 013 | US6: `verificar-area-cuentas.mjs` (US1–US6), tres pasadas; capturas del perfil a 360 y 1440 px | **37/37 OK** en las tres: contraseña incorrecta con el campo vacío y el foco, sin correo; enlace a la nueva, aviso a la antigua y correo sin cambiar; «Correo cambiado», la nueva entra y la antigua no; contraseña cambiada con la otra sesión en «Tu sesión ha caducado»; «Usar otro correo» con el foco en la dirección nueva; axe 0 y sin desbordamiento del perfil sin verificar a 4 anchos; datos como estaban. Capturas: dos columnas a 1440 px («Tus datos» \| «Correo» y «Contraseña») y una a 360 px |
| 2026-12-20 | 013 | US7: medida del botón en 19 anchos entre 1001 y 1440 px (`/carreras` y `/`) | Botón de 141,4 px con «Área Peñasagra», 83,3 con «Mi área» y 46 compacto, con la altura de INSCRIPCIONES (47,1 px). El texto largo cabe desde 1082 px (hueco 20) y desde 1244 px (hueco 32): forma compacta en 1001–1089 y 1201–1251 px |
| 2026-12-20 | 013 | US7: `verificar-logo.mjs --comparar capturas/logo-antes-013.json` con `AREA_ACTIVA=no`, y `--area` con el área encendida (referencia nueva `capturas/logo-area-013.json`) | Apagada: **0 px** en 90 vistas y área → 404. Encendida: logotipo, cabecera, INSCRIPCIONES y menú con 0 px; navegación desplazada solo lo que ocupa el botón; hueco mínimo respetado (el menor, 34,6 px a 1001 px); compacta a 1001, 1024 y 1201 px; desplegable con «Área Peñasagra» al final de 320 a 1000 px |
| 2026-12-20 | 013 | US7: capturas a 360, 768, 1024 y 1440 px (`capturas/despues-013-apagada` y `capturas/despues-013`) comparadas píxel a píxel con `capturas/antes-013`; desplegable a 360 px | Apagada: 44/44 idénticas. Encendida: 22 idénticas (360 y 768) y 22 que solo cambian en la franja de la cabecera entre el logotipo e INSCRIPCIONES (y 22–90), con el mismo alto; 0 desbordamientos |
| 2026-12-20 | 013 | US7: vitest, typecheck, build, `verificar-rutas`, `verificar-accesibilidad` y `verificar-area-cuentas.mjs` (US1–US7) | **344 passed**; OK; fragmento principal 301,20 kB (+2,5 kB: acceso, pista e icono) y área 45,18 kB; rutas 40/42 (los dos fallos conocidos de `proxima-edicion`); axe 0 y sin desbordamiento en 17 rutas; **40/40 OK**: «Área Peñasagra» sin sesión e INSCRIPCIONES con su destino, «Mi área» con texto, compacta y en el desplegable, y cambio de rótulo al cerrar la sesión en otra pestaña |
| 2026-12-20 | 013 | US8: pytest (`tests/test_area_admin.py`, 49 casos nuevos) y ruff | **600 passed**; ruff correcto (137 archivos) |
| 2026-12-20 | 013 | US8: vitest, typecheck y build | **354 passed** (10 nuevos: barra lateral, vista de diseño sin datos, resumen, lista con paginación, ficha sin secretos, conflicto, diálogo y auditoría); OK; fragmento principal 302,26 kB (+1,06 kB: grupo de la barra lateral) y panel del área 24,93 kB aparte |
| 2026-12-20 | 013 | US8: `verificar-area-cuentas.mjs` (US1–US8) | **51/51 OK**: grupo en la barra lateral; búsqueda sin distinguir mayúsculas y filtros; ficha sin contraseña ni enlaces; suspender con el foco atrapado y motivo obligatorio (sesión del corredor → 401, acceso → 403); 409 con dos pestañas y «Recargar la ficha»; Esc devuelve el foco; reactivar; reenviar con enlace nuevo en Mailpit; auditoría con quién y motivo; resumen igual que la base; sesión de corredor → 401 en el panel; axe 0 y sin desbordamiento en 4 vistas y el diálogo a 4 anchos; datos como estaban |
| 2026-12-20 | 013 | US8: `verificar-panel-aa.mjs` y `verificar-panel.mjs --comparar capturas/panel-antes-013.json` (encendida y con `AREA_ACTIVA=no`) | axe 0 en 81 vistas (26 rutas, 3 de ellas del área). Encendida: las once opciones anteriores, la barra, el contenido y el logotipo sin moverse; el grupo añade sus tres opciones al final y las 8 ventanas pasan a desplazarse, con todo alcanzable. Apagada: igual que antes (7 ventanas con desplazamiento y 1 sin él) y el área → 404 |
| 2026-12-21 | 013 | US9: pytest (`tests/test_area_perfil.py`, 6 casos nuevos de baja) y ruff | **606 passed**; ruff correcto (137 archivos). Las pruebas buscan en la base cualquier dato personal que quede tras la baja (cuenta, cola y auditoría) |
| 2026-12-21 | 013 | US9: vitest, typecheck y build | **366 passed** (sección y diálogo de baja, y «Cuenta n.º <id>» en el panel); OK; fragmento principal 302,27 kB, área 44,51 kB y panel del área 23,83 kB aparte |
| 2026-12-21 | 013 | US9: `verificar-area-cuentas.mjs` (US1–US9) | **57/57 OK**: diálogo con el foco en la contraseña, atrapado dentro y Esc lo devuelve; axe 0 y sin desbordamiento con el diálogo abierto a 4 anchos; sin contraseña o con una incorrecta, error junto al campo y la cuenta igual; baja → vuelta a `/` con «Área Peñasagra», la otra sesión → 401 y el acceso → 401; fila anonimizada en la base y en el panel, sin acciones y con la baja y su motivo en la auditoría (axe 0); el mismo correo crea otra cuenta; datos como estaban |
| 2026-12-21 | 013 | US10: pytest (`tests/test_correo.py`, 8 casos nuevos: `correo-prueba` en la cola, con `--ya` y sus tres fallos; SIGTERM real a mitad de un lote; rechazo 550 de un SMTP simulado que repite la dirección; fallo inesperado) y ruff | **614 passed**; ruff correcto (137 archivos). El rechazo queda `fallido` con «Error permanente: SMTPRecipientsRefused (código 550)» y figura en el resumen del panel sin la dirección ni la contraseña del SMTP; tras la señal, los tres correos salen y ninguno queda en `enviando` |
| 2026-12-21 | 013 | US10: `verificar-area-worker.mjs` en Compose (T099; unos 2 min) | **5/5 OK**: con el `worker` parado el correo espera y no llega nada; al arrancarlo, un solo mensaje y `procesos` con el último éxito; con Mailpit en pausa, «Error temporal: SMTPServerDisconnected» y reintento a 60 s, y al volver sale una vez (2 intentos); `correo-prueba` en la cola y con `--ya`, uno de cada en el buzón; ningún correo cerrado conserva datos; datos como estaban y Mailpit sin reiniciar (buzón intacto) |
| 2026-12-21 | 013 | US10: `deploy.sh` con shellcheck 0.12.0, `bash -n` en bash 3.2 y los fragmentos nuevos ejecutados con `/bin/bash` 3.2 | shellcheck correcto (tras corregir SC2337); área sin definir, `no`, `quizá` (error), `si` sin correo (error con las 3 variables), `si` con SMTP sin servidor (error), `si` completo con y sin comillas (pasa); `CAMBIAR` en un valor (error) y solo en un comentario (pasa); la consulta del `worker` contra la base local → 1 |
| 2026-12-21 | 013 | Pulido (T104) · regresión con el área encendida: pytest, ruff, vitest, typecheck y build; `verificar-rutas`, `verificar-accesibilidad`, `verificar-panel-aa`, `verificar-panel --comparar capturas/panel-antes-013.json`, `verificar-logo --area --comparar capturas/logo-antes-013.json`, `verificar-area-cuentas`, `verificar-cierre` y capturas (`capturas/despues-013` frente a `antes-013`) | **614 passed**; ruff correcto; **366 passed**; OK; fragmento principal 302,27 kB. Rutas 55/57: las del área en 200 con `noindex` y `no-referrer`, y `xyz`, `index.html` y `acceso/otra` en 404 con todas las cabeceras de seguridad; los 2 fallos son los conocidos de `proxima-edicion`. axe 0 y sin desbordamiento en 23 rutas (6 del área); panel axe 0 en 81 vistas y grupo al final sin mover nada; cabecera con 0 px salvo el botón en 90 vistas; **57/57** con los datos como estaban; cierre **7/7** con la configuración restaurada, también el área. Capturas: 22 idénticas y 22 que solo cambian en la franja de la cabecera, con el mismo alto |
| 2026-12-21 | 013 | Pulido (T104) · regresión con `AREA_ACTIVA=no`: `verificar-rutas`, `verificar-logo --comparar capturas/logo-antes-013.json`, `verificar-panel --comparar` y capturas (`capturas/despues-013-apagada`) | Rutas: todo el área y su API en 404 (los 2 fallos conocidos aparte); cabecera y pie con **0 px** en 90 vistas; barra lateral igual que antes (7 ventanas con desplazamiento y 1 sin él); capturas **44/44 idénticas** a `antes-013`. El área vuelve a quedar encendida |
| 2026-12-21 | 013 | Pulido (T103) · cabeceras con `curl` en 10 rutas, antes y después del fragmento `(cabeceras_seguridad)` | Antes: los 404 de `/area-penasagra/*` sin CSP, HSTS, `nosniff`, `X-Frame-Options` ni `Referrer-Policy`, y `/area-penasagra/index.html` en 200. Después: todas las respuestas (200 y 404, web y API) con las cinco cabeceras y sin `Server`; el área con `no-referrer` también en sus 404; `index.html` en 404 |
| 2026-12-21 | 013 | `converge` (T105): spec, plan, research, contratos y tareas frente al código; BASE_COMUN §10 y ficha §11 | *Converged*: 0 hallazgos, sin tareas nuevas. Rutas del corredor 13/13 y del panel 7/7 como en `contracts/`; validador de producción probado (`test_area_aislamiento.py`, tres variables) |
| 2026-12-21 | 013 | Cierre (T106): retirar `verificacion013` y comprobar | `administradores` solo con `admin`; sus 43 sesiones borradas en cascada; 3 archivos de prueba con `subido_por` vacío; `git merge --no-ff` a `main` sin conflictos |
| 2026-12-21 | 014 | Regresión final (T095 y T096; detalle en el punto de continuidad) | pytest **913 passed**; ruff correcto; vitest **606 passed**; typecheck y build (fragmento principal 303,72 kB); navegador 51/51 y 57/57; rutas 70/72 (los 2 fallos conocidos de `proxima-edicion`); axe 0 en 25 rutas y en 90 vistas del panel; cabecera y pie con 0 px; capturas 44/44 idénticas; con el área apagada, todo lo nuevo en 404 y la web y el panel como antes de la 013 |
| 2026-12-21 | 014 | `converge` (T097): spec, plan, research, contratos y tareas frente al código; BASE_COMUN §10 y ficha §11; `curl` al verificador y `docker compose logs api` | *Converged*: 0 hallazgos, sin tareas nuevas. FR-001–FR-055, SC-001–SC-012 y los 14 casos límite con su prueba; el registro de la API escribe `/api/area/verificar/…` y no el código; la clave de límite de la prueba se borró |
| 2026-12-21 | 014 | Cierre (T098): retirar `verificacion014` y comprobar | `administradores` solo con `admin`; sus 173 sesiones borradas en cascada; 1 archivo de prueba más con `subido_por` vacío; base sin cuentas ni socios del área; `git merge --no-ff` a `main` |
| 2026-12-21 | 015 | Base (T005–T026): pytest completo y de los archivos nuevos (`test_pagos_configuracion`, `test_pagos_migracion`, `test_pagos_pasarela`), ruff, vitest, typecheck, build, migración local, `verificar-rutas` con el área encendida y apagada, `deploy.sh` con shellcheck y bash 3.2 | pytest **998 passed** (20 de configuración, 56 de migración con la de la 014 adaptada, 35 de la pasarela); ruff correcto (172 archivos); vitest **650 passed**; typecheck correcto; `index` 304,98 kB (+1,26 kB: las dos opciones nuevas del panel), `Area` 54,24 kB y `AreaAdmin` 74,94 kB; `0012 → 0013_pagos` y `/api/ready` «disponible»; rutas 78/80 encendida y 78/80 apagada (todo el área y `POST /api/stripe/webhook` en 404), los 2 fallos conocidos de `proxima-edicion`; shellcheck sin avisos y seis casos del bloque de pagos correctos |
| 2026-12-21 | 015 | US1 (T028–T036): pytest completo y de `test_pagos_checkout`, `test_membresia_estado`, `test_admin_planes` y `test_carnet`; ruff; vitest, typecheck y build; `verificar-area-pagos.mjs` (US1) y `verificar-area-membresia.mjs` de la 014 como regresión | pytest **1041 passed** (los cuatro archivos, 113); ruff correcto; vitest **700 passed**; typecheck correcto; `index` 304,98 kB (sin cambios), `Area` 63,03 kB. Navegador: sin credenciales, «El alta está temporalmente indisponible» sin botón de pago ni pago creado; el resumen con sus seis datos y sin textos de reembolso; los bloqueos (sin verificar con «Reenviar», suspendida y cuota pagada por delante) a 360, 768, 1024 y 1440 px con axe 0 y sin desbordamiento; «Continuar al pago» en 3 pulsaciones (SC-001); la petición solo lleva `plan` y `renovacion`; con la clave ficticia Stripe rechaza el pago, se ve «No se ha podido iniciar el pago» con «Reintentar» y el pago queda `fallido` sin sesión; sin errores de JavaScript ni peticiones a otros orígenes; API restaurada y datos como estaban. 014: 51/51 |
| 2026-12-21 | 015 | US2 (T038–T043): pytest completo y de `test_pagos_webhook` y `test_correo`; ruff; `verificar-area-pagos.mjs` (US1 y US2) | pytest **1073 passed**: diez avisos iguales en serie y diez a la vez dejan un pago cobrado, una anualidad, un correo y un aviso `procesado` con 1 intento; firma ausente, inválida, de otro secreto, cuerpo alterado, antigua (301 s) o vacía → 400 sin registro; 413 por encima de 256 KiB sin verificar; 503 sin configuración; con `PAGOS_ACTIVOS=no` se procesa; área apagada → 404; un fallo a mitad no deja nada (ni el número de socio) y la repetición lo completa con 2 intentos. Navegador 15/15: el aviso firmado a través de Caddy deja el pago «pagado» con su anualidad, el socio y un correo en Mailpit; repetido, nada más; con la firma alterada o de otro secreto, 400 sin registro |
| 2026-12-21 | 015 | US3 (T045–T050): pytest completo y de `test_pagos_consulta`, `test_pagos_webhook`, `test_area_acceso`, `test_carnet`, `test_membresia_estado` y `test_pagos_checkout`; ruff; vitest, typecheck y build; `verificar-area-pagos.mjs` (US1, US2 y US3); `verificar-area-membresia.mjs` y `verificar-area-cuentas.mjs` como regresión | pytest **1097 passed** (los seis archivos, 108; un aviso de pydantic sobre el alias `q` en la prueba de diez avisos a la vez, del arranque concurrente de la aplicación, no del código nuevo); ruff correcto; vitest **740 passed**; typecheck correcto; `index` 304,97 kB, `Area` 71,51 kB. Navegador 24/24: el inicio con un pago sin terminar enlaza «Consultar el estado» a su resultado; «Verificando el pago» en `aria-live="polite"` sin activar nada; tras el aviso firmado, «Pago confirmado» en 0,8 s con el n.º 0004 y la vigencia; «Sigue pendiente de confirmar» tras 11 consultas con el reloj simulado; `cancelado=1` con una sola consulta y el pago sin cambios; un pago ajeno y `?pago=abc` dan «No encontramos ese pago»; la vuelta desde otro origen se ve con sesión y, sin ella, entra y vuelve a `?pago=…&cancelado=1`; una renovación sin terminar muestra el carnet y «Consultar el estado»; axe 0 y sin desbordamiento a 360, 768, 1024 y 1440 px; datos y API como estaban. 014: 51/51; 013: 57/57 |
| 2026-12-21 | 015 | US4 (T052–T055): `test_pagos_consulta` (renovación), vitest del resumen y `verificar-area-pagos.mjs` (US1–US4) | 5 casos nuevos correctos (encadenada con 0 s y el mismo número, tras caducar y con la vigente revocada desde la confirmación, alta tras un alta manual con correo de renovación, renovación sin vigente); vitest 741; navegador 26/26: el resumen de un socio vigente con «El <fin>, cuando termina tu anualidad vigente.» y, tras el aviso, la vigencia nueva con el mismo número y el correo `cuota_renovacion` |
| 2026-12-21 | 015 | Punto de control del MVP (T056): pytest completo, ruff, vitest, typecheck, build, `verificar-area-pagos.mjs`, `verificar-area-membresia.mjs`, `verificar-area-cuentas.mjs` y `verificar-rutas.mjs` con el área encendida y apagada | pytest **1102 passed** (2 avisos de pydantic sobre un alias en las pruebas con varios hilos a la vez); ruff correcto (175 archivos); vitest **741 passed**; `index` 304,97 kB, `Area` 71,51 kB; pagos 26/26, membresía 51/51, cuentas 57/57; rutas 82/84 encendida (Mi membresía y el resultado 401, el inicio del pago 403, el webhook sin firma 503) y 82/84 apagada (todo el área, la API nueva y el webhook en 404); los 2 fallos son los conocidos de `/noticias` |
| 2026-12-21 | 015 | US5 (T058–T062): `test_pagos_consulta` (Mis pagos y la tabla de estados), pytest completo, ruff, vitest, typecheck, build, `verificar-area-pagos.mjs` (US1–US5), `verificar-area-membresia.mjs`, `verificar-area-cuentas.mjs` y `verificar-rutas.mjs` | `test_pagos_consulta` 52 passed (23 nuevas); pytest **1112 passed** antes de los 13 casos de la tabla (1 aviso de pydantic de las pruebas con varios hilos); ruff correcto (175 archivos); vitest **760 passed**; `index` 304,97 kB, `Area` 75,44 kB; pagos 30/30 (20 de 23 pagos, «Más antiguos» con 3 y el foco en el título, recibo en otra pestaña, vacío desde Mi membresía, axe 0 y sin desbordamiento a los cuatro anchos); membresía 51/51; cuentas 57/57; rutas 83/85 con `/api/area/yo/pagos` → 401 (los 2 fallos conocidos de `/noticias`) |
| 2026-12-21 | 015 | US6 (T064–T071): `test_pagos_anular`, `test_pagos_revision`, `test_cli`, pytest completo, ruff, vitest, typecheck, build, `verificar-area-pagos.mjs` (US1–US6), `verificar-area-membresia.mjs`, `verificar-area-cuentas.mjs` y `verificar-rutas.mjs` | 33 pruebas nuevas (anular 26, revisión 5, CLI 2); pytest **1158 passed** (1 aviso de pydantic de las pruebas con varios hilos); ruff correcto (177 archivos); vitest **781 passed**; `index` 304,97 kB, `Area` 79,85 kB; pagos 38/38 (Mi membresía con el pago abierto y el diálogo a los cuatro anchos, foco atrapado y Esc, «Continuar el pago» a la página sembrada sin salir del equipo, el rechazo de la clave ficticia con el pago abierto, anular en 2 pulsaciones y empezar otro en el acto; axe 0 y sin desbordamiento); membresía 51/51; cuentas 57/57; rutas 84/86 con `POST /api/area/yo/pagos/1/anular` → 403 (los 2 fallos conocidos de `/noticias`) |
| 2026-12-21 | 015 | US7 (T073–T078): `test_admin_pagos`, `test_admin_socios`, pytest completo, ruff, vitest, typecheck, build, `verificar-area-pagos.mjs` (US1–US7), `verificar-panel.mjs --comparar capturas/panel-antes-015.json`, `verificar-panel-aa.mjs`, `verificar-area-membresia.mjs`, `verificar-area-cuentas.mjs` y `verificar-rutas.mjs` | 64 pruebas nuevas del panel de pagos; `test_admin_socios` 113 con los campos aditivos; pytest **1222 passed**; ruff correcto (178 archivos); vitest **812 passed** (31 nuevas); `index` 304,99 kB, `AreaAdmin` 103,71 kB; pagos 45/45 (filtros con el total de la base, ficha con «Copiar», CSV leído con la fórmula neutralizada y una sola auditoría, «Resolver» con foco atrapado y Esc, las cuatro tarjetas de «Cuotas» con el total de su listado, «Ver pago» y «Ver pagos»; axe 0 y sin desbordamiento a los cuatro anchos); panel 3/3 y 96 vistas AA sin incumplimientos; membresía 51/51; cuentas 57/57; rutas 89/91 con las 5 rutas nuevas del panel (los 2 fallos conocidos de `/noticias`) |
| 2026-12-21 | 015 | US8 (T080–T083): `test_pagos_discrepancias` y pagos afectados, pytest completo, ruff, vitest, typecheck, build, `verificar-area-pagos.mjs`, `verificar-panel.mjs --comparar`, `verificar-panel-aa.mjs` y `verificar-rutas.mjs` | **21 passed** en discrepancias (13 funciones) y 192 en los archivos de pagos afectados; pytest completo **1243 passed** sin avisos; ruff correcto (179 archivos); vitest **823**; typecheck correcto; `index` 304,99 kB, `Area` 80,61 kB, `AreaAdmin` 105,40 kB; navegador **50/50** (US8: aviso con otro importe, «en revisión» y «revisado» para la persona y el panel, lo esperado y lo recibido, axe 0 a 360–1440 px) con los datos restaurados; panel 3/3; 96 vistas sin incumplimientos; rutas 89/91 (los 2 fallos conocidos de `/noticias`) |
| 2026-12-21 | 015 | US9 (T085–T090): `test_pagos_configuracion`, `test_admin_planes`, pytest completo, ruff, vitest, typecheck, build, `verificar-area-pagos.mjs`, `verificar-area-membresia.mjs`, `verificar-panel.mjs --comparar capturas/panel-antes-015.json`, `verificar-panel-aa.mjs` y `verificar-rutas.mjs` | 23 pruebas nuevas de configuración y precio, 3 más en planes (87 en los dos archivos); pytest completo **1269 passed** sin avisos; ruff correcto (179 archivos); vitest **831** (6 nuevas de US9 y las de 014 y ortografía adaptadas); typecheck correcto; `index` 304,99 kB (sin cambios), `AreaAdmin` 106,65 kB; navegador **53/53** (US9: «Activos · modo de pruebas» y el rechazo de Stripe con la clave ficticia; «Sin configurar» en el editor y el resumen, el formato avisado junto al campo sin PATCH, «Sin la clave de Stripe no se puede comprobar el precio.» con el foco en el aviso y el plan sin cambios; axe 0 y sin desbordamiento a 360–1440 px) con los datos y la API restaurados; membresía 51/51 (el precio único ya editable); panel 3/3; 96 vistas sin incumplimientos; rutas 89/91 (los 2 fallos conocidos de `/noticias`) |
| 2026-12-22 | 015 | Pulido (T092–T098): `test_pagos_privacidad`, pytest completo, ruff, vitest, typecheck, build, `verificar-area-pagos.mjs`, `verificar-area-membresia.mjs`, `verificar-area-cuentas.mjs`, `verificar-rutas.mjs`, `verificar-accesibilidad.mjs`, `verificar-panel.mjs --comparar capturas/panel-antes-015.json`, `verificar-panel-aa.mjs`, `verificar-logo.mjs --comparar capturas/logo-antes-015.json`, `verificar-area-worker.mjs`, `verificar-cierre.mjs`, capturas `despues-015`, `despues-015-area` y, con `AREA_ACTIVA=no`, `verificar-rutas`, `verificar-panel --comparar capturas/panel-antes-013.json`, `verificar-logo --comparar capturas/logo-antes-013.json` y `despues-015-apagada`; registro de `api` durante la pasada de pagos, `git grep` e imagen `runtime` | Privacidad: el SDK de Stripe registraba respuestas enteras a nivel INFO/DEBUG → registrador fijo en WARNING; ningún secreto ni dato personal en registros, metadatos, filas ni auditoría. Navegador: pagos **53/53**, membresía 51/51, cuentas 57/57, rutas 89/91 (los 2 fallos conocidos de `/noticias`), axe 0 en 25 rutas y en 96 vistas del panel, sin desbordamiento, panel 3 OK, logotipo 0 px en 90 vistas, worker 5/5, cierre 7/7. Capturas: `despues-015` **44/44 idénticas**; en el área cambian solo el bloque de membresía del inicio, el de cuotas del Resumen, la tarjeta «Pago en línea» del editor y la barra lateral. Área apagada: todo lo de pagos en 404, panel como antes de la 013, logotipo 0 px, 44/44 idénticas a `antes-013`. Registro de 5 contenedores `api` (516 líneas): 0 claves, errores de Stripe con `[oculto]`; Git solo con valores de ejemplo; la imagen sin `tests/`. pytest **1277**, 0 avisos; vitest **831**; `index` 304,99 kB. Una clave de límite que dejó una pasada interrumpida se retiró (`limites_login` vacía) |
| 2026-12-22 | 015 | `converge` (T099) y sus ajustes (T105–T110): `test_pagos_concurrencia` (también sin el ajuste), `test_admin_pagos`, `test_pagos_configuracion`, `test_pagos_consulta`, `test_pagos_anular`, `test_pagos_checkout`, `test_pagos_webhook`, `test_pagos_discrepancias` y `test_pagos_privacidad`; vitest de pagos; las cuatro pruebas concurrentes 15 veces con el aviso de Pydantic como error | Sin el ajuste T105 las tres pruebas de concurrencia fallan (`UniqueViolation` en `uq_anualidades_pago_id` en la consulta y en la anulación; 201 con la página de un pago sustituido); con él, 3/3. Pagos: **278 passed**; vitest de pagos 114. Concurrentes: 15 de 15 vueltas limpias (antes, una de cada seis con el aviso) |
| 2026-12-22 | 015 | Validación con Stripe en modo de pruebas (T101–T103): `verificar-area-pagos.mjs --stripe` en el *sandbox* de la asociación con `stripe listen --latest`, registro de los contenedores `api` durante la pasada, estado de la base tras ella, `test_pagos_pasarela`, pytest completo, ruff y `verificar-area-pagos.mjs` (nivel 1) | **21/21** con la tarjeta 4242: precios desde el panel (rechazo de otro importe y de un precio inexistente), alta con «Pago confirmado» y el n.º 0001 en 0,1 s, recibo de Stripe, tres `stripe events resend` sin cambios, renovación encadenada con su correo y el tercer intento en 409, «Atrás», «Continuar el pago» a la misma página, «Anularlo» con la sesión `expired` en Stripe, caducidad por la CLI, aviso perdido confirmado solo por `revisar-pagos` (la segunda, 0 revisados), metadatos y cliente sin datos personales, y la API `2026-12-16.endive` aceptada y en los avisos. Hallazgo: `payment_method_types` ya no se admite → `allowed_payment_method_types`. Registro: 134 líneas, 0 claves, sin errores. Base tras la pasada: planes sin importe ni precio, 0 pagos, cuentas, avisos, socios y claves de límite; la API en «desactivados». pytest **1277**, 0 avisos; ruff correcto; nivel 1 **53/53** |
| 2026-12-22 | 015 | Cierre (T104): retirar `verificacion015` y comprobar | `administradores` solo con `admin`; sus 155 sesiones borradas en cascada; 1 archivo de prueba más con `subido_por` vacío; base sin cuentas del área, socios ni pagos; `git merge --no-ff` a `main` |
| 2026-12-22 | 016 | Verificación sin Stripe (T060–T063): `verificar-area-renovacion.mjs`, `test_renovacion_privacidad`, regresión (`verificar-rutas`, `-accesibilidad`, `-panel`, `-panel-aa`, `-logo`, `-area-cuentas`, `-area-membresia`, `-area-worker`, `-area-pagos`), capturas frente a `antes-016` y `antes-016-area`, y la web real con `AREA_ACTIVA=no` | Renovación 24/24, axe 0 y sin desbordamiento en 165 vistas; regresión correcta, axe del panel 0 en 96 vistas y 88 capturas públicas idénticas; con el área apagada, rutas nuevas y webhook en 404 y `/api/content` idéntico; rutas 89/91 (los 2 fallos conocidos de `/noticias`). `index` 304,54 kB (antes 304,99) |
| 2026-12-22 | 016 | Revisión del código (T067): una prueba por hallazgo, pytest completo, ruff, vitest, typecheck y build | Las pruebas fallaban antes de corregir; después, pytest **1576 passed**, ruff correcto (202 archivos), vitest **970** |
| 2026-12-22 | 016 | `converge` (T068, T070) con las imágenes reconstruidas: `test_renovacion_portal`, pytest completo, ruff, vitest, typecheck, build, `verificar-area-renovacion.mjs`, `verificar-area-cuentas.mjs`, `verificar-area-membresia.mjs` y `verificar-area-pagos.mjs` | pytest **1578 passed**, vitest **970**, ruff y typecheck correctos; renovación 25/25 (nuevo estado «caducada, sin renovación»), axe 0 en 175 vistas; cuentas 57/57, membresía 51/51 y pagos 53/53 |
| 2026-12-22 | 016 | Validación con Stripe en modo de pruebas (T064, T065): permisos de la clave restringida, operación por operación, y `verificar-area-renovacion.mjs --stripe` en el *sandbox* de la asociación con `stripe listen` y relojes de prueba | Permisos completos tras ampliarla el propietario (antes, el guion se detenía sin crear nada). **16/16** en 135 s: precios comprobados en Stripe; alta y dos renovaciones con tres anualidades contiguas y tres pagos de 10,00 €; activación diferida con 0,00 € hoy y el primer cargo en el fin exacto; desactivar y reanudar sin cargos; cambio de tarjeta y cancelación en el portal; cobro fallido y recuperado; reembolso parcial y total; disputa ganada; suspensión, baja y cambio de cuota sin cargos futuros; avisos perdidos recuperados por `conciliar-pagos`, sin cambios al repetirla. Metadatos y registros sin datos personales; 8 relojes borrados; 0 cargos reales |
| 2026-12-22 | 016 | Cierre (T069): retirar `verificacion016` y comprobar | `administradores` solo con `admin`; sesiones borradas en cascada; base sin cuentas del área, socios, pagos, suscripciones ni avisos de Stripe; `git merge --no-ff` a `main` |
| 2026-12-22 | 017 | Verificación en navegador (T054, T056): `verificar-area-avisos.mjs` y `test_avisos_privacidad` | 0 fallos, axe 0 y sin desbordamiento en 65 vistas, 59 s; datos y API como estaban |
| 2026-12-22 | 017 | Regresión (T055): `verificar-rutas`, `-accesibilidad`, `-panel --comparar`, `-panel-aa`, `-logo --comparar`, `-area-cuentas`, `-area-membresia`, `-area-pagos`, `-area-renovacion`, `-area-worker`, y capturas frente a `antes-017` y `antes-017-area` | Rutas 98/100 (los 2 fallos conocidos de `/noticias`: la noticia sigue despublicada); axe 0 en 25 rutas y en 105 vistas del panel; cabecera y pie con 0 px en 90 vistas; la barra lateral pasa de 18 a 20 opciones; cuentas 57/57, membresía 51/51, pagos 53/53, renovación 25/25 y `worker` 5/5. Capturas públicas 44/44 idénticas. En el área cambian el Resumen y la ficha del socio, lo previsto; en las demás, solo el QR, los números y las horas de los datos de prueba |
| 2026-12-22 | 017 | Revisión del código (T059) y fallo de la regresión: una prueba por hallazgo, 9 nuevas | Fallaban antes de corregir; después, todas correctas |
| 2026-12-22 | 017 | Suite final (T058): pytest completo en 12 grupos, ruff, vitest, typecheck, build, `probar-tareas.sh` y shellcheck | pytest **1858 passed**, vitest **1002**, ruff correcto (229 archivos), typecheck y build correctos, 17 de 17 y shellcheck sin avisos |
| 2026-12-22 | 017 | Cierre (T061): retirar `verificacion017` y comprobar | `administradores` solo con `admin`; sus 75 sesiones borradas en cascada, sin archivos subidos; base sin cuentas del área, socios, pagos, avisos, correos ni auditoría; `ajustes_area` con los valores iniciales; `git merge --no-ff` a `main`, sin push |
| 2026-12-22 | 018 | Verificación en navegador (T040): `verificar-area-ventajas.mjs` | 0 fallos, axe 0 y sin desbordamiento en 85 vistas, 37 s; de cero a la primera ventaja publicada, 9 s; datos y API como estaban |
| 2026-12-22 | 018 | Regresión (T041): `verificar-rutas`, `-accesibilidad`, `-panel --comparar`, `-panel-aa`, `-logo --comparar`, los seis `-area-*` anteriores, y capturas frente a `antes-018` y `antes-018-area` | Rutas 106/108 (los 2 fallos conocidos de `/noticias`: la noticia sigue despublicada); axe 0 en 25 rutas y en 111 vistas del panel; cabecera y pie sin cambios; la barra lateral pasa de 20 a 21 opciones; cuentas 57/57, membresía 51/51, pagos 53/53, renovación 25/25, `worker` 5/5 y avisos 8/8. Capturas públicas 44/44 idénticas; en el área cambia el Resumen y, en las demás, solo el QR, los números y las horas de los datos de prueba |
| 2026-12-22 | 018 | Revisión del código (T044): 4 hallazgos en las pantallas | Corregidos, con 2 pruebas nuevas, un caso más en otra y tres comprobaciones en el navegador |
| 2026-12-22 | 018 | Suite final (T043): pytest completo en 12 grupos, ruff, vitest, typecheck y build | pytest **2016 passed**, vitest **1051**, ruff correcto (245 archivos), typecheck y build correctos (fragmento principal 306,05 kB) |
| 2026-12-22 | 018 | Cierre (T046): retirar `verificacion018` y comprobar | `administradores` solo con `admin`; sus 48 sesiones borradas en cascada; 74 archivos y 8 entidades, como antes; base sin empresas, ventajas, cuentas del área, socios, correos ni auditoría; `git merge --no-ff` a `main`, sin push |
| 2026-12-22 | 019 | Verificación en navegador (T048): `verificar-area-pasaporte.mjs` | 0 fallos, axe 0 y sin desbordamiento en 108 vistas, 58 s; solicitar, 2 s, y resolver, 3 s (SC-001 y SC-002); `/api/content` idéntico; datos y API como estaban |
| 2026-12-22 | 019 | SC-006 con las tres clasificaciones reales de 2026, en una transacción de solo lectura | 492 de 492 puestos de categoría iguales que un cálculo aparte y que el podio |
| 2026-12-22 | 019 | Regresión (T049): `verificar-rutas`, `-accesibilidad`, `-panel --comparar`, `-panel-aa`, `-logo --comparar` (también `--area`), `-clasificaciones`, `-podio`, los siete `-area-*` anteriores, y capturas frente a `antes-019` y `antes-019-area` | Rutas sin fallos salvo los 2 conocidos de `/noticias`; axe 0 en 25 rutas y en 114 vistas del panel; cabecera y pie sin cambios; la barra lateral pasa de 21 a 22 opciones; cuentas 57/57, membresía 51/51, pagos 53/53, renovación 25/25, avisos 5/5, ventajas 10/10 y `worker` 5/5; 0 de 44 capturas públicas distintas y 25 de 48 del área, todas por lo previsto (entrada nueva, Ajustes, Resumen, A-012, fechas y QR) |
| 2026-12-22 | 019 | Revisión del código (T052): 3 hallazgos | Corregidos, con 2 pruebas nuevas, 9 casos más en otra y una comprobación en el navegador |
| 2026-12-22 | 019 | `/speckit-converge` (T053) | Una tarea (T055), resuelta con su prueba |
| 2026-12-22 | 019 | Suite final (T051): pytest completo en 8 grupos, ruff, vitest, typecheck y build | pytest **2267 passed**, vitest **1214**, ruff correcto (263 archivos), typecheck y build correctos (fragmento principal 308,58 kB) |
| 2026-12-22 | 019 | Cierre (T054): retirar `verificacion019` y comprobar | `administradores` solo con `admin`; sus 47 sesiones borradas en cascada; 74 archivos y 8 entidades, como antes; base sin solicitudes, vinculaciones, cuentas del área, socios, correos ni auditoría; `git merge --no-ff` a `main`, sin push |
| 2026-12-22 | 020 | Verificación en navegador (T050): `verificar-area-quedadas.mjs` | 16 comprobaciones, 0 fallos, axe 0 y sin desbordamiento en 156 vistas, 55 s; apuntarse, 1 s, y publicar, 4 s (SC-001 y SC-002); `/api/content` idéntico; datos, disco y API como estaban |
| 2026-12-22 | 020 | SC-007 (T029): copia, borrado y restauración en un clon aparte (`COMPOSE_PROJECT_NAME=ensayo020`, retirado) | 43 tablas y 4 archivos, 3 de ellos privados, idénticos |
| 2026-12-22 | 020 | SC-009 (T049): 500 quedadas y 10.180 inscripciones en una base temporal | Medianas de 3 a 16 ms; máximo, 37 ms |
| 2026-12-22 | 020 | Regresión (T051): `verificar-rutas`, `-accesibilidad`, `-panel --comparar`, `-panel-aa`, `-logo --comparar` (también `--area`), `-clasificaciones`, `-podio`, `-subida`, los ocho `-area-*` anteriores, y capturas frente a `antes-020` y `antes-020-area` | 126 rutas sin fallos salvo los 2 conocidos de `/noticias`; axe 0 en la web y en 123 vistas del panel; cabecera y pie sin cambios; cuentas 57/57, membresía 51/51, pagos 53/53, renovación 25/25, pasaporte 17/17, ventajas 10/10, avisos 5/5 y `worker` 5/5; 0 de 44 capturas públicas distintas y 32 de 48 del área, por lo previsto (destino y secciones nuevas, Resumen, plantilla en Ajustes, frase de la baja y fechas). La comparación descubrió un margen que se escapaba a otras tarjetas: corregido |
| 2026-12-22 | 020 | Revisión del código (T054): 6 hallazgos | Corregidos, con 8 pruebas de vitest, 4 casos de pytest y tres comprobaciones nuevas en el navegador |
| 2026-12-22 | 020 | `/speckit-converge` (T055) | Converged: 53 FR, 11 SC, 10 historias y 7 principios, sin tareas nuevas |
| 2026-12-22 | 020 | Suite final (T053): pytest completo en 8 grupos, ruff, vitest, typecheck y build | pytest **2459 passed**, vitest **1477**, ruff correcto (284 archivos), typecheck y build correctos (fragmento principal 309,51 kB) |
| 2026-12-22 | 020 | Cierre (T056): retirar `verificacion020` y comprobar | `administradores` solo con `admin`; sus 46 sesiones borradas en cascada; 74 filas en `archivos` y 8 entidades, como antes; base sin quedadas, organizadores, archivos privados, cuentas del área, socios, correos ni auditoría; `git merge --no-ff` a `main`, sin push |
| 2026-12-23 | 016 | Avisos simultáneos (T071–T073): prueba del cruce antes y después; `test_diez_avisos_a_la_vez_no_duplican_nada` repetida con cuatro contenedores a la vez; pytest completo | Antes, 18 fallos de 48; después, 0 de 112. pytest **2461 passed** |
| 2026-12-23 | 012, 013 | Correcciones (T066–T070 y T107): pytest completo, ruff, vitest, typecheck y build | pytest **2462 passed**, sin avisos; vitest 1477; ruff (284 archivos). Las pruebas nuevas fallan con el código anterior |
| 2026-12-23 | 012 | Navegador: `verificar-rutas`, `-accesibilidad`, `-panel --comparar`, `-subida`, `-noticias`, `-galeria`, `-entidades`, `-evento-carreras`, `-respaldo`, `-cierre`, `-area-worker`, `-area-renovacion`, `-area-pagos` y capturas | 0 fallos en todas: rutas 130 OK (con `HEAD` y `POST`), subida 3, noticias 9, galería 7, entidades 11, evento y carreras 17, cierre 8, worker 5, renovación 25 y pagos 53; axe a 0; 44 capturas públicas, ninguna distinta. Los guiones retiran lo que suben |
| 2026-12-23 | 021 | Navegador (T032): `verificar-area-rutas.mjs`, repetido tras la revisión del código; crear, filtrar, descargar, elegir en una quedada, editar, retirar y panel | 11 OK, 0 fallos en 54 s; axe 0 y sin desbordamiento en 136 vistas; SC-001 1 s y SC-002 2 s; datos y disco como estaban |
| 2026-12-23 | 021 | Regresión (T033): `verificar-rutas`, `-accesibilidad`, `-panel --comparar`, `-panel-aa`, `-logo --comparar`, `-subida`, `-acceso` y los nueve `-area-*` anteriores | 0 fallos en todas: rutas 142 OK, panel-aa 0 en 129 vistas, cuentas 57, membresía 51, pagos 53, renovación 25, pasaporte 17, quedadas 16 (repetida tras la revisión), ventajas 10, avisos 8 y worker 5 |
| 2026-12-23 | 021 | Capturas antes y después: 44 públicas y 80 del área y del panel | Públicas, idénticas. En el área y el panel, solo la pestaña y la entrada «Rutas», el bloque de ruta de la quedada y el texto de «Organizadores», además del QR y las horas de cada carga |
| 2026-12-23 | 012 | `verificar-titulo`, `-podio` y `-fotos`, contra sus referencias de la 012 | Título y podio, sin fallos. Fotos daba 10 falsos fallos por una noticia despublicada tras la referencia; corregido el guion: 165 fotos completas y 155 marcos idénticos |
| 2026-12-23 | 021 | Suite completa (T037): pytest, ruff, vitest, typecheck y build | pytest **2696 passed**; vitest 1685; ruff (300 archivos); typecheck y build correctos |
| 2026-12-23 | 022 | Navegador (T033): `verificar-area-articulos.mjs`, repetido tras la revisión del código | 19 OK, 0 fallos en 74 s; axe 0 y sin desbordamiento en 164 vistas; SC-001 0,9 s y SC-002 0,8 s; datos y disco como estaban |
| 2026-12-23 | 022 | Stripe en modo de pruebas: `verificar-area-articulos.mjs --stripe` | 6 OK, 0 fallos en 32 s: compra, devolución parcial y total, y cierre con la página de pago abierta. Sin ningún cargo real |
| 2026-12-23 | 022 | SC-008: 20 campañas, 100 artículos y 5.000 pedidos, contra PostgreSQL | Catálogo 33 ms, «Mis pedidos» 7, listado del panel 48, resumen 55 y cierre de 250 pedidos 13, como máximo |
| 2026-12-23 | 022 | Regresión (T035): `verificar-rutas`, `-accesibilidad`, `-panel --comparar`, `-panel-aa`, `-logo --comparar`, `-subida`, `-acceso`, `-titulo`, `-fotos`, `-podio` y los diez `-area-*` anteriores | 0 fallos en todas: rutas 155 OK, accesibilidad 3, panel-aa 0 en 138 vistas, subida 3, acceso 7, cuentas 57, pagos 53, membresía 51, renovación 25, pasaporte 17, quedadas 16, rutas del área 11, ventajas 10, avisos 8, worker 5, título 5, fotos 2 y podio 1 |
| 2026-12-23 | 022 | Capturas antes y después: 44 públicas y 96 del área y del panel | La web pública, idéntica en las 44 capturas; en las 96 del área y del panel, solo lo previsto (la tarjeta «Artículos exclusivos», «Campañas», «Pedidos», su bloque del Resumen, los dos correos nuevos y los enlaces a los pedidos), además del QR, los números y las horas de cada carga. |
| 2026-12-23 | 022 | Suite completa (T039): pytest, ruff, vitest, typecheck y build | pytest **2943 passed**; vitest 1883; ruff (320 archivos); typecheck y build correctos |
| 2026-12-23 | 023 | Navegador (T023): `verificar-area-asociacion.mjs`, repetido tras la revisión del código | 16 OK, 0 fallos en 42 s; axe 0 y sin desbordamiento en 116 vistas; SC-001 en 0,8 s y SC-002 en 2,5 s, sin contar lo que se tarda en escribir; datos y disco como estaban |
| 2026-12-23 | 023 | SC-007: 500 publicaciones con texto largo, contra PostgreSQL | Sección 8 ms, detalle 4 y listado del panel 47, como máximo en 20 peticiones |
| 2026-12-23 | 023 | Regresión (T024): `verificar-rutas`, `-accesibilidad`, `-panel --comparar`, `-panel-aa`, `-logo --comparar`, `-subida`, `-acceso`, `-titulo`, `-fotos`, `-podio` y los once `-area-*` anteriores | 0 fallos en todas: rutas 165 OK, accesibilidad 3, panel-aa 0 en 144 vistas, cuentas 57, membresía 51, quedadas 16, rutas del área 11, ventajas 10, Pasaporte 17, avisos 5, worker 5, pagos 53, renovación 25 y artículos 19 |
| 2026-12-23 | 023 | Capturas antes y después: 44 públicas y 116 del área y del panel | La web pública, idéntica en las 44 capturas; en las 116 del área y del panel, solo lo previsto (la tarjeta «Asociación», que ya enlaza, y «Publicaciones» en el menú), además del QR, los números y las horas de cada carga |
| 2026-12-23 | 023 | Suite completa (T028): pytest, ruff, vitest, typecheck y build | pytest **3153 passed**; vitest 2006; ruff (335 archivos); typecheck y build correctos |
| 2026-12-24 | 024 | Navegador (T026): `verificar-area-comunicaciones.mjs`, repetido tras la revisión del código | 15 bloques OK, con axe 0 y sin desbordamiento en 156 vistas; crear, probar y confirmar un envío con el teclado, 2,2 s sin contar lo que se tarda en escribir (SC-001), y dejar de recibir novedades, 0,7 s y dos toques (SC-002) |
| 2026-12-24 | 024 | SC-009: los 21 correos de ejemplo que ya existían, en `main` y en la rama | Idénticos byte a byte |
| 2026-12-24 | 024 | Regresión (T027): `verificar-rutas`, `-accesibilidad`, `-panel --comparar`, `-panel-aa`, `-logo --comparar`, `-subida`, `-acceso`, `-titulo`, `-fotos`, `-podio` y los doce `-area-*` anteriores | Sin fallos: rutas 171, cuentas 57, pagos 53, membresía 51, renovación 25, artículos 19, pasaporte 17, quedadas 16, asociación 16, rutas del área 11, ventajas 10, acceso 7, avisos 5 y worker 5; axe del panel, 0 en 150 vistas. Tras los arreglos de la revisión se repitieron todos menos las capturas, el logotipo, `-panel`, título, fotos y pódium, a los que no alcanzan |
| 2026-12-24 | 024 | Capturas antes y después: 44 públicas y 128 del área y del panel | La web pública, idéntica; en el área y el panel, solo lo previsto («Comunicaciones» en el menú, el ajuste nuevo y la explicación de la casilla del perfil), además del QR, los números y las horas de cada carga |
| 2026-12-24 | 024 | Registro de fallos de Caddy (T029), en contenedores aparte: la API ausente y cortada a mitad de una respuesta | Antes, el código de la baja, el del carnet y lo buscado en el panel quedaban en el segundo caso; ahora, en ninguno |
| 2026-12-24 | 024 | Suite completa (T031): pytest, ruff, vitest, typecheck y build | pytest **3441 passed**; vitest 2120; ruff (355 archivos); typecheck y build correctos |

## Bloqueos

Ninguno para el desarrollo. Antes del lanzamiento, el propietario debe introducir desde el panel
(o facilitar) estos datos de producción:

- fecha y hora de 2027;
- enlaces de inscripción y de pago del Dorsal Solidario;
- webs de los patrocinadores;
- reglamento definitivo de 2027;
- GPX de los recorridos;
- autorizaciones de uso de las imágenes.

Para el **Área Peñasagra**, la planificación no tiene bloqueos. Cada feature indica en su ficha
los datos que debe facilitar la asociación (cuotas, credenciales e identificadores de precio de
Stripe, remitente y servidor de correo, textos legales, política de reembolso…); la tabla
completa, con la feature a la que afecta cada uno, está en `docs/socios/ROADMAP.md` §5. Ninguno
se inventa: mientras falten, la función correspondiente queda desactivada de forma controlada.

## Avisos técnicos menores

- En esta máquina el puerto 8000 del host está ocupado por otro proceso. `compose.dev.yaml` permite
  cambiarlo con `API_PORT_LOCAL` (por ejemplo, `API_PORT_LOCAL=8001`).

- pytest no muestra avisos: ni de dependencias (se usa `httpx2` desde la feature 011) ni los «Duplicate Operation ID» de
  OpenAPI, resueltos el 2026-12-23 (012, T069).

- Resuelto el 2026-12-23 (016, T071–T073): dos avisos de Stripe casi a la vez podían abrir una incidencia falsa sobre
  una renovación legítima. Era lo que hacía fallar a veces `test_diez_avisos_a_la_vez_no_duplican_nada`: 18 fallos de
  48 antes y 0 de 112 después, con la misma carga. Al repetir pruebas en paralelo, no pasar de unos cuatro
  contenedores con esa prueba: con ocho se agotan las 100 conexiones de PostgreSQL.

- Resuelto en la 013: las respuestas 404 que genera Caddy (`handle_errors`) salían sin las
  cabeceras de seguridad (CSP, HSTS, `nosniff`, `X-Frame-Options`, `Referrer-Policy`). Ahora las
  lleva el fragmento `(cabeceras_seguridad)`, importado también en `handle_errors`.

- Wikiloc responde 403 (desafío anti-bots de Cloudflare) a navegadores automatizados. En las
  pruebas el mapa insertado no carga, pero la CSP no lo bloquea; en un navegador real funciona.

- En local quedan restos de verificaciones antiguas: unas 70 imágenes sin referencias, una fila de `archivos` sin fichero
  (id 6) y una base de pruebas (`trail_test_7c6352b31097`). Desde el 2026-12-23 los guiones retiran lo que suben (012,
  T068). Las imágenes se pueden borrar con `limpiar-archivos --borrar`, si el propietario lo pide.
