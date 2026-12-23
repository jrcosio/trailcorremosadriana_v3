# Research: Feature 021 · Biblioteca de rutas

Decisiones técnicas, con su motivo y lo que se descartó. Parte de las quedadas y los archivos privados (020), las
cuentas (013) y el patrón de listado, ficha y formulario compartido del área.

## R1 · La quedada recibe una copia del track

- **Decisión**: `POST …/rutas/{id}/copiar-track` lee el track de la ruta, lo guarda con otra clave y crea un
  `archivos_privados` **suelto**, de tipo `quedada`, a nombre de quien lo pide. Responde lo mismo que una subida
  (`{id, nombre, tamano}`), y el formulario lo trata como si se hubiera subido: viaja en `gpx_id`.
- **Motivo**: FR-018. `gpx_id` es único y sustituir un track lo borra (020, R3): compartirlo haría que editar la ruta
  borrara el de las quedadas. Así no hay código nuevo para adjuntar, sustituir ni limpiar.
- **Descartado**: copiarlo al guardar la quedada. Mezclaría el almacenamiento con la transacción, y el organizador no
  vería el track antes de publicar. Contar referencias sobre un archivo común: cambia la garantía de la 020 de que
  quitar un track lo borra.
- **Coste**: decenas de archivos de unos cientos de kB. Los que no se lleguen a guardar los recoge `limpiar-privados`.

## R2 · Quién ve la biblioteca

- **Decisión**: `Quien.ve_biblioteca` es `socio or organizador`, en el `Quien` que ya calcula la 020. Lo usan
  el listado, la ficha, la descarga y el enlace desde una quedada. Sin permiso, el listado y la ficha responden 403 con
  su explicación, igual exista o no la ruta; la descarga, 404.
- **Una ruta retirada** solo la ve su autor con designación vigente. Para los demás, 404.
- **Diferencia**: la ficha decía `requiere_socio`. La cambia P35.

## R3 · Distancia, desnivel y perfil

- **Decisión**: `analisis_gpx.analizar(datos)` lee los puntos `trkpt` de cada `trkseg`; si no hay, los `rtept` de cada
  `rte`. No mira el espacio de nombres: hay GPX 1.0, 1.1 y sin declarar.
  - **Punto válido**: latitud y longitud numéricas, finitas y en rango. Los demás se saltan.
  - **Distancia**: haversine entre puntos seguidos de un mismo tramo. El salto entre tramos no cuenta.
  - **Altitud suficiente**: la tienen al menos nueve de cada diez puntos válidos, entre −500 y 9.000 m, y no son todas
    cero (lo que escriben las aplicaciones que no la conocen).
  - **Desnivel**: la altitud se suaviza con la media de los puntos a 30 m o menos por el camino; después se suma cada
    subida entre un mínimo y el máximo siguiente, si el cambio llega a 7 m.
  - **Perfil**: 200 puntos como máximo, a distancias iguales, sobre la altitud suavizada, con su mínima y su máxima.
  - **Propuesta**: distancia redondeada a 0,1 km y desnivel a 10 m. Fuera de los límites del formulario, nada.
- **Motivo**: SC-005. Sumar cada diferencia de altitud cuenta el ruido del GPS como subida: con ±3 m, una hora de
  camino llano da cientos de metros. El umbral de 7 m supera el máximo de ese ruido (6 m), y tomar los extremos, en
  vez de acumular escalones, no recorta las subidas de verdad.
- **Medido**: leer un track de 8,5 MB con 85.000 puntos cuesta 0,15 s en el contenedor. La validación y el análisis lo
  leen cada uno: no compensa mezclarlos.
- **Descartado**: `gpxpy` (dependencia nueva) y un servicio de altitudes (petición externa con la ubicación).

## R4 · El análisis se guarda con el archivo

- **Decisión**: columna `archivos_privados.analisis` (JSONB, nula): `{distancia_km, desnivel_m, perfil}`. Se calcula una
  vez, al subirlo con `?para=ruta`, y no cambia nunca, igual que el archivo.
- **Motivo**: FR-027. El perfil siempre es el del track vigente, porque cuelga de él. Guardarlo en la ruta obligaría a
  mantenerlo al sustituir el archivo. Calcularlo en cada ficha leería el almacenamiento en cada visita.
