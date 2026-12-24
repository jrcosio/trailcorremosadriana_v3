# Data Model: Cierre del Área Peñasagra

Sin tablas nuevas. Migración `0023_modulos`, sobre `0022_envios`; aditiva y con `downgrade`.

## `ajustes_area`: el estado de los módulos (R1)

| Columna | Tipo | Al instalar | Valores (`CHECK`) |
|---|---|---|---|
| `registro_estado` | `varchar(8)` | `abierto` | `abierto`, `cerrado` |
| `cuota_estado` | `varchar(8)` | `abierto` | `abierto`, `cerrado` |
| `ventajas_estado` | `varchar(8)` | `abierto` | `abierto`, `cerrado` |
| `entrenamientos_estado` | `varchar(8)` | `cerrado` | `abierto`, `pausa`, `cerrado` |
| `articulos_estado` | `varchar(8)` | `cerrado` | `abierto`, `pausa`, `cerrado` |
| `asociacion_estado` | `varchar(8)` | `cerrado` | `abierto`, `cerrado` |
| `pasaporte_en_pausa` | `boolean` | `false` | |

`pasaporte_acceso` no cambia. Todas `NOT NULL`.

**Al actualizar** (FR-019), en la misma migración: `entrenamientos_estado = 'abierto'` si hay alguna fila en `quedadas` o en
`rutas`; `articulos_estado`, si la hay en `campanas`; `asociacion_estado`, si la hay en `publicaciones`. Cuentan también los
borradores: alguien está trabajando en ello.

### Estado de cada módulo

| Módulo | Clave | De dónde sale |
|---|---|---|
| Cuentas nuevas | `registro` | `registro_estado` |
| Contratación de la cuota | `cuota` | `cuota_estado` |
| Ventajas | `ventajas` | `ventajas_estado` |
| Pasaporte | `pasaporte` | `cerrado` si `pasaporte_acceso = 'cerrado'`; si no, `pausa` si `pasaporte_en_pausa`; si no, `abierto` |
| Entrenamientos | `entrenamientos` | `entrenamientos_estado` |
| Artículos exclusivos | `articulos` | `articulos_estado` |
| Asociación | `asociacion` | `asociacion_estado` |

Cualquier cambio entre dos estados vale en los dos sentidos. Se guarda con la `version` de la fila y una entrada
`ajustes.modificados` en la auditoría, con el valor anterior y el nuevo, como los demás ajustes.

### Escrituras del corredor (FR-027)

| Clase | Rutas |
|---|---|
| Módulo `registro` | `POST /cuentas` |
| Módulo `cuota` | `POST /yo/checkout`; `POST /yo/renovacion` al activar |
| Módulo `pasaporte` | `POST /yo/vinculos`, `POST /yo/vinculos/{id}/respuesta` |
| Módulo `entrenamientos` | `POST`, `PATCH` y `PUT` de `/quedadas`; `POST` y `PATCH` de `/rutas`, `/publicar` y `/copiar-track`; `POST /archivos` |
| Módulo `articulos` | `POST /yo/pedidos` |
| Salidas | `POST /quedadas/{id}/cancelar`, `DELETE /quedadas/{id}/yo`, `POST /rutas/{id}/retirar`, `POST /yo/pedidos/{id}/anular`, `POST /yo/pagos/{id}/anular`, `POST /yo/renovacion` al desactivar, `POST /yo/renovacion/descartar`, `POST /yo/baja`, `POST /comunicaciones/baja` y `/un-clic` |
| Siempre (la propia cuenta) | Entrar, salir, confirmar, reenviar, recuperar, aceptar una invitación, perfil, correo, contraseña y `POST /yo/portal` |

## `avisos`: un motivo más (R14)

`motivo_omision` admite `copia_restaurada`, con el texto «Se restauró una copia». `downgrade` convierte los que haya en
`atrasado`, que es lo más parecido.

## `correos`: sin dirección al cumplir el plazo (R10)

`CHECK` `direccion_en_cola`: `destinatario <> '' OR envio_id IS NOT NULL OR estado IN ('enviado', 'fallido', 'cancelado')`. Los
correos de un envío masivo nunca llevan dirección: se lee de la cuenta al entregarlos (024, R8). `downgrade` lo retira; las
filas sin dirección se quedan como están, porque la columna ya admitía el texto vacío.

## `procesos`: una fila más

`limpieza`, con el recuento de cada parte en `detalle`:
`{"sesiones": 0, "enlaces": 0, "limites": 0, "cuentas": 0, "correos": 0, "avisos_stripe": 0, "subidas": 0}`. Se considera
retrasada tras 24 horas más el margen de «horas para la alerta», como la conciliación.

## Plazos (P47 y P48)

En `services/inventario.py`: `RASTRO` (30 días: sesiones, enlaces y cuentas sin confirmar) y `REGISTRO` (13 meses naturales:
dirección de los correos y avisos de Stripe).

| Dato | Cuenta desde |
|---|---|
| Sesión | La caducidad, o el cierre si fue antes |
| Enlace | La caducidad, o el uso si fue antes |
| Correo | El más reciente de: creación, último turno de envío, último intento y envío |
| Aviso de Stripe | La recepción |
| Cuenta sin confirmar | La creación y el último enlace pedido |

## Auditoría: acciones nuevas

| Acción | Actor | Recurso | Datos |
|---|---|---|---|
| `cuenta.datos_descargados` | `cuenta` o `sistema` | `cuenta` | origen: `perfil` u `operador` |
| `cuenta.eliminada` | `sistema` | `cuenta` | `{"motivo": "sin_confirmar"}` |
| `copia.restaurada` | `sistema` | `copia`, con la fecha | cuántos correos, envíos detenidos y a borrador, bajas y permisos |

## Archivo de datos propios (R8)

```text
{
  "acerca_de": { "generado_en", "que_contiene": [...], "que_no_contiene": [...] },
  "cuenta": { correo, nombre, apellidos, teléfono, tallas, preferencias con su fecha, condiciones aceptadas, fechas },
  "membresia": { número, estado, anualidades: [...], carnets: [ emitido, revocado ] },
  "pagos": [...], "renovaciones": [...], "aceptaciones": [...],
  "avisos": [...], "correos": [ fecha, asunto, estado ],
  "pasaporte": { solicitudes: [...], participaciones: [...] },
  "quedadas": { organizadas: [...], inscripciones: [...] }, "designaciones": [...], "rutas": [...],
  "pedidos": [...], "archivos": [ nombre, tamaño, fecha ],
  "sesiones": [ inicio, caducidad, último uso ], "actividad": [ fecha, acción ]
}
```

Las secciones sin nada aparecen como lista vacía: también eso es una respuesta.
