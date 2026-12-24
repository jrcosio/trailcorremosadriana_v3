# Antes de cobrar de verdad

Lista de lo que hay que decidir, preparar y comprobar antes de que los socios paguen su cuota en la web con dinero real.
**Hoy los cobros están apagados** y nada de esta lista se ha hecho en producción.

- **Asociación**: decide y autoriza. Lo que depende de ella está marcado como **pendiente** y nadie lo ha rellenado por ella.
- **Stripe**: quien administre la cuenta de Stripe de la asociación.
- **Servidor**: quien instala y mantiene la web. Los detalles de cada paso están en [la guía de operación](../operacion.md).

Marca un punto solo cuando se haya comprobado. Las claves no se escriben aquí, ni en correos, ni en chats.

## 1. Lo que decide la asociación

| | Qué | Cómo se sabe que está | Estado |
|---|---|---|---|
| ☐ | Cuota anual de Base y de Colaborador, y qué ofrece cada una | Aprobada por escrito | **Pendiente** |
| ☐ | Si se ofrece la renovación automática | Aprobado por escrito | **Pendiente** |
| ☐ | Condiciones del Área Peñasagra y política de privacidad | Textos aprobados, con su fecha | **Pendiente** |
| ☐ | Condiciones de la cuota: qué pasa si alguien se arrepiente, se da de baja o pide una devolución | Texto aprobado | **Pendiente** |
| ☐ | Qué se hace ante un fraude o una reclamación al banco | Texto aprobado, y quién decide | **Pendiente** |
| ☐ | Si las cuotas y las ventas necesitan factura o llevan impuestos | Respuesta de quien lleve la contabilidad | **Pendiente** |
| ☐ | Quién atiende las incidencias de pago, y en cuánto tiempo | Persona y sustituto, con acceso al panel | **Pendiente** |
| ☐ | Cuánto tiempo se guardan cuotas, pagos y pedidos | Respuesta a las preguntas de [Datos personales](DATOS_PERSONALES.md) | **Pendiente** |

**Falta en la web**: el registro pide aceptar las condiciones, pero todavía no hay ninguna página donde leerlas, porque no
existe el texto. Cuando la asociación lo apruebe hay que publicarlo y enlazarlo **antes de abrir las cuentas**, no solo antes
de cobrar.

## 2. En Stripe, en modo real

| | Qué | Quién | Cómo se comprueba |
|---|---|---|---|
| ☐ | Cuenta de la asociación verificada, con su cuenta bancaria | Asociación y Stripe | Stripe permite cobros y transferencias |
| ☐ | Verificación en dos pasos para todas las personas con acceso | Stripe | Stripe → Equipo |
| ☐ | Nombre que verá la gente en el extracto y correo de contacto | Asociación y Stripe | Stripe → Configuración → Datos públicos |
| ☐ | Un precio de pago único por modalidad, en euros y por la cuota aprobada | Stripe | Al guardarlo en el panel, la web lo compara con la cuota |
| ☐ | Si hay renovación automática: un precio anual por modalidad, el portal de clientes y los reintentos | Stripe | [Operación §18](../operacion.md) |
| ☐ | Clave restringida, con los nueve permisos y ninguno más | Stripe | [Operación §17](../operacion.md) |
| ☐ | Webhook con la dirección del dominio y los eventos de la lista | Stripe | [Operación §17](../operacion.md) |

## 3. En el servidor

| | Qué | Quién | Cómo se comprueba |
|---|---|---|---|
| ☐ | La web instalada y el área encendida, con los pagos aún apagados | Servidor | `sudo ./deploy.sh` termina con «todo correcto» |
| ☐ | El correo sale desde el dominio de la asociación y no va a *spam* | Servidor | `correo-prueba` a direcciones de Gmail, Outlook y otra ([§15](../operacion.md)) |
| ☐ | Una copia restaurada en otro equipo, no solo hecha | Servidor | `verificar-copia.sh` en un entorno de prueba ([§7](../operacion.md)) |
| ☐ | Una copia fuera del servidor | Servidor | Se puede abrir desde otro sitio |
| ☐ | Alguien se entera si algo falla | Servidor | Un vigilante externo lanza `estado-area` ([§28](../operacion.md)) |
| ☐ | «Contratación de la cuota» **cerrada** en el panel, «Ajustes del área» | Administración | El panel lo muestra como «Cerrado» |
| ☐ | Las claves reales en el `.env`, y `PAGOS_ACTIVOS=si` | Servidor | `deploy.sh` dice «Pagos con Stripe en modo real» |
| ☐ | La cuota y los precios de cada modalidad en el panel | Administración | El panel los acepta |
| ☐ | Todo coincide | Servidor | `comprobar-stripe` no lista nada más que la falta del primer aviso real |

```bash
dc exec -T api python -m app.cli comprobar-stripe
```

Solo lee: dice el modo de la clave, si encaja con el servidor, cuándo llegó el último aviso de Stripe y si el precio de cada
modalidad coincide con la cuota. No cobra, no cambia nada y no muestra ninguna clave.

## 4. Ensayo completo con claves de prueba

Se hace en una instalación de prueba, nunca en la real, y con las tarjetas de prueba de Stripe.

| | Recorrido | Debe pasar |
|---|---|---|
| ☐ | Alta, pago y carnet | La cuota y el carnet aparecen al volver de la página de pago |
| ☐ | Pago cancelado y tarjeta rechazada | No se concede nada y se puede volver a intentar |
| ☐ | Renovación automática: alta, cobro del año siguiente y desactivación | Sigue siendo socio, y al desactivarla no se le cobra más |
| ☐ | Devolución de todo el importe | Se retira esa cuota y queda en «Incidencias» |
| ☐ | La web apagada mientras alguien paga | Al volver, el pago se recupera solo |
| ☐ | Artículo de pago | El pedido queda confirmado y sale en el encargo |

## 5. Autorización y apertura

| | Qué | Quién |
|---|---|---|
| ☐ | **Autorización expresa y por escrito** para cobrar | Asociación |
| ☐ | Copia de seguridad justo antes | Servidor |
| ☐ | Abrir «Contratación de la cuota» en «Ajustes del área» | Administración |
| ☐ | Acompañar el primer pago: será el de una persona que quiera hacerse socia, no una prueba con dinero real | Administración y servidor |
| ☐ | Comprobar ese pago en el panel, en Stripe y en el correo de la persona | Administración |
| ☐ | Repetir `comprobar-stripe`: ya no lista nada | Servidor |
| ☐ | Mirar «Incidencias» y `estado-area` cada día durante la primera semana | Administración y servidor |

**Si algo va mal**: se cierra «Contratación de la cuota». No se empieza ningún pago nuevo, los que estaban a medias se
confirman y los socios conservan lo suyo. Después se siguen los pasos de [Operación §28](../operacion.md).