- **Los tracks de quedadas** no se analizan: queda nulo. Está fuera de alcance.

## R5 · Subida

- **Decisión**: `POST /api/area/archivos` y `/api/admin/area/archivos` ganan `?para=quedada|ruta`, por defecto
  `quedada`. Con `ruta`, la respuesta añade `analisis`. `ADMITIDOS` y `PERMISOS` ganan su entrada.
- **Motivo**: es la extensión que dejó prevista la 020 (R2). Un archivo subido para una ruta no se puede adjuntar a una
  quedada ni al revés: `adjuntar` ya lo comprueba.

## R6 · Enlace a Wikiloc

- **Decisión**: una sola expresión en el servidor y en el navegador: `^https://([a-z0-9-]+\.)*wikiloc\.com([/?#][^\s\\]*)?$`,
  sin distinguir mayúsculas, y un `CHECK` que exige lo mismo del dominio. Vacío es nulo. Se pinta con
  `target="_blank" rel="noopener noreferrer"`.
- **Motivo**: FR-012. Cada parte cierra un engaño: el dominio acaba ahí (`wikiloc.com.otro.es`), sin usuario
  (`https://wikiloc.com@otro.es`), sin puerto y sin barra invertida, que Python deja dentro del dominio y el navegador
  lee como «/» (`https://otro.es\.wikiloc.com`). Analizar la dirección con una biblioteca y comparar el final del
  dominio deja pasar ese último caso.
- **Privacidad**: `noreferrer`: Wikiloc no sabe de qué ruta privada viene la visita.

## R7 · La ruta en la quedada

- **Decisión**: `ruta_id` es un campo más del formulario, obligatorio en el `PATCH` como los demás (020, R9). Al crear o
  si cambia, tiene que ser de una ruta publicada; si no cambia, no se mira. El servidor no rellena nada: los datos los
  copia el formulario y llegan como si se hubieran escrito.
- **Motivo**: FR-016 y FR-019. Copiar en el servidor obligaría a decidir qué campos ha ajustado la persona.
- **Lo que se devuelve**: `ruta: {id, titulo, disponible}`. A quien organiza la quedada, siempre que haya enlace, para
  que guardar lo conserve. A los demás, solo si está publicada y pueden ver la biblioteca (FR-028). Al panel, siempre.

## R8 · Bloqueos

- **Decisión**: gestionar una ruta bloquea la cuenta de su autor con `FOR KEY SHARE` y después la ruta con
  `FOR UPDATE`, como `quedadas._para_gestionar`. Copiar el track bloquea la cuenta de quien lo pide y la ruta con
  `FOR SHARE` mientras lee el archivo. Orden: cuenta → quedada → ruta → archivo.
- **Motivo**: sustituir un track lo borra tras el `commit`. Con la ruta retenida, nadie puede sustituirlo mientras se
  copia. Enlazar una quedada con una ruta ya toma `FOR KEY SHARE` de la ruta por la clave foránea, después de la
  quedada; ninguna operación de rutas bloquea quedadas, así que no hay ciclo.
- **Retirar mientras alguien publica una quedada con ella**: gana cualquiera de las dos. Una quedada enlazada con una
  ruta retirada es un caso previsto.

## R9 · Orden alfabético en español

- **Decisión**: `ORDER BY titulo COLLATE "es-x-icu", id`.
- **Motivo**: FR-003. La imagen de PostgreSQL es Alpine y su orden por defecto es el de los códigos: «Ándara» sale
  detrás de «Zarzosa» y las minúsculas, detrás de todas las mayúsculas. Las reglas ICU vienen con la imagen.
- **El mismo fallo en el directorio de ventajas** (018), que ordena con `lower(nombre)`: se corrige aquí, en su propio
  commit `fix(018)`.

## R10 · Filtros

- **Decisión**: `dificultad` (`baja`, `media`, `alta`) y `distancia` (`hasta-10`, `10-20`, `mas-20`), los mismos nombres
  en la API y en la dirección de la página. Los tramos no se solapan: 10 km está en el primero y 20, en el segundo.
