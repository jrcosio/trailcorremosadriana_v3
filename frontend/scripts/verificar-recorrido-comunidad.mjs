// Feature 025 · US1 (US1.4 y US1.7): una quedada convocada desde el móvil, con una sola plaza.
// Uso (desde frontend/, con el Compose de desarrollo en marcha):
//   ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-recorrido-comunidad.mjs [url-base]
//
// Se ejecuta SOLO (recorridos.mjs).
import { AREA, APELLIDOS, PANEL, abrir, boton, caduca, comprobador, crearCuenta, entrar, entrarEnPanel, estados, hacerSocio, idDe, ir, numero, recorrer, sufijo, textoDe } from './recorridos.mjs';

const AGENDA = `${AREA}/entrenamientos`;
const TITULO = `Quedada ficticia ${sufijo}`;
const enDias = (dias) => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Madrid', dateStyle: 'short', timeStyle: 'short' }).format(Date.now() + dias * 86400000).replace(' ', 'T');

/** La asociación designa a quien organiza. */
async function designa(panel, olga) {
  const c = comprobador('la asociación designa a quien organiza');
  const antes = await abrir(olga, `${AGENDA}/nueva`, 'text=No puedes organizar quedadas');
  await antes.close();
  const pg = await abrir(panel, `${PANEL}/organizadores`, '#organizador-nuevo');
  await pg.fill('.area-admin-filtros input[type="search"]', `olga-${sufijo}`);
  await pg.click(`button[aria-label="Designar a Olga ${APELLIDOS}"]`);
  await pg.locator('.area-dialogo button:has-text("Designar")').click();
  await pg.waitForSelector('.success-message');
  await pg.close();
  c.fin('antes no podía y se le explica; la designación se confirma en el panel');
}

/** Convoca desde un móvil, con una plaza. */
async function convoca(olga) {
  const c = comprobador('convoca la quedada desde el móvil');
  const pg = await abrir(olga, AGENDA, `a[href="${AGENDA}/nueva"]`);
  await pg.click(`a[href="${AGENDA}/nueva"]`);
  await pg.waitForSelector('#quedada-titulo');
  const datos = { titulo: TITULO, inicio: enDias(12), punto_encuentro: 'Plaza inventada', recorrido: 'Subida por la pista ficticia y vuelta.', distancia_km: '12,5', desnivel_m: '640', ritmo: 'Tranquilo', aforo: '1' };
  for (const [campo, valor] of Object.entries(datos)) await pg.fill(`#quedada-${campo}`, valor);
  await pg.selectOption('#quedada-dificultad', 'media');
  await boton(pg, 'Publicar la quedada').click();
  await pg.waitForSelector('text=La quedada está publicada');
  await pg.click('text=Ver la ficha');
  await pg.waitForSelector('#titulo-tu-quedada');
  const id = idDe(pg);
  c.que((await textoDe(pg, 'main')).includes('0 de 1 plaza'), 'la ficha no dice que queda una plaza');
  await pg.close();
  c.fin('publicada a 360 px, con una sola plaza');
  return id;
}

const seApunta = async (pg) => {
  await boton(pg, 'Me apunto').click();
  await pg.waitForSelector('.area-tu-plaza .success-message, .area-tu-plaza [role="alert"]');
  return textoDe(pg, '.area-tu-plaza');
};

/** Dos personas a la vez por la última plaza; quien la consigue la cancela y la ocupa la otra. */
async function unaPlaza(id, personas) {
  const c = comprobador('dos personas a la vez por una plaza');
  const paginas = await Promise.all(
    personas.map(async ({ ctx }) => {
      const pg = await abrir(ctx, AGENDA, `a[href="${AGENDA}/${id}"]`);
      await pg.click(`a[href="${AGENDA}/${id}"]`);
      await boton(pg, 'Me apunto').waitFor();
      return pg;
    }),
  );
  const textos = await Promise.all(paginas.map(seApunta));
  const dentro = textos.findIndex((t) => t.includes('Plaza confirmada'));
  c.que(textos.filter((t) => t.includes('Plaza confirmada')).length === 1, `no entra exactamente una: ${textos.join(' / ')}`);
  if (dentro < 0) throw Error(`nadie consigue la plaza: ${textos.join(' / ')}`);
  const fuera = 1 - dentro;
  await paginas[fuera].waitForSelector('.area-tu-plaza:has-text("Completa")');
  c.que((await boton(paginas[fuera], 'Me apunto').count()) === 0, 'completa, todavía deja apuntarse');

  await boton(paginas[dentro], 'Cancelar mi plaza').click();
  await paginas[dentro].locator('.area-dialogo button:has-text("Cancelar mi plaza")').click();
  await paginas[dentro].waitForSelector('text=Tu plaza está cancelada');
  await ir(paginas[fuera], `${AGENDA}/${id}`, 'button:has-text("Me apunto")');
  c.que((await seApunta(paginas[fuera])).includes('Plaza confirmada'), 'la plaza cancelada no se puede ocupar');
  c.que(numero(`SELECT count(*) FROM inscripciones_quedada WHERE quedada_id = ${id} AND estado = 'confirmada'`) === 1, 'hay más plazas ocupadas que aforo');
  await Promise.all(paginas.map((pg) => pg.close()));
  c.fin('entra una y la otra lee «Completa»; al cancelar la primera, la ocupa la segunda');
  return { va: personas[fuera], noVa: personas[dentro] };
}

