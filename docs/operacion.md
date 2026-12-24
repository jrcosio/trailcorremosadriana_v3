# Operación y despliegue independiente

Guía para instalar, mantener y recuperar la web **Trail Peñasagra — Corremos por Adriana** en un
servidor propio. Probada en ensayos locales desde un clon limpio:

- el de la feature 011 (sección 11);
- el ensayo en modo producción con HTTPS y un dominio con «ñ» de la feature 012 (sección 14);
- el de instalar, actualizar, volver atrás, copiar y restaurar de la feature 025, que se repite con una orden
  (sección 28).

Nada de esta guía se ha ejecutado contra el dominio ni la producción real.

> **Lo más sencillo: `deploy.sh`** (sección 0). Instala o actualiza todo con una orden, también
> cuando sustituye a la web anterior en su misma MV. Las secciones 2–12 explican los mismos pasos a
> mano. **¿Cómo entro al panel?** Lo explica la **sección 13**.

> Todos los comandos se ejecutan en la carpeta del repositorio. En producción, añade siempre
> `-f compose.yaml -f compose.produccion.yaml`. En esta guía se hace con la función `dc`, que
> funciona igual en bash y en zsh (una variable `dc` con espacios no funciona en zsh):

```bash
dc() { docker compose -f compose.yaml -f compose.produccion.yaml "$@"; }
```

## 0. Despliegue automático con `deploy.sh`

Feature 012, US12. Ensayado en local con una web anterior simulada (ver `docs/ESTADO_PROYECTO.md`).

**Primera vez** (como root o con `sudo`):

```bash
git clone https://github.com/jrcosio/trailcorremosadriana_v3.git /srv/trail-v3
# desde tu ordenador, el .env de producción preparado para la MV:
scp .env.produccion <usuario>@<mv>:/srv/trail-v3/.env
# en la MV:
cd /srv/trail-v3 && sudo ./deploy.sh
```

**Cada actualización**: `cd /srv/trail-v3 && sudo ./deploy.sh`. El script descarga el código nuevo
y, si `deploy.sh` ha cambiado, se relanza con la versión nueva.

**Si la versión nueva va mal**: `sudo ./deploy.sh --volver` deja la anterior sin perder datos
(sección 8).

**Qué hace, en orden** (se puede repetir sin riesgo):

1. Comprueba Docker y Compose 2.24 o posterior, el `.env` (lo deja con permisos 600) y la
   configuración de producción. Con `AREA_ACTIVA=si`, se detiene si faltan las variables de
   correo o de condiciones, o la clave del carnet (secciones 15 y 16).
2. Descarga el código (`git pull --ff-only`). Se detiene si hay cambios locales en archivos del
   repositorio. `--sin-descargar` se salta este paso.
3. Si ya hay una base en marcha, hace una copia (`infra/scripts/backup.sh`) en `COPIAS_DIR`.
4. Construye las imágenes, arranca la base y aplica las migraciones.
5. **Solo si la base está vacía** (sin ediciones):
   - importa los datos aprobados;
   - importa las 3 clasificaciones de 2026, que busca en `CSV_2026_DIR` o en la carpeta de la web
     anterior (`datos/2026`). Si no las encuentra, avisa: se pueden subir desde el panel.

   Con datos, no importa nada ni sobrescribe.
6. Si no hay ninguna cuenta del panel, crea `ADMIN_USUARIO` con `ADMIN_PASSWORD`. Si ya hay
   cuentas, no cambia ninguna contraseña.
7. Detecta otra web (otro proyecto de Docker) que ocupe los puertos 80/443, como la v2, y la para
   con `docker compose down`, **sin `-v`**, así que sus datos se conservan. Anota cuál era en
   `.despliegue/web-anterior`. Si los puertos los ocupa un programa que no es Docker, se detiene
   sin arrancar.
8. Arranca la web y espera hasta 180 s (`DEPLOY_ESPERA`) a que
   `https://<dominio>/api/ready` responda «disponible», con su certificado. **Si no responde y
   había parado la web anterior, la vuelve a arrancar** y termina con error: la web nueva queda
   parada con sus datos. Cuando responde, anota la versión en `.despliegue/version`, junto a la
   que había.
9. Repite las comprobaciones de la sección 6 e informa de cada una:
   - HTTP a HTTPS y `www` al dominio principal;
   - las cabeceras de seguridad;
   - 404 en `/no-existe` y en `/pantallas`;
   - el Área Peñasagra: 404 si está apagada y 200 si está encendida;
   - el `worker` del correo, con una vuelta registrada en el último minuto;
   - el esquema en `head`;
   - el emisor del certificado.
10. Programa la copia diaria a las 04:00 en el crontab de quien lo ejecuta y conserva 14 días; el
    registro queda en `COPIAS_DIR/copias.log`. No duplica la tarea ni toca las demás. Con
    `COPIAS_PROGRAMADAS=no`, no la programa. Con el área encendida, programa también los avisos de
    la cuota, la limpieza de datos y la conciliación con Stripe, las ejecuta una vez (sección 19) y
    dice qué módulos están abiertos y si algo necesita atención (sección 28). Al final, borra las
    imágenes de Docker huérfanas.

Al terminar muestra la dirección de la web y del panel, el usuario y la orden exacta para volver a
la web anterior. Con el área encendida, también la orden del correo de prueba. Cada ejecución deja su registro en `COPIAS_DIR/despliegue-AAAAMMDD-HHMMSS.log`.

**Variables del `.env` que solo usa `deploy.sh`** (Compose no las pasa a los contenedores):

| Variable | Uso |
|---|---|
| `ADMIN_USUARIO`, `ADMIN_PASSWORD` | Cuenta del panel que se crea si no hay ninguna. Después se puede borrar `ADMIN_PASSWORD` del `.env` |
| `COPIAS_DIR` | Copias y registros (por defecto `/srv/copias-trail`) |
| `COPIAS_PROGRAMADAS` | `si` (por defecto) o `no` |
| `TAREAS_PROGRAMADAS` | `si` (por defecto) o `no`: avisos de la cuota, conciliación y limpieza de datos (secciones 19 y 27) |
| `WEB_ANTERIOR_DIR`, `CSV_2026_DIR` | Solo si no detecta sola la carpeta de la web anterior o los CSV |

**Volver a la web anterior** (lo que imprime el script al final):

```bash
cd /srv/trail-v3 && docker compose -f compose.yaml -f compose.produccion.yaml down
cd <carpeta de la v2> && docker compose -p <proyecto de la v2> up -d
```

## 1. Requisitos

- Servidor Linux con Docker Engine 24 o posterior y Docker Compose v2.24 o posterior.
- 2 GB de RAM y 10 GB de disco libres (más el espacio de las fotos si se usa almacenamiento local).
- Dominio con registro DNS `A` apuntando al servidor, y **sin registro `AAAA`** (`dig +short AAAA <dominio>` no
  devuelve nada). Docker entrega todas las conexiones IPv6 con la misma dirección interna: esas personas
  compartirían los límites de uso, y ocho accesos fallidos de una bloquearían a las demás. Solo se publica `AAAA`
  después de activar IPv6 en la red de Docker y de ver en el registro de `api` direcciones distintas.
- Puertos 80 y 443 abiertos (TCP; 443 también UDP para HTTP/3).
- Un bucket de Cloudflare R2 (recomendado) o espacio en disco para las fotos.

## 2. Instalación

1. **Clonar el repositorio.** `datos_iniciales/` no forma parte del repositorio ni hace falta.
2. **Crear `.env`** a partir de `.env.example` y fijar como mínimo:

   | Variable | Producción |
   |---|---|
   | `POSTGRES_DB`, `POSTGRES_USER` | Nombres a elegir |
   | `POSTGRES_PASSWORD` | Secreto aleatorio: `openssl rand -base64 32` |
   | `PUBLIC_ORIGIN` | `https://<dominio>`, en *punycode* si el dominio lleva «ñ»: `https://xn--trailpeasagra-okb.com`. La API lo normaliza igualmente, pero el *punycode* evita dudas |
   | `SITE_ADDRESS` | `<dominio>`, solo el principal, sin `https://` ni `www`: `xn--trailpeasagra-okb.com` |
   | `ALMACENAMIENTO` | `s3` (R2) o `local` |
   | `S3_*` | Solo con R2 (sección 4) |
   | `SESSION_HOURS`, `LOGIN_*`, `UPLOAD_MAX_BYTES` | Por defecto, salvo necesidad |

   `compose.produccion.yaml` fija `ENTORNO=produccion`, `COOKIE_SECURE=true` y `PANTALLAS=no`,
   y publica los puertos 80 y 443. Si falta una variable obligatoria, Compose se detiene con un
   error que la nombra. `.env` **nunca** se versiona ni se copia fuera del servidor.
3. **Comprobar la configuración** sin arrancar nada: `dc config > /dev/null`.
4. **Varias instalaciones en el mismo servidor** (por ejemplo, un ensayo): define en `.env` un
   `COMPOSE_PROJECT_NAME` distinto en cada una. Así cada instalación tiene sus propios
   contenedores y volúmenes, y los scripts de copia actúan sobre la suya. Compruébalo con
   `docker compose config --format json | grep '"name"'` antes de restaurar nada.

## 3. Dominio y HTTPS

- Caddy obtiene y renueva los certificados automáticamente para `SITE_ADDRESS` cuando el DNS ya
  apunta al servidor y los puertos 80 y 443 están abiertos.
- Los certificados se guardan en el volumen `caddy_data`: **no borres ese volumen**, porque
  forzaría a pedirlos de nuevo y hay límites de emisión.
