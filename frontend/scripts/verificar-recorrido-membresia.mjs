// Feature 025 · US1 (US1.1, US1.2 y US1.7): de no tener cuenta a enseñar el carnet en un comercio.
// Uso (desde frontend/, con el Compose de desarrollo en marcha, Stripe CLI con `stripe login` hecho y
// `.env.stripe-pruebas` en la raíz):
//   ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-recorrido-membresia.mjs [url-base]
//
// Paga de verdad en Stripe, siempre en modo de pruebas, con la tarjeta 4242. Se ejecuta SOLO: recrea `api`
// con las claves de pruebas y la deja como estaba (recorridos.mjs).
import { AREA, FOTO, PAGINA_STRIPE, PANEL, PASSWORD, APELLIDOS, abrir, base, boton, caduca, comprobador, conStripe, correoDe, enApi, entrarEnPanel, escribirAcceso, esperarCorreo, estados, ir, nuevoContexto, numero, pagarConTarjeta, precioDePruebas, psql, recorrer, sufijo, textoDe } from './recorridos.mjs';

const lucia = { nombre: 'Lucía', correo: correoDe('Lucia') };
const EMPRESA = `Ficticia Alfa ${sufijo}`;
const VENTAJA = `Descuento ficticio ${sufijo}`;
const GUARDADO = '.area-admin-aviso-accion .success-message';

/** El precio de pruebas del plan Base, desde su editor, como lo pondría la asociación. */
async function ponePrecio(panel) {
  const c = comprobador('la asociación pone el importe');
  const precio = precioDePruebas('Cuota Base (pruebas)');
  const importe = (precio.unit_amount / 100).toFixed(2).replace('.', ',');
  const pg = await abrir(panel, `${PANEL}/planes`, '.admin-main a[href*="/planes/"]');
  const plan = numero("SELECT id FROM planes_socio WHERE codigo = 'base'");
  await pg.click(`a[href="${PANEL}/planes/${plan}"]`);
  await pg.waitForSelector('#plan-precio-unico');
  await pg.fill('#plan-importe', importe);
  await pg.fill('#plan-precio-unico', precio.id);
  await pg.click('.area-admin-editor-plan button[type="submit"]');
  await pg.waitForSelector('.area-admin-aviso-accion [role="status"], .area-admin-aviso-accion [role="alert"]');
  c.que((await textoDe(pg, '.area-admin-aviso-accion')).includes('Plan guardado.'), `dice «${await textoDe(pg, '.area-admin-aviso-accion')}»`);
  await pg.close();
  c.fin(`Base, ${importe} €, comprobado en Stripe`);
  return { importe, plan };
}

