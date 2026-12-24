// Feature 025 · US2 (FR-003, FR-004, SC-002): TODAS las pantallas del área y de su panel, con contenido.
// Uso (desde frontend/, con el Compose de desarrollo en marcha):
//   ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-area-pantallas.mjs [url-base] [--solo=<parte de la dirección>]
//   Con CAPTURAS=<carpeta> guarda además cada pantalla y cada diálogo a 360 y 1440 px, para revisarlos a ojo.
//
//   1. la lista está completa: las pantallas se leen de `Area.tsx`, `AreaAdmin.tsx` y `secciones.ts`, y los
//      formularios y diálogos, del código; si aparece uno que este guion no sabe abrir, falla y lo nombra;
//   2. cada pantalla a 360, 768, 1024 y 1440 px: axe A/AA a 0, sin desbordamiento, y a 360 px el carnet, su
//      QR y la plaza confirmada, enteros;
//   3. cada pantalla solo con Tab, en móvil y escritorio: se llega a todo lo que se puede usar, siempre se ve
//      dónde está el foco y nada lo tapa;
//   4. cada diálogo: se abre con Intro, atrapa el foco, cabe en el móvil, Esc lo cierra y el foco vuelve;
//   5. cada formulario enviado sin rellenar: no sale ninguna petición, el foco va al primer error y cada
//      error está unido a su campo o se anuncia.
//
// Una vez sembrado, ninguna escritura llega al servidor. Se ejecuta SOLO: al terminar compara toda la base.
import { createHash } from 'node:crypto';
import { readdirSync, readFileSync } from 'node:fs';
import { basename, join } from 'node:path';
import AxeBuilder from '@axe-core/playwright';
import ts from 'typescript';
import { ANCHOS } from './comun.mjs';
import { AREA, PANEL, abrir, base, comprobador, crearCuenta, enApi, entrar, entrarEnPanel, exigir, lista, literal, nuevoContexto, psql, raiz, recorrer, sembrarPrueba, sufijo } from './recorridos.mjs';

const AREA_SRC = join(raiz, 'frontend/src/area');
const PANEL_SRC = join(raiz, 'frontend/src/components/admin/area');
const ETIQUETAS_AXE = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const APERTURA = '[role="dialog"]';
const CAPTURAS = process.env.CAPTURAS;
const SOLO = process.argv.find((a) => a.startsWith('--solo='))?.slice(7) ?? '';
const PLAN = "(SELECT id FROM planes_socio WHERE codigo = 'base')";
const LARGO = `ficticia con un título largo, como los que se escriben de verdad ${sufijo}`;

/** Hace las tareas de `n` en `n`; el fallo de una no para las demás. */
async function enParalelo(c, tareas, n = 8) {
  const cola = [...tareas];
  await Promise.all(
    Array.from({ length: n }, async () => {
      for (let t = cola.shift(); t; t = cola.shift()) await t[1]().catch((e) => c.que(false, `${t[0]}: ${String(e.message).split('\n').slice(0, 3).join(' ')}`));
    }),
  );
}

// ── 1 · Lo que hay en el código ──────────────────────────────────────────────────────────────