- **`www.<dominio>`**: `compose.produccion.yaml` monta `infra/caddy/redireccion-www.caddy`, que
  pide su certificado y redirige con 301 al dominio principal, conservando la ruta, como hacía la
  web anterior. El DNS de `www` también debe apuntar a la MV.
- **HTTP**: redirige a HTTPS automáticamente. Las respuestas llevan
  `Strict-Transport-Security: max-age=31536000`, sin incluir otros subdominios.
- **Dominio con «ñ»**: Caddy acepta el nombre con «ñ» o en *punycode*. La API compara el origen
  del panel en *punycode*, que es lo que envían los navegadores.
- Las cookies del panel exigen HTTPS (`COOKIE_SECURE=true`). En producción no se puede usar el
  panel por HTTP.

## 4. Almacenamiento de fotos en Cloudflare R2

1. Crea un bucket privado (p. ej. `trail-penasagra-media`). Los archivos siempre se entregan a
   través de la API (`/media/...`); el bucket **no** necesita acceso público.
2. Crea un token de API de R2 con permiso de lectura y escritura de objetos solo para ese bucket.
3. En `.env`:
   - `ALMACENAMIENTO=s3`;
   - `S3_ENDPOINT_URL=https://<cuenta>.r2.cloudflarestorage.com`;
   - `S3_BUCKET`, `S3_REGION=auto`, `S3_ACCESS_KEY_ID` y `S3_SECRET_ACCESS_KEY`;
   - `S3_CREAR_BUCKET=false`.
4. **Copias de R2**: activa el versionado de objetos o una réplica a otro bucket. Como
   alternativa, programa un `rclone sync` diario a otro almacenamiento. `backup.sh` no copia R2.

## 5. Primera puesta en marcha (base nueva)

```bash
dc build
dc up -d db
dc run --rm api alembic upgrade head                  # esquema (paso explícito)
dc run --rm api python -m app.cli importar-inicial    # datos aprobados (solo partes vacías)
dc run --rm api python -m app.cli crear-admin <usuario>   # pide la contraseña (12–128)
dc up -d
```

- Para cargar clasificaciones desde un CSV:
  `dc run --rm -T api python -m app.cli importar-clasificacion --carrera trail-27k --edicion 2026 --titulo "…" --archivo original.csv --publicar < original.csv`.
- **Alternativa**: si se parte de una copia existente (por ejemplo, la del entorno de revisión con
  las clasificaciones de 2026 ya importadas), sigue la sección 7 en lugar de `importar-inicial`.

## 6. Comprobaciones después de desplegar

| Comprobación | Resultado esperado |
|---|---|
| `curl -s https://<dominio>/api/ready` | `{"estado":"disponible", …}` |
| `curl -sI https://<dominio>/` | 200 con `Content-Security-Policy`, `Strict-Transport-Security`, `X-Content-Type-Options` y `Referrer-Policy` |
| `curl -sI http://<dominio>/` | 308 a `https://<dominio>/` |
| `curl -sI https://www.<dominio>/noticias` | 301 a `https://<dominio>/noticias` |
| `echo \| openssl s_client -connect <dominio>:443 -servername <dominio> 2>/dev/null \| openssl x509 -noout -issuer -dates` | Emisor Let's Encrypt; vigente |
| `curl -s -o /dev/null -w '%{http_code}' https://<dominio>/no-existe` | `404` |
| `curl -s -o /dev/null -w '%{http_code}' https://<dominio>/pantallas` | `404` (P5) |
| `curl -s https://<dominio>/noticias/<id>` | Título y `og:*` propios en el HTML |
| `/admin` | Acceso con la cuenta creada; cookie `penasagra_admin` con `Secure` y `HttpOnly` |
| Subir una imagen desde el panel | Se ve en la web (`/media/…`) |
| `dc run --rm api alembic current` | Revisión en la cabeza (`head`) |
| `dc exec db psql -U trail -c "SELECT ultimo_intento_en, ultimo_exito_en, ultimo_error FROM procesos"` | `ultimo_intento_en` de hace menos de un minuto: el `worker` atiende la cola (sección 15) |
| `curl -s -o /dev/null -w '%{http_code}' https://<dominio>/area-penasagra` | `404` con `AREA_ACTIVA=no`; `200` con `si` |

## 7. Copias de seguridad y restauración

**Copia** (base de datos y, con `ALMACENAMIENTO=local`, archivos):

```bash
infra/scripts/backup.sh /ruta/copias      # trail-AAAAMMDD-HHMMSS.dump [+ media-….tgz]
```

- `deploy.sh` programa la copia diaria a las 04:00. Las de más de 14 días se borran solo si la de hoy ha salido bien.
- Una copia toma su nombre cuando se ha comprobado que se lee entera. Si algo falla, la orden termina con error y no
  deja nada a medias.
- Lleva datos personales: solo la puede leer quien la hace. Guarda además una fuera del servidor.

**Restauración**: sustituye la base actual y, si se indica, los archivos. Lo que haya cambiado desde esa copia **se
pierde**: si la base actual se puede leer, haz antes una copia de ella.

```bash
infra/scripts/restore.sh /ruta/trail-….dump [/ruta/media-….tgz]   # pide escribir RESTAURAR
```

Vale igual para una copia de una versión anterior, que se pone al día sola, y en un servidor nuevo con la base recién
arrancada (`dc up -d db`). Qué hace:

1. Comprueba la copia, la restaura **aparte** y la pone al día, con la web en marcha.
2. Para la web unos segundos, prepara la copia y la cambia por la actual.
3. Comprueba que la web responde y entonces borra lo sustituido. **Si algo falla antes, todo vuelve a como estaba.**

La copia no sabe qué pasó después de hacerse. Por eso, al prepararla:

- **Se cancela todo lo que hubiera en la cola de correo**: pudo salir ya, y es preferible que falte un correo a que
  llegue dos veces. Un envío masivo a medias queda «Detenido». Uno programado vuelve a borrador si ya ha pasado su hora o
  si después de la copia se canceló, se cambió o salió. La orden dice cuántos. Los avisos constan como «Se restauró una copia» y se reenvían desde la ficha del socio.
- **Se recuperan de Stripe las renovaciones cobradas** después de la copia.
- **Quien se dio de baja o retiró un permiso después** sigue de baja o sin ese permiso.
- **Quien perdió el acceso después** sigue sin él: cuentas y membresías suspendidas, organizadores revocados, carnets
  sustituidos y cuentas del panel desactivadas. Valen las contraseñas de ahora, no las de la copia.
- Todo eso se lee en la base que se sustituye. En un servidor nuevo no está: repásalo a mano.
- **Se cierran todas las sesiones**: hay que volver a entrar, también en el panel.
- Los números internos de cuentas, carnets y pagos dan un salto de 10 000, para que el QR o el enlace de baja que
  alguien recibió después de la copia no valga nunca para otra persona. El número de socio sigue por donde iba.

**Qué revisar después**, porque es una decisión o ninguna orden puede saberlo:

| Qué | Cómo |
|---|---|
| Quien se registró después de la copia ya no tiene cuenta | Tiene que registrarse otra vez |
| Una cuota o un artículo pagados por primera vez después de la copia | Busca en Stripe los cobros desde esa fecha. Si falta en el panel, registra la anualidad a mano o devuelve el cobro |
| Lo demás que hizo la administración: una anualidad revocada, una publicación retirada, una cuenta reactivada… | La orden lo enumera al terminar, con la acción y el número de cada cosa (`anualidad.revocada: 12`). Repítelo en el panel |
| Un envío que en la copia era un borrador y salió después | Antes de confirmarlo, comprueba que no se envió |

**Si se corta a medias**, por ejemplo por un apagón, vuelve a lo que había y repítela:

```bash
infra/scripts/restore.sh --deshacer   # pide escribir DESHACER
```

Si la web ya funcionaba con la copia y quieres seguir así, `infra/scripts/restore.sh --terminar` borra lo que había
antes: la base y los archivos. No borres solo la base a mano. Mientras quede una a medias, no se puede restaurar otra.

**Si dice que no se ha podido leer la base que se sustituye, o repetir una baja o un acceso cortado**, la copia no se usa y
la web sigue como estaba: con ella volverían los datos o el acceso de quien ya no está. Si no queda más remedio que usarla,
añade `--sin-repetir-bajas` antes de la copia y repasa a mano quién se dio de baja, retiró un permiso o fue suspendido
después. Úsala también si restauras porque alguien entró y cambió contraseñas: sin ella se conservan las que puso.

**Verificación periódica** (en un entorno de pruebas, nunca en producción): `infra/scripts/verificar-copia.sh` hace una
copia, cambia datos, restaura y compara cada tabla y cada archivo.

## 8. Actualizar a una versión nueva

Con `sudo ./deploy.sh` (sección 0) estos pasos se hacen solos. A mano:

1. Haz una copia (sección 7).
2. Descarga el código: `git pull` o la etiqueta de la versión.
3. Construye y migra:

   ```bash
   dc build
   dc run --rm api alembic upgrade head
   dc up -d
   ```

4. Repite las comprobaciones de la sección 6.

**Volver atrás**, si la versión nueva no arranca o tiene un fallo grave:

```bash
sudo ./deploy.sh --volver             # a la que había antes de actualizar
sudo ./deploy.sh --volver <versión>   # a otra anterior (git log --oneline)
```

- **No se pierde nada**: hace una copia, cambia el código, lo construye y lo arranca sin tocar la base. Las
  migraciones solo añaden, así que el código anterior funciona con los datos nuevos. No restaures una copia
  para esto: borraría lo ocurrido desde que se hizo.
- Deja las tareas programadas que tenía esa versión y comprueba la portada y el contenido.
- Si esa versión no se puede construir, no arranca o la orden se corta antes de que arranque, se repone la que había,
  con sus tareas. Corrige lo que diga y repite la orden. También se puede repetir si arranca y falla alguna comprobación.
