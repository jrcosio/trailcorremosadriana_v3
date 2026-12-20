# 025 · `cierre-area` — Regresión, seguridad, operación y paso a cobros reales

| | |
|---|---|
| Entrega | Cierre |
| Depende de | 013–024 (o las que el propietario decida abrir) |
| Láminas | — |
| Origen | Funcional §4 «Entrega y conformidad»; técnica §8 (despliegue y monitorización), §11, §12, §13, §14 |
| Lectura obligatoria | [BASE_COMUN.md](../BASE_COMUN.md) §9 y §10; `docs/operacion.md`; `deploy.sh`; `specs/011-cierre/` (el cierre de la web pública es el modelo) |

## 1. Resumen y valor

El área está construida feature a feature; esta la deja lista para abrirse. Comprueba el
conjunto, revisa la seguridad y el tratamiento de los datos personales, prepara la operación en
la máquina de producción y deja una lista de comprobación para activar los cobros reales. Es el
equivalente de la feature 011 para el Área Peñasagra.

No añade funcionalidad de usuario. **No despliega**: prepara y ensaya; la publicación la pide el
propietario.

## 2. Alcance

Incluye:

- Regresión completa de la web pública, del panel y del área.
- Accesibilidad y adaptación de **todas** las vistas del área y del panel nuevo.
- Revisión de seguridad del conjunto y corrección de lo que aparezca.
- Datos personales: conservación, supresión, baja de cuenta de extremo a extremo y exportación
  de los datos propios.
- Operación: `deploy.sh` con `worker` y tareas programadas, variables de producción, copias y
  restauración con las tablas nuevas y los archivos privados, monitorización.
- Interruptores por módulo para cerrar contrataciones o escrituras ante una incidencia.
- Ensayo de despliegue en un clon aparte.
- Lista de comprobación del paso a Stripe en modo real.
- Documentación final.

Fuera de alcance:

- Desplegar en producción, cambiar el dominio o activar cobros reales.
- Funcionalidades nuevas: Wallet, insignias, calendario personal, aportaciones voluntarias.

## 3. Actores

Operador, administración y propietario.

## 4. Historias candidatas

| US | Prioridad | Historia | Prueba independiente |
|---|---|---|---|
| US1 | P1 | Como propietario tengo la evidencia de que los cinco recorridos de entrega se reproducen de principio a fin. | Los cinco recorridos de §5, ejecutados contra Compose detrás de Caddy. |
| US2 | P1 | Como persona usuaria puedo usar todas las pantallas con teclado y lector, en móvil y en escritorio. | axe con 0 incumplimientos AA y sin desbordamiento en todas las vistas, a 360, 768, 1024 y 1440 px. |
| US3 | P1 | Como propietario sé que el área no tiene fallos de autorización ni fugas de datos privados. | Informe de la revisión de seguridad sin hallazgos abiertos de gravedad alta. |
| US4 | P1 | Como operador instalo o actualizo la MV con una orden, con el `worker` y las tareas programadas en marcha. | Ensayo en un clon con otro `COMPOSE_PROJECT_NAME`, HTTPS y dominio de prueba. |
| US5 | P1 | Como operador restauro una copia y recupero cuentas, socios, pagos y archivos privados. | `verificar-copia.sh` ampliado: tablas y archivos idénticos. |
| US6 | P2 | Como administrador cierro un módulo ante una incidencia sin perder confirmaciones de pagos ya iniciados. | Con las contrataciones cerradas, un webhook de un pago en curso se procesa. |
| US7 | P2 | Como persona usuaria obtengo mis datos y doy de baja mi cuenta con efectos en todos los módulos. | La baja con suscripción, pedidos y plazas abiertas se resuelve según las reglas; lo económico se conserva. |
| US8 | P2 | Como propietario tengo la lista de pasos para activar los cobros reales. | Lista revisada punto por punto en el ensayo con claves de prueba. |
| US9 | P3 | Como visitante, la web pública pesa y tarda lo mismo que antes del área. | El paquete inicial público no crece más que el botón de la cabecera. |

## 5. Contenido de las comprobaciones

Recorridos de entrega (funcional §4), reproducibles con un guion cada uno:

1. **Cuenta y membresía**: alta gratuita → correo verificado → cuota de prueba → carnet →
   verificación en comercio → renovación o caducidad; la administración publica una ventaja y
   comprueba su aparición y su retirada.
2. **Pasaporte**: solicitar una fila → revisión → historial y diploma → reimportar el CSV →
   comprobar que se impide atribuir el resultado a otra persona.
3. **Comunidad**: crear quedada desde móvil → disputar la última plaza → cancelar inscripción →
   consultar inscritos autorizados.
4. **Artículos exclusivos**: pulsera gratuita sin talla y sudadera de pago con talla → Mis
   pedidos → cerrar campaña → exportar unidades → registrar recogida.
5. **Asociación**: acta en borrador → publicar → descargar con sesión válida → retirar → el
   enlace anterior deja de dar acceso.

En cada uno: estados vacío, carga, error recuperable, sesión caducada y acceso denegado;
navegación por teclado con foco devuelto al cerrar y errores anunciados; a 360 px, carnet
completo, QR y confirmación de plaza sin desplazamiento horizontal.

Regresión de la web aprobada (constitución I y IV): URLs, pantallas, metadatos, 404 reales,
`/api/content` sin información privada, inscripciones y Dorsal Solidario con sus destinos.

Seguridad (técnica §11), como mínimo:

- matriz de autorización: cada ruta de `/api/area` y `/api/admin/area` probada con cada tipo de
  sesión, incluida la del otro ámbito;
- recursos privados ajenos responden 404; ningún listado admite filtrado en el cliente;
- archivos privados inaccesibles por `/media`, por otra sesión y tras retirar su recurso;
- webhook: firma, cuerpo en bruto, entorno, repetición y desorden;
- enumeración de cuentas y de carnets; límites persistentes;
- cabeceras del verificador y ausencia de recursos externos; CSP sin violaciones en todas las
  páginas;
- secretos fuera de Git, de los registros y de las respuestas; exportaciones auditadas y con
  protección frente a fórmulas;
- dependencias nuevas revisadas y con versión fijada.

Datos personales:

- inventario de qué se guarda, por qué y cuánto tiempo;
- baja de cuenta: qué se anonimiza y qué se conserva por obligación económica;
- limpieza periódica de sesiones, tokens caducados, correos enviados y eventos antiguos;
- exportación de los datos de una persona a petición.

Operación:

- `deploy.sh`: servicio `worker`, migraciones, tareas programadas (avisos cada hora,
  conciliación diaria), comprobaciones tras desplegar y vuelta atrás. Una reversión del frontend
  **no borra** el histórico.
- Despliegue de cada entrega con copia comprobada, migración sobre una base poblada y prueba de
  accesos por URL directa.
- Monitorización: último éxito de cada proceso, cola de correo, incidencias de pago.
- Procedimiento de incidencia: cerrar contrataciones o escrituras del módulo, mantener la
  recepción de webhooks, conciliar Stripe y la base antes de reabrir.

Paso a cobros reales (lista de comprobación, no ejecución):

- validación completa en un entorno de ensayo con Stripe en modo de pruebas;
- cuotas y Price reales configurados y comprobados; endpoint del webhook real y su secreto;
- Customer Portal configurado; remitente y dominio de correo verificados;
- textos legales, condiciones de baja y de devolución publicados;
- política de reembolso, fraude y revocación aprobada;
- **autorización expresa de la asociación**.

## 6. Modelo de datos

Solo, si hace falta, columnas de interruptores por módulo en `ajustes_area` (017) y los índices
que la regresión muestre necesarios. Sin tablas nuevas.

## 7. API

Sin contratos nuevos de negocio. Posibles: `GET /api/area/yo/datos` (exportación propia) y los
interruptores en `PATCH /api/admin/area/ajustes`.

## 8. Pantallas

Ninguna nueva salvo la exportación de datos en el perfil y los interruptores en los ajustes del
panel. Se actualiza `docs/referencia/03_MAPA_PANTALLAS.md` con todas las del área.

## 9. Integración con el código existente

- `deploy.sh`, `infra/scripts/backup.sh`, `restore.sh` y `verificar-copia.sh` (bash 3.2,
  comprobados con `shellcheck`).
