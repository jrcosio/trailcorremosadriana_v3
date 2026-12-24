/**
 * Feature 013 · Área Peñasagra: base del frontend (T031). Vitest corre sin jsdom, así que se
 * prueban las funciones puras y el marcado estático de los componentes (BASE_COMUN §11).
 */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import Site from '@/components/Site';
import { destinoSeguro, INICIO_AREA, rutaAcceso } from '@/area/lib/destino';
import { campoDelMensaje, esTalla, normalizarCorreo, primerCampoConError, validarConfirmacion, validarCorreo, validarPassword, validarRegistro, validarTelefono, validarTexto } from '@/area/lib/validacion';
import { interpretar, textoEspera, MENSAJE_RED } from '@/area/lib/api';
import { TODO_ABIERTO, TODO_CERRADO } from '@/area/lib/modulos';
import { CLAVE_PISTA, consultarSesion, escucharPista, estadoDesde, guardarPista, leerPista } from '@/area/lib/sesion';
import { AccesoArea, AccesoAreaMovil } from '@/components/AccesoArea';
import BotonArchivo from '@/area/componentes/BotonArchivo';
import Estado from '@/area/componentes/Estado';
import Destinos from '@/area/componentes/Destinos';
import { destinosCon } from '@/area/lib/textos';
import Campo from '@/area/componentes/Campo';
import CampoPassword from '@/area/componentes/CampoPassword';
import { siguienteFoco } from '@/area/componentes/Dialogo';
import Registro, { RegistroEnviado } from '@/area/pantallas/Registro';
import { PantallaVerificacion } from '@/area/pantallas/Verificacion';
import Acceso from '@/area/pantallas/Acceso';
import { InicioConSesion, InicioSinSesion, type CuentaYo } from '@/area/pantallas/Inicio';
import { ConfirmaAntes } from '@/area/Area';
import { ContrasenaCambiada, ElegirContrasena, EnlaceNoSirve, PedirEnlace } from '@/area/pantallas/Recuperar';
import { ARCHIVO_DATOS, DarseDeBaja, FormularioContrasena, FormularioCorreo, FormularioDatos, PantallaPerfil } from '@/area/pantallas/Perfil';
import { pedirDatos } from '@/area/lib/quedadas';
import { tokenDeUrl } from '@/area/lib/token';
import AreaAdmin from '@/components/admin/area/AreaAdmin';
import { consulta, rangoPagina } from '@/components/admin/area/lib/api';
import { seccionArea } from '@/components/admin/area/secciones';
import Admin from '@/components/admin/Admin';
import { VistaResumen } from '@/components/admin/area/Resumen';
import { filtrosDe, TablaCuentas } from '@/components/admin/area/Cuentas';
import { DialogoAccion, sesionesTexto, VistaFicha } from '@/components/admin/area/FichaCuenta';
import { errorFechas, filtrosAuditoriaDe, ListaAuditoria } from '@/components/admin/area/Auditoria';
import { claseEstado, errorMotivo, fechaHora, nombreAccion, nombreCuenta } from '@/components/admin/area/lib/formato';
import type { CuentaPanel, CuentaPanelFicha, RegistroAuditoria, ResumenArea } from '@/components/admin/area/lib/api';

const json = (estado: number, cuerpo: unknown, cabeceras: Record<string, string> = {}) =>
  new Response(JSON.stringify(cuerpo), { status: estado, headers: { 'Content-Type': 'application/json', ...cabeceras } });

describe('destinoSeguro (FR-015, R18)', () => {
  it.each(['/area-penasagra', '/area-penasagra/perfil', '/area-penasagra/perfil/carnet-2'])('acepta %s', (ruta) => {
    expect(destinoSeguro(ruta)).toBe(ruta);
  });

  it.each([
    '//otra-web.com',
    '/\\otra',
    'https://otra-web.com/area-penasagra',
    'javascript:alert(1)',
    '/area-penasagra/../admin',
    '/admin',
    '/area-penasagra/perfil?x=1',
    '/area-penasagra/perfil#datos',
    '/area-penasagra/Perfil',
    '/area-penasagra//perfil',
    '/area-penasagra/',
    '',
    null,
    undefined,
    '/area-penasagra/' + 'a'.repeat(200),
  ])('rechaza %s y vuelve al inicio del área', (ruta) => {
    expect(destinoSeguro(ruta)).toBe(INICIO_AREA);
  });

  it.each(['acceso', 'registro', 'recuperar', 'verificacion'])('las pantallas públicas (%s) no son destino', (pantalla) => {
    expect(destinoSeguro(`/area-penasagra/${pantalla}`)).toBe(INICIO_AREA);
  });

  it('rutaAcceso añade el destino solo si no es el inicio', () => {
    expect(rutaAcceso()).toBe('/area-penasagra/acceso');
    expect(rutaAcceso('/area-penasagra')).toBe('/area-penasagra/acceso');
    expect(rutaAcceso('/area-penasagra/perfil')).toBe('/area-penasagra/acceso?destino=%2Farea-penasagra%2Fperfil');
    expect(rutaAcceso('//otra-web.com')).toBe('/area-penasagra/acceso');
  });
});

describe('Validación de formularios (data-model «Validación», P20)', () => {
  it('normaliza y valida el correo', () => {
    expect(normalizarCorreo('  Ana@Example.TEST ')).toBe('ana@example.test');
    expect(validarCorreo(' Ana@Example.test ')).toBeNull();
    expect(validarCorreo('ana@example')).toBe('Revisa el campo «correo».');
    expect(validarCorreo('ana example@x.es')).toBe('Revisa el campo «correo».');
    expect(validarCorreo('a'.repeat(250) + '@x.es')).toBe('Revisa el campo «correo».');
  });

  it('contraseña de 10 a 128 caracteres, sin reglas de composición y distinta del correo', () => {
    expect(validarPassword('a'.repeat(9), 'ana@example.test')).toBe('La contraseña debe tener al menos 10 caracteres.');
    expect(validarPassword('a'.repeat(10), 'ana@example.test')).toBeNull();
    expect(validarPassword('a'.repeat(128), 'ana@example.test')).toBeNull();
    expect(validarPassword('a'.repeat(129), 'ana@example.test')).toBe('La contraseña no puede superar 128 caracteres.');
    expect(validarPassword('cualquier frase larga', '')).toBeNull();
    expect(validarPassword(' ANA@example.test ', 'ana@example.test')).toBe('La contraseña no puede ser igual al correo.');
  });

  it('confirmación, texto, teléfono y tallas', () => {
    expect(validarConfirmacion('clave-segura-1', 'clave-segura-1')).toBeNull();
    expect(validarConfirmacion('clave-segura-1', 'clave-segura-2')).toBe('Las contraseñas no coinciden.');
    expect(validarTexto('  ', 100, 'nombre')).toBe('Revisa el campo «nombre».');
    expect(validarTexto('Ana', 100, 'nombre')).toBeNull();
    expect(validarTexto('A'.repeat(101), 100, 'nombre')).toBe('Revisa el campo «nombre».');
    expect(validarTelefono('')).toBeNull();
    expect(validarTelefono('+34 600 00 00 00')).toBeNull();
    expect(validarTelefono('12345')).toBe('Revisa el campo «teléfono».');
    expect(validarTelefono('llámame')).toBe('Revisa el campo «teléfono».');
    expect(esTalla('XL')).toBe(true);
    expect(esTalla('XXXL')).toBe(false);
  });
});