- **Lo que la versión anterior no conoce deja de aplicarse** mientras tanto. Una versión sin el Área Peñasagra
  responde 404 en ella, y una anterior a la 025 no sabe qué módulos están cerrados y los muestra todos.

Cuando la versión nueva esté arreglada: `git switch main && sudo ./deploy.sh`.

## 9. Recuperar el acceso al panel

| Situación | Comando |
|---|---|
| Contraseña olvidada | `dc run --rm api python -m app.cli restablecer-password <usuario>` (revoca sus sesiones) |
| Sospecha de sesión robada | `dc run --rm api python -m app.cli revocar-sesiones <usuario>` |
| Cuenta desactivada | `dc run --rm api python -m app.cli activar <usuario>` |
| Ver las cuentas | `dc run --rm api python -m app.cli listar-admins` |
| Nueva cuenta | `dc run --rm api python -m app.cli crear-admin <usuario>` |

Tras 8 intentos fallidos en 15 minutos desde la misma IP, el acceso se bloquea hasta que pasa la
ventana (`LOGIN_MAX_INTENTOS` y `LOGIN_VENTANA_MINUTOS`). El panel no tiene recuperación por
correo: el correo transaccional es solo del Área Peñasagra (sección 15).

## 10. Mantenimiento

- **Archivos subidos sin uso**: `dc run --rm api python -m app.cli limpiar-archivos` lista los
  archivos sin referencias con más de 24 horas. Con `--borrar` los elimina después de escribir
  `BORRAR`. Haz antes una copia. Los tracks de las quedadas y las rutas tienen su propia orden (§22).
- **Registros**: `dc logs --since 24h api web worker`. El `worker` no escribe direcciones ni
  enlaces.
- **Vistas de revisión `/pantallas`**: desactivadas en producción. Para revisarlas en local,
  `PANTALLAS=si` (lo hace `compose.dev.yaml`).

## 11. Ensayo de despliegue (feature 011)

El ensayo se hizo en la máquina de desarrollo, sin servidor ni dominio real:

1. **Clon limpio** de la rama en una carpeta temporal.
2. **`.env` propio**: `COMPOSE_PROJECT_NAME=trail-ensayo`, `WEB_PORT=8090`,
   `PUBLIC_ORIGIN=http://localhost:8090` y contraseña aleatoria.
3. **Sin `compose.produccion.yaml`**, porque no hay dominio para HTTPS.
4. **Pasos 2, 5 y 7**: restauración de una copia del entorno de desarrollo sobre la base nueva.
5. **Comprobaciones**: las de la sección 6 que no dependen de HTTPS.
6. **Retirada**: `docker compose -p trail-ensayo down -v`. Solo elimina los volúmenes del ensayo;
   el entorno de desarrollo (`trail-penasagra`) no se toca.

**Resultado (2026-11-20)**:

| Comprobación | Valor |
|---|---|
| Clon limpio (sin `datos_iniciales` ni `.env`) | OK |
| De la construcción a la restauración | 19 s |
| `/api/ready` | `disponible` |
| Páginas | `/` 200, `/no-existe` 404, detalle con `og:url` del ensayo |
| Clasificaciones de 2026 | 63/205/224 |
| Acceso al panel | Con la cuenta restaurada |
| Archivos | 42 restaurados, servidos con bytes idénticos |
| Entorno de desarrollo | Intacto tras la retirada |

## 12. Migración desde la web anterior en la misma MV

> `deploy.sh` (sección 0) hace esta migración entera, con la vuelta atrás automática si la web
> nueva no responde. Esta sección queda como referencia del procedimiento manual.

La web anterior (v2) se ejecuta en la MV con su propio `docker-compose.yml`: un servicio `app` y
un `caddy` que ocupa los puertos 80/443 y tiene los certificados de `trailpeñasagra.com`. Las dos
webs no pueden usar los puertos a la vez, así que el cambio consiste en parar una y arrancar la
otra. **Las comprobaciones y la carga de datos se hacen antes de parar la v2**, para que el corte
dure solo lo que tarda Caddy en pedir los certificados (segundos).

1. **Preparar la v3** en una carpeta nueva, sin tocar la v2 (por ejemplo `/srv/trail-v3`):

   ```bash
   git clone https://github.com/jrcosio/trailcorremosadriana_v3.git /srv/trail-v3 && cd /srv/trail-v3
   cp .env.example .env    # y edítalo (sección 2), con, como mínimo:
   #   POSTGRES_PASSWORD=<secreto: openssl rand -base64 32>
   #   PUBLIC_ORIGIN=https://xn--trailpeasagra-okb.com
   #   SITE_ADDRESS=xn--trailpeasagra-okb.com
   #   ALMACENAMIENTO=local    (o s3 con los datos de R2, sección 4)
   dc() { docker compose -f compose.yaml -f compose.produccion.yaml "$@"; }
   dc config > /dev/null && dc build
   ```

2. **Base de datos y datos** (la web aún no está publicada; solo arrancan `db` y `api`):

   ```bash
   dc up -d db
   dc run --rm api alembic upgrade head
   dc run --rm api python -m app.cli importar-inicial
   V2=/ruta/a/trailcorremosadriana_v2/datos/2026     # los CSV ya están en la MV, en la carpeta de la v2
   dc run --rm -T api python -m app.cli importar-clasificacion --carrera trail-27k --edicion 2026 \
     --titulo "Clasificación Trail Peñasagra 2026" --archivo Clasificacion_27km.csv --publicar < $V2/Clasificacion_27km.csv
   dc run --rm -T api python -m app.cli importar-clasificacion --carrera speed-14k --edicion 2026 \
     --titulo "Clasificación Speed Trail 2026" --archivo Clasificacion_14km.csv --publicar < $V2/Clasificacion_14km.csv
   dc run --rm -T api python -m app.cli importar-clasificacion --carrera familiar-7k --edicion 2026 \
     --titulo "Clasificación Familiar Peñasagra 2026" --archivo Clasificacion_marcha.csv --publicar < $V2/Clasificacion_marcha.csv
   dc run --rm api python -m app.cli crear-admin <tu-usuario>   # pide la contraseña dos veces
   ```

   Resultado esperado: 63, 205 y 224 participantes. Es una instalación limpia, sin los datos de
   prueba del entorno de desarrollo.

3. **Cambio** (el corte empieza aquí):

   ```bash
   cd /ruta/a/trailcorremosadriana_v2 && docker compose down    # SIN -v: conserva la v2 para volver
   cd /srv/trail-v3 && dc up -d
   dc logs -f web    # espera a «certificate obtained successfully» para el dominio y para www
   ```

4. **Comprobaciones**: las de la sección 6 y el acceso al panel (sección 13).

5. **Vuelta atrás** si algo falla (los datos de la v3 se conservan en sus volúmenes):

   ```bash
   cd /srv/trail-v3 && dc down
   cd /ruta/a/trailcorremosadriana_v2 && docker compose up -d
   ```

6. **Después**: programa las copias (sección 7). Cuando la v3 lleve unos días estable, puedes
   borrar la carpeta y los volúmenes de la v2.

## 13. Acceso al panel de administración

- **Dirección**: `https://<dominio>/admin`; con el dominio actual,
  `https://trailpeñasagra.com/admin`. No hay enlace desde la web pública.
- **Cuenta**: no hay usuario ni contraseña por defecto. La cuenta se crea en la MV con
  `dc run --rm api python -m app.cli crear-admin <usuario>` (sección 12, paso 2). La contraseña
  se pide oculta, dos veces, y debe tener entre 12 y 128 caracteres y ser distinta del usuario.
  Para crear más cuentas, repite el comando con otro usuario.
- **Sesión**: dura 8 horas (`SESSION_HOURS`) y se cierra con «Cerrar sesión». La cookie es
  `Secure`, así que el panel solo funciona por HTTPS.
- **Contraseña olvidada, cuenta bloqueada o sesión sospechosa**: sección 9. Tras 8 intentos
  fallidos en 15 minutos desde la misma IP hay que esperar a que pase la ventana.
- **Qué se gestiona**:
  - noticias, galería, pruebas y recorridos;
  - inscripciones y Dorsal Solidario;
  - fecha y contador;
  - clasificaciones (CSV);
  - patrocinadores y colaboradores;
  - reglamento;
  - contacto.

## 14. Ensayo en modo producción con HTTPS (feature 012)

Hecho en la máquina de desarrollo, sin servidor ni dominio real:

1. **Clon limpio**.
2. **Proyecto `trail-prod-ensayo`** con `compose.yaml` + `compose.produccion.yaml`.
3. **Dominio de prueba con «ñ»**: `SITE_ADDRESS=trailpeñasagra.localhost` y
   `PUBLIC_ORIGIN=https://trailpeñasagra.localhost`. Los `.localhost` reciben un certificado de la
   CA interna de Caddy en lugar de Let's Encrypt; el resto del mecanismo es el mismo.
4. **Puertos** 80/443 de la máquina.

Resultado en `docs/ESTADO_PROYECTO.md` (pruebas de la 012).

## 15. Área Peñasagra: correo y `worker` (feature 013)

El área de cuentas de corredor está **apagada** en producción (`AREA_ACTIVA=no`) hasta que la
asociación apruebe su apertura. Apagada, `/area-penasagra` y su API responden 404, la cabecera no
muestra el acceso y el panel no muestra el grupo «ÁREA PEÑASAGRA». El `worker` arranca igual y
deja los correos en la cola si no hay transporte.

**Encenderla** exige en el `.env` (sin estos valores la API y el `worker` no arrancan, y
`deploy.sh` se detiene en el paso 1 diciendo cuáles faltan):

