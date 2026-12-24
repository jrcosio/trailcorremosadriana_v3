<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="frontend/public/reused/logos/logo_pie-720.webp">
  <img src="frontend/public/reused/logos/logo_cabecera-720.webp" alt="Trail Peñasagra · Corremos por Adriana" width="380">
</picture>

<h3>La web y el panel de la carrera solidaria de montaña de Cosío</h3>

<p><em>Cada sendero, un reto. Cada paso, una razón.</em></p>

<p>
  <img alt="React 19" src="https://img.shields.io/badge/React-19-dc6537?style=flat-square&logo=react&logoColor=white&labelColor=172e28">
  <img alt="TypeScript 5.9" src="https://img.shields.io/badge/TypeScript-5.9-dc6537?style=flat-square&logo=typescript&logoColor=white&labelColor=172e28">
  <img alt="Vite 8" src="https://img.shields.io/badge/Vite-8-dc6537?style=flat-square&logo=vite&logoColor=white&labelColor=172e28">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.165-dc6537?style=flat-square&logo=fastapi&logoColor=white&labelColor=172e28">
  <img alt="Python 3.13" src="https://img.shields.io/badge/Python-3.13-dc6537?style=flat-square&logo=python&logoColor=white&labelColor=172e28">
  <img alt="PostgreSQL 17" src="https://img.shields.io/badge/PostgreSQL-17-dc6537?style=flat-square&logo=postgresql&logoColor=white&labelColor=172e28">
  <img alt="Docker Compose" src="https://img.shields.io/badge/Docker-Compose-dc6537?style=flat-square&logo=docker&logoColor=white&labelColor=172e28">
  <img alt="Caddy 2.11" src="https://img.shields.io/badge/Caddy-2.11-dc6537?style=flat-square&logo=caddy&logoColor=white&labelColor=172e28">
  <img alt="WCAG 2.1 AA" src="https://img.shields.io/badge/WCAG_2.1-AA-dc6537?style=flat-square&labelColor=172e28">
</p>

<p>
  <a href="https://xn--trailpeasagra-okb.com"><strong>trailpeñasagra.com</strong></a> ·
  <a href="docs/desarrollo.md">Desarrollo</a> ·
  <a href="docs/operacion.md">Despliegue</a> ·
  <a href="docs/arquitectura.md">Arquitectura</a> ·
  <a href="docs/ESTADO_PROYECTO.md">Estado</a>
</p>

</div>

<br>

<p align="center">
  <img src="docs/img/readme/portada.jpg" alt="Portada de la web en escritorio y en móvil" width="100%">
</p>

## La carrera

**Trail Peñasagra — Corremos por Adriana** es una carrera solidaria de montaña en la Sierra de
Peñasagra, con salida y meta en la Plaza de Cosío (Rionansa, Cantabria). La organiza la
Asociación Peñasagra para compartir deporte, naturaleza y solidaridad en el Valle del Nansa.

| | Prueba | Distancia | Desnivel |
|:-:|---|:-:|:-:|
| 🏔️ | **Trail Peñasagra** · la prueba reina | 27 km | +1700 m |
| 🥾 | **Speed Trail** · montaña a tu ritmo | 14 km | +800 m |
| 👨‍👩‍👧 | **Familiar Peñasagra** · para compartir | 7 km | +250 m |
| 🧡 | **Dorsal Solidario** · para quienes quieren apoyar sin correr | — | — |

<sub>Recorridos de referencia de la edición 2026. Los datos de 2027 se confirmarán desde el panel.</sub>

Este repositorio contiene la **web pública** y el **panel de administración**. Con el panel, la
organización actualiza fechas, pruebas, inscripciones, clasificaciones, noticias, fotos y
patrocinadores sin tocar código.

## Capturas

<table>
  <tr>
    <td width="50%"><img src="docs/img/readme/carrera.jpg" alt="Ficha de la prueba Trail Peñasagra"></td>
    <td width="50%"><img src="docs/img/readme/clasificaciones.jpg" alt="Clasificación con el podio destacado"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>Ficha de cada prueba</b>: distancia, desnivel, mapa de Wikiloc y datos prácticos</sub></td>
    <td align="center"><sub><b>Clasificaciones</b>: búsqueda, filtros y podio por sexo y por categoría</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/img/readme/galeria.jpg" alt="Galería de álbumes por edición"></td>
    <td width="50%"><img src="docs/img/readme/solidaridad.jpg" alt="Página de la causa: Corremos por Adriana"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>Galería</b>: álbumes por edición, con las fotos siempre completas</sub></td>
    <td align="center"><sub><b>La causa</b>: por qué corremos y cómo colaborar</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/img/readme/panel.jpg" alt="Resumen del panel de administración"></td>
    <td width="50%"><img src="docs/img/readme/panel-clasificaciones.jpg" alt="Clasificaciones en el panel de administración"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>Panel</b>: la próxima edición de un vistazo y lo que toca hacer hoy</sub></td>
    <td align="center"><sub><b>Panel</b>: un CSV por carrera y edición, con vista previa antes de publicar</sub></td>
  </tr>