describe('Cliente del área: respuesta → resultado con tipo (R18)', () => {
  it.each([
    [json(200, { ok: true }), { tipo: 'ok', datos: { ok: true } }],
    [json(400, { error: 'Revisa el campo «correo».' }), { tipo: 'error', mensaje: 'Revisa el campo «correo».' }],
    [json(401, { error: 'Inicia sesión para continuar.' }), { tipo: 'sin_sesion', mensaje: 'Inicia sesión para continuar.' }],
    [json(403, { error: 'Confirma tu correo para continuar.' }), { tipo: 'denegado', mensaje: 'Confirma tu correo para continuar.' }],
    [json(404, { error: 'No encontrado.' }), { tipo: 'no_disponible' }],
    [json(409, { error: 'Otra persona ha modificado estos datos.' }), { tipo: 'conflicto', mensaje: 'Otra persona ha modificado estos datos.' }],
    [json(429, { error: 'Demasiados intentos.' }, { 'Retry-After': '120' }), { tipo: 'limite', mensaje: 'Demasiados intentos.', segundos: 120 }],
    [json(500, {}), { tipo: 'red', mensaje: MENSAJE_RED }],
    [new Response('<html>Bad Gateway</html>', { status: 502 }), { tipo: 'red', mensaje: MENSAJE_RED }],
    [new Response('no es JSON', { status: 200 }), { tipo: 'red', mensaje: MENSAJE_RED }],
  ])('%#', async (respuesta, esperado) => {
    expect(await interpretar(respuesta)).toEqual(esperado);
  });

  it('un 429 sin Retry-After espera 60 segundos', async () => {
    expect(await interpretar(json(429, {}))).toMatchObject({ tipo: 'limite', segundos: 60 });
  });

  it('textoEspera', () => {
    expect(textoEspera(30)).toBe('Inténtalo de nuevo dentro de 30 segundos.');
    expect(textoEspera(60)).toBe('Inténtalo de nuevo dentro de 1 minuto.');
    expect(textoEspera(61)).toBe('Inténtalo de nuevo dentro de 2 minutos.');
  });
});

describe('Sesión del área y pista de la cabecera (R19)', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('404 → área apagada; 200 → activa; otro error → sin saber', async () => {
    expect(await estadoDesde(json(404, {}))).toEqual({ activa: false, autenticada: false, condicionesPendientes: false, modulos: TODO_CERRADO });
    expect(await estadoDesde(json(200, { autenticada: true, cuenta: { nombre: 'Ana', verificada: false }, condiciones_pendientes: true }))).toEqual({
      activa: true,
      autenticada: true,
      cuenta: { nombre: 'Ana', verificada: false },
      condicionesPendientes: true,
      modulos: TODO_CERRADO,
    });
    // Feature 025 (R5): el estado de cada módulo; uno que no se entiende cuenta como cerrado.
    const modulos = { ...TODO_ABIERTO, articulos: 'pausa', asociacion: 'otro' };
    expect((await estadoDesde(json(200, { autenticada: false, modulos })))?.modulos).toEqual({ ...modulos, asociacion: 'cerrado' });
    expect(await estadoDesde(json(500, {}))).toBeNull();
  });

  it('la pista solo guarda dos booleanos y se lee de forma defensiva', () => {
    const almacen = new Map<string, string>();
    const local = { getItem: (k: string) => almacen.get(k) ?? null, setItem: (k: string, v: string) => void almacen.set(k, v) };
    guardarPista(local, { activa: true, autenticada: true, cuenta: { nombre: 'Ana', verificada: true } } as never);
    expect(JSON.parse(almacen.get(CLAVE_PISTA)!)).toEqual({ activa: true, autenticada: true });
    expect(leerPista(local)).toEqual({ activa: true, autenticada: true });
    for (const valor of ['no es JSON', '"texto"', '{"activa":"si","autenticada":true}', '{}', 'null']) {
      almacen.set(CLAVE_PISTA, valor);
      expect(leerPista(local)).toBeNull();
    }
    expect(leerPista(undefined)).toBeNull();
  });
});

describe('Los cinco estados (FR-030)', () => {
  it('carga: anuncio de estado ocupado', () => {
    const html = renderToStaticMarkup(<Estado tipo="carga" />);
    expect(html).toContain('role="status"');
    expect(html).toContain('aria-busy="true"');
    expect(html).toContain('Cargando…');
  });

  it('vacío: anuncio de estado sin acción', () => {
    const html = renderToStaticMarkup(<Estado tipo="vacio" />);
    expect(html).toContain('role="status"');
    expect(html).not.toContain('<button');
  });

  it('error recuperable con «Reintentar»', () => {
    const html = renderToStaticMarkup(<Estado tipo="error" mensaje="Falló." onReintentar={() => {}} />);
    expect(html).toContain('role="alert"');
    expect(html).toContain('>Reintentar</button>');
  });

  it('sesión caducada: vuelve a entrar y regresa a la misma pantalla', () => {
    const html = renderToStaticMarkup(<Estado tipo="sesion_caducada" destino="/area-penasagra/perfil" />);
    expect(html).toContain('Tu sesión ha caducado.');
    expect(html).toContain('href="/area-penasagra/acceso?destino=%2Farea-penasagra%2Fperfil"');
  });

  it('acceso denegado', () => {
    const html = renderToStaticMarkup(<Estado tipo="denegado" mensaje="Confirma tu correo para continuar." />);
    expect(html).toContain('role="alert"');
    expect(html).toContain('Confirma tu correo para continuar.');
  });
});