- `compose.produccion.yaml`: variables obligatorias del área con `:?`.
- `frontend/scripts/`: un guion por recorrido de entrega y la ampliación de `verificar-rutas`,
  `verificar-accesibilidad`, `verificar-panel-aa`, `verificar-cierre` y `capturas`.
- `docs/arquitectura.md`, `docs/operacion.md`, `docs/desarrollo.md`, `README.md`, `CLAUDE.md`.

## 10. Seguridad y privacidad

Es el objeto de la feature. La revisión se hace con una lectura independiente del código
(`/security-review`) y con pruebas automáticas de la matriz de autorización, no solo con
inspección manual.

## 11. Aceptación

- Los cinco recorridos de entrega pasan de principio a fin.
- Todos los casos de la técnica §12 tienen una prueba automática localizada (se cruza con la
  matriz de trazabilidad del [roadmap](../ROADMAP.md)).
- Pruebas transversales de la técnica §12: fin de mes, años bisiestos, concurrencia, caída de
  Stripe, reintentos tras un fallo del `worker` y recuperación tras una caída del proceso
  periódico.
- Ensayo de despliegue desde un clon limpio, correcto y retirado sin tocar el Docker local.
- Copia y restauración verificadas con las tablas y los archivos nuevos.
- Regresión de la web pública y del panel sin cambios no previstos (capturas).

## 12. Configuración y operación

Todas las variables del área documentadas en `.env.example` y en `docs/operacion.md`, con las
obligatorias en producción. Nada de esto se aplica a la MV sin que el propietario lo pida.

## 13. Decisiones para `clarify` y datos pendientes

| Decisión | Recomendación |
|---|---|
| Plazos de conservación de sesiones, tokens, correos y eventos | Sesiones y tokens caducados: 30 días; cuerpo de correos enviados: se vacía al enviar; eventos de Stripe: 13 meses. |
| Interruptores por módulo | Uno por módulo en los ajustes del panel, más `PAGOS_ACTIVOS` para la pasarela. |
| ¿Se abre el área entera o por entregas? | Por entregas: `AREA_ACTIVA` y los interruptores permiten abrir primero cuenta y membresía. |
| Formato de la exportación de datos propios | Un archivo JSON descargable desde el perfil. |

Pendiente de la asociación: **credenciales de producción y autorización para habilitar cobros**;
criterios de **conservación y supresión** conforme a sus obligaciones; validación de condiciones
de socio, renovaciones, privacidad, devoluciones y obligaciones documentales con sus
responsables. Este roadmap no fija ninguna política jurídica o fiscal.

## 14. Texto para `/speckit-specify`

```text
Feature 025 «cierre-area»: cierre del Área Peñasagra para su apertura.

Con todos los módulos del área construidos, hay que dejarla lista para abrirse sin añadir
funcionalidad. La feature comprueba que los cinco recorridos de entrega se reproducen de principio
a fin (cuenta y membresía, Pasaporte, comunidad, artículos exclusivos y asociación), con sus
estados vacío, carga, error recuperable, sesión caducada y acceso denegado; que todas las
pantallas se usan con teclado y lector y se ven bien de 360 a 1440 px; y que la web pública y el
panel aprobados no han cambiado más de lo previsto.

Revisa la seguridad del conjunto: autorización en el servidor en todas las rutas y para cada tipo
de sesión, recursos privados ajenos, archivos privados, confirmaciones de pago, enumeración de
cuentas y carnets, cabeceras de privacidad, secretos y exportaciones. Ordena el tratamiento de
los datos personales: qué se conserva y cuánto, qué se anonimiza al darse de baja sin borrar lo
económico, y cómo obtiene una persona sus datos.

Prepara la operación: instalación y actualización con una orden incluyendo el proceso de correo
y las tareas programadas, copia y restauración con los datos y archivos nuevos, monitorización de
procesos y correo, y un procedimiento de incidencia que permita cerrar contrataciones o
escrituras de un módulo conservando la recepción de confirmaciones de pagos ya iniciados. Lo
ensaya en un entorno aparte y deja una lista de comprobación para activar los cobros reales, que
requieren la validación del ensayo y la autorización de la asociación. No despliega en producción
ni activa cobros.

Detalle: docs/socios/features/025-cierre-area.md y docs/socios/BASE_COMUN.md.
```