</table>

<p align="center">
  <img src="docs/img/readme/moviles.jpg" alt="La web en el móvil: portada, clasificación y ficha de una prueba" width="100%">
</p>

<p align="center"><sub>Probada de 320 a 1440 px sin desbordamientos. En las capturas, los nombres y clubes de las
clasificaciones están difuminados porque son datos personales.</sub></p>

## Qué incluye

<table>
<tr>
<td width="50%" valign="top">

**Web pública**

- Portada con cuenta atrás hasta la próxima salida
- Pruebas con mapa de Wikiloc, descarga del GPX y ficha práctica
- Inscripciones enlazadas a la plataforma externa y Dorsal Solidario
- Clasificaciones por edición, con búsqueda, filtros y podio
- Noticias, galería por ediciones, patrocinadores y colaboradores
- Reglamento y contacto
- Metadatos para compartir en redes, 404 reales y CSP estricta
- Accesibilidad WCAG 2.1 AA comprobada con axe

</td>
<td width="50%" valign="top">

**Panel de administración**

- Cuentas propias con Argon2id y sesiones revocables
- Límite de intentos, CSRF y comprobación de origen
- Edición, fecha (Europe/Madrid) y contador
- Pruebas, inscripciones y enlaces de pago solidario
- Importación de clasificaciones CSV con mapeo y vista previa
- Noticias con borradores, álbumes y logotipos
- Subida de imágenes y GPX a disco o a S3/R2
- Avisos si otra persona ha guardado antes (control de versiones)

</td>
</tr>
</table>

**Área Peñasagra**, la zona de socios de la asociación. Está terminada y **apagada** hasta que la asociación apruebe su
apertura; después, cada sección se abre por separado desde el panel:

- Cuenta de corredor, cuota anual con Stripe, renovación automática y carnet con QR verificable
- Ventajas en comercios, Pasaporte con los resultados de cada persona, quedadas y biblioteca de rutas
- Artículos exclusivos, boletín, documentos y transparencia económica
- Avisos por correo, envíos a los socios, descarga de los datos propios y baja

## Arquitectura

```mermaid
flowchart LR
    N([Navegador]) -->|HTTPS| W["web · Caddy 2.11<br/>HTML por ruta + SPA"]
    W -->|/api · /media| A["api · FastAPI<br/>Python 3.13"]
    A --> D[("db · PostgreSQL 17")]
    A --> F[("Archivos<br/>disco o S3/R2")]
    K["worker<br/>cola de correo"] --> D
```

| Capa | Tecnología |
|---|---|
| Frontend | React 19, TypeScript, Vite 8; un HTML con metadatos por ruta generado en el build |
| Backend | FastAPI, Pydantic 2, SQLAlchemy 2.1 y migraciones con Alembic |
| Datos | PostgreSQL 17 en red interna; fotos y GPX en disco o en S3 (Cloudflare R2) |
| Entrada | Caddy: HTTPS automático, redirección de `www`, CSP y cabeceras de seguridad |
| Ejecución | Docker Compose para desarrollo, pruebas y producción |

Todo se sirve desde el mismo origen: la API y la base de datos nunca se exponen fuera de la red
interna. Más detalle en [docs/arquitectura.md](docs/arquitectura.md).

## Empezar en local

Solo hace falta Docker con Compose v2:

```bash
docker compose build
docker compose up -d db
docker compose run --rm api alembic upgrade head                 # esquema
docker compose run --rm api python -m app.cli importar-inicial   # datos aprobados
docker compose run --rm api python -m app.cli crear-admin admin  # cuenta del panel
docker compose up -d
```

La web queda en <http://localhost:8080> y el panel en <http://localhost:8080/admin>. Recarga en
caliente, S3 de pruebas y el resto de comandos en [docs/desarrollo.md](docs/desarrollo.md).

## Desplegar en el servidor

```bash
git clone https://github.com/jrcosio/trailcorremosadriana_v3.git /srv/trail-v3
scp .env.produccion <usuario>@<servidor>:/srv/trail-v3/.env   # desde tu ordenador
cd /srv/trail-v3 && sudo ./deploy.sh                           # en el servidor
```

`deploy.sh` instala o actualiza todo con una sola orden:

- hace una copia previa;
- aplica las migraciones;
- carga los datos iniciales en una base vacía;
- sustituye a la web anterior y **vuelve a ella automáticamente si algo falla**;
- comprueba HTTPS y cabeceras;
- programa una copia diaria.

Para actualizar, basta con volver a ejecutar `sudo ./deploy.sh`. Guía completa en
[docs/operacion.md](docs/operacion.md).

## Calidad

- **Backend**: pytest contra **PostgreSQL real**, con una base temporal por prueba y sin SQLite, y
  S3 simulado por HTTP.
- **Frontend**: vitest, comprobación de tipos y build de producción.
- **En el navegador**: scripts de Playwright por funcionalidad, que dejan los datos como estaban.
- **Accesibilidad**: axe (WCAG 2.1 AA) a 0 incumplimientos en la web y en el panel.
- **Diseño**: capturas a 360, 768, 1024 y 1440 px, sin desbordamiento horizontal.
- **Operación**: restauración de copias verificada tabla a tabla, ensayo completo de instalación, vuelta atrás y
  recuperación, y `shellcheck` sin avisos.

<details>
<summary><b>Comandos de pruebas</b></summary>

```bash
# Backend (PostgreSQL real + S3 simulado)
docker compose -f compose.yaml -f compose.dev.yaml --profile test run --rm --build api-test

# Frontend
cd frontend && npm ci && npm run typecheck && npm test && npm run build

# Navegador (con la web en marcha)
cd frontend && node scripts/verificar-rutas.mjs && node scripts/verificar-accesibilidad.mjs
```

Las imágenes de este README se regeneran con `node scripts/capturas-readme.mjs` desde
`frontend/`.

</details>

## Cómo se trabaja

El proyecto sigue **Spec-Driven Development** con [GitHub Spec Kit](https://github.com/github/spec-kit).
Cada funcionalidad tiene su especificación, plan, tareas y verificación en [`specs/`](specs/):

```text
specify → clarify → plan → tasks → analyze → implement → pruebas → converge
```

Los principios del proyecto están en la [constitución](.specify/memory/constitution.md). Las
decisiones de la organización se registran una a una en
[DISCREPANCIAS.md](docs/referencia/DISCREPANCIAS.md), y [CLAUDE.md](CLAUDE.md) reúne las reglas
de trabajo para agentes de IA.

```text
.
├── frontend/        React + TypeScript: web pública, panel y verificaciones en el navegador
├── backend/         FastAPI, modelos, migraciones Alembic, semilla y pruebas
├── infra/           Caddy y scripts de copias y restauración
├── specs/           Una carpeta de Spec Kit por funcionalidad (001–025)
├── docs/            Arquitectura, desarrollo, operación, estado y referencia aprobada
├── deploy.sh        Instalación y actualización en el servidor
└── compose*.yaml    Servicios de desarrollo, pruebas y producción
```

## Documentación

| Documento | Contenido |
|---|---|
| [docs/ESTADO_PROYECTO.md](docs/ESTADO_PROYECTO.md) | Estado actual, decisiones, pruebas y punto de continuidad |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Funcionalidades y su estado |
| [docs/arquitectura.md](docs/arquitectura.md) | Procesos, estructura y decisiones técnicas |
| [docs/desarrollo.md](docs/desarrollo.md) | Arranque, pruebas y comandos |
| [docs/operacion.md](docs/operacion.md) | Despliegue, HTTPS, R2, copias, restauración y recuperación del acceso |
| [docs/socios/ROADMAP.md](docs/socios/ROADMAP.md) | Área Peñasagra: qué hace cada parte y su estado |
| [docs/socios/DATOS_PERSONALES.md](docs/socios/DATOS_PERSONALES.md) | Qué datos personales se guardan, para qué y cuánto tiempo |
| [docs/socios/COBROS_REALES.md](docs/socios/COBROS_REALES.md) | Lo que hay que decidir y comprobar antes de cobrar de verdad |
| [docs/socios/TRAZABILIDAD.md](docs/socios/TRAZABILIDAD.md) | Qué prueba demuestra cada caso de aceptación del área |
| [docs/PROCEDENCIA_RECURSOS.md](docs/PROCEDENCIA_RECURSOS.md) | Origen y licencias de los recursos reutilizados |
| [docs/referencia/](docs/referencia/README.md) | Documentación funcional aprobada |
| [CLAUDE.md](CLAUDE.md) | Guía para agentes de IA: reglas, flujo, comandos y trampas conocidas |

<br>

<div align="center">

<sub>Organiza la <b>Asociación Peñasagra</b> · Hecho por la <b>Escuela Hacker Cosío</b></sub>

<sub>Montaña, deporte y solidaridad. Desde Cosío, con todo el corazón. 🧡</sub>

</div>