const arbol = (ruta) => ts.createSourceFile(ruta, readFileSync(ruta, 'utf8'), ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
const recorrerArbol = (nodo, ver) => (ver(nodo), ts.forEachChild(nodo, (h) => recorrerArbol(h, ver)));
const declaracion = (fuente, nombre) => {
  let hallada = null;
  recorrerArbol(fuente, (n) => {
    if ((ts.isFunctionDeclaration(n) || ts.isVariableDeclaration(n)) && n.name?.getText() === nombre) hallada = n;
  });
  if (!hallada) throw Error(`no se encuentra «${nombre}» en ${basename(fuente.fileName)}: revisa cómo reparte sus pantallas`);
  return hallada;
};
/** Los componentes que pinta una función: `<Ficha … />`. */
const pinta = (nodo) => {
  const nombres = new Set();
  recorrerArbol(nodo, (n) => {
    if (ts.isJsxSelfClosingElement(n) || ts.isJsxOpeningElement(n)) nombres.add(n.tagName.getText());
  });
  return nombres;
};

function pantallasDelCodigo() {
  const area = arbol(join(AREA_SRC, 'Area.tsx'));
  const claves = declaracion(area, 'PANTALLAS').initializer.properties.map((p) => p.name.text);
  const panel = arbol(join(PANEL_SRC, 'AreaAdmin.tsx'));
  const delPanel = new Set([...pinta(declaracion(panel, 'Seccion')), ...pinta(declaracion(panel, 'Ventajas'))]);
  delPanel.delete('Ventajas'); // reparte las suyas
  const secciones = [...readFileSync(join(PANEL_SRC, 'secciones.ts'), 'utf8').matchAll(/\{ titulo: '[^']+', menu: '[^']+', ruta: '([^']*)'/g)].map((m) => m[1]);
  return { area: [...claves, ...pinta(declaracion(area, 'pantallaDe'))], panel: [...delPanel], secciones };
}

/** Los archivos con un formulario que se envía o con un diálogo; los buscadores no se envían. */
function piezasDelCodigo() {
  const archivos = [join(AREA_SRC, 'pantallas'), join(AREA_SRC, 'componentes'), PANEL_SRC].flatMap((d) => readdirSync(d).filter((f) => f.endsWith('.tsx')).map((f) => join(d, f)));
  const con = (cual) => archivos.filter((f) => cual(readFileSync(f, 'utf8'))).map((f) => `${f.startsWith(PANEL_SRC) ? 'panel' : 'area'}/${basename(f, '.tsx')}`);
  const envia = (texto) => [...texto.matchAll(/<form\b[^]*?>/g)].some(([f]) => !/role="search"|area-admin-filtros/.test(f));
  return { dialogos: con((t) => /<Dialogo\s/.test(t)), formularios: con(envia) };
}

// ── Lo que hay en la base ────────────────────────────────────────────────────────────────────

const GPX = Buffer.from(
  `<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="prueba" xmlns="http://www.topografix.com/GPX/1/1"><trk><name>${sufijo}</name><trkseg>${Array.from({ length: 101 }, (_, i) => `<trkpt lat="${(43.2 + i * 0.001).toFixed(4)}" lon="-4.4"><ele>${Math.round(200 + 600 * (1 - Math.abs(i / 50 - 1)))}</ele></trkpt>`).join('')}</trkseg></trk></gpx>\n`,
);
const hash = (t) => createHash('sha256').update(t).digest('hex');
const TOKENS = { restablecer: `restablecer-${sufijo}`, invitacion: `invitacion-${sufijo}` };

/** Una fila, y su identificador guardado con un nombre para las siguientes. */
const fila = (nombre, orden) => `WITH f AS (${orden} RETURNING id) INSERT INTO sembrado SELECT ${literal(nombre)}, id FROM f`;
const de = (nombre) => `(SELECT id FROM sembrado WHERE nombre = ${literal(nombre)})`;

async function sembrar(panel, ana, { cuentas }) {
  const { bea, sol, nora, inv } = cuentas;
  const carrera = `ficticia-${sufijo}`;
  const track = await exigir(ana, '/api/area/archivos?para=ruta', { multipart: { file: { name: 'senda-ficticia.gpx', mimeType: 'application/gpx+xml', buffer: GPX } } });
  const ruta = await exigir(ana, '/api/area/rutas', { data: { titulo: `Senda ${LARGO}`, descripcion: 'De un sitio inventado a otro.', punto_salida: 'Plaza inventada', distancia_km: 11.1, desnivel_m: 600, dificultad: 'media', wikiloc_url: 'https://es.wikiloc.com/rutas-senderismo/inventada-1', gpx_id: track.id } });
  sembrarPrueba(carrera, `Prueba ${LARGO}`, [2091, 2092]);
  const edicion = (anio) => `(SELECT x.id FROM carreras_edicion x JOIN carreras c ON c.id = x.carrera_id JOIN ediciones e ON e.id = x.edicion_id WHERE c.slug = ${literal(carrera)} AND e.anio = ${anio})`;
  const socio = (c, renovacion = 'manual') => fila(`socio-${c.nombre}`, `INSERT INTO socios (cuenta_id, numero, plan_id, renovacion) SELECT ${c.id}, (SELECT max(valor) + ${c.orden} FROM contadores WHERE nombre = 'socios'), ${PLAN}, ${literal(renovacion)}`);
  const pago = (nombre, c, campos) => fila(nombre, `INSERT INTO pagos (cuenta_id, plan_id, finalidad, renovacion, importe_centimos, modo_real, stripe_price_id, clave_idempotencia, ${Object.keys(campos).join(', ')}) VALUES (${c.id}, ${PLAN}, 'cuota_alta', ${campos.suscripcion_id ? "'automatica'" : "'manual'"}, 2000, false, 'price_ficticio', ${literal(`${nombre}-${sufijo}`)}, ${Object.values(campos).join(', ')})`);
  const quedada = (nombre, titulo, org) => fila(nombre, `INSERT INTO quedadas (organizador_id, responsable, titulo, descripcion, inicio, limite_inscripcion, punto_encuentro, recorrido, distancia_km, desnivel_m, dificultad, ritmo, recomendaciones, aforo, audiencia, ruta_id) VALUES (${org}, 'Olga Ficticia', ${literal(`${titulo} ${LARGO}`)}, 'Descripción inventada.', now() + interval '9 days', now() + interval '8 days', 'Plaza inventada', 'De un sitio a otro y vuelta.', 12.5, 640, 'media', 'Tranquilo', 'Agua y frontal.', 12, 'cuentas', ${ruta.id})`);
  const campana = (nombre, estado) => fila(nombre, `INSERT INTO campanas (titulo, descripcion, inicio, fin, recogida, recogida_fechas, condiciones, estado) VALUES (${literal(`Campaña ${nombre} ${LARGO}`)}, 'Texto inventado', now() - interval '1 day', now() + interval '20 days', 'Local inventado', 'Fechas inventadas', 'Condiciones inventadas', ${literal(estado)})`);
  const articulo = (nombre, cual, orden, variantes = '{}') => fila(nombre, `INSERT INTO articulos (campana_id, nombre, foto, descripcion, modalidad, variantes, orden) VALUES (${de(cual)}, ${literal(`${nombre} ficticia ${sufijo}`)}, '/media/ficticia.jpg', 'Descripción inventada', 'gratis', ${literal(variantes)}, ${orden})`);
  const publicacion = (nombre, tipo, campos) => fila(nombre, `INSERT INTO publicaciones (tipo, titulo, fecha, audiencia, ${Object.keys(campos).join(', ')}) VALUES (${literal(tipo)}, ${literal(`${nombre} ${LARGO}`)}, current_date, 'cuentas', ${Object.values(campos).join(', ')})`);
  const solicitud = (nombre, c, anio, dorsal, estado, resuelta = 'NULL') => fila(nombre, `INSERT INTO solicitudes_vinculo (cuenta_id, carrera_edicion_id, edicion_anio, prueba, dorsal, comentario_privado, estado, resuelta_en) VALUES (${c.id}, ${edicion(anio)}, ${anio}, ${literal(`Prueba ${LARGO}`)}, ${literal(dorsal)}, 'Comentario inventado', ${literal(estado)}, ${resuelta})`);
  const clasificacion = (anio) => [
    fila(`clasificacion-${anio}`, `INSERT INTO clasificaciones (identificador, carrera_edicion_id, titulo, publicada, archivo_origen, importada_en, participantes) VALUES (${literal(`${carrera}-${anio}`)}, ${edicion(anio)}, ${literal(`Prueba ${LARGO}`)}, true, 'ficticia.csv', now(), 2)`),
    ...['Ana', 'Nora'].map((n, i) => fila(`resultado-${n}-${anio}`, `INSERT INTO resultados (clasificacion_id, orden, posicion, dorsal, nombre, tiempo, categoria, club, sexo, busqueda) VALUES (${de(`clasificacion-${anio}`)}, ${i}, ${i + 1}, ${literal(String(101 + i))}, ${literal(`${n} Prueba Peñasagra`)}, '03:0${i}:00', 'Absoluta', 'Club inventado', 'F', ${literal(`${n} prueba penasagra ${101 + i}`.toLowerCase())})`)),
  ];
  psql(
    [
      'BEGIN',
      'CREATE TEMP TABLE sembrado (nombre text, id bigint)',
      `UPDATE cuentas SET visible_en_listados = true, acepta_comunicaciones = true WHERE id IN (${Object.values(cuentas).map((c) => c.id)})`,
      // Ana: socia por Stripe, con su recibo y una incidencia; Sol, con renovación automática; Bea, un pago a medias.
      ...[socio(cuentas.ana), socio(sol, 'automatica')],
      `UPDATE contadores SET valor = valor + 2 WHERE nombre = 'socios'`,
      fila('suscripcion', `INSERT INTO suscripciones (cuenta_id, plan_id, situacion, importe_centimos, stripe_price_id, modo_real, clave_idempotencia, stripe_checkout_id, stripe_subscription_id, estado_stripe, periodo_fin) VALUES (${sol.id}, ${PLAN}, 'vigente', 2000, 'price_ficticio', false, ${literal(`suscripcion-${sufijo}`)}, ${literal(`cs_ficticio_${sufijo}`)}, ${literal(`sub_ficticio_${sufijo}`)}, 'active', now() + interval '300 days')`),
      `INSERT INTO aceptaciones_renovacion (cuenta_id, suscripcion_id, plan_id, importe_centimos, condiciones_version) SELECT ${sol.id}, ${de('suscripcion')}, ${PLAN}, 2000, condiciones_version FROM cuentas WHERE id = ${sol.id}`,
      ...[cuentas.ana, sol].flatMap((c) => [
        pago(`pago-${c.nombre}`, c, { socio_id: de(`socio-${c.nombre}`), estado: "'pagado'", cobrado_centimos: 2000, pagado_en: "now() - interval '20 days'", url_recibo: "'https://pay.stripe.com/receipts/ficticio'", ...(c === sol ? { suscripcion_id: de('suscripcion') } : {}) }),
        fila(`anualidad-${c.nombre}`, `INSERT INTO anualidades (socio_id, plan_id, inicio, fin, origen, importe_centimos, pago_id) VALUES (${de(`socio-${c.nombre}`)}, ${PLAN}, now() - interval '20 days', now() + interval '345 days', 'stripe', 2000, ${de(`pago-${c.nombre}`)})`),
      ]),
      fila('incidencia', `INSERT INTO incidencias_pago (cuenta_id, pago_id, tipo, detalle, datos) VALUES (${cuentas.ana.id}, ${de('pago-Ana')}, 'importe', 'Stripe cobró 25,00 € y se esperaban 20,00 €.', '{"esperado": 2000, "recibido": 2500}')`),
      pago('pago-Bea', bea, { estado: "'pendiente'", stripe_checkout_id: literal(`cs_abierto_${sufijo}`), checkout_url: literal(`https://checkout.stripe.com/c/pay/cs_abierto_${sufijo}`), checkout_expira_en: "now() + interval '25 minutes'" }),
      fila('aviso', `INSERT INTO avisos (cuenta_id, tipo, anualidad_id, clave, debido_en, estado, motivo_omision, resuelto_en) VALUES (${cuentas.ana.id}, 'alta', ${de('anualidad-Ana')}, ${literal(`alta-${sufijo}`)}, now(), 'omitido', 'suspendido', now())`),
      // Una quedada suya con gente, y otra de la organización en la que está apuntada.
      quedada('suya', 'Quedada', cuentas.ana.id),
      quedada('ajena', 'Salida', 'NULL'),
      `INSERT INTO inscripciones_quedada (quedada_id, cuenta_id) VALUES (${de('suya')}, ${nora.id}), (${de('ajena')}, ${cuentas.ana.id}), (${de('ajena')}, ${nora.id})`,
      campana('abierta', 'abierta'),
      campana('borrador', 'borrador'),
      articulo('Pulsera', 'abierta', 0),
      articulo('Gorra', 'abierta', 1, '{Roja,Azul}'),
      articulo('Taza', 'borrador', 0),
      fila('pedido', `INSERT INTO pedidos (cuenta_id, articulo_id, articulo_nombre, modalidad, precio_centimos, condiciones, estado_economico, estado_logistico, confirmado_en) VALUES (${cuentas.ana.id}, ${de('Pulsera')}, ${literal(`Pulsera ficticia ${sufijo}`)}, 'gratis', 0, 'Condiciones inventadas', 'confirmado', 'reservado', now())`),
      publicacion('Boletín', 'boletin', { ejercicio: '2091', extracto: "'Extracto inventado'", cuerpo: literal('Un texto inventado.\n\nOtro párrafo inventado, con una dirección: https://example.test/una-direccion-larga-para-ver-que-no-desborda-la-pantalla-del-movil'), estado: "'publicada'", publicada_en: 'now()' }),
      publicacion('Cuentas', 'resumen_economico', { ejercicio: '2091', cuerpo: "'Texto inventado'", estado: "'publicada'", publicada_en: 'now()' }),
      `INSERT INTO partidas_ejercicio (publicacion_id, concepto, importe_centimos, orden) VALUES (${de('Cuentas')}, 'Concepto inventado', 120000, 0), (${de('Cuentas')}, 'Otro concepto inventado', 30000, 1)`,
      publicacion('Acta', 'documento', { categoria: "'acta'" }),
      fila('entidad', `INSERT INTO entidades (tipo, slug, nombre, logo) VALUES ('colaborador', ${literal(`empresa-${sufijo}`)}, ${literal(`Empresa ficticia ${sufijo}`)}, '/reused/logos/logo1.webp')`),
      `INSERT INTO entidades (tipo, slug, nombre, logo) VALUES ('colaborador', ${literal(`sin-area-${sufijo}`)}, ${literal(`Colaborador ficticio ${sufijo}`)}, '/reused/logos/logo1.webp')`,
      fila('empresa', `INSERT INTO fichas_colaborador (entidad_id, descripcion, habilitada) VALUES (${de('entidad')}, 'Descripción inventada', true)`),
      fila('ventaja', `INSERT INTO ventajas (ficha_id, titulo, tipo_beneficio, valor, condiciones, codigo, inicio, publicada) VALUES (${de('empresa')}, ${literal(`Ventaja ${LARGO}`)}, 'regalo', 'Un café ficticio', 'Condiciones inventadas', 'FICTICIO', now() - interval '1 day', true)`),
      ...[2091, 2092].flatMap(clasificacion),
      solicitud('aprobada', cuentas.ana, 2091, '101', 'aprobada', 'now()'),
      solicitud('aclarar', cuentas.ana, 2092, '101', 'requiere_informacion'),
      solicitud('pendiente', nora, 2091, '102', 'pendiente'),
      `INSERT INTO aclaraciones_vinculo (solicitud_id, pregunta) VALUES (${de('aclarar')}, '¿Con qué club corriste?')`,
      `INSERT INTO vinculos_resultado (cuenta_id, carrera_edicion_id, resultado_id, solicitud_id, dorsal, nombre_oficial, tiempo, posicion, categoria, importada_en_origen, aprobado_en) VALUES (${cuentas.ana.id}, ${edicion(2091)}, ${de('resultado-Ana-2091')}, ${de('aprobada')}, '101', 'Ana Prueba Peñasagra', '03:00:00', 1, 'Absoluta', now(), now())`,
      fila('envio', `INSERT INTO envios (asunto, cuerpo) VALUES (${literal(`Asunto ${LARGO}`)}, 'Un texto inventado.')`),
      `UPDATE cuentas SET correo_verificado_en = NULL, invitada_en = now() WHERE id = ${inv.id}`,
      `INSERT INTO tokens_cuenta (cuenta_id, proposito, token_hash, expira_en) VALUES (${nora.id}, 'restablecer', ${literal(hash(TOKENS.restablecer))}, now() + interval '1 hour'), (${inv.id}, 'invitacion', ${literal(hash(TOKENS.invitacion))}, now() + interval '1 hour')`,
      'COMMIT',
    ].join('; '),
  );
  const uno = (tabla, donde) => `(SELECT id FROM ${tabla} WHERE ${donde} LIKE ${literal(`%${sufijo}%`)} LIMIT 1)`;
  const consulta = {
    socio: `(SELECT id FROM socios WHERE cuenta_id = ${cuentas.ana.id})`,
    pago: `(SELECT id FROM pagos WHERE cuenta_id = ${cuentas.ana.id})`,
    plan: PLAN,
    suya: `(SELECT id FROM quedadas WHERE organizador_id = ${cuentas.ana.id})`,
    ajena: `(SELECT quedada_id FROM inscripciones_quedada WHERE cuenta_id = ${cuentas.ana.id})`,
    ruta: String(ruta.id),
    abierta: uno('campanas', "estado = 'abierta' AND titulo"),
    borrador: uno('campanas', "estado = 'borrador' AND titulo"),
    gorra: uno('articulos', "nombre LIKE 'Gorra%' AND nombre"),
    pedido: `(SELECT id FROM pedidos WHERE cuenta_id = ${cuentas.ana.id})`,
    boletin: uno('publicaciones', "tipo = 'boletin' AND titulo"),
    resumen: uno('publicaciones', "tipo = 'resumen_economico' AND titulo"),
    acta: uno('publicaciones', "tipo = 'documento' AND titulo"),
    empresa: `(SELECT f.id FROM fichas_colaborador f JOIN entidades e ON e.id = f.entidad_id WHERE e.slug = ${literal(`empresa-${sufijo}`)})`,
    ventaja: uno('ventajas', 'titulo'),
    pendiente: `(SELECT id FROM solicitudes_vinculo WHERE cuenta_id = ${nora.id})`,
    envio: uno('envios', 'asunto'),
  };
  const ids = lista(`SELECT concat_ws('|', ${Object.values(consulta).join(', ')})`)[0].split('|');
  return Object.fromEntries(Object.keys(consulta).map((k, i) => [k, ids[i]]));
}

// ── Las pantallas, los diálogos y los formularios ────────────────────────────────────────────

const RENOVACION = 'section.area-renovacion:has(#renovacion)';
/** En local los pagos están apagados: el formulario de la cuota se enseña con la respuesta que habría con ellos. */
const CON_PAGOS = {
  '/api/area/yo/membresia': (d) => ({ ...d, pagos_disponibles: true, motivo_no_disponible: null, planes: d.planes.map((p) => ({ ...p, importe_centimos: 2000, contratable: true, motivo_no_contratable: null, renovaciones: ['manual', 'automatica'] })), automatica: { ...d.automatica, disponible: true, motivo: null } }),
};

/** [pantalla, quién la abre, dirección, qué se ve cuando ya está, opciones]. La pantalla es la clave de `PANTALLAS` o el componente. */
const pantallasDelArea = (n, baja) => [
  ['', 'ana', AREA, '.area-carnet', { entero: ['.area-carnet', '.area-carnet-qr'] }],
  ['', 'bea', AREA, '.area-pago-acciones'],
  ['', 'nadie', AREA, 'main h1'],
  ['acceso', 'nadie', `${AREA}/acceso`, 'main form'],
  ['registro', 'nadie', `${AREA}/registro`, 'main form'],
  ['verificacion', 'nadie', `${AREA}/verificacion`, 'main form'],
  ['verificacion', 'nadie', `${AREA}/verificacion?token=no-existe`, 'main h1'],
  ['recuperar', 'nadie', `${AREA}/recuperar`, 'main form input[type="email"]'],
  ['recuperar', 'nadie', `${AREA}/recuperar?token=${TOKENS.restablecer}`, 'main form input[autocomplete="new-password"]'],
  ['invitacion', 'nadie', `${AREA}/invitacion?token=${TOKENS.invitacion}`, 'main form'],
  ['comunicaciones/baja', 'nadie', `${AREA}/comunicaciones/baja?token=${baja}`, 'main button'],
  ['perfil', 'ana', `${AREA}/perfil`, '#contrasena'],
  ['membresia', 'sol', `${AREA}/membresia`, RENOVACION],
  ['membresia', 'bea', `${AREA}/membresia`, '.area-pago-acciones'],
  ['membresia', 'nora', `${AREA}/membresia`, '#pagar', { respuestas: CON_PAGOS }],
  ['pagos', 'ana', `${AREA}/pagos`, 'main a[href^="https://pay.stripe.com/"]'],
  ['pagos/resultado', 'ana', `${AREA}/pagos/resultado?pago=${n.pago}`, '#resultado-pago'],
  ['pasaporte', 'ana', `${AREA}/pasaporte`, '.area-tabla'],
  ['pasaporte/vincular', 'ana', `${AREA}/pasaporte/vincular`, '#vincular-anio'],
  ['entrenamientos', 'ana', `${AREA}/entrenamientos`, `main a:has-text("${sufijo}")`],
  ['entrenamientos/nueva', 'ana', `${AREA}/entrenamientos/nueva`, '#quedada-titulo'],
  ['FichaQuedada', 'ana', `${AREA}/entrenamientos/${n.ajena}`, 'main button:has-text("Cancelar mi plaza")', { entero: ['main section:has(button:has-text("Cancelar mi plaza"))'] }],
  ['FichaQuedada', 'ana', `${AREA}/entrenamientos/${n.suya}`, 'main button:has-text("Cancelar la quedada")'],
  ['EditorQuedada', 'ana', `${AREA}/entrenamientos/${n.suya}/editar`, '#quedada-titulo'],
  ['entrenamientos/rutas', 'ana', `${AREA}/entrenamientos/rutas`, `main a:has-text("${sufijo}")`],
  ['FichaRuta', 'ana', `${AREA}/entrenamientos/rutas/${n.ruta}`, 'main button:has-text("Retirar la ruta")'],
  ['EditorRuta', 'ana', `${AREA}/entrenamientos/rutas/nueva`, '#ruta-titulo'],
  ['EditorRuta', 'ana', `${AREA}/entrenamientos/rutas/${n.ruta}/editar`, '#ruta-titulo'],
  ['articulos-exclusivos', 'ana', `${AREA}/articulos-exclusivos`, `main a:has-text("${sufijo}")`],
  ['articulos-exclusivos', 'nora', `${AREA}/articulos-exclusivos`, '.area-estado-denegado'],
  ['FichaArticulo', 'ana', `${AREA}/articulos-exclusivos/${n.gorra}`, '#pedido-acepta'],
  ['pedidos', 'ana', `${AREA}/pedidos`, '.area-pedido'],
  ['asociacion', 'ana', `${AREA}/asociacion?ejercicio=2091`, `main a:has-text("${sufijo}")`],
  ['FichaPublicacion', 'ana', `${AREA}/asociacion/${n.boletin}`, '.area-publicacion'],
  ['FichaPublicacion', 'ana', `${AREA}/asociacion/${n.resumen}`, 'main table'],
];

const conSufijo = `main :text("${sufijo}")`;
const pantallasDelPanel = (n) =>
  [
    ['Resumen', '', '#procesos-titulo'],
    ['Socios', '/socios', 'main tbody tr'],
    ['FichaSocio', `/socios/${n.socio}`, 'main button:has-text("Suspender membresía")'],
    ['Cuentas', '/cuentas', 'main tbody tr'],
    ['FichaCuenta', `/cuentas/${n.cuenta}`, 'main button:has-text("Suspender cuenta")'],
    ['Pagos', '/pagos', 'main tbody tr'],
    ['FichaPago', `/pagos/${n.pago}`, 'main dl'],
    ['Incidencias', '/incidencias', '.area-admin-resolver'],
    ['Planes', '/planes', 'main a[href*="/planes/"]'],
    ['EditorPlan', `/planes/${n.plan}`, '#plan-nombre'],
    ['EmpresasVentajas', '/ventajas', conSufijo],
    ['AltaEmpresa', '/ventajas/nueva', '#empresa-nombre'],
    ['FichaEmpresa', `/ventajas/${n.empresa}`, 'main button:has-text("Archivar la empresa")'],
    ['EditorVentaja', `/ventajas/${n.empresa}/nueva`, '#ventaja-titulo'],
    ['EditorVentaja', `/ventajas/${n.empresa}/${n.ventaja}`, '#ventaja-titulo'],
    ['Campanas', '/campanas', conSufijo],
    ['NuevaCampana', '/campanas/nueva', '#campana-titulo'],
    ['FichaCampana', `/campanas/${n.abierta}`, '.area-admin-unidades'],
    ['FichaCampana', `/campanas/${n.borrador}`, 'main button:has-text("Abrir la campaña")'],
    ['Pedidos', '/pedidos', '.area-admin-pedidos tbody tr'],
    ['FichaPedido', `/pedidos/${n.pedido}`, '[aria-labelledby="pedido-historial"]'],
    ['Publicaciones', '/publicaciones', conSufijo],
    ['NuevaPublicacion', '/publicaciones/nueva', 'main button, main a.button'],
    ['FichaPublicacion', `/publicaciones/${n.acta}`, 'main button:has-text("Borrar")'],
    ['FichaPublicacion', `/publicaciones/${n.resumen}`, 'main button:has-text("Retirar")'],
    ['Vinculaciones', '/vinculaciones', 'main tbody tr'],
    ['FichaVinculacion', `/vinculaciones/${n.pendiente}`, '#vinculo-evidencia, #vinculo-nota'],
    ['Quedadas', '/quedadas', conSufijo],
    ['NuevaQuedada', '/quedadas/nueva', '#quedada-titulo'],
    ['FichaQuedada', `/quedadas/${n.suya}`, 'main button[aria-label^="Liberar la plaza"]'],
    ['Rutas', '/rutas', conSufijo],
    ['NuevaRuta', '/rutas/nueva', '#ruta-titulo'],
    ['FichaRuta', `/rutas/${n.ruta}`, 'main button:has-text("Retirar la ruta")'],
    ['Organizadores', '/organizadores', 'main button[aria-label^="Revocar a"]'],
    ['Auditoria', '/auditoria', 'main tbody tr'],
    ['Comunicaciones', '/comunicaciones', conSufijo],
    ['NuevoEnvio', '/comunicaciones/nueva', '#envio-asunto'],
    ['FichaEnvio', `/comunicaciones/${n.envio}`, 'main button:has-text("Enviar una prueba")'],
    ['Avisos', '/avisos?estado=omitido', 'main h2, main h3'],
    ['Ajustes', '/ajustes', '#ajustes-dias'],
    ['Plantilla', '/ajustes/verificar_correo', 'main .area-admin-datos'],
  ].map(([pantalla, ruta, visto, opciones]) => [pantalla, 'panel', PANEL + ruta, visto, opciones]);

const elBoton = (texto) => `main button:has-text("${texto}")`;
/** [archivo, quién, dirección, con qué se abre, opciones]: `antes` prepara la pantalla; `vacio`, su formulario exige algo. */
const dialogos = (n) => [
  ['area/PagoAbierto', 'bea', AREA, '.area-pago-acciones button[aria-haspopup="dialog"]'],
  ['area/Carnet', 'ana', AREA, '.area-carnet-ampliar', { entero: [`${APERTURA} .area-carnet-qr-grande`] }],
  ['area/SelectorRuta', 'ana', `${AREA}/entrenamientos/nueva`, 'section.area-ruta-elegida button.secondary'],
  ['area/BloqueRenovacion', 'sol', `${AREA}/membresia`, `${RENOVACION} button:has-text("Desactivar")`],
  ['area/MisPedidos', 'ana', `${AREA}/pedidos`, elBoton('Anular el pedido')],
  ['area/FichaQuedada', 'ana', `${AREA}/entrenamientos/${n.ajena}`, elBoton('Cancelar mi plaza')],
  ['area/FichaQuedada', 'ana', `${AREA}/entrenamientos/${n.suya}`, elBoton('Cancelar la quedada'), { vacio: true }],
  ['area/FichaRuta', 'ana', `${AREA}/entrenamientos/rutas/${n.ruta}`, elBoton('Retirar la ruta')],
  ['area/Perfil', 'ana', `${AREA}/perfil`, elBoton('Darme de baja'), { vacio: true }],
  ...[
    ['Socios', '/socios', elBoton('Exportar')],
    ['FichaSocio', `/socios/${n.socio}`, elBoton('Suspender membresía'), { vacio: true }],
    ['FichaSocio', `/socios/${n.socio}`, elBoton('Regenerar carnet')],
    ['BloqueAvisos', `/socios/${n.socio}`, elBoton('Reenviar un aviso')],
    ['Cuentas', '/cuentas', elBoton('Crear'), { vacio: true }],
    ['FichaCuenta', `/cuentas/${n.cuenta}`, elBoton('Suspender cuenta'), { vacio: true }],
    ['FormularioAnualidad', `/cuentas/${n.cuenta}`, elBoton('Registrar anualidad'), { vacio: true }],
    ['Pagos', '/pagos', elBoton('Exportar')],
    ['Incidencias', '/incidencias', '.area-admin-resolver', { vacio: true }],
    ['EditorPlan', `/planes/${n.plan}`, 'main form button[type="submit"]', { antes: (pg) => pg.fill('#plan-importe', '31,50') }],
    ['FichaEmpresa', `/ventajas/${n.empresa}`, elBoton('Archivar la empresa')],
    ['FichaCampana', `/campanas/${n.abierta}`, elBoton('Cerrar la campaña')],
    ['FichaCampana', `/campanas/${n.borrador}`, elBoton('Abrir la campaña')],
    ['DialogoMotivo', `/pedidos/${n.pedido}`, elBoton('Anular'), { vacio: true }],
    ['FichaPublicacion', `/publicaciones/${n.acta}`, elBoton('Borrar')],
    ['DialogoMotivo', `/publicaciones/${n.resumen}`, elBoton('Retirar'), { vacio: true }],
    ['FichaVinculacion', `/vinculaciones/${n.pendiente}`, elBoton('Rechazar'), { vacio: true }],
    ['DialogoMotivo', `/quedadas/${n.suya}`, 'main button[aria-label^="Liberar la plaza"]', { vacio: true }],
    ['DialogoMotivo', `/quedadas/${n.suya}`, elBoton('Cancelar la quedada'), { vacio: true }],
    ['FichaRuta', `/rutas/${n.ruta}`, elBoton('Retirar la ruta')],
    ['DialogoMotivo', '/organizadores', 'main button[aria-label^="Revocar a"]', { vacio: true }],
    ['Organizadores', '/organizadores', elBoton('Designar'), { antes: (pg) => pg.fill('main input[type="search"]', `nora-${sufijo}`) }],
    ['ConfirmarEnvio', `/comunicaciones/${n.envio}`, elBoton('Enviar ahora')],
    ['ConfirmarEnvio', `/comunicaciones/${n.envio}`, elBoton('Programar'), { vacio: true }],
    ['ConfirmarEnvio', `/comunicaciones/${n.envio}`, elBoton('Enviar una prueba'), { vacio: true }],
    ['ConfirmarEnvio', `/comunicaciones/${n.envio}`, elBoton('Borrar')],
    ['BloqueModulos', '/ajustes', 'main form button[type="submit"]', { antes: (pg) => pg.locator('#ajustes-registro input[type="radio"]').last().check() }],
  ].map(([archivo, ruta, abre, opciones]) => [`panel/${archivo}`, 'panel', PANEL + ruta, abre, opciones]),
];

/** [archivo, quién, dirección, el formulario, opciones]. Los que están dentro de un diálogo se prueban con él. */
const formularios = (n) => [
  ['area/Acceso', 'nadie', `${AREA}/acceso`, 'main form'],
  ['area/Registro', 'nadie', `${AREA}/registro`, 'main form'],
  ['area/Reenvio', 'nadie', `${AREA}/verificacion`, 'main form'],
  ['area/Recuperar', 'nadie', `${AREA}/recuperar`, 'main form'],
  ['area/Recuperar', 'nadie', `${AREA}/recuperar?token=${TOKENS.restablecer}`, 'main form'],
  ['area/Invitacion', 'nadie', `${AREA}/invitacion?token=${TOKENS.invitacion}`, 'main form'],
  ['area/Perfil', 'ana', `${AREA}/perfil`, '#datos'],
  ['area/Perfil', 'ana', `${AREA}/perfil`, '#correo'],
  ['area/Perfil', 'ana', `${AREA}/perfil`, '#contrasena'],
  ['area/Membresia', 'nora', `${AREA}/membresia`, '#pagar', { respuestas: CON_PAGOS, antes: async (pg) => {
    await pg.locator('#pagar input[type="radio"]').first().check();
    await pg.check('#renovacion-automatica');
  } }],
  ['area/VincularParticipacion', 'ana', `${AREA}/pasaporte/vincular`, 'main form'],
  ['area/SolicitudesVinculo', 'ana', `${AREA}/pasaporte`, 'form.area-respuesta'],
  ['area/FormularioQuedada', 'ana', `${AREA}/entrenamientos/nueva`, 'main form'],
  ['area/FormularioRuta', 'ana', `${AREA}/entrenamientos/rutas/nueva`, 'main form'],
  ['area/FichaArticulo', 'ana', `${AREA}/articulos-exclusivos/${n.gorra}`, 'main form'],
  ...[
    ['Resumen', '', 'form.area-admin-periodo'],
    ['EditorPlan', `/planes/${n.plan}`, 'main form'],
    ['AltaEmpresa', '/ventajas/nueva', 'form:has(#empresa-colaborador)'],
    ['AltaEmpresa', '/ventajas/nueva', 'form:has(#empresa-nombre)'],
    ['FichaEmpresa', `/ventajas/${n.empresa}`, 'main form'],
    ['EditorVentaja', `/ventajas/${n.empresa}/nueva`, 'main form'],
    ['EditorVentaja', `/ventajas/${n.empresa}/${n.ventaja}`, 'main form'],
    ['FormularioCampana', '/campanas/nueva', 'main form'],
    ['EditorArticulo', `/campanas/${n.borrador}`, 'form:has(#articulo-nombre)', { antes: (pg) => pg.click('main button:has-text("Añadir un artículo")') }],
    ['FormularioPublicacion', `/publicaciones/${n.acta}`, 'form:has(#publicacion-titulo)'],
    ['FichaVinculacion', `/vinculaciones/${n.pendiente}`, 'form:has(#vinculo-evidencia)'],
    ['FormularioEnvio', '/comunicaciones/nueva', 'form:has(#envio-asunto)'],
    ['Ajustes', '/ajustes', 'main form'],
  ].map(([archivo, ruta, forma, opciones]) => [`panel/${archivo}`, 'panel', PANEL + ruta, forma, opciones]),
];

function completa(vistas, conDialogo, conFormulario) {
  const c = comprobador('1 la lista está completa');
  const codigo = pantallasDelCodigo();
  const [delArea, delPanel] = [vistas.filter((v) => v[1] !== 'panel'), vistas.filter((v) => v[1] === 'panel')].map((v) => new Set(v.map((x) => x[0])));
  const visitadas = new Set(vistas.filter((v) => v[1] === 'panel').map((v) => v[2].slice(PANEL.length + 1).split(/[/?]/)[0]));
  for (const p of codigo.area) c.que(delArea.has(p), `falta la pantalla del área «${p}»: añádela a pantallasDelArea`);
  for (const p of codigo.panel) c.que(delPanel.has(p), `falta la pantalla del panel «${p}»: añádela a pantallasDelPanel`);
  for (const s of codigo.secciones) c.que(visitadas.has(s), `falta la sección del panel «${s}»`);
  c.que(codigo.area.length > 20 && codigo.panel.length > 30 && codigo.secciones.length > 15, `solo se han leído ${codigo.area.length}, ${codigo.panel.length} y ${codigo.secciones.length}: ha cambiado cómo se reparten`);
  const piezas = piezasDelCodigo();
  const abiertos = new Set(conDialogo.map((d) => d[0]));
  const enviados = new Set([...conFormulario.map((f) => f[0]), ...conDialogo.filter((d) => d[4]?.vacio || d[0] === 'panel/BloqueAvisos').map((d) => d[0])]);
  for (const p of piezas.dialogos) c.que(abiertos.has(p), `falta un diálogo de ${p}.tsx: añádelo a dialogos`);
  for (const p of piezas.formularios) c.que(enviados.has(p), `falta un formulario de ${p}.tsx: añádelo a formularios`);
  c.fin(`${codigo.area.length} pantallas del área, ${codigo.panel.length} del panel en ${codigo.secciones.length} secciones, ${piezas.dialogos.length} archivos con diálogos y ${piezas.formularios.length} con formularios`);
}

// ── Lo que se mira en la página ──────────────────────────────────────────────────────────────

/** Se carga en cada página: qué se puede enfocar, cómo se ve sin foco y cómo se ve con él. */
function enLaPagina() {
  const SE_ENFOCA = 'a[href],button:not([disabled]),input:not([disabled]):not([type="hidden"]),select:not([disabled]),textarea:not([disabled]),summary,iframe,[tabindex]:not([tabindex="-1"])';
  const nombre = (e) => `${e.tagName.toLowerCase()}${e.id ? `#${e.id}` : e.className && typeof e.className === 'string' ? `.${e.className.trim().split(/\s+/)[0]}` : ''} «${(e.getAttribute('aria-label') ?? e.textContent ?? '').trim().slice(0, 40)}»`;
  const usables = (dentro) =>
    [...dentro.querySelectorAll(SE_ENFOCA)].filter((e) => {
      if (!e.checkVisibility({ visibilityProperty: true }) || e.closest('[inert]')) return false;
      if (e.type !== 'radio') return true;
      // De un grupo de opciones, Tab solo llega a la elegida; las demás, con las flechas.
      const grupo = [...document.querySelectorAll(`input[type="radio"][name="${CSS.escape(e.name)}"]`)].filter((r) => r.form === e.form && !r.disabled);
      return e === (grupo.find((r) => r.checked) ?? grupo[0]);
    });
  const aspecto = (e) =>
    [e, ...(e.labels ?? []), e.nextElementSibling, e.parentElement, e.parentElement?.parentElement]
      .filter(Boolean)
      // En las tarjetas, el foco se pinta en el `::after` del enlace, que las ocupa enteras.
      .flatMap((x) => [getComputedStyle(x), getComputedStyle(x, '::after')])
      .map((s) => [s.outlineStyle === 'none' ? '-' : `${s.outlineStyle} ${s.outlineWidth} ${s.outlineColor}`, s.boxShadow, s.borderColor, s.backgroundColor, s.textDecorationLine].join(';'))
      .join('|');
  /** Algo del elemento (o de su etiqueta, si está escondido tras ella) se ve y no lo tapa nada. */
  const seVe = (e) => {
    const cajas = [e, ...(e.labels ?? [])];
    return cajas.some((x) =>
      [...x.getClientRects()].some((r) =>
        [
          [0.5, 0.5],
          [0.05, 0.5],
          [0.95, 0.5],
          [0.5, 0.1],
          [0.5, 0.9],
        ].some(([a, b]) => {
          const p = document.elementFromPoint(r.left + r.width * a, r.top + r.height * b);
          return p && x.contains(p);
        }),
      ),
    );
  };
  window.__foco = { nombre, usables, aspecto, seVe, antes: new Map(), vistos: new Set() };
}

const cargados = (pg) => pg.waitForFunction(() => !document.querySelector('main [aria-busy="true"], main .area-admin-cargando'), null, { timeout: 15000 });

/** Abre la pantalla con contenido, con las respuestas que haya que cambiar. */
async function mostrar(ctx, ruta, visto, { respuestas = {}, antes } = {}) {
  const pg = await ctx.newPage();
  // Sin desplazamiento suave ni transiciones, el foco está en su sitio nada más pulsar Tab.
  await pg.emulateMedia({ reducedMotion: 'reduce' });
  for (const [cual, cambiar] of Object.entries(respuestas))
    await pg.route((u) => u.pathname === cual, async (r) => {
      const real = await r.fetch();
      await r.fulfill({ response: real, json: cambiar(await real.json()) });
    });
  await pg.goto(`${base}${ruta}`, { waitUntil: 'networkidle' });
  await pg.locator(visto).first().waitFor({ state: 'visible', timeout: 15000 });
  await cargados(pg);
  // Una dirección que ya no vale no cuenta como revisada: se quería ver con contenido.
  const aviso = await pg.locator('main h2:text-matches("no (existe|está disponible)", "i"), main button:has-text("Reintentar")').allTextContents();
  if (aviso.length) throw Error(`no se ve con contenido: «${aviso[0].trim()}»`);
  await antes?.(pg);
  return pg;
}

let vistas = 0;
/** axe y desbordamiento de lo que hay, a los cuatro anchos; `entero`, lo que a 360 px tiene que caber. */
async function revisar(pg, nombre, c, entero = []) {
  for (const ancho of ANCHOS) {
    await pg.setViewportSize({ width: ancho, height: ancho < 700 ? 740 : 900 });
    const { violations } = await new AxeBuilder({ page: pg }).withTags(ETIQUETAS_AXE).analyze();
    for (const v of violations) c.que(false, `${ancho}px ${nombre}: ${v.id} (${v.nodes.map((x) => x.target.join(' ')).slice(0, 3).join(', ')})`);
    const medida = await pg.evaluate(
      (cuales) => ({
        pagina: document.documentElement.scrollWidth,
        fuera: cuales.filter((s) => {
          const r = document.querySelector(s)?.getBoundingClientRect();
          return !r || r.width === 0 || r.left < 0 || r.right > innerWidth + 0.5;
        }),
        dialogo: [...document.querySelectorAll('[role="dialog"]')].some((d) => d.scrollWidth > d.clientWidth + 1 || d.getBoundingClientRect().left < 0 || d.getBoundingClientRect().right > innerWidth + 0.5),
      }),
      ancho === 360 ? entero.filter((s) => !s.includes(':has-text')) : [],
    );
    c.que(medida.pagina <= ancho, `${ancho}px ${nombre}: desborda (${medida.pagina} px)`);
    c.que(!medida.dialogo, `${ancho}px ${nombre}: el diálogo no cabe`);
    for (const s of medida.fuera) c.que(false, `360px ${nombre}: ${s} no se ve entero`);
    if (ancho === 360)
      for (const s of entero.filter((x) => x.includes(':has-text'))) {
        const r = await pg.locator(s).first().boundingBox();
        c.que(r && r.x >= 0 && r.x + r.width <= 360.5, `360px ${nombre}: ${s} no se ve entero`);
      }
    if (CAPTURAS && (ancho === 360 || ancho === 1440)) await pg.screenshot({ path: join(CAPTURAS, `${nombre.replaceAll(/[^\p{L}\d]+/gu, '-')}-${ancho}.png`), fullPage: !nombre.includes('(abierto)') });
    vistas += 1;
  }
}

/** Pulsa Tab y dice dónde queda el foco y si se nota; las transiciones se esperan. */
async function tabular(pg) {
  await pg.keyboard.press('Tab');
  return pg.evaluate(async () => {
    const f = window.__foco;
    const e = document.activeElement;
    if (!e || e === document.body) return { fuera: true };
    const mismo = f.ultimo === e;
    f.ultimo = e;
    if (f.vistos.has(e)) return { nombre: f.nombre(e), repetido: !mismo };
    f.vistos.add(e);
    let cambia = false;
    for (let i = 0; i < 12 && !cambia; i++) {
      cambia = f.antes.get(e) !== f.aspecto(e);
      if (!cambia) await new Promise((r) => setTimeout(r, 40));
    }
    if (!f.seVe(e)) await new Promise((r) => setTimeout(r, 250));
    return { nombre: f.nombre(e), cambia, seVe: f.seVe(e), enDialogo: Boolean(e.closest('[role="dialog"]')) };
  });
}
/** Anota cómo se ve todo sin foco. Devuelve cuántos hay. */
const anotar = (pg, dentro) =>
  pg.evaluate((s) => {
    const f = window.__foco;
    const todos = f.usables(s ? document.querySelector(s) : document);
    const activo = document.activeElement;
    activo?.blur?.();
    f.vistos = new Set();
    f.ultimo = null;
    f.esperados = todos;
    f.antes = new Map(todos.map((e) => [e, f.aspecto(e)]));
    activo?.focus?.({ preventScroll: true });
    return todos.length;
  }, dentro);

/** Toda la pantalla con Tab: se llega a todo, se ve dónde se está y nada lo tapa. */
async function conTeclado(pg, nombre, c, ancho) {
  await pg.setViewportSize({ width: ancho, height: ancho < 700 ? 740 : 900 });
  await pg.evaluate(() => {
    document.activeElement?.blur?.();
    window.scrollTo({ top: 0, behavior: 'instant' });
    getSelection()?.removeAllRanges();
  });
  const total = await anotar(pg, null);
  let vueltas = 0;
  for (; vueltas < total * 8 + 20; vueltas++) {
    const p = await tabular(pg);
    if (p.fuera || p.repetido) break;
    if (p.cambia === undefined) continue; // sigue en el mismo campo: una fecha tiene varias partes
    c.que(p.cambia, `${ancho}px ${nombre}: no se ve el foco en ${p.nombre}`);
    c.que(p.seVe, `${ancho}px ${nombre}: el foco queda tapado o fuera de la vista en ${p.nombre}`);
  }
  const sinLlegar = await pg.evaluate(() => window.__foco.esperados.filter((e) => e.isConnected && !window.__foco.vistos.has(e)).map(window.__foco.nombre));
  c.que(!sinLlegar.length, `${ancho}px ${nombre}: con Tab no se llega a ${sinLlegar.slice(0, 4).join(', ')}${sinLlegar.length > 4 ? ` y ${sinLlegar.length - 4} más` : ''}`);
  return total;
}

/** En el móvil, el menú del panel: cerrado no recibe el foco; abierto sí, y Esc lo devuelve. */
async function menuDelPanel(panel, c) {
  const pg = await mostrar(panel, PANEL, '#procesos-titulo');
  await pg.setViewportSize({ width: 360, height: 740 });
  const boton = pg.locator('.mobile-admin-menu');
  await boton.focus();
  await pg.keyboard.press('Enter');
  const enElMenu = () => pg.evaluate(() => Boolean(document.activeElement?.closest('.admin-sidebar')) && window.__foco.seVe(document.activeElement));
  await pg.waitForTimeout(100);
  c.que((await boton.getAttribute('aria-expanded')) === 'true' && (await enElMenu()), 'menú del panel: al abrirlo no recibe el foco');
  await pg.keyboard.press('Tab');
  await pg.keyboard.press('Tab');
  c.que(await enElMenu(), 'menú del panel: abierto, no se recorre con Tab');
  await pg.keyboard.press('Escape');
  await pg.waitForTimeout(100);
  c.que((await boton.getAttribute('aria-expanded')) === 'false' && (await boton.evaluate((b) => b === document.activeElement)), 'menú del panel: Esc no lo cierra o no devuelve el foco');
  c.que(!(await pg.locator('.admin-sidebar').isVisible()), 'menú del panel: cerrado, se sigue leyendo');
  await pg.close();
}

/** Vacía el formulario, lo envía con Intro y mira qué pasa con los errores. */
async function enviarVacio(pg, forma, nombre, c) {
  let salidas = 0;
  const contar = (r) => (salidas += r.method() !== 'GET' && r.url().includes('/api/') ? 1 : 0);
  pg.on('request', contar);
  const f = pg.locator(forma).first();
  const campos = await f.locator('input:not([type="hidden"]):not([type="file"]):not([type="radio"]):not([type="checkbox"]):not([readonly]), textarea').all();
  for (const campo of campos) if ((await campo.isVisible()) && (await campo.isEnabled())) await campo.fill('');
  for (const casilla of await f.locator('input[type="checkbox"][aria-required="true"], input[type="checkbox"][required]').all()) if (await casilla.isChecked()) await casilla.uncheck();
  await f.locator('button[type="submit"]').first().focus();
  await pg.keyboard.press('Enter');
  await pg.waitForFunction((s) => document.querySelector(s)?.querySelector('[aria-invalid="true"], [role="alert"]') || document.querySelector('main [role="alert"]'), forma.includes(':has') || forma.includes('text') ? 'main' : forma, { timeout: 5000 }).catch(() => null);
  await pg.waitForTimeout(100);
  const r = await f.evaluate((el) => {
    const visible = (x) => x && x.checkVisibility({ visibilityProperty: true }) && x.textContent.trim();
    const malos = [...el.querySelectorAll('[aria-invalid="true"]')];
    const texto = (e) => `${e.getAttribute('aria-describedby') ?? ''} ${e.getAttribute('aria-errormessage') ?? ''}`.split(/\s+/).filter(Boolean).some((id) => visible(document.getElementById(id)));
    const activo = document.activeElement;
    return {
      malos: malos.length,
      sinTexto: malos.filter((e) => !texto(e)).map((e) => e.id || e.name),
      foco: malos.some((e) => e === activo || e.contains(activo)) || Boolean(activo?.closest('fieldset')?.querySelector('[aria-invalid="true"],.area-error-campo')) || Boolean(activo?.closest('[role="alert"]')) || ([...el.querySelectorAll('[role="alert"]')].some(visible) && Boolean(activo?.matches('input,select,textarea'))),
      donde: activo ? `${activo.tagName.toLowerCase()}#${activo.id}` : 'nada',
      alerta: [...document.querySelectorAll('[role="alert"]')].some(visible),
    };
  });
  pg.off('request', contar);
  c.que(salidas === 0, `${nombre}: se envía sin rellenar`);
  c.que(r.malos || r.alerta, `${nombre}: no dice qué falta`);
  c.que(!r.sinTexto.length, `${nombre}: el error de ${r.sinTexto.join(', ')} no está unido a su campo`);
  c.que(r.foco || (!r.malos && r.alerta), `${nombre}: el foco se queda en ${r.donde}, no en el error`);
}

/** Un diálogo, de Intro a Esc. */
async function probarDialogo(ctx, [archivo, , ruta, abre, opciones = {}], c) {
  const nombre = `${ruta} · ${archivo.split('/')[1]}`;
  const pg = await mostrar(ctx, ruta, 'main', opciones);
  const boton = pg.locator(abre).first();
  await boton.waitFor({ state: 'visible', timeout: 15000 });
  await boton.focus();
  const origen = await boton.elementHandle();
  await pg.keyboard.press('Enter');
  await pg.locator(APERTURA).waitFor({ state: 'visible', timeout: 15000 });
  await pg.waitForTimeout(150);
  const dentro = () => pg.evaluate(() => Boolean(document.activeElement?.closest('[role="dialog"]')));
  c.que(await dentro(), `${nombre}: al abrirse no recibe el foco`);
  await cargados(pg).catch(() => null);
  await revisar(pg, `${nombre} (abierto)`, c, opciones.entero);
  const n = await anotar(pg, APERTURA);
  let pasos = 0;
  for (; pasos < n * 8 + 8; pasos++) {
    const p = await tabular(pg);
    if (p.fuera || (p.enDialogo === false)) {
      c.que(false, `${nombre}: Tab se sale del diálogo${p.nombre ? ` a ${p.nombre}` : ''}`);
      break;
    }
    if (p.repetido) break;
    if (p.cambia === undefined) continue;
    c.que(p.cambia, `${nombre}: no se ve el foco en ${p.nombre}`);
    c.que(p.seVe, `${nombre}: el foco queda fuera de la vista en ${p.nombre}`);
  }
  if (opciones.vacio) await enviarVacio(pg, `${APERTURA} form`, `${nombre} (diálogo)`, c);
  await pg.keyboard.press('Escape');
  await pg.locator(APERTURA).waitFor({ state: 'detached', timeout: 5000 }).catch(() => c.que(false, `${nombre}: Esc no lo cierra`));
  await pg.waitForTimeout(100);
  c.que(await origen.evaluate((e) => e === document.activeElement), `${nombre}: al cerrarlo, el foco no vuelve a su botón`);
  await pg.close();
}

await recorrer('Todas las pantallas del Área Peñasagra', { modulos: ['pasaporte', 'entrenamientos', 'articulos', 'asociacion'] }, async () => {
  const nombres = ['Ana', 'Sol', 'Bea', 'Nora', 'Inv'];
  const cuentas = Object.fromEntries((await Promise.all(nombres.map(crearCuenta))).map((c, i) => [c.nombre.toLowerCase(), { ...c, orden: i + 1 }]));
  const panel = await entrarEnPanel();
  await exigir(panel, '/api/admin/area/organizadores', { data: { cuenta_id: cuentas.ana.id } });
  const ana = await entrar(cuentas.ana);
  const n = { ...(await sembrar(panel, ana, { cuentas })), cuenta: cuentas.ana.id };
  const [sol, bea, nora, nadie] = await Promise.all([entrar(cuentas.sol), entrar(cuentas.bea), entrar(cuentas.nora), nuevoContexto()]);
  const quien = { ana, sol, bea, nora, nadie, panel };
  const baja = enApi('import sys; from app.core.config import get_settings; from app.services import baja; print(baja.codigo(get_settings(), int(sys.argv[1])))', String(cuentas.ana.id));
  for (const ctx of Object.values(quien)) {
    await ctx.addInitScript(enLaPagina);
    // Desde aquí, nada se guarda.
    await ctx.route('**/api/**', (r) => (r.request().method() === 'GET' ? r.fallback() : r.fulfill({ status: 422, json: { error: 'Escritura interceptada por la comprobación.' } })));
  }

  const todas = [...pantallasDelArea(n, baja), ...pantallasDelPanel(n)];
  const [conDialogo, conFormulario] = [dialogos(n), formularios(n)];
  completa(todas, conDialogo, conFormulario);
  const elegidas = (filas) => filas.filter((f) => f[2].includes(SOLO));

  const c2 = comprobador('2 a los cuatro anchos');
  const c3 = comprobador('3 solo con el teclado');
  let controles = 0;
  await enParalelo(
    c2,
    elegidas(todas).map(([, persona, ruta, visto, opciones = {}]) => [
      ruta,
      async () => {
        const pg = await mostrar(quien[persona], ruta, visto, opciones);
        const nombre = `${ruta.split('?')[0]} (${persona})`;
        await revisar(pg, nombre, c2, opciones.entero);
        for (const ancho of [360, 1440]) {
          const n = await conTeclado(pg, nombre, c3, ancho);
          controles += n;
        }
        await pg.close();
      },
    ]),
  );
  await menuDelPanel(panel, c3);
  c2.fin(`${elegidas(todas).length} pantallas con contenido: axe 0 y sin desbordamiento en ${vistas} vistas; el carnet, su QR y la plaza, enteros a 360 px`);
  c3.fin(`a 360 y 1440 px, se llega a los ${controles} controles, el foco siempre se ve y nada lo tapa; y el menú del panel en el móvil se abre, se recorre y se cierra`);

  vistas = 0;
  const c4 = comprobador('4 los diálogos');
  await enParalelo(c4, elegidas(conDialogo).map((d) => [`${d[2]} · ${d[0]}`, () => probarDialogo(quien[d[1]], d, c4)]));
  c4.fin(`${elegidas(conDialogo).length} diálogos: reciben el foco y lo atrapan, caben a los cuatro anchos (axe 0 en ${vistas} vistas), Esc los cierra y el foco vuelve a su botón`);

  const c5 = comprobador('5 los errores de los formularios');
  await enParalelo(
    c5,
    elegidas(conFormulario).map(([archivo, persona, ruta, forma, opciones]) => [
      `${ruta} · ${archivo}`,
      async () => {
        const pg = await mostrar(quien[persona], ruta, 'main', opciones);
        await pg.locator(forma).first().waitFor({ state: 'visible', timeout: 15000 });
        await enviarVacio(pg, forma, `${ruta} · ${archivo.split('/')[1]}`, c5);
        await pg.close();
      },
    ]),
  );
  c5.fin(`${elegidas(conFormulario).length} formularios y ${elegidas(conDialogo).filter((d) => d[4]?.vacio).length} diálogos: sin rellenar no se envían, el foco va al primer error y cada error está unido a su campo`);
});
