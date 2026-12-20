# 021 · `rutas` — Biblioteca de rutas (decisión P17)

| | |
|---|---|
| Entrega | 3 · Comunidad |
| Depende de | 020 (archivos privados, organizadores y quedadas) |
| Láminas | [06 · Quedadas](../imagen_mockup/06-quedadas.png) (entrada «Rutas» y pestaña «Ruta») |
| Origen | Decisión P17. No figura en las especificaciones funcional ni técnica: esta ficha es su única definición |
| Lectura obligatoria | [BASE_COMUN.md](../BASE_COMUN.md); ficha [020](020-quedadas.md) §5, §6 y §9 |

## 1. Resumen y valor

Los recorridos que el grupo repite (la circular de Cosío, la subida a Peña Sagra) se guardan una
vez, con su track, y se reutilizan. Los socios tienen un catálogo de rutas para entrenar por su
cuenta y el organizador crea una quedada eligiendo una ruta en lugar de volver a teclear
distancia, desnivel y dificultad.

Es la feature más pequeña del roadmap y la única cuyo alcance sale solo de una lámina y de una
decisión del propietario: `clarify` es obligatorio.

## 2. Alcance

Incluye:

- `rutas`: recorridos reutilizables con título, descripción, punto de salida, distancia,
  desnivel, dificultad y GPX privado.
- Catálogo y ficha de ruta para socios, con descarga del GPX.
- Alta y edición por organizadores designados y por la administración.
- En el editor de quedadas: elegir una ruta y heredar sus datos; en la ficha de la quedada,
  enlace a la ruta.
- Panel: **Rutas**.

Fuera de alcance:

- Mapa interactivo y teselas externas (la CSP no los admite).
- Rutas subidas por cualquier socio, valoraciones y comentarios.
- Las «Pruebas y rutas» de la web pública (`/carreras`): son los recorridos de la carrera y no se
  tocan.
- Importación masiva de tracks.

## 3. Actores

Socio vigente, organizador designado y administración.

## 4. Historias candidatas

| US | Prioridad | Historia | Prueba independiente |
|---|---|---|---|
| US1 | P1 | Como organizador creo una ruta con sus datos y su GPX. | La ruta aparece en la biblioteca; el GPX se valida como en la 020. |
| US2 | P1 | Como socio consulto la biblioteca, filtro por dificultad o distancia y descargo el GPX. | Sin ser socio vigente no se descarga; el enlace copiado en otra sesión no sirve. |
| US3 | P1 | Como organizador, al crear una quedada, elijo una ruta y se rellenan recorrido, distancia, desnivel, dificultad y GPX. | Puedo ajustar los datos heredados sin cambiar la ruta original. |
| US4 | P2 | Como socio veo en la ficha de una quedada su ruta y, en la de una ruta, las próximas quedadas que la usan. | Los enlaces llevan de una a otra. |
| US5 | P2 | Como organizador edito o retiro mis rutas; la administración, cualquiera. | Retirar una ruta usada por quedadas no rompe esas quedadas. |
| US6 | P3 | Como organizador, al subir un GPX, veo la distancia y el desnivel calculados del track como propuesta. | El valor propuesto se puede corregir a mano. |

## 5. Reglas de negocio

- Una ruta es un recurso editable con `version`; solo su autor (organizador) o la administración
  la modifican.
- Audiencia: socios vigentes (igual que las quedadas por defecto).
- Estados: publicada o retirada. Una ruta retirada no aparece en la biblioteca ni se puede elegir
  para quedadas nuevas, pero las quedadas que ya la usaban conservan sus datos.
- Al elegir una ruta para una quedada, los datos se **copian** a la quedada (se pueden ajustar) y
  se guarda la referencia a la ruta. El GPX de la quedada es el de la ruta salvo que la quedada
  suba uno propio.
- El permiso para descargar el GPX de una ruta se revalida contra la ruta en cada descarga, con
  el mecanismo de archivos privados de la 020.
- Distancia y desnivel son **aproximados** y así se rotulan.
- No se inventan rutas: la biblioteca arranca vacía.

## 6. Modelo de datos (propuesta)

`rutas` — `id`, `autor_cuenta_id` (FK `SET NULL`), `autor_admin_id` (FK `SET NULL`), `titulo`,
`descripcion`, `punto_salida`, `distancia_km`, `desnivel_m`, `dificultad` (`baja`, `media`,
`alta`), `gpx_id` (FK a `archivos_privados`, `SET NULL`), `estado` (`publicada`, `retirada`),
`version`, fechas. Índices por dificultad y distancia.

Cambio en `quedadas`: `ruta_id` (FK a `rutas`, `SET NULL`).

Migración: `0019_rutas` (el número depende del orden real).

## 7. API

