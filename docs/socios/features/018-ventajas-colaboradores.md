# 018 · `ventajas-colaboradores` — Empresas y ventajas para socios

| | |
|---|---|
| Entrega | 1 · Cuenta y membresía |
| Depende de | 014 |
| Láminas | [02 · Carnet](../imagen_mockup/02-carnet.png) (accesos bajo el carnet), [10 · Configuración](../imagen_mockup/10-configuracion.png) («Empresas y ventajas», «Editar ventaja»), [12 · Editores](../imagen_mockup/12-editores.png) («Editar empresa colaboradora») |
| Origen | Funcional §3 «Mi perfil, carnet y ventajas» (ventajas); técnica §1 (fila de `entidades`), §2, §4.7, §9.5, §9.6, §10.2 (ofertas y empresas) |
| Lectura obligatoria | [BASE_COMUN.md](../BASE_COMUN.md); ficha [014](014-membresia-carnet.md) §5 |

## 1. Resumen y valor

Ser socio tiene premio en los comercios del valle. El administrador publica desde el panel las
ventajas de cada empresa colaboradora y aparecen solas bajo el carnet de los socios que pueden
disfrutarlas, sin tocar código ni desplegar. Cuando una ventaja caduca, se despublica o su
empresa se desactiva, desaparece en la siguiente consulta.

Puede hacerse en cualquier momento después de la 014: no depende de los pagos.

## 2. Alcance

Incluye:

- `fichas_colaborador`: ficha **privada** del área ligada a una `entidad` de tipo colaborador.
  Reutiliza su nombre, logotipo y web; añade descripción, dirección, contacto, orden y
  habilitación en el área.
- `ventajas`: varias por empresa, con beneficio de cualquier tipo, condiciones, vigencia,
  modalidad elegible opcional y código promocional reservado opcional.
- Directorio bajo el carnet, solo para socio vigente; invitación a hacerse socio para el resto.
- Panel: **Empresas y ventajas** (alta, edición, orden, habilitar, archivar) y editor de ventaja
  con vista previa y publicación.

Fuera de alcance:

- Planes de pago para empresas, vencimiento de la colaboración y «Renovar» (descartado por P17).
- Canje o validación de códigos en el comercio: el comercio verifica el carnet (014) y aplica la
  ventaja por su cuenta.
- Estadísticas de uso de las ventajas.

## 3. Actores

Socio vigente, corredor no socio, visitante (página pública de colaboradores) y administración.

## 4. Historias candidatas

| US | Prioridad | Historia | Prueba independiente |
|---|---|---|---|
| US1 | P1 | Como administrador creo o completo la ficha de una empresa colaboradora y la habilito en el área. | La ficha se guarda con versión; habilitar en el área no cambia si su logotipo sale en la web pública. |
| US2 | P1 | Como administrador creo una ventaja con título, beneficio, condiciones, vigencia y modalidad, la previsualizo y la publico. | Publicada y vigente, aparece al socio elegible en su siguiente consulta, sin desplegar. |
| US3 | P1 | Como socio veo bajo mi carnet las ventajas a las que tengo derecho, con comercio, beneficio, condiciones, vigencia y, si existen, dirección y contacto. | Un socio de modalidad no elegible no ve la ventaja limitada. |
| US4 | P1 | Como administrador despublico o archivo y la ventaja deja de mostrarse. | Tras despublicar, caducar o deshabilitar la empresa, la siguiente consulta no la devuelve. |
| US5 | P2 | Como corredor no socio veo una invitación a hacerme socio en lugar de las ventajas. | La API responde sin códigos ni condiciones reservadas. |
| US6 | P2 | Como visitante de la página pública de colaboradores nunca veo códigos ni condiciones reservadas. | `/api/content` no contiene ningún campo de las fichas ni de las ventajas. |
| US7 | P2 | Como administrador ordeno empresas y ventajas, filtro el listado y archivo una empresa con ventajas. | Archivar conserva el historial; borrar una empresa con ventajas no está permitido. |

## 5. Reglas de negocio

- Una ventaja es **visible para un socio** solo mientras se cumplen a la vez: empresa habilitada
  en el área y no archivada; ventaja publicada; `inicio ≤ ahora` y (`fin` vacío o `ahora < fin`);
  modalidad del socio elegible (o ventaja sin límite de modalidad). Se evalúa en cada consulta.