/** Quien organiza y la asociación ven quién va; el resto, no. */
async function quienVa(olga, panel, id, { va, noVa }) {
  const c = comprobador('quién va');
  const pg = await abrir(olga, `${AGENDA}/${id}`, '.area-tabla-participantes');
  const tabla = await textoDe(pg, '.area-tabla-participantes');
  c.que(tabla.includes(`${va.cuenta.nombre} ${APELLIDOS}`), `no ve a quien va: ${tabla}`);
  c.que((await textoDe(pg, 'main')).includes('1 plaza confirmada'), 'el recuento no dice una plaza');
  c.que(!(await pg.content()).includes('@example.test'), 'el listado enseña algún correo');
  await pg.close();
  const suya = await abrir(noVa.ctx, `${AGENDA}/${id}`, '.area-tu-plaza');
  c.que((await suya.locator('.area-tabla-participantes').count()) === 0, 'otra persona ve el listado');
  await suya.close();
  const admin = await abrir(panel, `${PANEL}/quedadas/${id}`, `main:has-text("${va.cuenta.nombre} ${APELLIDOS}")`);
  await admin.close();
  c.fin('lo ven quien organiza, sin correos, y la asociación en el panel; el resto, no');
}

await recorrer('Recorrido 3 · Una quedada de la comunidad', { modulos: ['entrenamientos'] }, async () => {
  const cuentas = [];
  for (const n of ['Olga', 'Ana', 'Bea']) cuentas.push(await crearCuenta(n));
  const [olga, ana, bea, panel] = await Promise.all([entrar(cuentas[0], 360), entrar(cuentas[1], 360), entrar(cuentas[2], 360), entrarEnPanel()]);
  for (const cuenta of cuentas.slice(1)) await hacerSocio(panel, cuenta);
  await designa(panel, olga);
  const id = await convoca(olga);
  const plazas = await unaPlaza(id, [
    { ctx: ana, cuenta: cuentas[1] },
    { ctx: bea, cuenta: cuentas[2] },
  ]);
  await quienVa(olga, panel, id, plazas);
  await estados(olga, [
    { ruta: AGENDA, lista: `a[href="${AGENDA}/${id}"]`, vacio: 'No hay ninguna quedada próxima' },
    { ruta: `${AGENDA}/${id}`, lista: '#titulo-tu-quedada', inexistente: [`${AGENDA}/999999999`, 'Esta quedada no existe'] },
    { ruta: `${AGENDA}/nueva`, lista: '#quedada-titulo' },
    { ruta: `${AGENDA}/${id}/editar`, lista: '#quedada-titulo' },
  ]);
  await estados(panel, [
    { ruta: `${PANEL}/organizadores`, lista: `.admin-table:has-text("olga-${sufijo}")`, vacio: 'Todavía no hay organizadores.' },
    { ruta: `${PANEL}/quedadas`, lista: `a[href="${PANEL}/quedadas/${id}"]`, vacio: 'No hay ninguna quedada próxima.' },
    { ruta: `${PANEL}/quedadas/${id}`, lista: `main:has-text("${TITULO}")`, inexistente: [`${PANEL}/quedadas/999999999`, 'Esta quedada no existe.'] },
  ]);
  await caduca(olga, cuentas[0], `${AGENDA}/${id}`, '#titulo-tu-quedada');
});