| Variable | Valor |
|---|---|
| `AREA_ACTIVA` | `si` |
| `CORREO_TRANSPORTE` | `smtp` |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_SEGURIDAD` | Servidor de la asociación: `starttls` (587) o `ssl` (465) |
| `SMTP_USUARIO`, `SMTP_PASSWORD` | Credenciales del buzón remitente. **Nunca** se versionan |
| `CORREO_REMITENTE` | Por ejemplo `Trail Peñasagra <no-responder@dominio>` |
| `CONDICIONES_VERSION` | Versión de las condiciones que apruebe la asociación |
| `CARNET_SECRETO` | Clave del carnet, de 32 caracteres o más (feature 014, sección 16) |

Los demás ajustes (`AREA_SESION_DIAS`, los límites `AREA_*` y `CORREO_MAX_POR_MINUTO`, sección 26) tienen
valores por defecto documentados en `.env.example`. Tras cambiar el `.env`: `dc up -d api worker web`.

**Comprobar el correo** después de encenderla:

```bash
dc run --rm api python -m app.cli correo-prueba <tu-dirección> --ya
#   «Correo de prueba enviado.»  → ha salido; mira la bandeja (y la de spam)
#   «No se ha podido enviar: …»  → error permanente (5xx): revisa el remitente y la dirección
#   «… se reintentará: …»        → error temporal: servidor caído o lento; se reintenta solo
#   «… SMTPAuthenticationError»  → usuario o contraseña: corrige `SMTP_USUARIO` y `SMTP_PASSWORD`
dc exec db psql -U trail -c "SELECT ultimo_intento_en, ultimo_exito_en, ultimo_error, detalle FROM procesos"
dc exec db psql -U trail -c "SELECT estado, count(*) FROM correos GROUP BY estado"
```

Sin `--ya`, el correo de prueba entra en la cola y lo envía el `worker` en unos segundos. El
resumen del panel (`/admin/area-penasagra`) muestra los pendientes, los fallidos, el último envío
correcto y el último error.

**Cómo funciona la cola**:

- **Reintentos**: un correo que no sale por un fallo pasajero se reintenta a los 1, 5, 15, 60 y
  240 minutos; tras el sexto fallo queda `fallido`. Un rechazo definitivo del servidor (5xx) lo
  deja `fallido` al momento.
- **Contraseña rechazada** (decisión P33): también se reintenta. Hay unas 5 h 20 min para corregirla en
  el `.env` y ejecutar `dc up -d api worker web`; los correos pendientes salen solos. El error se ve en
  el resumen del panel desde el primer intento.
- **Reinicios**: un reinicio o una parada del `worker` (`dc restart worker`) no pierde correos.
  Termina el lote en curso y sale; lo pendiente sale al volver. En un envío de «Comunicaciones» solo
  termina el correo que está entregando. Docker le da un minuto antes de cortarlo.
- **Datos**: una vez enviado, fallido o cancelado, la cola ya no guarda los datos del mensaje,
  como los enlaces de un solo uso.
- **Registros**: `dc logs --since 24h worker` muestra cuántos se enviaron, reprogramaron o
  fallaron en cada lote, sin direcciones.

**Cuentas**: el panel permite buscar cuentas, suspenderlas o reactivarlas con motivo, reenviar
la verificación y consultar la auditoría. Una cuenta que se da de baja queda anonimizada (decisión
P21). No hay órdenes de operador para las cuentas de corredor: todo se hace desde el panel.

## 16. Área Peñasagra: socios, carnet y verificador (feature 014)

**Clave del carnet** (`CARNET_SECRETO`): con ella se derivan los códigos de los QR de los
carnets. Con el área encendida es obligatoria en producción y debe tener 32 caracteres o más;
sin ella, la API no arranca y `deploy.sh` se detiene en el paso 1. Se genera una vez:

```bash
openssl rand -hex 32     # pegar el resultado en el .env de la MV como CARNET_SECRETO=…
```

- **No se cambia** salvo que se sospeche que se ha filtrado. Cambiarla invalida al instante
  todos los QR: el verificador dirá «Membresía no activa» con cualquier carnet anterior, y cada
  socio recibe uno nuevo la próxima vez que abra su carnet en el área (queda en la auditoría
  como acción del sistema). Para un solo carnet, basta con «Regenerar carnet» en la ficha del
  socio. También dejan de valer los enlaces para no recibir novedades de los correos ya enviados
  (sección 26).
- Como las demás credenciales, nunca se versiona y solo vive en el `.env` de la MV.
- Tras cambiarla: `dc up -d api worker web`.

**Verificador** (`/verificar/<código>`, la página que abre un comercio al escanear el QR):

- Responde con `noindex`, `no-referrer` y `no-store`, y solo con el área encendida; apagada, da
  404.
- El código no queda en ningún registro: la API lo sustituye por `…` en el suyo (`dc logs api`
  muestra `/api/area/verificar/…`), y Caddy, que no guarda registro de acceso, hace lo mismo
  cuando anota un fallo. Vale también para el del enlace de baja y para lo que se busca en el panel.
- Admite 30 resultados «Membresía no activa» cada 15 minutos por dirección IP; después responde
  «Demasiadas comprobaciones» hasta que pase la ventana. Como los demás límites, está en
  `limites_login`.

**Socios desde el panel** (`/admin/area-penasagra`): no hay órdenes de operador para los socios.

- Registrar una anualidad cobrada en efectivo, Bizum o transferencia, o de cortesía, desde la
  ficha de la cuenta (nunca figura como pago en línea, decisión P15).
- Revocar una anualidad registrada por error: la anualidad se conserva marcada.
- Suspender o reactivar una membresía y regenerar el carnet, siempre con motivo.
- Exportar el listado filtrado en CSV: la exportación queda en la auditoría.
- Configurar los planes Base y Colaborador. Desde la feature 015, un plan con importe y precio
  único de Stripe se puede pagar en línea (sección 17).
- Crear la cuenta de una persona e invitarla por correo (decisión P22).

Con el área apagada, nada de esto se ve: la web y el panel quedan como antes de la 014.

## 17. Área Peñasagra: cuota con pago en Stripe (features 015 y 016)

Los socios pagan la cuota anual en la página alojada por Stripe; la web nunca ve la tarjeta.
Solo el servidor, al recibir el aviso firmado de Stripe, concede la anualidad. Los pagos están
**desactivados** mientras `PAGOS_ACTIVOS` no valga `si`: Mi membresía dice que el alta en línea
está temporalmente indisponible y el alta manual del panel sigue funcionando.

**Variables** (solo del servicio `api`; el `worker` no las necesita):

| Variable | Valor |
|---|---|
| `PAGOS_ACTIVOS` | `si` para activarlos (por defecto `no`). Solo tiene efecto con `AREA_ACTIVA=si` |
| `STRIPE_SECRET_KEY` | Clave **restringida** del modo real (`rk_live_…`); una secreta (`sk_live_…`) también vale. **Nunca** se versiona |
| `STRIPE_WEBHOOK_SECRET` | Secreto de firma del endpoint del webhook (`whsec_…`). **Nunca** se versiona |

Con el área y los pagos activos en producción, la API no arranca sin las dos credenciales con su
prefijo, y `deploy.sh` se detiene en el paso 1 diciendo cuáles faltan (nunca su valor). Tras
cambiarlas: `dc up -d api`. El panel dice en el Resumen y en el editor de cada plan cómo están:
«Desactivados», «Sin configurar», «Activos · modo de pruebas» o «Activos · modo real».

**Clave restringida** (en Stripe, en el modo real: Desarrolladores → Claves de API → crear una
clave → «Crea tu propia integración» → «Permisos personalizados»). Ha de empezar por `rk_live_`.
Lo que usa la web, y nada más:

| Recurso | Permiso | Para qué |
|---|---|---|
| Customers | Escritura | Crear el cliente de Stripe de la cuenta (solo con su número interno) |
| Checkout Sessions | Escritura | Crear, consultar y cerrar la página de pago |
| Prices | Lectura | Comprobar el precio al guardar el plan |
| Payment Intents, y Charges and Refunds | Lectura | Leer el cobro: la página del recibo, lo reembolsado y las disputas |
| Subscriptions | Escritura | Consultar la renovación automática, detenerla, reanudarla y cancelarla (016) |
| Invoices | Escritura | Leer las facturas anuales y anular la que quede abierta al cancelar (016) |
| Payment Disputes | Lectura | Saber cómo va una disputa (016) |
| Customer Portal | Escritura | Abrir la gestión del método de pago de cada persona (016) |

La lista está confirmada en la validación con Stripe en modo de pruebas (2026-12-22): son nueve
permisos, cuatro de lectura y cinco de escritura. Si falta uno, el panel lo dice al guardar el
precio («Stripe ha rechazado la comprobación del precio. Revisa la clave.») o el pago no se puede
iniciar. «Resincronizar» en la ficha de un socio falla si faltan los de la 016.

**Alta del webhook** (Desarrolladores → Webhooks → Añadir endpoint):

- URL: `https://<dominio>/api/stripe/webhook` (con el dominio en *punycode*:
  `https://xn--trailpeasagra-okb.com/api/stripe/webhook`);
- eventos, solo estos:
  - el pago: `checkout.session.completed` y `checkout.session.expired`;
  - la renovación automática (016): `invoice.paid`, `invoice.payment_failed`,
    `customer.subscription.created`, `customer.subscription.updated` y
    `customer.subscription.deleted`;
  - las devoluciones y las disputas (016): `charge.refunded`, `refund.updated`, `refund.failed`,
    `charge.dispute.created`, `charge.dispute.updated` y `charge.dispute.closed`;
- versión de la API: `2026-12-16.endive`, la misma que fija la web;
- el secreto de firma que muestra Stripe va a `STRIPE_WEBHOOK_SECRET`.