describe('Los cinco destinos (FR-028)', () => {
  const html = renderToStaticMarkup(<Destinos />);

  it('van en su orden', () => {
    const titulos = [...html.matchAll(/<strong>([^<]+)<\/strong>/g)].map((m) => m[1]);
    expect(titulos).toEqual(['Mi perfil y carnet', 'Artículos exclusivos', 'Pasaporte', 'Quedadas', 'Asociación']);
  });

  it('enlazan a su sección; los de un módulo cerrado dicen «Disponible próximamente» (feature 025)', () => {
    expect([...html.matchAll(/href="([^"]+)"/g)].map((m) => m[1])).toEqual(['/area-penasagra/perfil', '/area-penasagra/articulos-exclusivos', '/area-penasagra/pasaporte', '/area-penasagra/entrenamientos', '/area-penasagra/asociacion']);
    expect(html).not.toContain('Disponible próximamente');
    const cerrado = renderToStaticMarkup(<Destinos destinos={destinosCon({ ...TODO_ABIERTO, pasaporte: 'cerrado' })} />);
    expect(cerrado.match(/href=/g)).toHaveLength(4);
    expect(cerrado.match(/Disponible próximamente/g)).toHaveLength(1);
  });
});

describe('Campos accesibles (FR-050)', () => {
  it('error con aria-invalid y aria-describedby', () => {
    const html = renderToStaticMarkup(<Campo id="correo" etiqueta="Correo" ayuda="Te enviaremos un enlace." error="Revisa el campo «correo»." />);
    expect(html).toContain('<label for="correo">Correo</label>');
    expect(html).toContain('aria-invalid="true"');
    expect(html).toContain('aria-describedby="correo-ayuda correo-error"');
    expect(html).toContain('id="correo-error"');
  });

  it('sin error no hay aria-invalid', () => {
    const html = renderToStaticMarkup(<Campo id="telefono" etiqueta="Teléfono" opcional />);
    expect(html).not.toContain('aria-invalid');
    expect(html).not.toContain('aria-describedby');
    expect(html).toContain('(opcional)');
  });

  it('la contraseña se oculta y el botón dice qué hará', () => {
    const html = renderToStaticMarkup(<CampoPassword id="password" etiqueta="Contraseña" />);
    expect(html).toContain('type="password"');
    expect(html).toContain('type="button" aria-label="Mostrar contraseña"');
  });

  it('el diálogo da la vuelta al foco con Tab y Mayús+Tab', () => {
    expect(siguienteFoco(0, 3, false)).toBe(1);
    expect(siguienteFoco(2, 3, false)).toBe(0);
    expect(siguienteFoco(0, 3, true)).toBe(2);
    expect(siguienteFoco(-1, 3, false)).toBe(0);
    expect(siguienteFoco(-1, 3, true)).toBe(2);
    expect(siguienteFoco(0, 0, false)).toBe(-1);
  });
});

describe('Web y panel: el área va aparte (R18, R20)', () => {
  it('/area-penasagra se carga bajo demanda dentro de la cabecera y el pie reales', () => {
    const html = renderToStaticMarkup(<Site path="/area-penasagra" />);
    expect(html).toContain('class="header"');
    expect(html).toContain('<footer>');
    expect(html).toContain('Cargando…');
  });

  it('panel: vista de demostración, área apagada y sección desconocida', () => {
    expect(renderToStaticMarkup(<AreaAdmin path="/admin/area-penasagra/cuentas" previewOnly areaActiva={false} onSinSesion={() => {}} />)).toContain('Vista de diseño');
    expect(renderToStaticMarkup(<AreaAdmin path="/admin/area-penasagra" previewOnly={false} areaActiva={false} onSinSesion={() => {}} />)).toContain('Esta sección no está disponible.');
    expect(renderToStaticMarkup(<AreaAdmin path="/admin/area-penasagra/otra" previewOnly={false} areaActiva onSinSesion={() => {}} />)).toContain('Esta sección no existe.');
    expect(seccionArea(undefined)?.titulo).toBe('Resumen del área');
    expect(seccionArea('auditoria')?.titulo).toBe('Auditoría');
  });

  it('consultas paginadas sin valores vacíos y rango visible', () => {
    expect(consulta({ q: 'ana', estado: '', verificada: undefined, limite: 25, desplazamiento: 0 })).toBe('?q=ana&limite=25&desplazamiento=0');
    expect(consulta({ q: '' })).toBe('');
    expect(consulta({ q: 'José Ñ' })).toBe('?q=Jos%C3%A9+%C3%91');
    expect(rangoPagina({ total: 120, desplazamiento: 25, mostrados: 25 })).toBe('Del 26 al 50 de 120');
    expect(rangoPagina({ total: 0, desplazamiento: 0, mostrados: 0 })).toBe('Sin resultados');
  });
});

describe('US1 · Registro (FR-001–FR-006)', () => {
  it('valida el alta con las reglas del servidor y lleva el foco al primer error', () => {
    const vacio = { nombre: ' ', apellidos: '', correo: 'x', password: 'corta', acepta: false };
    const errores = validarRegistro(vacio);
    expect(errores).toEqual({
      nombre: 'Revisa el campo «nombre».',
      apellidos: 'Revisa el campo «apellidos».',
      correo: 'Revisa el campo «correo».',
      password: 'La contraseña debe tener al menos 10 caracteres.',
      acepta: 'Debes aceptar las condiciones del área.',
    });
    expect(primerCampoConError(['nombre', 'apellidos', 'correo', 'password', 'acepta'], errores)).toBe('nombre');
    expect(validarRegistro({ nombre: 'Ana', apellidos: 'Prueba', correo: 'ana@example.test', password: 'una frase larga', acepta: true })).toEqual({});
  });

  it('relaciona los errores del servidor con su campo', () => {
    const claves = { correo: /«correo»/, password: /contraseña/i, acepta: /condiciones/ };
    expect(campoDelMensaje('Revisa el campo «correo».', claves)).toBe('correo');
    expect(campoDelMensaje('La contraseña no puede ser igual al correo.', claves)).toBe('password');
    expect(campoDelMensaje('Debes aceptar las condiciones del área.', claves)).toBe('acepta');
    expect(campoDelMensaje('Demasiados intentos.', claves)).toBeNull();
  });

  it('pantalla: etiquetas, «Mostrar contraseña» y aviso de condiciones pendientes', () => {
    const html = renderToStaticMarkup(<Registro condicionesPendientes />);
    for (const [id, etiqueta] of [['nombre', 'Nombre'], ['apellidos', 'Apellidos'], ['correo', 'Correo'], ['password', 'Contraseña']])
      expect(html).toContain(`<label for="registro-${id}">${etiqueta}</label>`);
    expect(html).toContain('="new-password"');
    expect(html).toContain('aria-label="Mostrar contraseña"');
    expect(html).toContain('Acepto las condiciones del Área Peñasagra.');
    expect(html).toContain('pendientes de aprobación por la asociación');
    expect(html).toContain('aria-describedby="registro-acepta-ayuda"');
    expect(html).toContain('noValidate=""');
    expect(renderToStaticMarkup(<Registro condicionesPendientes={false} />)).not.toContain('pendientes de aprobación');
  });

  it('enviado: «Revisa tu correo», sin decir si la cuenta existía', () => {
    const html = renderToStaticMarkup(<RegistroEnviado />);
    expect(html).toContain('role="status"');
    expect(html).toContain('Revisa tu correo');
    expect(html).toContain('href="/area-penasagra/verificacion"');
    expect(html).not.toMatch(/ya tienes|ya existe/i);
  });
});

describe('US2 · Verificación y reenvío (FR-007–FR-009)', () => {
  const sinSesion = { autenticada: false };
  const conSesion = { autenticada: true, cuenta: { nombre: 'Ana', verificada: false } };

  it('lee el token de la URL', () => {
    expect(tokenDeUrl('?token=abc_-1')).toBe('abc_-1');
    expect(tokenDeUrl('?otra=1')).toBeNull();
    expect(tokenDeUrl('?token=')).toBeNull();
  });

  it.each([
    ['verificado', 'Correo confirmado'],
    ['correo_cambiado', 'Correo cambiado'],
    ['ya_verificado', 'Tu correo ya estaba confirmado'],
  ] as const)('resultado %s', (resultado, titulo) => {
    const html = renderToStaticMarkup(<PantallaVerificacion fase={{ tipo: 'resultado', resultado }} sesion={sinSesion} />);
    expect(html).toContain(`<h2>${titulo}</h2>`);
    expect(html).toContain('role="status"');
    expect(html).toContain('href="/area-penasagra/acceso"');
    expect(renderToStaticMarkup(<PantallaVerificacion fase={{ tipo: 'resultado', resultado }} sesion={conSesion} />)).toContain('Ir a mi área');
  });

  it.each(['Este enlace ya se ha usado.', 'Este enlace ha caducado. Pide uno nuevo.', 'El enlace no es válido. Pide uno nuevo.'])('enlace que no sirve: «%s» y formulario de reenvío', (mensaje) => {
    const html = renderToStaticMarkup(<PantallaVerificacion fase={{ tipo: 'fallo', mensaje, reintentable: false }} sesion={sinSesion} />);
    expect(html).toContain('role="alert"');
    expect(html).toContain(mensaje);
    expect(html).not.toContain('Reintentar');
    expect(html).toContain('<h2>Pide otro enlace</h2>');
    expect(html).toContain('<label for="reenvio-correo">Correo</label>');
  });

  it('un fallo de red se puede reintentar', () => {
    const html = renderToStaticMarkup(<PantallaVerificacion fase={{ tipo: 'fallo', mensaje: 'Sin conexión.', reintentable: true }} sesion={sinSesion} onReintentar={() => {}} />);
    expect(html).toContain('>Reintentar</button>');
    expect(html).not.toContain('Pide otro enlace');
  });

  it('sin token: «Te hemos enviado un enlace», reenvío y «Usar otro correo»', () => {
    const anonimo = renderToStaticMarkup(<PantallaVerificacion fase={{ tipo: 'sin_token' }} sesion={sinSesion} />);
    expect(anonimo).toContain('Te hemos enviado un enlace');
    expect(anonimo).toContain('id="reenvio-correo"');
    expect(anonimo).toContain('href="/area-penasagra/registro"');
    const sesion = renderToStaticMarkup(<PantallaVerificacion fase={{ tipo: 'sin_token' }} sesion={conSesion} />);
    expect(sesion).not.toContain('id="reenvio-correo"');
    expect(sesion).toContain('>Reenviar el enlace</button>');
    expect(sesion).toContain('href="/area-penasagra/perfil#correo"');
  });

  it('comprobando: estado de carga', () => {
    const html = renderToStaticMarkup(<PantallaVerificacion fase={{ tipo: 'comprobando' }} sesion={sinSesion} />);
    expect(html).toContain('aria-busy="true"');
    expect(html).toContain('Comprobando el enlace…');
  });
});

/** Cuenta de `GET /api/area/yo` para las pruebas de marcado (contracts/area-cuenta.openapi.yaml). */
const yo = (verificada: boolean, perfil: Partial<CuentaYo['perfil']> = {}): CuentaYo => ({
  id: 1,
  nombre: 'Ana',
  apellidos: 'Prueba Peñasagra',
  correo: 'ana@example.test',
  verificada,
  perfil: {
    nombre: 'Ana',
    apellidos: 'Prueba Peñasagra',
    telefono: '',
    talla_camiseta: 'M',
    talla_sudadera: null,
    acepta_comunicaciones: false,
    acepta_comunicaciones_en: null,
    visible_en_listados: false,
    visible_en_listados_en: null,
    version: 1,
    ...perfil,
  },
  // Feature 014: `membresia` deja de ser el marcador de la 013 y lleva el estado calculado.
  membresia: { estado: 'sin_membresia', numero: null, plan: null, renovacion: null, vigente_hasta: null, caducada_en: null, pago_abierto_id: null },
  renovacion: null,
  pasaporte: { abierto: false, por_responder: 0 },
  organizador: false,
  tiene_pedidos: false,
  puede: { editar_perfil: verificada, cambiar_password: verificada },
});

describe('US3 · Acceso, inicio y cierre (FR-009–FR-015, FR-027, FR-028)', () => {
  const perfil = '/area-penasagra/perfil';

  it('acceso: correo, contraseña actual, recuperación y registro', () => {
    const html = renderToStaticMarkup(<Acceso destino={INICIO_AREA} sesion={{ autenticada: false }} />);
    expect(html).toContain('<label for="acceso-correo">Correo</label>');
    expect(html).toContain('<label for="acceso-password">Contraseña</label>');
    expect(html).toContain('autoComplete="current-password"');
    expect(html).toContain('href="/area-penasagra/recuperar"');
    expect(html).toContain('href="/area-penasagra/registro"');
    expect(html).not.toContain('Al entrar volverás');
  });

  it('acceso con destino: avisa de que volverá allí', () => {
    const html = renderToStaticMarkup(<Acceso destino={perfil} sesion={{ autenticada: false }} />);
    expect(html).toContain('Al entrar volverás a la página que querías abrir.');
  });

  it('acceso con la sesión abierta: no pide la contraseña y sigue al destino', () => {
    const html = renderToStaticMarkup(<Acceso destino={perfil} sesion={{ autenticada: true }} />);
    expect(html).toContain('Ya has entrado');
    expect(html).toContain(`href="${perfil}"`);
    expect(html).toContain('>Continuar</a>');
    expect(html).not.toContain('acceso-password');
  });

  it('inicio sin sesión: qué es el área, «Acceder», «Crear cuenta» y los cinco destinos', () => {
    const html = renderToStaticMarkup(<InicioSinSesion />);
    expect(html).toContain('El Área Peñasagra permitirá');
    expect(html).toContain('href="/area-penasagra/acceso"');
    expect(html).toContain('href="/area-penasagra/registro"');
    expect(html.match(/class="area-destino[ "]/g)).toHaveLength(5);
    expect(html).not.toContain('Cerrar sesión');
  });


  it('inicio con sesión: saludo, resumen, «Hazte socio» sin precios, destinos y «Cerrar sesión»', () => {
    const html = renderToStaticMarkup(<InicioConSesion yo={yo(true)} />);
    expect(html).toContain('<h1>Hola, Ana</h1>');
    expect(html).toContain('Ana Prueba Peñasagra');
    expect(html).toContain('Camiseta: M · Sudadera: Sin talla');
    expect(html).toContain('Sin indicar');
    expect(html).toContain('Hazte socio');
    // Feature 014 (US2, FR-022): sin pago en línea, la cuota se registra a mano.
    expect(html).toContain('la asociación puede registrar tu cuota a mano');
    expect(html).not.toMatch(/€|\d+ ?euros|precio/i);
    expect(html.match(/class="area-destino[ "]/g)).toHaveLength(5);
    expect(html).toContain('>Cerrar sesión</button>');
    expect(html).toContain('href="/area-penasagra/perfil"');
    expect(html).not.toContain('Confirma tu correo');
    // Orden de FR-028: saludo, (aviso), resumen, «Hazte socio» y destinos.
    const orden = ['Hola, Ana', 'Tu perfil', 'Hazte socio', 'Secciones del área'].map((t) => html.indexOf(t));
    expect(orden).toEqual([...orden].sort((a, b) => a - b));
  });

  it('inicio sin verificar: aviso con «Reenviar» y «Usar otro correo», sin editar el perfil', () => {
    const html = renderToStaticMarkup(<InicioConSesion yo={yo(false)} />);
    expect(html).toContain('Confirma tu correo');
    expect(html).toContain('>Reenviar el enlace</button>');
    expect(html).toContain('href="/area-penasagra/perfil#correo"');
    expect(html).toContain('sin confirmar');
    expect(html).not.toContain('Editar mi perfil');
    expect(html).not.toContain('<h2>Pide otro enlace</h2>');
    expect(html.indexOf('Confirma tu correo')).toBeLessThan(html.indexOf('Tu perfil'));
  });

  it('cerrando la sesión: el botón lo dice y no se puede pulsar dos veces', () => {
    const html = renderToStaticMarkup(<InicioConSesion yo={yo(true)} cerrando error="Sin conexión." />);
    expect(html).toMatch(/disabled="">Cerrando la sesión…<\/button>/);
    expect(html).toContain('Sin conexión.');
  });

  it('página privada sin verificar: acceso denegado con salida al inicio', () => {
    const html = renderToStaticMarkup(<ConfirmaAntes />);
    expect(html).toContain('role="alert"');
    expect(html).toContain('Confirma tu correo');
    expect(html).toContain('href="/area-penasagra"');
  });

  it('sesión caducada en una página privada: vuelve a entrar y regresa a ella', () => {
    const html = renderToStaticMarkup(<Estado tipo="sesion_caducada" destino={perfil} />);
    expect(html).toContain('>Volver a entrar</a>');
    expect(html).toContain(`href="${rutaAcceso(perfil)}"`);
  });
});

