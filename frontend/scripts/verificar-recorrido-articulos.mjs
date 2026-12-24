// Feature 025 · US1 (US1.5 y US1.7): una pulsera de regalo y una sudadera de pago, de la campaña a la entrega.
// Uso (desde frontend/, con el Compose de desarrollo en marcha, Stripe CLI con `stripe login` hecho y
// `.env.stripe-pruebas` en la raíz):
//   ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-recorrido-articulos.mjs [url-base]
//
// La sudadera se paga en Stripe, siempre en modo de pruebas. Se ejecuta SOLO: recrea `api` (recorridos.mjs).
import { readFile } from 'node:fs/promises';
import { AREA, APELLIDOS, FOTO, PAGINA_STRIPE, PANEL, abrir, boton, caduca, comprobador, conStripe, crearCuenta, entrar, entrarEnPanel, estados, hacerSocio, idDe, ir, numero, pagarConTarjeta, recorrer, sufijo, textoDe } from './recorridos.mjs';

const CATALOGO = `${AREA}/articulos-exclusivos`;
const PEDIDOS = `${AREA}/pedidos`;
const CAMPANA = `Campaña ficticia ${sufijo}`;
const PULSERA = `Pulsera ficticia ${sufijo}`;
const SUDADERA = `Sudadera ficticia ${sufijo}`;
const enDias = (dias) => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Madrid', dateStyle: 'short', timeStyle: 'short' }).format(Date.now() + dias * 86400000).replace(' ', 'T');
const confirmar = (pg) => pg.locator('.area-dialogo-botones .button:not(.secondary)').click();

/** La asociación prepara y abre la campaña, con sus dos artículos. */
async function prepara(panel) {
  const c = comprobador('la asociación abre la campaña');
  const pg = await abrir(panel, `${PANEL}/campanas`, `a[href="${PANEL}/campanas/nueva"]`);
  await pg.click(`a[href="${PANEL}/campanas/nueva"]`);
  await pg.waitForSelector('#campana-titulo');
  const datos = { titulo: CAMPANA, descripcion: 'Campaña inventada para la comprobación.', inicio: enDias(-1), fin: enDias(20), recogida: 'Local inventado', recogida_fechas: 'Cuando se avise', condiciones: 'Condiciones inventadas.' };
  for (const [campo, valor] of Object.entries(datos)) await pg.fill(`#campana-${campo}`, valor);
  await boton(pg, 'Guardar borrador').click();
  await boton(pg, 'Añadir un artículo').waitFor();
  const articulo = async (nombre, { precio, variantes } = {}) => {
    await boton(pg, 'Añadir un artículo').click();
    await pg.waitForSelector('#articulo-nombre');
    await pg.fill('#articulo-nombre', nombre);
    await pg.setInputFiles('#articulo-foto', { name: 'foto.png', mimeType: 'image/png', buffer: FOTO });
    await pg.waitForSelector('.area-admin-imagen img.upload-preview');
    await pg.selectOption('#articulo-modalidad', precio ? 'de_pago' : 'gratis');
    if (precio) await pg.fill('#articulo-precio', precio);
    if (variantes) await pg.fill('#articulo-variantes', variantes);
    await boton(pg, 'Añadir el artículo').click();
    await pg.waitForSelector(`text=Artículo «${nombre}» guardado.`);
  };
  await articulo(PULSERA);
  await articulo(SUDADERA, { precio: '25,50', variantes: 'S\nM\nL' });
  await boton(pg, 'Abrir la campaña').click();
  await confirmar(pg);
  await pg.waitForSelector('text=Campaña abierta.');
  c.fin('una pulsera de regalo y una sudadera de 25,50 € con tres tallas');
  return { pg, id: idDe(pg) };
}

/** Pide las dos desde el móvil: una se reserva y la otra se paga. */
async function pideLasDos(ana, cuenta) {
  const c = comprobador('pide las dos desde el móvil');
  const cuota = () => numero(`SELECT count(*) FROM anualidades a JOIN socios s ON s.id = a.socio_id WHERE s.cuenta_id = ${cuenta.id}`);
  const antes = cuota();
  const pg = await abrir(ana, CATALOGO, `main a:has-text("${PULSERA}")`);
  const catalogo = await textoDe(pg, 'main');
  c.que(catalogo.includes('Gratis') && /25,50\s€/.test(catalogo), 'el catálogo no dice «Gratis» y el precio');
  await pg.click(`main a:has-text("${PULSERA}")`);
  await pg.waitForSelector('#pedido-acepta');
  await pg.check('#pedido-acepta');
  await boton(pg, 'Solicitar gratis').click();
  await pg.waitForSelector('text=Tu pedido está reservado');

  await ir(pg, CATALOGO, `main a:has-text("${SUDADERA}")`);
  await pg.click(`main a:has-text("${SUDADERA}")`);
  await pg.waitForSelector('#pedido-variante');
  const ficha = new URL(pg.url()).pathname;
  await pg.selectOption('#pedido-variante', 'M');
  await pg.check('#pedido-acepta');
  await Promise.all([pg.waitForURL(PAGINA_STRIPE, { timeout: 60000 }), boton(pg, 'Reservar y pagar').click()]);
  await pagarConTarjeta(pg, cuenta);
  await pg.waitForSelector('#resultado-pago:has-text("Pago confirmado")', { timeout: 60000 });

  await ir(pg, PEDIDOS, `.area-pedido:has-text("${SUDADERA}")`);
  const [pulsera, sudadera] = await Promise.all([textoDe(pg, `.area-pedido:has-text("${PULSERA}")`), textoDe(pg, `.area-pedido:has-text("${SUDADERA}")`)]);
  c.que(pulsera.includes('Reservado') && sudadera.includes('Reservado') && /M · 25,50\s€/.test(sudadera), `Mis pedidos dice «${pulsera}» y «${sudadera}»`);
  await ir(pg, ficha, 'main');
  c.que((await boton(pg, 'Reservar y pagar').count()) === 0, 'puede comprar otra sudadera (P39: una por persona)');
  c.que(cuota() === antes, 'comprar un artículo cambia la cuota');
  await pg.close();
  c.fin('la pulsera, reservada sin pagar; la sudadera de la talla M, pagada en Stripe; las dos en «Mis pedidos»');
  return ficha;
}