/** Registro con un fallo por medio, correo y confirmación. */
async function seRegistra(ctx) {
  const c = comprobador('se registra y confirma su correo');
  const pg = await abrir(ctx, AREA, `main a[href="${AREA}/registro"]`);
  await pg.click(`main a[href="${AREA}/registro"]`);
  await pg.waitForSelector('#registro-nombre');
  await pg.fill('#registro-nombre', lucia.nombre);
  await pg.fill('#registro-apellidos', APELLIDOS);
  await pg.fill('#registro-correo', lucia.correo);
  await pg.fill('#registro-password', PASSWORD);
  await pg.check('#registro-acepta');
  // El servidor falla la primera vez: se lee, no se pierde nada y basta con repetir.
  await pg.route('**/api/area/cuentas', (r) => r.abort());
  await boton(pg, 'Crear cuenta').click();
  await pg.waitForSelector('main [role="alert"]');
  c.que((await pg.inputValue('#registro-correo')) === lucia.correo && (await pg.inputValue('#registro-password')) === PASSWORD, 'con un fallo de red se pierde lo escrito');
  await pg.unroute('**/api/area/cuentas');
  await boton(pg, 'Crear cuenta').click();
  await pg.waitForSelector('text=Revisa tu correo');

  const correo = await esperarCorreo(lucia.correo, 'Confirma tu correo del Área Peñasagra');
  c.que(correo, 'no llega el correo de confirmación');
  const enlace = correo?.Text.match(/https?:\/\/[^\s"<>]+(\/area-penasagra\/verificacion\?token=[\w-]+)/)?.[1];
  if (!enlace) throw Error('el correo no lleva el enlace de confirmación');
  await ir(pg, enlace, 'text=Correo confirmado');
  await pg.click(`main a[href="${AREA}/acceso"]`);
  await pg.waitForSelector('main input[type="email"]');
  await escribirAcceso(pg, lucia);
  await pg.waitForURL(`${base}${AREA}`);
  await pg.waitForSelector('#hazte-socio');
  lucia.id = numero(`SELECT id FROM cuentas WHERE correo = '${lucia.correo}'`);
  c.que((await pg.locator('.area-carnet').count()) === 0, 'tiene carnet sin haber pagado');
  await ir(pg, enlace, 'main .area-estado');
  c.que(!(await textoDe(pg, 'main')).includes('Correo confirmado'), 'el enlace del correo sirve dos veces');
  await pg.close();
  c.fin('un fallo de red no pierde lo escrito; el enlace del correo confirma una sola vez; entra y aún no tiene carnet');
}

/** Paga la cuota y llega a su carnet. */
async function paga(ctx, importe) {
  const c = comprobador('paga la cuota');
  const pg = await abrir(ctx, AREA, 'a:has-text("Elegir modalidad")');
  await pg.click('a:has-text("Elegir modalidad")');
  await pg.waitForSelector('label[for="modalidad-base"]');
  await pg.click('label[for="modalidad-base"]');
  await pg.waitForSelector('.area-pago-resumen');
  c.que((await textoDe(pg, '.area-pago-resumen')).includes(`${importe} €`), 'el resumen no dice el importe');
  await Promise.all([pg.waitForURL(PAGINA_STRIPE, { timeout: 60000 }), boton(pg, 'Continuar al pago').click()]);
  await pagarConTarjeta(pg, lucia);
  await pg.waitForSelector('#resultado-pago:has-text("Pago confirmado")', { timeout: 60000 });
  const resultado = new URL(pg.url());
  c.que((await textoDe(pg, 'main')).includes('N.º de socio'), 'el resultado no dice el número de socio');
  c.que(await esperarCorreo(lucia.correo, 'Ya eres socio de la Asociación Peñasagra'), 'no llega el correo de alta');
  await pg.close();
  c.fin(`${importe} € en Stripe (modo de pruebas), «Pago confirmado» con su número y el correo de alta`);
  return `${resultado.pathname}${resultado.search}`;
}

/** El QR del móvil, leído en otro equipo sin sesión. */
async function enseña(ctx) {
  const c = comprobador('enseña el carnet en un comercio');
  const pg = await abrir(ctx, AREA, '.area-carnet-qr path');
  const carnet = await textoDe(pg, '.area-carnet');
  for (const t of [`${lucia.nombre} ${APELLIDOS}`, 'Activa', 'Válida hasta']) c.que(carnet.includes(t), `el carnet no dice «${t}»`);
  await boton(pg, 'Ampliar QR').click();
  const enPantalla = await pg.getAttribute('.area-carnet-qr-grande path', 'd');
  // Lo que codifica un QR es su trazado: se compara con el de la dirección que se va a abrir.
  const fila = numero(`SELECT c.id FROM carnets c JOIN socios s ON s.id = c.socio_id WHERE s.cuenta_id = ${lucia.id} AND c.revocado_en IS NULL`);
  const [url, trazado] = enApi('import sys; from app.core.config import get_settings; from app.services.carnets import derivar_token, trazado_qr, url_verificador; s = get_settings(); u = url_verificador(s, derivar_token(s.secreto_carnet, int(sys.argv[1]))); print(u, trazado_qr(u)["trazado"], sep="\\n")', String(fila)).split('\n');
  c.que(enPantalla === trazado, 'el QR de la pantalla no lleva a la dirección del verificador');
  await pg.close();

  const ruta = new URL(url).pathname;
  const comercio = await (await nuevoContexto(360)).newPage();
  let soltar;
  const espera = new Promise((r) => (soltar = r));
  await comercio.route('**/api/area/verificar/**', async (r) => {
    await espera;
    await r.abort();
  });
  await comercio.goto(`${base}${ruta}`);
  await comercio.waitForSelector('text=Comprobando el carnet…');
  soltar();
  await comercio.waitForSelector('text=No se ha podido verificar');
  await comercio.unroute('**/api/area/verificar/**');
  await boton(comercio, 'Reintentar').click();
  await comercio.waitForSelector('text=Socio activo');
  const dice = await textoDe(comercio, 'main');
  c.que(dice.includes('Lucía P.') && !dice.includes(APELLIDOS) && !dice.includes('@'), `el comercio lee «${dice}»`);
  c.fin('el QR lleva al verificador, que espera, avisa si falla y dice «Socio activo» con el nombre abreviado');
  return { comercio, ruta };
}

/** La asociación publica una ventaja y la retira; quien es socia la ve y deja de verla. */
async function ventaja(panel, ctx) {
  const c = comprobador('una ventaja, publicada y retirada');
  const socia = await abrir(ctx, AREA, '.area-ventajas');
  c.que(!(await textoDe(socia, 'main')).includes(VENTAJA), 'la ventaja ya estaba');
  const pg = await abrir(panel, `${PANEL}/ventajas`, 'text=Añadir empresa');
  await pg.click('text=Añadir empresa');
  await pg.waitForSelector('#empresa-nombre');
  await pg.fill('#empresa-nombre', EMPRESA);
  await pg.fill('#empresa-web', 'https://ficticia.example');
  await pg.setInputFiles('#empresa-logo', { name: 'logo.png', mimeType: 'image/png', buffer: FOTO });
  await pg.waitForSelector('.upload-preview');
  await pg.click('text=Crear la empresa');
  await pg.waitForURL(/\/ventajas\/\d+$/);
  await pg.waitForSelector('#empresa-descripcion');
  const empresa = new URL(pg.url()).pathname;
  await pg.fill('#empresa-descripcion', 'Empresa inventada para la comprobación.');
  await pg.check('input[aria-label="Habilitada en el área"]');
  await boton(pg, 'Guardar cambios').click();
  await pg.waitForSelector(GUARDADO);
  await pg.click('text=Nueva ventaja');
  await pg.waitForSelector('#ventaja-titulo');
  await pg.fill('#ventaja-titulo', VENTAJA);
  await pg.selectOption('#ventaja-tipo_beneficio', 'porcentaje');
  await pg.fill('#ventaja-valor', '10 % inventado');
  await pg.fill('#ventaja-condiciones', 'Condiciones inventadas.');
  await pg.fill('#ventaja-desde', new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Madrid' }).format(new Date()));
  await boton(pg, 'Guardar borrador').click();
  await pg.waitForURL(/\/ventajas\/\d+\/\d+$/);
  await pg.waitForSelector('.publish-card .status-pill');
  await socia.reload({ waitUntil: 'networkidle' });
  c.que(!(await textoDe(socia, 'main')).includes(VENTAJA), 'el borrador ya se ve');
  await boton(pg, 'Guardar y publicar').click();
  await pg.waitForSelector(GUARDADO);
  await ir(socia, AREA, `.area-ventajas-lista:has-text("${VENTAJA}")`);
  await boton(pg, 'Despublicar').click();
  await pg.waitForSelector('.publish-card .status-pill:has-text("Borrador"), .publish-card .status-pill:has-text("Sin publicar")');
  await socia.reload({ waitUntil: 'networkidle' });
  await socia.waitForSelector('.area-ventajas');
  c.que(!(await textoDe(socia, 'main')).includes(VENTAJA), 'retirada, la sigue viendo');
  const editor = new URL(pg.url()).pathname;
  await Promise.all([pg.close(), socia.close()]);
  c.fin('no se ve en borrador, se ve al publicarla y desaparece al retirarla');
  return { empresa, editor };
}

/** Pasa el año: el mismo QR deja de valer, y se le ofrece renovar. */
async function pasaElAño(ctx, { comercio, ruta }) {
  const c = comprobador('la anualidad caduca');
  psql(`UPDATE anualidades SET inicio = inicio - interval '13 months', fin = fin - interval '13 months' WHERE socio_id = (SELECT id FROM socios WHERE cuenta_id = ${lucia.id})`);
  await comercio.goto(`${base}${ruta}`, { waitUntil: 'networkidle' });
  await comercio.waitForSelector('text=Membresía no activa');
  c.que(!(await textoDe(comercio, 'main')).includes('Lucía'), 'caducada, todavía dice de quién es');
  await comercio.context().close();
  const pg = await abrir(ctx, AREA, '#renovar');
  c.que((await pg.locator('.area-carnet').count()) === 0, 'sigue enseñando el carnet');
  c.que((await textoDe(pg, 'main')).includes('Tu carnet ya no es válido.'), 'no explica que ya no vale');
  await pg.close();
  c.fin('el mismo QR dice «Membresía no activa» sin ningún dato, y el área ofrece renovar');
}

await recorrer('Recorrido 1 · Del registro al carnet', {}, async () => {
  await conStripe();
  const panel = await entrarEnPanel();
  const { importe, plan } = await ponePrecio(panel);
  const movil = await nuevoContexto(360);
  await seRegistra(movil);
  const resultado = await paga(movil, importe);
  const carnet = await enseña(movil);
  const { empresa, editor } = await ventaja(panel, movil);
  await estados(movil, [
    { ruta: AREA, lista: '.area-carnet' },
    { ruta: `${AREA}/membresia`, lista: '#tu-membresia' },
    { ruta: `${AREA}/pagos`, lista: '.area-pago-fila', vacio: 'Aún no has hecho ningún pago' },
    { ruta: resultado, lista: '#resultado-pago:has-text("Pago confirmado")', inexistente: [`${AREA}/pagos/resultado?pago=999999999`, 'No encontramos'] },
    { ruta: `${AREA}/perfil`, lista: '#titulo-datos' },
  ]);
  await estados(panel, [
    { ruta: `${PANEL}/planes`, lista: `a[href="${PANEL}/planes/${plan}"]`, vacio: 'No hay planes.' },
    { ruta: `${PANEL}/planes/${plan}`, lista: '#plan-importe', inexistente: [`${PANEL}/planes/999999999`, 'Este plan no existe.'] },
    { ruta: `${PANEL}/ventajas`, lista: '.admin-table', vacio: 'Todavía no hay empresas en el área.' },
    { ruta: empresa, lista: '#empresa-nombre', inexistente: [`${PANEL}/ventajas/999999999`, 'Esta empresa no existe.'] },
    { ruta: editor, lista: '#ventaja-titulo' },
  ]);
  await caduca(movil, lucia, `${AREA}/membresia`, '#tu-membresia');
  await pasaElAño(movil, carnet);
});