describe('US4 · Recuperar la contraseña (FR-016–FR-018)', () => {
  it('la contraseña nueva cumple P20 y la confirmación debe coincidir', () => {
    expect(validarPassword('corta', '')).toMatch(/al menos 10/);
    expect(validarPassword('una frase larga', '')).toBeNull();
    expect(validarConfirmacion('una frase larga', 'una frase larg')).toBe('Las contraseñas no coinciden.');
    expect(validarConfirmacion('una frase larga', 'una frase larga')).toBeNull();
  });

  it('paso 1: pide el correo, marca el paso actual y vuelve al acceso', () => {
    const html = renderToStaticMarkup(<PedirEnlace />);
    expect(html).toContain('<label for="recuperar-correo">Correo</label>');
    expect(html).toContain('<li aria-current="step">1. Pedir el enlace</li>');
    expect(html).toContain('<li>2. Contraseña nueva</li>');
    expect(html).toContain('>Enviar el enlace</button>');
    expect(html).toContain('href="/area-penasagra/acceso"');
  });

  it('paso 1 enviado: la respuesta uniforme, sin decir si la cuenta existe', () => {
    const mensaje = 'Si hay una cuenta con esa dirección, te hemos enviado un enlace para elegir una contraseña nueva.';
    const html = renderToStaticMarkup(<PedirEnlace hecho={mensaje} />);
    expect(html).toContain('role="status"');
    expect(html).toContain(mensaje);
    expect(html).not.toContain('recuperar-correo');
  });

  it('paso 2: contraseña nueva y su repetición, con el aviso de que se cierran las sesiones', () => {
    const html = renderToStaticMarkup(<ElegirContrasena token="abc" />);
    expect(html).toContain('<li aria-current="step">2. Contraseña nueva</li>');
    expect(html).toContain('<label for="recuperar-password">Contraseña nueva</label>');
    expect(html).toContain('<label for="recuperar-confirmacion">Repite la contraseña nueva</label>');
    expect(html.match(/autoComplete="new-password"/g)).toHaveLength(2);
    expect(html).toContain('Al guardarla se cerrarán todas tus sesiones abiertas.');
    expect(html).not.toContain('abc');
  });

  it('cambiada: lleva a entrar con la nueva', () => {
    const html = renderToStaticMarkup(<ContrasenaCambiada />);
    expect(html).toContain('Contraseña cambiada');
    expect(html).toContain('href="/area-penasagra/acceso"');
  });

  it('enlace usado o caducado: lo explica y ofrece «Pedir otro enlace»', () => {
    const html = renderToStaticMarkup(<EnlaceNoSirve mensaje="Este enlace ya se ha usado." />);
    expect(html).toContain('role="alert"');
    expect(html).toContain('Este enlace ya se ha usado.');
    expect(html).toContain('href="/area-penasagra/recuperar"');
    expect(html).toContain('>Pedir otro enlace</a>');
  });
});