| Método y ruta | Acceso | Entrada → salida |
|---|---|---|
| `GET /api/area/rutas` | `requiere_socio` | Lista paginada con filtros de dificultad y distancia |
| `GET /api/area/rutas/{id}` | `requiere_socio` | Ficha + próximas quedadas que la usan |
| `POST /api/area/rutas` | `requiere_organizador`, escritura | Alta |
| `PATCH /api/area/rutas/{id}` | Autor, escritura | Campos + `version`; retirar |
| `GET`, `POST /api/admin/area/rutas`; `PATCH /rutas/{id}` | Panel | Equivalentes |

`POST` y `PATCH` de quedadas (020) aceptan `ruta_id`. La descarga usa
`GET /api/area/archivos/{id}`.

## 8. Pantallas

- `/area-penasagra/entrenamientos/rutas`: biblioteca con filtros.
- `/area-penasagra/entrenamientos/rutas/{id}`: ficha con datos, **Descargar GPX** y próximas
  quedadas.
- Editor de quedada: selector «Usar una ruta de la biblioteca».
- `/admin/area-penasagra/rutas`.

Divergencias de la lámina ya resueltas:

- **06**: «Rutas» aparece como entrada de un menú inventado; en el área es una subsección de
  Quedadas (no un sexto destino). La pestaña «Ruta» de la ficha de quedada enlaza con la ruta de
  la biblioteca cuando existe.

## 9. Integración con el código existente

- Reutiliza de la 020: `services/archivos_privados.py`, `requiere_organizador`,
  `requiere_socio`, las clases del editor móvil y la validación de GPX (`services/archivos.py:35`).
- Se amplían `services/quedadas.py`, `api/area_quedadas.py` y el editor de quedadas.
- Backend nuevo: `models/rutas.py`, `services/rutas.py`, `api/area_rutas.py`,
  `api/admin_area_rutas.py`.
- Si se aborda la US6, el cálculo sale del propio GPX con `defusedxml`, sin dependencias nuevas.

## 10. Seguridad y privacidad

- Mismas garantías de archivo privado que en la 020.
- Un organizador no edita rutas ajenas (404).
- El autor visible de una ruta es su nombre solo si ha consentido figurar en listados; si no,
  «Organización».

## 11. Aceptación

No hay casos en la técnica §12 (feature añadida por P17). Propios:

- Elegir una ruta rellena la quedada y cambiar después la ruta no altera las quedadas ya creadas.
- Retirar una ruta la quita del catálogo y del selector, sin romper quedadas.
- El GPX de una ruta no se descarga sin sesión de socio vigente ni por `/media`.
- A 360 px se consulta la biblioteca y se descarga un track sin desplazamiento horizontal.

## 12. Configuración y operación

Sin variables ni servicios nuevos.

## 13. Decisiones para `clarify` (obligatorio)

| Decisión | Recomendación |
|---|---|
| ¿Quién crea rutas? | Organizadores designados y administración. |
| ¿Quién las consulta? | Socios vigentes. |
| ¿Se muestra un perfil de altitud? | Opcional (US6 ampliada): un SVG propio calculado del GPX; sin mapa. |
| ¿Se enlaza con Wikiloc como en las pruebas públicas? | Enlace opcional de texto; sin incrustar. |
| ¿Foto de la ruta? | Opcional, pública como las demás fotos de la web; si no, sin foto. |
| ¿Rutas ligadas a las pruebas de la carrera? | No: la biblioteca es independiente de `/carreras`. |

## 14. Texto para `/speckit-specify`

```text
Feature 021 «rutas»: biblioteca de rutas del Área Peñasagra (decisión P17 del propietario).

Además de las quedadas, el área ofrece un catálogo de recorridos reutilizables. Cada ruta tiene
título, descripción, punto de salida, distancia y desnivel aproximados, dificultad y un track GPX
privado. Los organizadores designados y la administración crean, editan y retiran rutas. Los
socios consultan la biblioteca, la filtran por dificultad o distancia y descargan el track.

Al crear una quedada, el organizador puede elegir una ruta de la biblioteca: sus datos se copian
a la quedada, donde pueden ajustarse, y la ficha de la quedada enlaza con la ruta. La ficha de
una ruta muestra las próximas quedadas que la usan. Retirar una ruta la quita del catálogo sin
romper las quedadas que ya la utilizaban.

Los tracks son privados, con las mismas garantías que los de las quedadas. La biblioteca es
independiente de las pruebas y recorridos de la carrera que ya publica la web, que no cambian. No
hay mapa interactivo.

Esta feature no figura en las especificaciones originales: su alcance debe cerrarse en clarify.

Detalle: docs/socios/features/021-rutas.md y docs/socios/BASE_COMUN.md.
```
