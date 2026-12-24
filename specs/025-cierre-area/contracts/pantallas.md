# Contrato de pantallas

## Área

| Situación | Qué se ve |
|---|---|
| Módulo cerrado, en el inicio | Su destino, sin enlace, con «Disponible próximamente» (como hasta ahora) |
| Módulo cerrado, por su dirección | «Disponible próximamente», para qué sirve la sección y «Volver al inicio del área»; se explica antes de pedir que se entre. En «Artículos exclusivos», además, «Ver mis pedidos». No se pide nada más al servidor |
| Artículos cerrados, con algún pedido | En el inicio, «Mis pedidos» junto a «Mis pagos». En «Mis pedidos» no aparece la pestaña del catálogo |
| Módulo en pausa | Un aviso bajo la cabecera: «Los entrenamientos están en pausa. Puedes consultar lo que ya hay y cancelar tu plaza, pero no apuntarte ni crear nada por ahora.» Cada módulo tiene el suyo (`lib/textosModulos.ts`). No aparecen los botones de alta. Los editores muestran el aviso en lugar del formulario |
| Pausa mientras se rellena un formulario | El error del servidor en el formulario, con lo escrito intacto |
| Contratación cerrada | Lo que ya se muestra con la pasarela apagada: «El alta en línea está temporalmente indisponible…» |
| Registro cerrado | En Registro: «Ahora mismo no se pueden crear cuentas nuevas.», y «Acceder». En el inicio sin sesión no aparece «Crear cuenta» |
| Ventajas cerradas | En el inicio no aparece el bloque de ventajas, ni su invitación |

**Perfil**: sección «Una copia de tus datos» antes de la baja, con «Descargar mis datos». También sin confirmar el correo. Mientras se
prepara, el botón lo dice; después anuncia «Tus datos se han descargado.». Con el límite alcanzado dice cuánto esperar. La baja dice
qué se conserva, y su motivo, que «Se guarda sin tu nombre.».

## Panel

**Ajustes del área**: bloque «Módulos», el primero, con un grupo de opciones por módulo y una línea que dice a qué afecta cada estado.
El acceso al Pasaporte pasa a este bloque, con la casilla «En pausa». Al guardar, si algo se cierra o se pone en pausa, un diálogo
enumera los cambios y lo que implican, y pide «Aplicar los cambios» o «Cancelar».

- Cerrar «Entrenamientos»: «Quien ya participa dejará de ver lo suyo. Si es por una incidencia, usa «En pausa».»
- Cerrar «Artículos exclusivos»: lo mismo, y que quien pidió alguno lo sigue encontrando en «Mis pedidos».
- Cerrar la cuota: «Los pagos empezados y las renovaciones contratadas siguen adelante.»

**Aviso de módulo**: en las secciones de un módulo que no está abierto: «Entrenamientos está cerrado: nadie ve las quedadas ni las rutas
en el área. Puedes preparar el contenido.» (o «en pausa») y un enlace a los ajustes. «Cuentas» lo dice de las cuentas nuevas y
«Planes», de la contratación.

**Resumen**: el bloque del Pasaporte dice si está en pausa; la salud de los procesos gana «Limpieza diaria de datos».