describe('US5 · Perfil (FR-019, FR-020)', () => {
  it('cuenta recién creada: datos, «Sin talla» y las dos casillas desactivadas', () => {
    const html = renderToStaticMarkup(<PantallaPerfil yo={yo(true, { talla_camiseta: null })} />);
    expect(html).toContain('<h2 id="titulo-datos">Tus datos</h2>');
    expect(html).toContain('<label for="perfil-nombre">Nombre</label>');
    expect(html).toContain('value="Prueba Peñasagra"');
    expect(html).toMatch(/<label for="perfil-telefono">Teléfono<span class="area-opcional"> \(opcional\)<\/span><\/label>/);
    expect(html).toContain('<option value="" selected="">Sin talla</option>');
    expect([...html.matchAll(/<option value="(XS|S|M|L|XL|XXL)"/g)].map((m) => m[1])).toEqual(['XS', 'S', 'M', 'L', 'XL', 'XXL', 'XS', 'S', 'M', 'L', 'XL', 'XXL']);
    expect(html).toContain('<legend>Preferencias</legend>');
    expect(html).toMatch(/id="perfil-comunicaciones" type="checkbox"(?![^>]*checked)[^>]*>/);
    // Feature 024 (FR-031): qué se recibe con la casilla y qué no depende de ella.
    expect(html).toContain('id="perfil-comunicaciones-ayuda" class="form-help">Son noticias, actividades y artículos de la asociación. Si no la marcas, seguirás recibiendo los avisos');
    expect(html).toMatch(/id="perfil-listados" type="checkbox"(?![^>]*checked)[^>]*>/);
    expect(html).toContain('>Guardar los cambios</button>');
  });

  it('las tallas guardadas salen seleccionadas', () => {
    const html = renderToStaticMarkup(<PantallaPerfil yo={yo(true, { talla_camiseta: 'M', talla_sudadera: 'XL' })} />);
    expect(html).toContain('<option value="M" selected="">M</option>');
    expect(html).toContain('<option value="XL" selected="">XL</option>');
  });

  it('guardado: «Cambios guardados» anunciado', () => {
    const html = renderToStaticMarkup(<FormularioDatos yo={yo(true)} aviso={{ tipo: 'guardado' }} />);
    expect(html).toContain('<p class="success-message" role="status">Cambios guardados.</p>');
  });

  it('conflicto: el mensaje y «Recargar», sin perder lo escrito', () => {
    const mensaje = 'Otra persona ha modificado estos datos. Recarga la página antes de guardar.';
    const html = renderToStaticMarkup(<FormularioDatos yo={yo(true)} aviso={{ tipo: 'conflicto', mensaje }} />);
    expect(html).toContain('role="alert"');
    expect(html).toContain(mensaje);
    expect(html).toContain('>Recargar</button>');
    expect(html).toContain('id="perfil-nombre"');
  });

  it('sesión caducada al guardar: vuelve a entrar y regresa al perfil', () => {
    const html = renderToStaticMarkup(<FormularioDatos yo={yo(true)} aviso={{ tipo: 'caducada' }} />);
    expect(html).toContain('href="/area-penasagra/acceso?destino=%2Farea-penasagra%2Fperfil"');
  });

  it('cuenta sin verificar: no edita; «Reenviar» y «Usar otro correo»', () => {
    const html = renderToStaticMarkup(<PantallaPerfil yo={yo(false)} />);
    expect(html).toContain('area-estado-denegado');
    expect(html).toContain('Confirma tu correo');
    expect(html).toContain('>Reenviar el enlace</button>');
    expect(html).toContain('href="/area-penasagra/perfil#correo"');
    expect(html).not.toContain('perfil-nombre');
  });

  it('el teléfono se valida como en el servidor', () => {
    expect(validarTelefono('')).toBeNull();
    expect(validarTelefono('+34 600 11 22 33')).toBeNull();
    expect(validarTelefono('(600) 1-2')).toBe('Revisa el campo «teléfono».');
    expect(validarTelefono('seis-cifras')).toBe('Revisa el campo «teléfono».');
  });
});

describe('US6 · Cambiar el correo o la contraseña (FR-021–FR-024)', () => {
  it('verificada: «Correo» y «Contraseña» junto a «Tus datos»', () => {
    const html = renderToStaticMarkup(<PantallaPerfil yo={yo(true)} />);
    const orden = ['id="datos"', 'id="correo"', 'id="contrasena"'].map((s) => html.indexOf(s));
    expect(orden.every((i) => i > 0)).toBe(true);
    expect(orden).toEqual([...orden].sort((a, b) => a - b));
    expect(html).toContain('<div class="area-columna">');
  });

  it('«Correo»: el actual, la dirección nueva y la contraseña, con su ayuda', () => {
    const html = renderToStaticMarkup(<FormularioCorreo yo={yo(true)} />);
    expect(html).toContain('<h2 id="titulo-correo">Correo</h2>');
    expect(html).toContain('Correo actual: <strong>ana@example.test</strong>');
    expect(html).not.toContain('sin confirmar');
    expect(html).toMatch(/<label for="correo-nuevo">Correo nuevo<\/label>/);
    expect(html).toMatch(/id="correo-nuevo"[^>]*type="email"[^>]*autoComplete="email"/);
    expect(html).toContain('El correo de tu cuenta no cambia hasta que lo abras.');
    expect(html).toMatch(/<input id="correo-password" type="password"[^>]*autoComplete="current-password"/);
    expect(html).toContain('>Cambiar el correo</button>');
  });

  it('«Correo» enviado: el aviso del servidor se anuncia', () => {
    const mensaje = 'Si la dirección está disponible, te hemos enviado un enlace para confirmarla.';
    const html = renderToStaticMarkup(<FormularioCorreo yo={yo(true)} enviado={mensaje} />);
    expect(html).toContain(`<p class="success-message" role="status">${mensaje}</p>`);
  });

  it('«Contraseña»: actual, nueva con su ayuda, repetición y aviso de las otras sesiones', () => {
    const html = renderToStaticMarkup(<FormularioContrasena yo={yo(true)} />);
    expect(html).toContain('<h2 id="titulo-contrasena">Contraseña</h2>');
    expect(html).toMatch(/<input id="password-actual" type="password"[^>]*autoComplete="current-password"/);
    expect(html).toMatch(/<input id="password-nueva" type="password"[^>]*autoComplete="new-password"/);
    expect(html).toMatch(/<input id="password-confirmacion" type="password"[^>]*autoComplete="new-password"/);
    expect(html).toContain('Al menos 10 caracteres.');
    expect(html).toContain('se cerrarán tus otras sesiones abiertas; esta seguirá abierta.');
    expect(html).toContain('>Cambiar la contraseña</button>');
    expect(html).toContain('aria-label="Mostrar contraseña actual"');
  });

  it('«Contraseña» cambiada: se anuncia', () => {
    const html = renderToStaticMarkup(<FormularioContrasena yo={yo(true)} cambiada />);
    expect(html).toContain('<p class="success-message" role="status">Contraseña cambiada. Hemos cerrado tus otras sesiones abiertas.</p>');
  });

  it('sin verificar: «Usar otro correo» lleva a «Correo», que está disponible; «Contraseña» no', () => {
    const html = renderToStaticMarkup(<PantallaPerfil yo={yo(false)} />);
    expect(html).toContain('href="/area-penasagra/perfil#correo"');
    expect(html).toContain('<form id="correo"');
    expect(html).toContain('<strong>ana@example.test</strong> (sin confirmar)');
    expect(html).not.toContain('id="contrasena"');
    const inicio = renderToStaticMarkup(<InicioConSesion yo={yo(false)} />);
    expect(inicio).toContain('href="/area-penasagra/perfil#correo"');
  });
});