/** Se cierra y se encarga lo pedido. */
async function cierra({ pg, id }) {
  const c = comprobador('se cierra la campaña y se encarga');
  await ir(pg, `${PANEL}/campanas/${id}`, '.area-admin-unidades');
  await boton(pg, 'Cerrar la campaña').click();
  await confirmar(pg);
  await pg.waitForSelector('text=Campaña cerrada. Ya puedes descargar el encargo.', { timeout: 60000 });
  const [descarga] = await Promise.all([pg.waitForEvent('download'), boton(pg, 'Descargar el encargo').click()]);
  const texto = (await readFile(await descarga.path())).toString('utf8');
  const filas = texto.replace(/^\uFEFF/, '').trim().split('\r\n').slice(1).sort();
  c.que(filas.join('|') === [`${PULSERA};;1;0;1`, `${SUDADERA};M;1;0;1`].join('|'), `el encargo dice ${JSON.stringify(filas)}`);
  c.que(!texto.includes('Ana') && !texto.includes(APELLIDOS) && !texto.includes('@'), 'el encargo lleva datos personales');
  c.fin('el fichero lleva una pulsera y una sudadera M, sin decir de quién');
}

/** Se avisa de que ya están y se registra la recogida. */
async function entrega({ pg, id }, ana) {
  const c = comprobador('se recogen');
  await boton(pg, 'Marcar como «Disponible para recogida»').click();
  await confirmar(pg);
  await pg.waitForSelector('text=pedidos marcados como «Disponible para recogida».');
  const suya = await abrir(ana, PEDIDOS, '.area-pedido:has-text("Disponible para recogida")');
  c.que((await textoDe(suya, 'main')).includes('Local inventado'), 'no le dice dónde recogerlo');

  await ir(pg, `${PANEL}/pedidos?campana=${id}&estado=por_entregar`, '.area-admin-pedidos tbody tr');
  const pendientes = pg.locator('button[aria-label^="Marcar el pedido n.º"]');
  c.que((await pendientes.count()) === 2, `hay ${await pendientes.count()} por entregar`);
  const ficha = await pg.locator('.area-admin-pedidos tbody a').first().getAttribute('href');
  for (let quedan = await pendientes.count(); quedan > 0; quedan--) {
    await pendientes.first().click();
    await pg.waitForFunction((n) => document.querySelectorAll('button[aria-label^="Marcar el pedido n.º"]').length < n, quedan);
  }
  await suya.reload({ waitUntil: 'networkidle' });
  c.que((await suya.locator('.area-pedido:has-text("Entregado")').count()) === 2, 'Mis pedidos no dice que se han entregado los dos');
  await Promise.all([suya.close(), pg.close()]);
  c.fin('le dice dónde recogerlos; se marcan desde el listado y «Mis pedidos» los da por entregados');
  return ficha;
}

await recorrer('Recorrido 4 · Artículos exclusivos', { modulos: ['articulos'] }, async () => {
  await conStripe();
  const cuentas = [await crearCuenta('Ana'), await crearCuenta('Nora')];
  const [ana, nora, panel] = await Promise.all([entrar(cuentas[0], 360), entrar(cuentas[1]), entrarEnPanel()]);
  await hacerSocio(panel, cuentas[0]);
  // Quien no es socia no ve el catálogo, y se le dice por qué.
  await (await abrir(nora, CATALOGO, '.area-estado-denegado a[href="/area-penasagra/membresia"]')).close();
  const campana = await prepara(panel);
  const ficha = await pideLasDos(ana, cuentas[0]);
  await estados(ana, [
    { ruta: CATALOGO, lista: `main a:has-text("${PULSERA}")`, vacio: 'Ahora no hay artículos que pedir' },
    { ruta: ficha, lista: `main:has-text("${SUDADERA}")`, inexistente: [`${CATALOGO}/999999999`, 'Este artículo no se puede pedir'] },
    { ruta: PEDIDOS, lista: '.area-pedido', vacio: 'Aún no has pedido nada' },
  ]);
  await cierra(campana);
  const pedido = await entrega(campana, ana);
  await estados(panel, [
    { ruta: `${PANEL}/campanas`, lista: `a[href="${PANEL}/campanas/${campana.id}"]`, vacio: 'Todavía no hay ninguna campaña.' },
    { ruta: `${PANEL}/campanas/${campana.id}`, lista: '.area-admin-unidades', inexistente: [`${PANEL}/campanas/999999999`, 'Esta campaña no existe.'] },
    { ruta: `${PANEL}/pedidos`, lista: '.area-admin-pedidos tbody tr', vacio: 'Todavía no hay pedidos.' },
    { ruta: pedido, lista: '[aria-labelledby="pedido-historial"]', inexistente: [`${PANEL}/pedidos/999999999`, 'Este pedido no existe.'] },
  ]);
  await caduca(ana, cuentas[0], PEDIDOS, '.area-pedido');
});
