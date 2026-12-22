# Research: Feature 018 · Empresas colaboradoras y ventajas para socios

Decisiones técnicas, con su motivo y lo que se descartó. Parte de las entidades de la web (009), el estado
de la membresía de la 014 (R1) y el patrón de listados y ajustes con versión de la 014 a la 017.

## R1 · La ficha se apoya en la entidad, sin copiarla

- **Decisión**: tabla `fichas_colaborador` con FK única a `entidades`. El nombre, el logotipo, la web y su
  publicación siguen solo en `entidades`; la tabla no cambia.
- **Motivo**: FR-004. Una copia obligaría a sincronizar dos sitios.
- **Descartado**: columnas nuevas en `entidades` (mezcla lo privado con lo que sirve `/api/content`, y un
  descuido lo filtraría).

## R2 · Dos versiones en la misma pantalla

- **Decisión**: la ficha del panel devuelve `version` (de la ficha) y `version_web` (de la entidad). El
  `PATCH` exige la primera siempre y la segunda si cambia el nombre, el logotipo, el enlace o la publicación
  en la web. Todo en una transacción: o se guarda todo o nada.
- **Motivo**: la sección «Colaboradores» edita la misma entidad con su propia versión. Sin la segunda, una
  edición hecha allí se pisaría desde aquí sin aviso (FR-007).
- **Orden de bloqueo**: entidad → ficha → ventaja, siempre. `services/entidades.py` solo bloquea la entidad.
- **Descartado**: editar esos datos solo en «Colaboradores», con un enlace (la técnica §9.5 y la lámina 12
  los piden en la ficha, y el alta desde el área los necesita igual).

## R3 · Una sola regla de visibilidad, en SQL

- **Decisión**: `services/ventajas.py:estado_sql(ahora)` devuelve el estado de una ventaja con un `CASE`:

  1. sin publicar → `borrador`;
  2. `fin <= ahora` → `caducada`;
  3. `inicio > ahora` → `programada`;
  4. empresa sin habilitar o archivada → `oculta`;
  5. si no → `visible`.

  Lo usan el listado y sus filtros, la ficha, el recuento por empresa, el resumen, la vista previa y el
  directorio del socio, que añade la modalidad.
- **Motivo**: con dos implementaciones, el panel podría decir «visible» de algo que el socio no recibe
  (SC-003, SC-009).
- **Descartado**: guardar el estado (lo prohíbe FR-016 y exigiría un proceso programado).

## R4 · Días de calendario peninsulares, guardados como instantes

- **Decisión**: la base guarda `inicio` y `fin` como instantes, con el intervalo `[inicio, fin)` de la ficha.
  La API habla en días: `desde` y `hasta`, los dos incluidos. `inicio` es la medianoche peninsular de `desde`
  y `fin`, la del día siguiente a `hasta`. La conversión vive en `services/fechas.py` (`inicio_de_dia`).
- **Motivo**: quien escribe «hasta el 31/12» espera que ese día valga. Un campo de hora invita a errores.
- **Cambio de hora**: se calcula con la zona, no sumando 24 horas.
- **Límites**: días entre 2000 y 2100, para que la conversión nunca desborde.
- **Refactor**: `auditoria._inicio_dia` y `avisos_panel._medianoche` hacen lo mismo; pasan a usar la común.

## R5 · La modalidad es la de la anualidad vigente

- **Decisión**: `ventajas.plan_id` apunta a `planes_socio`. El directorio compara con el código de
  `membresia.estado(db, cuenta, ahora).plan`, calculado con el mismo `ahora` que las fechas.
- **Motivo**: `socios.plan_id` es la modalidad con la que se renueva, que puede ser otra (spec, Edge Cases).
- **Además**: si en ese cálculo la membresía ya no está activa, se responde 403, como el carnet (014).

## R6 · El código viaja con el directorio

- **Decisión**: `codigo` va en la respuesta del socio y la pantalla lo oculta hasta pulsar «Ver código».
- **Motivo**: el socio tiene derecho a verlo. Ocultarlo es una comodidad (FR-021), no una barrera, y la
  respuesta ya exige ser socio vigente y elegible.
- **Descartado**: una ruta aparte por código (otra autorización que mantener, sin proteger más).

## R7 · Imágenes

- **Decisión**: se suben con `/api/upload`, que valida el contenido real. La `imagen` de una ventaja solo
  admite `/media/<clave>` con extensión `jpg`, `png` o `webp`. El logotipo mantiene la regla de la 009, pero
  un logotipo **nuevo** escrito desde el área tampoco puede ser un PDF ni un GPX.
- **Motivo**: FR-033, y `BASE_COMUN` §8 no quiere recursos externos en el área.
- **`limpiar-archivos`** recorre todas las tablas: una imagen usada solo por una ventaja no es huérfana. Hay
  prueba.

## R8 · Borrar un colaborador con ficha

- **Decisión**: la FK es `RESTRICT`. `services/entidades.borrar` traduce su violación en `Conflicto` con un
  mensaje que remite a archivar en el área (FR-009). El panel ya muestra el mensaje de cualquier error.
  El diálogo de confirmación, que lo tapaba, se cierra también cuando no se ha podido borrar.
- **Alta simultánea**: crear la ficha bloquea antes la entidad con `FOR UPDATE`, así que se ordena con el
  borrado: o encuentra la entidad y el borrado recibe el 409, o ya no existe y el alta responde 404.
- **Doble alta**: con la entidad bloqueada, la segunda encuentra la ficha de la primera y recibe un 409. La
  restricción única queda como última barrera.

## R9 · Archivar deshabilita