describe('US7 · Acceso «Área Peñasagra» en la cabecera (FR-031, FR-032, P18)', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('área apagada o sin saber: no se pinta nada', () => {
    expect(renderToStaticMarkup(<AccesoArea pista={null} />)).toBe('');
    expect(renderToStaticMarkup(<AccesoArea pista={{ activa: false, autenticada: false }} />)).toBe('');
    expect(renderToStaticMarkup(<AccesoAreaMovil pista={{ activa: false, autenticada: true }} />)).toBe('');
  });

  it('sin sesión: «Área Peñasagra», con nombre accesible y título para la forma compacta', () => {
    const html = renderToStaticMarkup(<AccesoArea pista={{ activa: true, autenticada: false }} />);
    expect(html).toMatch(/^<a class="nav-area" href="\/area-penasagra" aria-label="Área Peñasagra" title="Área Peñasagra"><svg[^>]*aria-hidden="true"/);
    expect(html).toContain('<span>Área Peñasagra</span>');
  });

  it('con sesión: «Mi área», también en el desplegable, marcado si se está en el área', () => {
    const pista = { activa: true, autenticada: true };
    const html = renderToStaticMarkup(<AccesoArea pista={pista} />);
    expect(html).toContain('aria-label="Mi área" title="Mi área"');
    expect(html).toContain('<span>Mi área</span>');
    const movil = renderToStaticMarkup(<AccesoAreaMovil pista={pista} activo />);
    expect(movil).toMatch(/^<a class="nav-area-movil active" href="\/area-penasagra"><svg[^>]*aria-hidden="true"[^>]*>.*<\/svg> Mi área<\/a>$/);
    expect(renderToStaticMarkup(<AccesoAreaMovil pista={{ activa: true, autenticada: false }} />)).toContain('class="nav-area-movil" href');
  });

  it('la cabecera pinta al instante el estado de la pista; sin pista, queda como antes', () => {
    const sinPista = renderToStaticMarkup(<Site path="/" />);
    expect(sinPista).not.toContain('nav-area');
    const almacen = new Map([[CLAVE_PISTA, '{"activa":true,"autenticada":true}']]);
    vi.stubGlobal('localStorage', { getItem: (k: string) => almacen.get(k) ?? null, setItem: (k: string, v: string) => void almacen.set(k, v) });
    const conPista = renderToStaticMarkup(<Site path="/carreras" />);
    // Orden: navegación (con el enlace del desplegable al final), botón del área e «INSCRIPCIONES».
    expect(conPista).toMatch(/<a class="nav-area-movil" href="\/area-penasagra">.*Mi área<\/a><\/nav><a class="nav-area"[^>]*>.*<\/a><a class="nav-cta" href="\/inscripciones">INSCRIPCIONES<\/a>/);
    almacen.set(CLAVE_PISTA, '{"activa":false,"autenticada":false}');
    expect(renderToStaticMarkup(<Site path="/" />)).toBe(sinPista);
  });

  it('la cabecera y la página del área comparten la consulta en curso', async () => {
    let llamadas = 0;
    vi.stubGlobal('fetch', async () => {
      llamadas++;
      return json(200, { autenticada: false });
    });
    const [a, b] = await Promise.all([consultarSesion(), consultarSesion()]);
    expect(llamadas).toBe(1);
    expect(a).toEqual(b);
    await consultarSesion();
    expect(llamadas).toBe(2);
  });

  it('guardar la pista avisa a quien escucha (la cabecera cambia el rótulo sin recargar)', () => {
    let avisos = 0;
    const dejar = escucharPista(() => avisos++);
    guardarPista(undefined, { activa: true, autenticada: true });
    dejar();
    guardarPista(undefined, { activa: true, autenticada: false });
    expect(avisos).toBe(1);
  });
});