El webhook no lleva sesión, Origin ni CSRF: lo protege la firma. Un aviso mal firmado responde
400 sin ningún efecto; con los pagos sin configurar, 503 (Stripe lo reintentará). Con el área
apagada, 404.

**Precios de los planes**: en el panel, editor de cada plan, se fija el importe aprobado y se
pega la referencia de su precio de pago único de Stripe (`price_…`), creado en euros y con el
mismo importe. Al guardar se comprueba en Stripe; si no cuadra, se dice por qué y no se guarda.
Un pago ya empezado se cobra con el importe con el que se inició.

**La página de pago de Stripe**:

- Además del formulario de tarjeta, Stripe ofrece Apple Pay, Google Pay y Link. Los tres pagan
  con tarjeta y al momento; P25 solo excluye los métodos diferidos. Si la asociación no los
  quiere, se quitan en Stripe, en Configuración → Pagos → Métodos de pago.
- La primera vez, Stripe pide el correo y lo guarda en su cliente, igual que el nombre del titular
  de la tarjeta en el cobro. La web no se lo envía: crea el cliente solo con el número interno de
  la cuenta. La asociación debe saber que Stripe tiene esos datos.

**Pagos pendientes antiguos**: la caducidad de la página de pago es la de Stripe. Para cerrar
los que se quedaron a medias y completar los recibos que falten:

```bash
dc run --rm api python -m app.cli revisar-pagos            # pendientes de más de 24 h
dc run --rm api python -m app.cli revisar-pagos --horas 0  # todos los pendientes
```

Imprime un resumen sin datos personales y deja el resultado en `procesos`. Lanzarla dos veces no
cambia nada más. Desde la 016, `conciliar-pagos` hace esto y además revisa las renovaciones
(sección 18); la 017 la incluirá en la tarea programada.

**Un pago en revisión** (panel → «Incidencias»): Stripe cobró, pero algo no coincide (importe,
moneda, modalidad, titular, una cuenta suspendida o dada de baja, un cobro repetido…). El dinero
queda registrado y **no** se ha concedido nada; la persona ve «Pago recibido y en revisión».

1. Abrir la incidencia y su pago: muestran lo esperado, lo recibido y la referencia de la
   operación, que se copia para buscarla en el panel de Stripe.
2. Decidir con la persona: devolver el dinero desde el panel de Stripe, o registrar la anualidad
   a mano desde la ficha de su cuenta («Registrar anualidad»).
3. «Resolver» la incidencia con una nota de lo hecho. Resolverla no cambia el pago ni concede
   nada; la persona pasa a ver «Pago revisado por la asociación».

**Secretos**: la clave y el secreto no salen en respuestas, registros ni en el panel. Una
comprobación rápida tras desplegar:

```bash
dc logs api | grep -c -E 'sk_(test|live)_|rk_(test|live)_|whsec_'   # 0
```

No se define `STRIPE_LOG`: haría que el SDK escribiera las peticiones fuera del registro.

**Comprobar toda la configuración** (feature 025), antes de abrir los pagos y después de cambiar una clave, el
webhook, una cuota o un precio:

```bash
dc exec -T api python -m app.cli comprobar-stripe
```

Solo lee. Dice si la clave es de pruebas o real y si encaja con el servidor, si el secreto de los avisos tiene su
formato, cuándo llegó el último aviso firmado y si el precio de cada modalidad coincide con su cuota. Termina con 1
si algo no cuadra. Lo que hay que decidir y autorizar antes de cobrar de verdad está en
[`docs/socios/COBROS_REALES.md`](socios/COBROS_REALES.md).

## 18. Área Peñasagra: renovación automática (feature 016)

Quien la elige paga la cuota cada año, hasta que la desactiva. La web nunca cobra por su cuenta:
Stripe hace el cargo anual y la anualidad se concede solo cuando confirma que la factura está
pagada. Entre el fin de una anualidad y el cobro de la siguiente pasa alrededor de una hora; en ese
rato el carnet no vale y Mi membresía dice «Se está cobrando tu renovación».

**Antes de ofrecerla**, en el modo real de Stripe:

1. **Permisos y avisos**: añadir a la clave restringida y al endpoint del webhook los de la feature
   016 que lista la sección 17. Sin ellos, los cobros anuales no se aplican.
2. **Precio anual de cada plan**: recurrente, en euros, cada año y por el mismo importe que la cuota.
   Su referencia (`price_…`) se pega en el editor del plan, que lo comprueba en Stripe.
3. **Portal de clientes** (Configuración → Facturación → Portal de clientes), donde la persona cambia
   su tarjeta. La web usa la configuración por defecto y **no abre el portal** si no cumple esto:
   - cambiar de plan o de cantidad: desactivado;
   - pausar la suscripción: desactivado;
   - cancelar la suscripción: permitido solo «al final del periodo de facturación».
4. **Reintentos de cobro** (Configuración → Facturación → Suscripciones y correos electrónicos): los
   que quiera la asociación y, tras el último, **cancelar la suscripción**. Cada intento fallido
   queda en «Incidencias» y la persona recibe un solo correo por factura.
5. Por último, activar «Renovación automática» en el editor del plan. Hasta entonces nadie la ve.

Desactivarla después en el plan deja de ofrecerla, pero **no** cancela las que ya están en marcha.

**Qué la detiene** (siempre se avisa a la persona por correo, salvo en la baja):

| Qué ocurre | Efecto |
|---|---|
| La persona la desactiva, o se da de baja | Sin más cargos. Al desactivarla conserva lo pagado y puede volver a activarla |
| Se suspende la membresía o la cuenta (P28) | Se desactiva. Reactivar la membresía no la vuelve a activar |
| Se cambia la cuota del plan (P29) | Se desactiva la de quienes aceptaron otro importe; renuevan como la primera vez. El editor dice a cuántos afecta antes de guardar |
| Se devuelve todo el importe (P30) | Se revoca esa anualidad y se desactiva |
| Se revoca la anualidad vigente o una futura | Se desactiva |

Si Stripe no confirma una cancelación, la ficha del socio lo dice y se reintenta con cada aviso y con
`conciliar-pagos`. Mientras tanto, Stripe podría intentar un cobro.

**Devoluciones y disputas** (P30): se hacen y se responden en el panel de Stripe; la web solo las
refleja, con una incidencia. Devolver **todo** revoca la anualidad al momento; devolver una parte o
una disputa no la cambian, aunque se pierda: si procede, se revoca a mano en la ficha del socio.

**Conciliación**: recupera lo que se haya perdido si los avisos no llegaron (una caída, un permiso o
un evento sin configurar).

```bash
dc run --rm api python -m app.cli conciliar-pagos            # lo pendiente de más de 24 h
dc run --rm api python -m app.cli conciliar-pagos --horas 0  # todo lo pendiente
```

Incluye `revisar-pagos`, completa las cancelaciones que falten, y revisa las renovaciones con el cargo
vencido y las devoluciones y disputas de los últimos 30 días. Imprime un resumen sin datos
personales, lo deja en `procesos` y sale con un código distinto de 0 si algo falló. Repetirla no cambia
nada más. `deploy.sh` la programa cada día (sección 19); tras una caída se puede lanzar a mano.

Para una sola persona, «Resincronizar» en la ficha del socio hace lo mismo y lista los cambios.

## 19. Área Peñasagra: avisos de la cuota y tareas programadas (feature 017)

Los avisos salen solos: 30, 7 y 1 día antes del fin de la cuota o del próximo cargo, y al caducar. Los
de fecha se envían de 9:00 a 21:00, hora peninsular (P31 y P32). Cada aviso sale una sola vez y se
comprueba otra vez justo antes de enviarlo.

**Tareas del servidor**: con `AREA_ACTIVA=si`, `deploy.sh` las deja en el crontab de quien lo ejecuta y
conserva las demás tareas:

| Tarea | Cuándo | Qué hace |
|---|---|---|
| `procesar-avisos` | Cada hora, en el minuto 5 | Crea los avisos que tocan; los envía el `worker` |
| `limpiar-datos` | Cada día a las 05:20 | Borra los datos que han cumplido su plazo (sección 27) |
| `conciliar-pagos` | Cada día a las 05:35 | La conciliación de la sección 18. Solo con Stripe configurado |

```bash
infra/scripts/tareas.sh ver        # las que hay
infra/scripts/tareas.sh instalar   # ponerlas o actualizarlas; repetirlo no duplica nada
infra/scripts/tareas.sh retirar    # quitar solo estas
tail -n 40 /srv/copias-trail/tareas.log          # el registro (COPIAS_DIR), sin datos personales
dc exec -T api python -m app.cli procesar-avisos  # lanzarla ahora
```

- **Dos a la vez**: la segunda no hace nada y lo dice. Un proceso que muere a mitad no deja nada
  bloqueado.
- **Tras una parada** no hay que hacer nada: la siguiente vuelta manda a cada socio solo el aviso más
  cercano a su fecha y deja los anteriores como «Omitido».
- **Sin crontab** en el servidor: `deploy.sh` lo avisa. Hay que lanzar las tres órdenes con el
  programador que haya, con la misma frecuencia.
- **Apagar el área** o poner `TAREAS_PROGRAMADAS=no` y repetir `deploy.sh` retira las tres tareas.

**La alerta del resumen** (`/admin/area-penasagra`): sale en rojo, arriba, si un proceso lleva más de
la cuenta sin terminar bien. El plazo son las «Horas para la alerta de los procesos» de Ajustes del área
(3 al empezar); la conciliación y la limpieza, que son diarias, tienen un día más. Sin Stripe configurado,
la conciliación no se vigila. `deploy.sh` lanza las tres órdenes una vez al terminar, así que tras desplegar no debería verse.