- **«Mis rutas»**: una casilla junto a los filtros; `?ver=mias` en la página y `mias=true` en la API. Sin designación, no devuelve ninguna.
- **Volver tras entrar**: `destinoSeguro` admite la biblioteca con esos dos filtros y ningún otro valor.

## R11 · Operaciones

- **Decisión**: `PATCH` con el formulario entero y `version`; `POST …/retirar` y `POST …/publicar` con `version`.
- **Motivo**: igual que cancelar una quedada (020, R9): consecuencias, confirmación y auditoría propias. Retirar no
  pide motivo: es reversible y no avisa a nadie.
- **Una ruta retirada se puede editar**: se corrige antes de volver a publicarla.
- **Repetir la orden** (retirar la ya retirada) es un 409: quien la da está viendo datos antiguos.

## R12 · Formularios

- **Decisión**: `FormularioRuta` es el mismo para el área y el panel (020, R18). `CampoTrack` y el botón de descarga
  salen de los archivos de la quedada a los suyos, sin cambiar lo que pintan. `SelectorRuta` es un diálogo con los
  filtros y las páginas de la biblioteca; recibe cómo pedir los datos y cómo copiar el track, y así vale para los dos.
- **Elegir**: `aplicarRuta(datos, ruta)` y `sustituye(datos, ruta)` son funciones puras. La primera dice cómo queda el
  formulario; la segunda, qué se va a perder, para preguntar antes (FR-017).
- **Sitio**: el bloque «¿Repites un recorrido?» va al principio del formulario de la quedada, porque también rellena el
  título. En la edición, igual.
- **Propuesta del track**: `conElTrack(datos, analisis)` rellena solo lo vacío (FR-024). Si había algo distinto, el
  formulario muestra «Según el track: 12,4 km y 640 m» (`avisoDelTrack`) y el botón para usarlo.
- **Lo común** a los formularios de una quedada y de una ruta (errores, envío, sesión caducada mientras se rellena) sale
  a `componentes/envio.tsx`, sin cambiar lo que hace el de la 020.

## R13 · Direcciones

- **Decisión**: `/area-penasagra/entrenamientos/rutas`, `/rutas/nueva`, `/rutas/{id}` y `/rutas/{id}/editar`, con el
  mismo patrón numérico que las quedadas, en `Area.tsx` y en Caddy. Cualquier otra, 404 real.

## R14 · Perfil

- **Decisión**: un SVG propio (`PerfilAltitud.tsx`): área, línea, la distancia y las altitudes mínima y máxima
  rotuladas, con los colores del área. Es una imagen (`role="img"`) cuyo nombre es el resumen; los mismos datos se
  leen debajo, en texto. Sin animación ni interacción.
- **Motivo**: FR-026 y FR-027. Los atributos del SVG no son estilos en línea: la CSP no cambia.

## R15 · Auditoría

- **Decisión**: `ruta.creada`, `ruta.editada` (con los nombres de los campos cambiados, no sus valores), `ruta.retirada`
  y `ruta.publicada`. Copiar un track no se audita: queda en `archivos_privados.subido_por_*`.

## R16 · Baja de la cuenta

- **Decisión**: nada que hacer. La ruta no guarda ningún nombre: se lee de la cuenta cada vez, y la baja ya la deja sin
  nombre y sin consentimiento. Consta «Organización».
- **Texto libre**: la descripción puede citar a alguien; la administración puede editarla.

## R17 · Panel

- **Decisión**: sección «Rutas» entre «Quedadas» y «Organizadores»: listado con `q`, `estado` (`publicadas`, por defecto,
  `retiradas` y `todas`), dificultad y distancia; alta y ficha con el formulario, la situación, el track y las próximas
  quedadas. El selector de la quedada usa ese listado.

## R18 · Diferencias con la ficha

| Ficha | Aquí | Por qué |
|---|---|---|
| `requiere_socio` | Socio u organizador | P35, R2 |
| Retirar por `PATCH` | `POST …/retirar` y `…/publicar` | R11 |
| El GPX de la quedada es el de la ruta | Una copia | R1 |
| Índices por dificultad y distancia | Sin ellos | Con decenas de rutas PostgreSQL no los usaría; SC-007 se mide sin ellos |
| Foto opcional | Sin foto | P37 |
| — | `analisis` en `archivos_privados` y `?para=ruta` | R4, R5 |