describe('US8 · Panel del área (FR-033–FR-039, R20)', () => {
  const nada = () => {};
  const cuenta: CuentaPanel = { id: 7, nombre: 'Ana', apellidos: 'Prueba Peñasagra', correo: 'ana@example.test', estado: 'activa', verificada: true, creado_en: '2026-12-01T09:00:00Z', ultimo_acceso_en: null, invitacion_pendiente: false };
  const registro: RegistroAuditoria = { id: 3, creado_en: '2026-12-20T09:30:00Z', actor_tipo: 'administrador', actor_id: 1, actor: 'organizacion', accion: 'cuenta.suspendida', entidad: 'cuenta', entidad_id: '7', motivo: 'Uso indebido', datos: {} };
  const ficha: CuentaPanelFicha = {
    ...cuenta,
    telefono: '',
    talla_camiseta: 'M',
    talla_sudadera: null,
    acepta_comunicaciones: false,
    visible_en_listados: false,
    condiciones_version: 'pendiente',
    condiciones_aceptadas_en: '2026-12-01T09:00:00Z',
    correo_verificado_en: '2026-12-01T09:05:00Z',
    suspendida_en: null,
    motivo_suspension: null,
    baja_en: null,
    version: 4,
    sesiones_activas: 2,
    ultimas_acciones: [registro],
    // Feature 014 (US1): bloque de la membresía.
    membresia: { socio_id: null, numero: null, estado: 'sin_membresia', vigente_hasta: null, inicio_siguiente: null },
    // Feature 014 (US10): cuenta registrada por la propia persona, no invitada.
    invitada_en: null,
    invitada_por: null,
  };

  it('la barra lateral muestra el grupo «ÁREA PEÑASAGRA» en la vista de diseño', () => {
    const html = renderToStaticMarkup(<Admin path="/admin" previewOnly />);
    expect(html).toContain('<span class="sidebar-label sidebar-label-area">ÁREA PEÑASAGRA</span><nav aria-label="Área Peñasagra">');
    for (const [href, texto] of [
      ['/admin/area-penasagra', 'Resumen'],
      ['/admin/area-penasagra/cuentas', 'Cuentas'],
      ['/admin/area-penasagra/auditoria', 'Auditoría'],
    ])
      expect(html).toMatch(new RegExp(`<a href="${href}" class="">.*?${texto}</a>`));
    const enCuentas = renderToStaticMarkup(<Admin path="/admin/area-penasagra/cuentas" previewOnly />);
    expect(enCuentas).toMatch(/<a href="\/admin\/area-penasagra\/cuentas" class="selected">/);
  });

  it('en la vista de diseño ninguna vista del área pide datos', () => {
    for (const ruta of ['', '/cuentas', '/cuentas/7', '/auditoria']) {
      const html = renderToStaticMarkup(<AreaAdmin path={`/admin/area-penasagra${ruta}`} previewOnly areaActiva onSinSesion={nada} />);
      expect(html).toContain('Vista de diseño');
      expect(html).not.toContain('Cargando');
    }
    expect(renderToStaticMarkup(<AreaAdmin path="/admin/area-penasagra/auditoria/7" previewOnly={false} areaActiva onSinSesion={nada} />)).toContain('Esta sección no existe.');
  });

  it('fechas peninsulares, estados y acciones legibles', () => {
    expect(fechaHora('2026-12-20T09:30:00Z')).toMatch(/^20 dic 2026, 10:30$/);
    expect(fechaHora('2026-07-01T09:30:00Z')).toContain('11:30');
    expect(fechaHora(null)).toBe('—');
    expect([claseEstado('activa'), claseEstado('suspendida'), claseEstado('baja')]).toEqual(['published', 'draft', 'area-estado-baja']);
    expect(nombreAccion('cuenta.reactivada')).toBe('Cuenta reactivada');
    expect(nombreAccion('otra.cosa')).toBe('otra.cosa');
    expect(sesionesTexto(0)).toBe('Ninguna sesión abierta');
    expect(sesionesTexto(1)).toBe('1 sesión abierta');
    expect(sesionesTexto(3)).toBe('3 sesiones abiertas');
  });

  // Feature 014 · US8 (contracts/admin-socios.openapi.yaml): el resumen lleva además el bloque `socios`.
  const cero = { total: 0, filtro: {} };
  const SOCIOS_A_CERO: ResumenArea['socios'] = { vigentes: cero, caducan_7: cero, caducan_30: cero, caducados: cero, suspendidos: cero, periodo: { desde: '2026-11-22', hasta: '2026-12-21' }, altas: { stripe: cero, manual: cero, cortesia: cero } };
  // Feature 015 · US7.8: y el bloque `cuotas`.
  const CUOTAS_A_CERO: ResumenArea['cuotas'] = { cobradas: cero, reembolsado_centimos: 0, neto_centimos: 0, por_administracion: cero, pendientes: cero, fallidas: cero, incidencias_abiertas: cero, estado_pagos: 'desactivados' };

  it('el resumen cuenta cuentas y correos y dice cuándo fue el último envío', () => {
    const r: ResumenArea = { cuentas: { total: 12, verificadas: 9, activas: 10, suspendidas: 1, bajas: 1 }, correos: { pendientes: 2, fallidos: 1 }, worker: { ultimo_intento_en: null, ultimo_exito_en: null, ultimo_envio_en: null, ultimo_error: null }, socios: SOCIOS_A_CERO, cuotas: CUOTAS_A_CERO, avisos: { en_cola: cero, fallidos: cero }, procesos: [], ventajas: { empresas_habilitadas: cero, visibles: cero }, pasaporte: { acceso: 'cerrado', en_pausa: false, pendientes: cero, en_revision: cero }, quedadas: { proximas: cero, sin_organizador: cero }, articulos: { cobrados: cero, reembolsado_centimos: 0, neto_centimos: 0, pendientes: cero } };
    const html = renderToStaticMarkup(<VistaResumen r={r} />);
    expect(html).toContain('<strong>12</strong><span>Cuentas registradas</span>');
    expect(html).toContain('<strong>9</strong><span>Con el correo verificado</span>');
    expect(html).toContain('href="/admin/area-penasagra/cuentas?estado=suspendida"');
    expect(html).toContain('<dt>Correos pendientes</dt><dd>2</dd>');
    expect(html).toContain('Todavía no se ha enviado ningún correo.');
    expect(html).not.toContain('error-message');
    const conError = renderToStaticMarkup(<VistaResumen r={{ ...r, worker: { ...r.worker, ultimo_envio_en: '2026-12-20T09:30:00Z', ultimo_error: 'SMTP caído' } }} />);
    expect(conError).toContain('20 dic 2026, 10:30');
    expect(conError).toContain('Último error del servicio de envío: SMTP caído');
  });

  it('la lista enlaza cada ficha y pagina con el total de la API', () => {
    const pagina = { elementos: [cuenta, { ...cuenta, id: 6, estado: 'suspendida' as const, verificada: false }], total: 27, limite: 25, desplazamiento: 25 };
    const html = renderToStaticMarkup(<TablaCuentas pagina={pagina} filtrando={false} onPagina={nada} />);
    expect(html).toContain('<a class="area-admin-nombre" href="/admin/area-penasagra/cuentas/7"><strong>Ana Prueba Peñasagra</strong></a>');
    expect(html).toContain('<span class="status-pill draft">Suspendida</span><small>Sin verificar</small>');
    expect(html).toContain('Del 26 al 27 de 27');
    expect(html).toMatch(/<button type="button" class="button secondary">.*?Anterior<\/button><button type="button" class="button secondary" disabled="">Siguiente/);
    const vacia = renderToStaticMarkup(<TablaCuentas pagina={{ elementos: [], total: 0, limite: 25, desplazamiento: 0 }} filtrando onPagina={nada} />);
    expect(vacia).toContain('No hay cuentas que coincidan.');
    // Sin filas no se pinta la tabla: a 360 px sería una zona desplazable sin nada que enfocar.
    expect(vacia).not.toContain('<table');
    expect(vacia).toContain('Sin resultados');
    expect(vacia).not.toContain('Siguiente');
  });

  it('los filtros de la dirección solo admiten valores conocidos', () => {
    expect(filtrosDe(new URLSearchParams('estado=suspendida&verificada=true&q=ana'))).toEqual({ q: 'ana', estado: 'suspendida', verificada: 'true' });
    expect(filtrosDe(new URLSearchParams('estado=borrada&verificada=si'))).toEqual({ q: '', estado: '', verificada: '' });
    expect(filtrosAuditoriaDe(new URLSearchParams('entidad=cuenta&entidad_id=7x&actor_tipo=robot&desde=2026-12-01&hasta=ayer'))).toEqual({ entidad: 'cuenta', entidad_id: '7', actor_tipo: '', desde: '2026-12-01', hasta: '' });
    expect(errorFechas({ desde: '2026-12-02', hasta: '2026-12-01' })).toBe('La fecha «desde» no puede ser posterior a «hasta».');
    expect(errorFechas({ desde: '2026-12-01', hasta: '2026-12-01' })).toBeNull();
  });

  it('la ficha muestra datos, sesiones y acciones, nunca la contraseña ni los enlaces', () => {
    const html = renderToStaticMarkup(<VistaFicha c={ficha} aviso={null} onAccion={nada} onRecargar={nada} />);
    expect(html).toContain('<dt>Sesiones</dt><dd>2 sesiones abiertas</dd>');
    expect(html).toContain('<dt>Condiciones</dt><dd>Pendientes de aprobación por la asociación</dd>');
    expect(html).toContain('<dt>Teléfono</dt><dd>Sin indicar</dd>');
    expect(html).toContain('Cuenta suspendida');
    expect(html).toContain('href="/admin/area-penasagra/auditoria?entidad=cuenta&amp;entidad_id=7"');
    // La tabla puede desplazarse en horizontal: su zona se enfoca con el teclado.
    expect(html).toContain('<div class="admin-table-wrap" role="region" aria-label="Últimas acciones de la cuenta" tabindex="0">');
    expect(html).toContain('Suspender cuenta');
    expect(html).not.toContain('Reactivar cuenta');
    expect(html).not.toContain('Reenviar verificación');
    expect(html.toLowerCase()).not.toMatch(/contraseña|password|hash|token|enlace de verificación/);

    const sinVerificar = renderToStaticMarkup(<VistaFicha c={{ ...ficha, verificada: false, correo_verificado_en: null }} aviso={null} onAccion={nada} onRecargar={nada} />);
    expect(sinVerificar).toContain('Reenviar verificación');
    expect(sinVerificar).toContain('<dt>Verificación del correo</dt><dd>Sin verificar</dd>');

    const suspendida = renderToStaticMarkup(<VistaFicha c={{ ...ficha, estado: 'suspendida', suspendida_en: '2026-12-20T09:30:00Z', motivo_suspension: 'Uso indebido' }} aviso={null} onAccion={nada} onRecargar={nada} />);
    expect(suspendida).toContain('Reactivar cuenta');
    expect(suspendida).toContain('Motivo: «Uso indebido».');
    expect(suspendida).not.toContain('Suspender cuenta');

    const baja = renderToStaticMarkup(<VistaFicha c={{ ...ficha, estado: 'baja', baja_en: '2026-12-20T09:30:00Z' }} aviso={null} onAccion={nada} onRecargar={nada} />);
    expect(baja).toContain('Una cuenta dada de baja no admite acciones.');
    expect(baja).not.toMatch(/Suspender cuenta|Reactivar cuenta|Reenviar verificación/);
  });

  it('un conflicto se anuncia y ofrece recargar la ficha', () => {
    const html = renderToStaticMarkup(<VistaFicha c={ficha} aviso={{ tipo: 'error', texto: 'Otra persona ha modificado estos datos. Recarga la página antes de guardar.', recargar: true }} onAccion={nada} onRecargar={nada} />);
    expect(html).toContain('role="alert"><span>Otra persona ha modificado estos datos.');
    expect(html).toContain('Recargar la ficha');
    const hecho = renderToStaticMarkup(<VistaFicha c={ficha} aviso={{ tipo: 'ok', texto: 'Cuenta reactivada. Ya puede volver a entrar.' }} onAccion={nada} onRecargar={nada} />);
    expect(hecho).toContain('class="success-message" role="status"');
  });

  it('el diálogo pide el motivo con su etiqueta, ayuda y error', () => {
    const props = { c: ficha, motivo: '', error: null, enviando: false, onMotivo: nada, onConfirmar: nada, onCerrar: nada };
    const suspender = renderToStaticMarkup(<DialogoAccion {...props} accion="suspender" />);
    expect(suspender).toContain('role="dialog" aria-modal="true"');
    expect(suspender).toContain('¿Suspender esta cuenta?');
    expect(suspender).toContain('<label for="motivo-accion">Motivo</label><textarea id="motivo-accion" rows="3" maxLength="500" required="" aria-describedby="motivo-accion-ayuda">');
    expect(suspender).toContain('Se cerrarán sus sesiones abiertas (2).');
    const conError = renderToStaticMarkup(<DialogoAccion {...props} accion="reactivar" error="Escribe el motivo (al menos 3 caracteres)." />);
    expect(conError).toContain('aria-invalid="true" aria-describedby="motivo-accion-ayuda motivo-accion-error"');
    expect(conError).toContain('Reactivar cuenta');
    const reenviar = renderToStaticMarkup(<DialogoAccion {...props} accion="reenviar" />);
    expect(reenviar).toContain('Se enviará un enlace nuevo a ana@example.test.');
    expect(reenviar).not.toContain('textarea');
    expect(renderToStaticMarkup(<DialogoAccion {...props} accion={null} />)).toBe('');
    expect(errorMotivo('ab')).toBe('Escribe el motivo (al menos 3 caracteres).');
    expect(errorMotivo('   abc  ')).toBeNull();
    expect(errorMotivo('x'.repeat(501))).toBe('El motivo no puede pasar de 500 caracteres.');
  });

  it('la auditoría enlaza la cuenta afectada y nombra al actor', () => {
    const html = renderToStaticMarkup(<ListaAuditoria pagina={{ elementos: [registro], total: 1, limite: 25, desplazamiento: 0 }} filtrando={false} onPagina={nada} />);
    expect(html).toContain('<a href="/admin/area-penasagra/cuentas/7">Cuenta n.º 7</a>');
    expect(html).toContain('<td><strong>Cuenta suspendida</strong></td>');
    expect(html).toContain('<td>organizacion</td><td>Uso indebido</td>');
    expect(html).toContain('Del 1 al 1 de 1');
    const vacia = renderToStaticMarkup(<ListaAuditoria pagina={{ elementos: [], total: 0, limite: 25, desplazamiento: 0 }} filtrando onPagina={nada} />);
    expect(vacia).toContain('No hay acciones que coincidan.');
  });
});