- Publicar, despublicar o archivar se refleja en la **siguiente** consulta: no hay catálogo
  estático ni caché.
- La **publicación del logotipo en la web pública** (`entidades.publicada`) y la **habilitación
  de beneficios en el área** son dos interruptores independientes.
- Beneficio: no se obliga a un porcentaje. Tipos: descuento porcentual, descuento fijo, regalo o
  condición especial, con un valor en texto.
- Código promocional: opcional y reservado; solo lo recibe un socio vigente y elegible.
- Una empresa con ventajas no se borra: se archiva. Borrar un colaborador desde la sección
  existente del panel responde 409 con un mensaje que remite a archivar.
- El alta de una empresa desde el área crea la `entidad` de tipo colaborador **sin publicar** en
  la web y su ficha.
- No se inventan empresas ni ventajas: el entorno arranca vacío.

## 6. Modelo de datos (propuesta)

`fichas_colaborador` — `id`, `entidad_id` (FK única a `entidades.id`, `RESTRICT`; el servicio
comprueba `tipo = 'colaborador'`), `descripcion`, `direccion`, `contacto_correo`,
`contacto_telefono`, `orden`, `habilitada`, `archivada_en`, `version`, fechas.

`ventajas` — `id`, `ficha_id` (FK), `titulo`, `descripcion`, `tipo_beneficio` (`porcentaje`,
`importe`, `regalo`, `condicion`), `valor`, `condiciones`, `codigo` (anulable), `ambito`
(anulable), `imagen` (anulable), `plan_id` (anulable: modalidad elegible), `inicio`, `fin`
(anulable; `CHECK fin > inicio`), `publicada`, `orden`, `version`, fechas. Índice
`(ficha_id, orden)`.

Migración: `0016_ventajas` (el número depende del orden real de ejecución).

## 7. API

| Método y ruta | Acceso | Entrada → salida |
|---|---|---|
| `GET /api/area/yo/ventajas` | `requiere_socio` | Ventajas visibles, agrupadas por empresa, con código si procede |
| `GET /api/admin/area/empresas`, `POST /empresas` | Panel | Lista con búsqueda, filtros y paginación; alta |
| `GET /api/admin/area/empresas/{id}`, `PATCH /empresas/{id}` | Panel | Ficha + `version`; habilitar, archivar, ordenar |
| `GET /api/admin/area/ventajas`, `POST /ventajas` | Panel | Lista por empresa y estado; alta |
| `GET /api/admin/area/ventajas/{id}`, `PATCH /ventajas/{id}` | Panel | Editor + `version`; publicar y despublicar |
| `GET /api/admin/area/ventajas/{id}/vista-previa` | Panel | Cómo la verá el socio |
| `GET /api/admin/area/resumen` (ampliado) | Panel | Empresas habilitadas y ventajas publicadas |

`GET /api/area/yo` puede indicar `ventajas_disponibles: n` para un socio. Para una cuenta no
socia, la pantalla muestra la invitación sin llamar al endpoint reservado.

## 8. Pantallas

- `/area-penasagra` (socio): bajo el carnet, el directorio de ventajas; cada una abre su detalle
  con condiciones, vigencia, dirección y contacto. Vacío: «Aún no hay ventajas publicadas».
- `/admin/area-penasagra/ventajas`: empresas con su número de ventajas → ficha de empresa →
  editor de ventaja.

Divergencias de las láminas ya resueltas:

- **02**: «Ventajas», «Comercio colaborador» y «Ver condiciones» se funden en un único directorio
  bajo el carnet.
- **10 «Empresas y ventajas»**: las columnas «Plan» y «Vigencia» de la empresa y el filtro
  «Todos los planes» se eliminan (no hay planes de empresa). Los nombres de comercios son
  inventados.
- **10 «Editar ventaja»**: faltan título, tipo y valor del beneficio, modalidad elegible, código
  y orden. «Publicada (visible en la web)» es incorrecto: es visible **en el área**, para socios.
- **12 «Editar empresa colaboradora»**: el interruptor «Activa en el directorio … lista pública
  de colaboradores» mezcla dos cosas; en la ficha hay dos interruptores distintos. La barra
  lateral la sitúa en «Patrocinadores»; va en el grupo «Área Peñasagra».

## 9. Integración con el código existente