| Proceso | Qué pasa mientras | Qué hacer |
|---|---|---|
| Avisos de la cuota | No se crean avisos nuevos; los que ya están en la cola salen | `tareas.sh ver`; si falta la tarea, `tareas.sh instalar`. Si está, `tail` de `tareas.log` y lanzarla a mano |
| Envío de correo | Los correos se quedan en la cola y salen al volver | `dc ps worker` y `dc logs --tail 50 worker` (sección 15) |
| Conciliación con Stripe | Los cobros cuyo aviso no llegó no se recuperan solos | Como los avisos, con `conciliar-pagos` (sección 18) |
| Limpieza diaria de datos | Se guardan más tiempo del debido datos que ya no hacen falta | Como los avisos, con `limpiar-datos` (sección 27) |

El «Último error» que acompaña a los avisos y a la conciliación dice cuántas operaciones quedaron sin
completar, sin datos personales. Las demás sí se han hecho, y las que fallan se vuelven a intentar en la
siguiente vuelta.

**Lo que se hace desde el panel**, sin entrar en el servidor:

- **Avisos**: lo que está en cola, lo fallido, lo enviado y lo omitido con su motivo. «Reintentar»
  devuelve un aviso fallido a la cola con los datos de hoy y a la dirección actual de la persona; si ya
  no procede, no se envía y queda como «Omitido».
- **Ficha del socio → «Reenviar un aviso»**: solo ofrece los que describen su situación de hoy. No
  cambia ni sustituye a los automáticos.
- **Ajustes del área**: los días de aviso (hasta cinco, entre 1 y 90), si se avisa al caducar y las
  horas de la alerta. Valen desde la siguiente vuelta. Las plantillas se pueden ver, no editar.

Reintentar, reenviar y cambiar los ajustes quedan en Auditoría.

## 20. Área Peñasagra: empresas y ventajas para socios (feature 018)

Todo se hace desde el panel, en **Área Peñasagra → Empresas y ventajas**. No hay nada que programar en
el servidor ni variables nuevas: solo la migración `0016_ventajas`, que `deploy.sh` aplica como las demás.

**Añadir una empresa**: se elige un colaborador que ya está en la web o se crea una empresa nueva, que
aparece también en «Colaboradores», sin publicar. Nace sin habilitar. En su ficha hay dos interruptores
que no dependen uno del otro:

| Interruptor | Qué cambia |
|---|---|
| Logotipo en la web pública | Si cualquier visitante lo ve en la portada y en «Patrocinadores y colaboradores» |
| Habilitada en el área | Si los socios ven sus ventajas publicadas |

**Una ventaja se ve** solo si se cumple todo a la vez: la empresa está habilitada, la ventaja está
publicada, hoy está entre su primer y su último día (los dos incluidos, hora peninsular) y la cuota
vigente del socio es de la modalidad elegida. Si falta algo, el panel dice qué. No hay que esperar a
ninguna tarea: el cambio vale desde la siguiente vez que el socio abre su inicio.

| Para retirar | Qué hacer |
|---|---|
| Una ventaja | «Despublicar», o ponerle último día |
| Todas las de una empresa, por un tiempo | Apagar «Habilitada en el área» |
| Una empresa que ya no colabora | «Archivar la empresa». Al recuperarla, vuelve sin habilitar |

- **Borrar**: ni las empresas del área ni las ventajas se borran. Un colaborador con ficha tampoco se
  puede eliminar desde «Colaboradores»: el panel lo explica.
- **Archivar no toca la web pública**: si el logotipo está publicado, sigue ahí hasta que se apague su
  interruptor.
- **El código** solo lo reciben los socios que pueden usar la ventaja, y lo ven al pulsar «Ver código».
  No sale en los listados del panel ni en Auditoría. **Las imágenes** sí son públicas para quien tenga su
  dirección: el código no debe ir en la foto.
- **El contacto de la empresa** (correo, teléfono y dirección) lo ven los socios: hay que poner solo el
  que la empresa quiera dar.
- Las altas y los cambios quedan en Auditoría.

## 21. Área Peñasagra: Pasaporte del corredor (feature 019)

El Pasaporte reúne los resultados de una persona en el trail, con sus estadísticas y sus diplomas. Un
resultado entra en él solo cuando alguien de la organización comprueba que es suyo. No hay variables ni
tareas nuevas: solo la migración `0017_pasaporte`, que `deploy.sh` aplica como las demás.

**Nace cerrado.** Se abre en **Área Peñasagra → Ajustes**, en «Quién puede usar el Pasaporte», cuando la
asociación haya decidido quién revisa y con qué datos se comprueba cada solicitud:

| Acceso | Qué pasa |
|---|---|
| Cerrado | Nadie lo usa: en el área se anuncia como «Próximamente». Lo ya vinculado se conserva |
| Abierto a todas las cuentas | Cualquiera con el correo verificado, sea socio o no |
| Solo para socios | Quien ha sido socio consulta y descarga; para pedir más, su membresía tiene que estar activa |

**Revisar una solicitud** (Área Peñasagra → Vinculaciones; el Resumen dice cuántas esperan):

1. Compara lo que escribió la persona con la fila oficial. Que coincidan el nombre, el dorsal o el club no
   basta, porque son públicos: hay que mirar un dato de la organización, como la inscripción.
2. Elige la fila, marca que lo has comprobado y aprueba. Un resultado solo puede ser de una cuenta: si ya es
   de otra, el panel dice de cuál.
3. Si falta algo, «Pedir una aclaración». La persona ve la pregunta en su Pasaporte y contesta ahí. **No se
   envía ningún correo**: la solicitud espera a que entre.
4. Si no se puede acreditar, «Rechazar». La persona lee el motivo y puede volver a pedirlo.

La pregunta y el motivo los lee quien lo pidió: no deben llevar datos de otras personas. La nota interna solo
la ve la administración. En Auditoría queda quién decidió, sin el dorsal ni los textos.

**Al corregir una clasificación** (sustituir el CSV, cambiarla de prueba o borrarla, desde el panel o con
`app.cli`), los resultados que ya estaban vinculados a ella pasan a «En revisión»: dejan de contar y su diploma
no se puede descargar hasta que alguien confirma la fila nueva. El panel avisa antes de guardar y dice después
cuántos hay. Nada se revincula solo, aunque el dorsal siga igual. **Despublicar** una clasificación solo oculta
sus resultados mientras no esté publicada; al publicarla otra vez, vuelven sin revisar nada.

- **Retirar la vinculación**: si se aprobó por error. El resultado queda libre y la persona ve el motivo.
- **Diploma**: se genera en cada descarga con los datos oficiales de ese momento; no se guarda ninguno. Lleva el
  diseño común, sin firmas ni cargos, hasta que la asociación dé una plantilla oficial.
- **Baja de una cuenta**: borra sus solicitudes y sus vinculaciones. La clasificación pública no cambia.

## 22. Área Peñasagra: quedadas y archivos privados (feature 020)

Una quedada es un entrenamiento o una actividad de la asociación, con su ficha, sus plazas y, si se quiere, un
track GPX. No hay variables ni tareas nuevas: solo la migración `0018_quedadas`, que `deploy.sh` aplica como las
demás. **No hay interruptor**: mientras nadie convoque ninguna, la agenda dice que no hay quedadas próximas.

**Quién las convoca** (Área Peñasagra → Organizadores). Busca la cuenta y pulsa «Designar». No hace falta que sea
socia y no se le envía ningún correo: avísala tú. Desde ese momento ve «Organizar quedada» en su área. También se
pueden crear desde el panel, en «Quedadas».

| Persona | Qué puede hacer |
|---|---|
| Socio con la membresía activa | Ver todas las quedadas y quién va, descargar el track, apuntarse y cancelar su plaza |
| Cuenta sin membresía | Ver solo las que se abran a «cualquier cuenta»; no puede apuntarse |
| Quien fue socio y conserva una plaza | Ver esa quedada y cancelar su plaza, sin nombres ni track |
| Organizador | Lo suyo como cuenta y, además, crear quedadas, editarlas y cancelarlas, y ver el listado de las suyas |
| Administración | Todas, y además liberar la plaza de una persona |

- **Nombres**: los socios ven cuántas personas van y, abreviados («Ana P.»), solo los de quienes aceptaron figurar
  en listados en su perfil. El listado completo, sin correos ni teléfonos, lo ven quien organiza y el panel.
- **Editar** no avisa a nadie. Las plazas se conservan, y el aforo no puede bajar de las personas apuntadas.
- **Cancelar** pide un motivo, no se puede deshacer y envía un correo a cada persona con plaza. Para corregir una
  fecha, edita la quedada; no la canceles.
- **Revocar a un organizador**: sus quedadas siguen publicadas y pasan a gestionarse desde el panel. El Resumen las
  cuenta en «Próximas sin organizador».
- **Liberar una plaza** (ficha de la quedada en el panel): pide un motivo, que queda en Auditoría. No avisa a la
  persona.
- **Baja de una cuenta**: libera sus plazas de las quedadas que no han salido y termina su designación. Las
  quedadas que organizó siguen, con la asociación como responsable en lugar de su nombre.

**Los tracks son privados.** Se guardan aparte de las fotos de la web (carpeta `privado/` del mismo almacenamiento)
y nunca se sirven por `/media`. Cada descarga comprueba la sesión y el permiso; un enlace copiado no sirve a quien
no puede ver la quedada. Con Cloudflare R2 no hay que hacer nada, siempre que el *bucket* **siga siendo privado**,
sin dominio público.