describe('025 · US7 · Una copia de tus datos (FR-028)', () => {
  it('está en el perfil antes de la baja, también sin verificar', () => {
    for (const verificada of [true, false]) {
      const html = renderToStaticMarkup(<PantallaPerfil yo={yo(verificada)} />);
      expect(html).toContain('<section id="copia-datos" class="area-formulario" aria-labelledby="titulo-copia-datos"><h2 id="titulo-copia-datos">Una copia de tus datos</h2>');
      expect(html).toMatch(/<button type="button" class="button secondary">.*? Descargar mis datos<\/button><small>mis-datos-penasagra\.json<\/small>/);
      expect(html).toContain('guárdalo en un sitio seguro.');
      expect(html.indexOf('id="copia-datos"')).toBeLessThan(html.indexOf('id="baja"'));
    }
  });

  it('el botón dice lo que pasa si no se puede descargar', () => {
    const html = renderToStaticMarkup(<BotonArchivo archivo={ARCHIVO_DATOS} textos={{ descargar: 'Descargar mis datos', preparando: '', descargado: '', noDisponible: '' }} pedir={pedirDatos} error="Demasiados intentos." />);
    expect(html).toContain('<p class="area-error-campo" role="alert">Demasiados intentos.</p>');
  });

  it('pide lo suyo al servidor y entiende el límite por hora', async () => {
    const llamadas: string[] = [];
    vi.stubGlobal('fetch', async (url: string) => {
      llamadas.push(url);
      return llamadas.length === 1 ? new Response('{}', { status: 200 }) : Response.json({ error: 'Has hecho demasiados intentos.' }, { status: 429, headers: { 'Retry-After': '1800' } });
    });
    expect((await pedirDatos()).tipo).toBe('ok');
    expect(await pedirDatos()).toMatchObject({ tipo: 'limite' });
    expect(llamadas).toEqual(['/api/area/yo/datos', '/api/area/yo/datos']);
  });
});

describe('US9 · Darse de baja (FR-025, decisión P21)', () => {
  it('el perfil ofrece la baja, también sin verificar, sin abrir el diálogo', () => {
    for (const verificada of [true, false]) {
      const html = renderToStaticMarkup(<PantallaPerfil yo={yo(verificada)} />);
      expect(html).toContain('<section id="baja" class="area-formulario" aria-labelledby="titulo-baja"><h2 id="titulo-baja">Darse de baja</h2>');
      expect(html).toContain('No se puede deshacer, pero podrás crear una cuenta nueva cuando quieras.');
      // Feature 025 (FR-031): qué queda, y dónde está la copia de sus datos.
      expect(html).toContain('La asociación conserva tus cuotas, tus pagos y tus pedidos, ya sin tu nombre. Si quieres una copia de tus datos, descárgala antes.');
      expect(html).not.toContain('role="dialog"');
    }
  });

  it('en el panel, una baja se nombra por su número (nunca un enlace ni un título vacíos)', () => {
    const baja: CuentaPanel = { id: 9, nombre: '', apellidos: '', correo: 'baja-9-0123456789abcdef@baja.invalid', estado: 'baja', verificada: true, creado_en: '2026-12-01T09:00:00Z', ultimo_acceso_en: null, invitacion_pendiente: false };
    const lista = renderToStaticMarkup(<TablaCuentas pagina={{ elementos: [baja], total: 1, limite: 25, desplazamiento: 0 }} filtrando={false} onPagina={() => {}} />);
    expect(lista).toContain('<a class="area-admin-nombre" href="/admin/area-penasagra/cuentas/9"><strong>Cuenta n.º 9</strong></a>');
    expect(lista).toContain('<span class="status-pill area-estado-baja">Dada de baja</span>');
    expect(nombreCuenta({ id: 3, nombre: 'Ana', apellidos: 'Gómez' })).toBe('Ana Gómez');
  });

  it('el diálogo pide la contraseña y un motivo opcional', () => {
    const html = renderToStaticMarkup(<DarseDeBaja abierto />);
    expect(html).toContain('role="dialog" aria-modal="true"');
    expect(html).toContain('>¿Darte de baja?</h2>');
    expect(html).toContain('Se cerrará la sesión en todos tus dispositivos.');
    expect(html).toMatch(/<label for="baja-password">Contraseña<\/label>.*<input[^>]*id="baja-password"[^>]*autoComplete="current-password"/);
    expect(html).toContain('<label for="baja-motivo">Motivo<span class="area-opcional"> (opcional)</span></label><textarea id="baja-motivo" rows="3" maxLength="500" aria-describedby="baja-motivo-ayuda">');
    expect(html).toContain('Si quieres, cuéntanos por qué te vas. Se guarda sin tu nombre.');
    expect(html).toMatch(/<div class="area-dialogo-botones"><button type="button" class="button secondary">Cancelar<\/button><button type="submit" class="button">Darme de baja<\/button><\/div>/);
  });
});