- `entidades` (`backend/app/models/entidades.py:22`) ya distingue `patrocinador` y
  `colaborador`, con `UniqueConstraint(tipo, slug)`. No se modifica la tabla.
- `services/entidades.py`: el borrado de un colaborador con ficha debe traducir la violación de
  FK en `Conflicto` con mensaje propio.
- `services/contenido.py` y `/api/content`: **sin cambios**. Prueba explícita de que las fichas
  y las ventajas no se filtran.
- El logotipo sigue subiéndose con `/api/upload` y sirviéndose por `/media`: es contenido
  público. La imagen de una ventaja, si se usa, también es pública; el código, nunca.
- Backend nuevo: `models/ventajas.py`, `services/ventajas.py`, `api/area_ventajas.py`,
  `api/admin_area_ventajas.py`. Frontend: componente `Ventajas` en el inicio y vistas del panel.
- La sección «Colaboradores» actual del panel no cambia; la ficha del área enlaza con ella.

## 10. Seguridad y privacidad

- Las ventajas se protegen en el servidor con `requiere_socio`; ocultar el bloque no basta.
- El contacto de la empresa es dato de la empresa, visible para socios; no se publica en la web.
- Validación de logotipos e imágenes con las reglas existentes de `services/archivos.py`; sin
  contenido activo.

## 11. Aceptación

Casos de la técnica §12 que cierra: oferta publicada aparece en el perfil de los socios elegibles
sin nuevo despliegue; oferta desactivada o caducada, o empresa inactiva, no aparece.

Del recorrido de la entrega 1: la administración publica una ventaja y comprueba su aparición y
su retirada.

Propios: límite exacto de `inicio` y `fin`; ventaja limitada a Colaborador invisible para Base;
dos ediciones simultáneas de la misma ventaja → 409.

## 12. Configuración y operación

Sin variables ni servicios nuevos.

## 13. Decisiones para `clarify` y datos pendientes

| Decisión | Recomendación |
|---|---|
| ¿Puede una cuenta no socia ver qué comercios colaboran? | Solo lo que ya es público (logotipos publicados); el detalle de las ventajas, no. |
| ¿Imagen propia por ventaja? | Opcional; por defecto se usa el logotipo de la empresa. |
| ¿Se muestra el código directamente o tras pulsar «Ver código»? | Tras pulsar, para evitar capturas accidentales. |
| ¿Aviso a los socios cuando se publica una ventaja? | No en esta feature; puede hacerse con un envío de la 024. |

Pendiente de la asociación: **empresas y ventajas reales** y los **requisitos de descuento por
modalidad**. No bloquean el desarrollo.

## 14. Texto para `/speckit-specify`

```text
Feature 018 «ventajas-colaboradores»: empresas colaboradoras y ventajas para socios.

El administrador gestiona desde el panel las empresas colaboradoras del área y sus ventajas.
Cada empresa parte del colaborador que ya existe en la web (nombre, logotipo y enlace) y añade
una ficha privada con descripción, dirección, contacto, orden y habilitación en el área. Publicar
su logotipo en la web pública y habilitar sus beneficios para socios son decisiones separadas.
Una empresa puede tener varias ventajas, y una ventaja no tiene por qué ser un descuento
porcentual: puede ser un importe fijo, un regalo o una condición especial. Cada ventaja tiene
título, descripción, beneficio, condiciones, fecha de inicio, vencimiento opcional, orden y,
opcionalmente, modalidad de socio elegible y código promocional reservado. El administrador la
previsualiza, la publica y la despublica; una empresa con ventajas se archiva en lugar de
borrarse.

Las ventajas publicadas aparecen automáticamente en el directorio situado bajo el carnet del
socio, sin cambios de código ni despliegues, y solo mientras coinciden a la vez: empresa
habilitada, ventaja publicada, fechas vigentes y modalidad elegible. Al caducar, despublicarse o
deshabilitarse la empresa, dejan de mostrarse en la siguiente consulta. Cada ventaja muestra el
comercio, el beneficio, las condiciones, la vigencia y, si existen, la dirección y el contacto.

Un usuario registrado que no es socio ve una invitación a hacerse socio, pero nunca códigos ni
condiciones reservadas. La página pública de colaboradores tampoco los entrega.

Detalle: docs/socios/features/018-ventajas-colaboradores.md y docs/socios/BASE_COMUN.md.
```