- **Copias**: `backup.sh` ya los incluye con `ALMACENAMIENTO=local`, y `verificar-copia.sh` comprueba que vuelven.
- **Tracks sin usar**: si alguien sube un track y no llega a guardar la quedada, queda suelto y nadie puede
  descargarlo. `dc run --rm api python -m app.cli limpiar-privados` lista los que tienen más de 24 horas; con
  `--borrar` los elimina después de escribir `BORRAR`.

## 23. Área Peñasagra: biblioteca de rutas (feature 021)

Una ruta es un recorrido que el grupo repite, con su punto de salida, su distancia, su dificultad y, si se quiere, un
track GPX y un enlace a Wikiloc. Sirve para entrenar por libre y para no teclear cada vez la misma quedada. No tiene
relación con las pruebas de «Carreras». No hay variables ni tareas nuevas: solo la migración `0019_rutas`, que
`deploy.sh` aplica como las demás. La biblioteca empieza vacía.

**Quién las crea**: los organizadores (§22), desde «Quedadas → Rutas» en su área, y la administración, en
Área Peñasagra → Rutas. Se publican al guardarlas.

| Persona | Qué puede hacer |
|---|---|
| Socio con la membresía activa | Ver la biblioteca, filtrarla y descargar los tracks |
| Organizador, aunque no tenga cuota | Lo mismo y, además, crear rutas, corregir y retirar las suyas, y elegirlas en una quedada |
| Cuenta sin membresía | Nada: la biblioteca le explica que es para los socios. En una quedada abierta no ve el enlace a la ruta |
| Administración | Todas, también las de quien ya no organiza |

- **Elegir una ruta en una quedada** copia sus datos y su track. Desde ese momento son independientes: corregir o
  retirar la ruta no cambia las quedadas que ya la usaban, y ajustar la quedada no cambia la ruta.
- **Distancia y desnivel**: al subir un GPX, la web los propone y dibuja el perfil de altitud. Son aproximados y se
  pueden corregir. Si el track no lleva altitudes, solo propone la distancia.
- **Retirar** quita la ruta de la biblioteca y de las que se pueden elegir. Se puede volver a publicar cuando se
  quiera, no avisa a nadie y queda en Auditoría.
- **Quién la propuso**: sale abreviado («Ana P.») solo si esa persona acepta figurar en listados; si no, o si da de
  baja su cuenta, pone «Organización». Sus rutas siguen publicadas.
- **Track**: es privado, con las mismas garantías, copias y limpieza que los de las quedadas (§22). Se entrega tal como
  se subió: conviene comprobar antes que no empieza ni termina en un domicilio. Cada persona puede subir veinte
  archivos por hora; copiar el de una ruta cuenta como una subida.

## 24. Área Peñasagra: artículos exclusivos (feature 022)

La asociación abre campañas con artículos para sus socios, gratuitos o de pago, y encarga lo que se ha pedido. No es una
tienda: cada socio puede tener **una unidad de cada artículo** (decisión P42). No hay variables ni tareas nuevas: solo la
migración `0020_articulos`, que `deploy.sh` aplica como las demás. No hay ninguna campaña hasta que se crea.

Todo se hace en Área Peñasagra → **Campañas** y **Pedidos**:

1. **Preparar**: título, descripción, plazo, lugar y fechas de recogida, y condiciones. Es un borrador que nadie más ve. En
   «Estado» dice lo que falta para poder abrirla.
2. **Añadir los artículos**: nombre, foto, precio (o gratis) y, si las hay, variantes, una por línea. Las fotos son
   públicas para quien tenga su dirección desde que se suben, como las demás de la web.
3. **Abrir**: los socios con la membresía activa la ven durante el plazo. Al terminar deja de admitir pedidos sola.
4. **Cerrar**: fija el encargo y no se puede deshacer. Si alguien tiene la página de pago abierta, la web pregunta antes a
   Stripe: lo cobrado entra y lo demás se anula. Si hay cobros en revisión, primero hay que resolverlos.
5. **Descargar el encargo**: un CSV para el proveedor con las unidades de cada artículo y variante, sin datos de nadie.
6. **Avanzar**: «En producción» y «Disponible para recogida» se marcan de una vez para toda la campaña o para un artículo. Al
   pasar a disponible sale un correo a cada persona con el lugar y las fechas: conviene revisarlos antes.
7. **Entregar**: de uno en uno, en Pedidos, cuando la persona lo recoge. Se puede deshacer con un motivo.

| Situación | Qué ocurre |
|---|---|
| Un socio se arrepiente de un regalo | Lo anula en «Mis pedidos», mientras la campaña siga abierta y en plazo |
| Se arrepiente de algo pagado | Escribe a la organización. Se devuelve en Stripe (§17) |
| Devolución de todo el importe, sin entregar | El pedido se anula solo y queda una incidencia informativa |
| Devolución de una parte, disputa, o ya entregado | El pedido no cambia. Queda una incidencia para decidir |
| Llega un cobro con la campaña ya cerrada | El pedido sale «En revisión»: **Admitir el pedido**, y consta como cambio tras el corte, o devolver el dinero en Stripe |
| Alguien deja de ser socio | Conserva sus pedidos y puede recogerlos. No puede hacer otros |
| Alguien da de baja su cuenta | Sus regalos sin entregar de campañas sin cerrar se anulan. Los demás pedidos siguen, sin su nombre |

- **Precio**: se escribe en el panel, de 0,50 € a 9.999,99 €. No hay que crear nada en Stripe, ni permisos ni avisos nuevos
  en el webhook. Stripe recibe solo el nombre del artículo, su variante, el importe y números internos.
- **Pagos desactivados**: los artículos gratuitos se piden igual. Los de pago explican que no se pueden comprar.
- **Anular un pedido desde el panel no devuelve dinero**: la devolución se hace siempre en Stripe.
- **La compra no toca la cuota**: ni la concede ni la alarga. En el Resumen y en Cuotas y pagos, las ventas van aparte.
- **Límite**: cada persona puede hacer veinte pedidos o anulaciones por hora.

## 25. Área Peñasagra: boletín, documentos y transparencia (feature 023)

La sección «Asociación» del área enseña a los socios el destino de las aportaciones, el boletín interno y los documentos,
por ejercicios. No hay variables ni tareas nuevas: solo la migración `0021_asociacion`, que `deploy.sh` aplica como las
demás. **Arranca vacía**: donde falta un resumen, los socios leen «Pendiente de publicación».

Antes de publicar nada, la asociación tiene que decidir:

- quién revisa los datos personales de cada PDF y los importes de cada resumen;
- qué documentos ven solo los socios y cuáles, todas las cuentas.

Todo se hace en Área Peñasagra → **Publicaciones**:

1. **Crear publicación** y elegir el tipo, que después no se puede cambiar:
   - *Boletín interno*: un texto, con una foto y un PDF si se quiere;
   - *Documento*: estatutos, acta, convocatoria, memoria u otro, en PDF, como texto o las dos cosas;
   - *Resumen económico*: los conceptos de un ejercicio con su importe. El total se calcula.
2. **Guardar borrador**: basta el título. Nadie más lo ve.
3. **Vista previa**: lo guardado, igual que lo verá su audiencia.
4. **Publicar**: se ve en ese momento. Si es para todas las cuentas, hay que confirmarlo aparte.
5. **Retirar**, con un motivo que solo ve la administración: deja de verse y su PDF deja de descargarse, también con el
   enlace guardado. Se puede corregir y volver a publicar.
6. **Borrar**: solo un borrador o una retirada, con sus archivos. No se puede deshacer.

| Quién | Qué ve |
|---|---|
| Socio con la cuota al día | Todo lo publicado |
| Cuenta con el correo confirmado, sin cuota | Solo lo publicado para «Todas las cuentas», y que hay más contenido para socios |
| Sin sesión, o en la web pública | Nada |

- **El PDF se entrega tal como se sube**, con los nombres, firmas y datos que lleve: hay que revisarlo antes. Hasta 10 MB.
- **La foto se guarda rehecha**: derecha, de 1.600 píxeles como máximo y sin la ubicación, la fecha ni los demás datos de la
  original. Conviene no perder la original: en la web no queda.
- **Corregir algo publicado** se ve en cuanto se guarda. Si dos personas editan a la vez, la segunda recibe un aviso y no
  pisa a la primera.
- **Un resumen por ejercicio**: para publicar otro del mismo año, antes hay que retirar el que está.
- **Documentos sin ejercicio**, como los estatutos: salen con todos los años.
- **La fecha** es la que se lee en la publicación. No programa nada.
- **Los importes son los que se escriben**: no salen de los pagos del área ni de Stripe.
- **Auditoría**: queda quién crea, edita, publica, retira y borra, y qué campos cambian, sin su contenido. De lo borrado se
  guarda el título.
- **Archivos sin usar** (se subió un PDF y no se guardó la publicación): los borra `limpiar-privados` (§22). Las copias de
  seguridad (§7) incluyen los archivos y las fotos.

## 26. Área Peñasagra: envíos masivos de correo (feature 024)

En Área Peñasagra → **Comunicaciones** se escribe a muchas personas a la vez. Los correos pasan por la misma cola y los envía
el mismo `worker` (sección 15). `deploy.sh` aplica la migración `0022_envios` como las demás. **Arranca sin envíos** y con la
información a los socios apagada.

### Antes del primer envío

La asociación tiene que aprobar, con quien lleve sus asuntos legales:

- el texto con el que se pide permiso para enviar novedades (registro y perfil) y lo que dice la política de privacidad;
- si puede escribir a todos sus socios sin pedirles permiso, y para qué. Hasta entonces, **Información a los socios** se deja
  apagada en Ajustes del área (decisión P43);
- los datos legales que deba llevar el pie. Hoy lleva el nombre, el lugar, por qué se recibe el correo y el enlace de baja.

**Ritmo**: pregunta al proveedor de correo cuántos mensajes admite y ponlo en el `.env`, con margen:

