# Contrato de operación

Órdenes de `python -m app.cli` y guiones. Todas en español. Salida 0 si todo va bien; 1 si algo falla o necesita atención; 2 si
se usan mal.

## Órdenes de la aplicación

| Orden | Hace | Escribe |
|---|---|---|
| `limpiar-datos [--simular]` | La limpieza diaria (R10) | Una línea con el recuento de cada parte |
| `exportar-datos (--cuenta N \| --correo X)` | El archivo de datos propios (FR-030) | El JSON en la salida estándar; lo demás, en la de errores |
| `estado-area` | Procesos, cola, fallidos, incidencias y módulos (FR-041) | Una línea por dato y, al final, lo que necesita atención |
| `comprobar-stripe` | Modo, entorno, secreto de avisos, último aviso y precio de cada plan (FR-045) | Una línea por comprobación, sin claves |
| `tras-restaurar [--sustituida BASE]` | Prepara una copia restaurada antes de usarla (R14). Con la opción, mira en la base que se deja, del mismo servidor, qué se cortó después de la copia | Cuántos correos, envíos, bajas, permisos, accesos y contraseñas ha cambiado, y qué más hizo la administración. Si no puede leer esa base o repetir algo, lo dice y termina con 1 |

`limpiar-datos` usa el mismo turno que las demás tareas: si otra está en marcha, lo dice y termina con 0.

`estado-area` termina con 1 si un proceso va retrasado o terminó con error, un correo lleva en la cola más horas que las de la
alerta, hay avisos fallidos por reintentar, algún otro correo ha fallado en las últimas 24 horas o hay incidencias de pago abiertas.
Los correos de un envío masivo esperan su turno y no cuentan. Con el área apagada lo dice y termina con 0.

`comprobar-stripe` termina con 1 si una credencial no tiene su prefijo, el modo no encaja con el entorno, todavía no ha llegado
ningún aviso firmado de ese modo, hay avisos sin procesar, un plan visible con importe no tiene un precio válido o Stripe no
responde. Con los pagos sin configurar lo dice y termina con 0.

## Guiones

| Guion | Cambio |
|---|---|
| `deploy.sh` | Guarda la versión que funciona; recrea `web`; programa la limpieza y la ejecuta una vez; muestra `estado-area` |
| `deploy.sh --volver [versión]` | Vuelve a la anterior, o a la indicada, sin tocar la base (R15). Si falla o se corta antes de que arranque, repone la instalada y se puede repetir |
| `infra/scripts/backup.sh [carpeta]` | Nombre definitivo solo si el volcado se lee; permisos 600 |
| `infra/scripts/restore.sh [--conservar-cola] [--sin-repetir-bajas] <dump> [media]` | Restaura aparte, migra, prepara y cambia (R13). `--conservar-cola` deja la copia tal cual; `--sin-repetir-bajas` no repite las bajas ni los accesos cortados después de la copia |
| `infra/scripts/restore.sh --deshacer` | Vuelve a lo que había si una restauración se cortó |
| `infra/scripts/restore.sh --terminar` | Se queda con la copia si se cortó con ella ya puesta, y borra lo anterior |
| `infra/scripts/verificar-copia.sh [carpeta]` | Para el `worker` mientras compara |
| `infra/scripts/tareas.sh` | Una línea más: `20 5 * * *`, `limpiar-datos` |
| `infra/scripts/ensayo-area.sh` | Instala, actualiza, vuelve y restaura en un clon aparte (FR-043) |

`restore.sh` pide escribir `RESTAURAR` y, con `--terminar`, `TERMINAR`. Con una restauración a medias no empieza otra. Mensajes que dejan la base actual como estaba: «La copia no se puede leer», «La copia es de
una versión más nueva que la instalada» y «Los archivos de la copia no se pueden leer».