- **Decisión**: `archivada_en` con `CHECK (archivada_en IS NULL OR NOT habilitada)`. Archivar pone
  `habilitada = false`; habilitar una archivada da 409.
- **Motivo**: FR-008. Recuperar una empresa no debe devolver sus ventajas a la vista sin querer.

## R10 · Alta desde el área

- **Decisión**: `POST /empresas` acepta `{entidad_id}` o `{nombre, logo, web}`, nunca las dos. El segundo
  crea la entidad sin publicar, al final del orden de la web, con un `slug` derivado del nombre y un sufijo
  numérico si ya existe (dentro de un *savepoint*, por si dos altas coinciden).
- **Colaboradores sin ficha**: `GET /empresas/disponibles`, por nombre, con un máximo de 100 y su total.
- **Después**: el alta lleva a la ficha para completarla.

## R11 · Actualización parcial y acciones

- **Decisión**: un `PATCH` por recurso con los campos recibidos y su versión. Habilitar, archivar y publicar
  son campos (`habilitada`, `archivada`, `publicada`), como pide la ficha §7. Solo sube la versión y audita si
  algo cambia de verdad.
- **Auditoría**: `empresa.creada`, `empresa.actualizada`, `empresa.habilitada`, `empresa.deshabilitada`,
  `empresa.archivada`, `empresa.recuperada`, `ventaja.creada`, `ventaja.actualizada`, `ventaja.publicada` y
  `ventaja.despublicada`. `datos` lleva los **nombres** de los campos cambiados, nunca su valor (FR-030,
  FR-036).

## R12 · Rutas del panel

- **Decisión**: una entrada, «Empresas y ventajas», en `/admin/area-penasagra/ventajas`, detrás de Planes:

  | Ruta | Pantalla |
  |---|---|
  | `/ventajas` | empresas; `?vista=ventajas`, todas las ventajas |
  | `/ventajas/nueva` | alta de empresa |
  | `/ventajas/{empresa}` | ficha con sus ventajas |
  | `/ventajas/{empresa}/nueva` | ventaja nueva |
  | `/ventajas/{empresa}/{ventaja}` | editor con vista previa |

- **Motivo**: la jerarquía de la ficha §8. `AreaAdmin` admite un tercer segmento solo en esta sección. Caddy
  ya sirve todo `/admin/*`.

## R13 · Un componente para el directorio y la vista previa

- **Decisión**: `area/componentes/Ventajas.tsx` pinta el grupo de empresas. Lo usan el inicio del socio y la
  vista previa del panel, con la misma forma de datos.
- **Detalle**: `<details>` y `<summary>` nativos: teclado y lectores sin código propio y compatibles con la
  CSP.
- **Motivo**: FR-017 pide el mismo aspecto. Dos componentes acabarían siendo distintos.

## R14 · Carga independiente del carnet

- **Decisión**: el directorio se pide aparte del carnet, con sus cinco variantes (`VarianteCarga`).
- **Motivo**: FR-022. En el mostrador importa el QR; un fallo de las ventajas no puede taparlo.

## R15 · Invitación sin llamar al servidor

- **Decisión**: con `yo.membresia.estado` distinto de `activa`, el inicio pinta un texto fijo y no pide las
  ventajas. `sin_membresia` y `caducada` enlazan a Mi membresía; `pendiente` solo explica; `suspendida` no
  muestra el bloque, porque ya remite a la asociación.
- **Motivo**: ficha §7, FR-023 y FR-024.
- **`ventajas_disponibles`** en `GET /api/area/yo`: la ficha lo da como opcional y ninguna pantalla lo
  necesita. No se añade.

## R16 · Listados

- **Decisión**: búsqueda sin comodines, filtro de estado, `limite` hasta 100, `total` y orden estable, como
  los demás. Empresas: `habilitada`, `deshabilitada`, `archivada` y `todas`; sin filtro, las no archivadas.
  Ventajas: los cinco estados y `empresa`.
- **Resumen**: `{total, filtro, listado: 'ventajas'}`, el patrón de la 015 y la 017 (FR-029).

## R17 · Texto plano

- **Decisión**: los textos se guardan recortados y se pintan como texto con React; las condiciones y las
  descripciones respetan los saltos de línea con CSS (`white-space: pre-line`). Se rechazan los caracteres de
  control, que PostgreSQL no admite (nulo) o no se ven.
- **Motivo**: FR-033, Edge Cases.

## R18 · Pruebas

- **Decisión**: las 72 combinaciones de SC-003 se generan en una prueba que compara el directorio, el
  listado, la ficha y una regla escrita aparte en la prueba. Los límites de fecha usan un `ahora` explícito,
  también en los cambios de hora. Las de concurrencia, dos conexiones.
- **Rendimiento** (SC-008): 100 empresas y 500 ventajas sembradas en la prueba.
- **Navegador**: `verificar-area-ventajas.mjs` siembra datos ficticios señalados como tales y los retira.

## R19 · Diferencias con la ficha

| Ficha | Se hace | Por qué |
|---|---|---|
| Enlazar con «Colaboradores» para editar nombre y logotipo | Se editan también en la ficha del área, con su versión | R2 |
| `ventajas_disponibles` en `/yo` | No se añade | R15 |
| «Lista por empresa y estado» solo en la ficha de la empresa | Además, un listado de todas | El número del resumen necesita un listado con el mismo total |
| Contacto sin límite de formato | Las mismas reglas de correo y teléfono que el perfil (013) | Un teléfono mal escrito no se puede pulsar |

## R20 · Sin cambios de infraestructura

Ninguna dependencia, variable, servicio, ruta de Caddy ni tarea programada nueva. `deploy.sh` aplica la
migración como siempre.