| Variable | Valor |
|---|---|
| `CORREO_MAX_POR_MINUTO` | De 1 a 600; 30 si no se indica. Si el límite es por hora, divídelo entre 60; si es por día, entre 720, que son los minutos del horario de envío |

Cuentan todos los correos del área, pero solo esperan los de los envíos: una recuperación de contraseña sale siempre antes.
Con 30 por minuto, 600 personas tardan unos 20 minutos. Tras cambiarlo: `dc up -d api worker`.

**Dominio del remitente**: sin estos tres registros de DNS, muchos correos acabarán en spam o serán rechazados. Los valores los
da el proveedor de correo:

| Registro | Para qué | Comprobarlo |
|---|---|---|
| SPF | Qué servidores pueden enviar con el dominio. Solo puede haber uno | `dig +short TXT <dominio>` |
| DKIM | Firma cada correo. Lo activa el proveedor, que dice el selector | `dig +short TXT <selector>._domainkey.<dominio>` |
| DMARC | Qué hacer con lo que no cumple los anteriores | `dig +short TXT _dmarc.<dominio>` |

`<dominio>` es el de `CORREO_REMITENTE`; si lleva «ñ», en su forma `xn--…`. Para comprobar los tres de una vez, usa **Enviar una
prueba** con una dirección de Gmail y, en el correo recibido, «Mostrar original»: SPF, DKIM y DMARC tienen que decir `PASS`.

### Hacer un envío

1. **Crear envío**: asunto, texto, tipo y destinatarios. Dice a cuántas personas llegaría, cuántas quedan fuera y por qué.
2. **Vista previa** y **Enviar una prueba**, que llega solo a la dirección que se escriba y a cualquier hora.
3. **Enviar ahora** o **Programar**. Hay que confirmar el número de personas; si cambia entre tanto, se vuelve a preguntar.

| Tipo | A quién puede llegar |
|---|---|
| Novedades | Solo a quien ha marcado en su perfil que quiere recibirlas |
| Información a los socios | A todos los socios con la cuota al día. No sirve para contar novedades |

- **Horario**: de 9:00 a 21:00, hora peninsular (decisión P44). Fuera de él, espera; lo que quede a medias sigue al día siguiente.
- **Quién lo recibe** se vuelve a calcular al empezar y se comprueba antes de cada correo. Quien ya no cumple queda como
  «Omitido», con su motivo.
- **Un enviado no se puede recoger.** Un programado se puede editar (vuelve a ser un borrador) o cancelar.
- **Dejar las novedades**: cada correo lleva un enlace que funciona sin contraseña. Gmail y otros programas muestran además su
  propio botón para cancelar la suscripción, que hace lo mismo. Los enlaces no caducan mientras no cambie `CARNET_SECRETO`; si cambia, quien pulse uno antiguo leerá que no
  sirve y podrá hacerlo en su perfil.
- **Auditoría**: queda quién crea, confirma, detiene o borra cada envío, sin su texto ni ninguna dirección.

### Si algo va mal

| Qué pasa | Qué hacer |
|---|---|
| Se ha enviado por error | **Detener** en su ficha (decisión P45): no sale ninguno más. No se puede reanudar |
| No sale nada | Mira la hora y `CORREO_MAX_POR_MINUTO`. Después, `dc ps worker` y `dc logs --tail 50 worker`. Con el área apagada no sale ninguno |
| Hay fallidos | La ficha dice quién y el error del servidor. **Reintentar los fallidos** solo escribe a esas personas |
| Muchos fallidos a la vez | Casi siempre es el límite del proveedor o el dominio. Corrígelo antes de reintentar |
| Ha vuelto a borrador solo | La ficha dice por qué: se apagó la información a los socios o se retiró la publicación que enlazaba |

**Al restaurar una copia de seguridad** (sección 7), un envío a medias queda detenido. Uno programado vuelve a borrador si ha
pasado su hora, o si después de la copia se canceló, se cambió o salió: nadie lo recibe dos veces.

## 27. Área Peñasagra: datos personales y limpieza diaria (feature 025)

Qué se guarda de cada persona, cuánto tiempo y qué pasa con la baja está en
[`docs/socios/DATOS_PERSONALES.md`](socios/DATOS_PERSONALES.md), escrito para la asociación.

```bash
dc exec -T api python -m app.cli limpiar-datos --simular   # cuánto borraría, sin borrar nada
dc exec -T api python -m app.cli limpiar-datos             # lanzarla ahora; repetirla no hace nada más
```

La lanza el servidor cada día a las 05:20, entre la copia y la conciliación, y dice cuánto ha borrado de
cada cosa, sin datos de nadie:

- **Sesiones y enlaces** que caducaron, se cerraron o se usaron hace más de 30 días, y contadores de
  intentos que ya no frenan a nadie.
- **Cuentas sin confirmar** de más de 30 días sin nada asociado. No borra una invitación, una cuenta
  suspendida ni una que haya pedido otro enlace hace poco. Queda en la auditoría como «cuenta.eliminada».
- **Dirección de los correos** cerrados hace más de 13 meses. El registro de cada correo y las cifras de
  los envíos masivos siguen igual.
- **Avisos de Stripe** de más de 13 meses, salvo los de una incidencia sin resolver.
- **Archivos** que alguien subió y no llegó a usar, y clasificaciones sin guardar, al día siguiente.

Nunca toca anualidades, pagos, renovaciones, pedidos ni auditoría. Si una parte falla, las demás se hacen
igual, el resumen del panel dice cuál falta y se vuelve a intentar al día siguiente. Una cuenta que alguien
esté usando en ese instante se deja para otro día.

### Alguien pide sus datos

Cada persona los descarga desde «Mi perfil» → «Una copia de tus datos», también sin haber confirmado el
correo. Si no puede entrar, comprueba primero que es quien dice ser y dáselos con la misma orden:

```bash
dc exec -T api python -m app.cli exportar-datos --correo ana@ejemplo.es > datos.json
dc exec -T api python -m app.cli exportar-datos --cuenta 12 > datos.json
```

El archivo sale solo; lo que la orden te diga va aparte, por la salida de errores. Entrégaselo en mano o
por un medio seguro y bórralo del servidor. Queda en la auditoría como «cuenta.datos_descargados».

La baja la hace la propia persona desde su perfil. Conserva cuotas, pagos, renovaciones y pedidos sin su
nombre, y vacía todo texto escrito sobre ella, también en la auditoría.

## 28. Área Peñasagra: comprobar cómo está y qué hacer si algo va mal (feature 025)

**Cómo está**, sin entrar en el panel:

```bash
dc exec -T api python -m app.cli estado-area
```

Dice cuándo terminó bien cada proceso, cuántos correos hay en la cola, los fallidos, las incidencias de pago
abiertas y qué módulos están abiertos. No muestra datos personales. Al final lista lo que necesita atención y,
en ese caso, **termina con 1**: sirve para que un vigilante externo avise.

**Si algo va mal**, en este orden:

1. **Mira qué falla**: `estado-area`, `dc ps` y `dc logs --tail 100 api worker web`. Apunta la hora en que
   empezó.
2. **Frena solo lo que falla**, en el panel, «Ajustes del área» → «Módulos». Vale desde la petición siguiente.

   | Qué falla | Qué hacer |
   |---|---|
   | Los pagos o la cuota | Cierra «Contratación de la cuota»: no se empieza ningún pago nuevo. Los ya empezados se confirman, y carnets, avisos y renovaciones siguen |
   | Las altas | Cierra «Cuentas nuevas»: quien ya tiene cuenta entra igual |
   | Quedadas, rutas, artículos o Pasaporte | Pon en pausa «Entrenamientos», «Artículos exclusivos» o «Pasaporte»: se consultan y solo se puede salir de lo que ya se tenía |
   | Otra sección | Ciérrala: se anuncia como «Disponible próximamente» y no pierde nada |
   | Un envío masivo | «Detener» en el propio envío (sección 26) |
   | Lo que falla vino con la última actualización | `sudo ./deploy.sh --volver` (sección 8) |
   | Hay que pararlo todo | `AREA_ACTIVA=no` en el `.env` y `sudo ./deploy.sh`. La web pública sigue |

3. **No toques Stripe**: no desactives el webhook, no cambies las claves ni borres nada en su panel. Si la web
   no contesta a un aviso, Stripe lo repite durante días, y lo que no llegue lo recupera la conciliación. Con
   `AREA_ACTIVA=no` los avisos no se atienden: apágalo solo el tiempo imprescindible.
4. **Arregla la causa**. Restaurar una copia es el último recurso, porque borra lo ocurrido desde entonces
   (sección 7). Antes, haz una copia de cómo está.
5. **Ponte al día con Stripe** y repasa los pagos:

   ```bash
   dc exec -T api python -m app.cli revisar-pagos --horas 0
   dc exec -T api python -m app.cli conciliar-pagos
   ```

   Resuelve las incidencias que queden en el panel, «Incidencias» (sección 17). Ningún cobro se repite por
   lanzar estas órdenes más de una vez.
6. **Comprueba antes de reabrir**: `estado-area` no lista nada nuevo, y el recorrido que fallaba funciona.
7. **Reabre** los módulos y apunta qué pasó, desde cuándo y a quién afectó. Si se han visto o perdido datos
   personales, avisa enseguida a la asociación: puede tener que comunicarlo, y el plazo es corto.

**Ensayar todo esto** sin tocar ninguna instalación:

```bash
infra/scripts/ensayo-area.sh
```

Instala en una carpeta aparte la versión anterior al área, actualiza, crea actividad, vuelve atrás, actualiza,
prueba una versión que no arranca, copia, restaura y lo retira. Necesita libres los puertos 80 y 443. No es para el
servidor de producción.
