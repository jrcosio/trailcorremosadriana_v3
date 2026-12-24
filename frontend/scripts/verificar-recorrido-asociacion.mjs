// Feature 025 · US1 (US1.6 y US1.7): un acta, de borrador a retirada.
// Uso (desde frontend/, con el Compose de desarrollo en marcha):
//   ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-recorrido-asociacion.mjs [url-base]
//
// El acta es un PDF vacío inventado. Se ejecuta SOLO (recorridos.mjs).
import { readFile } from 'node:fs/promises';
import { AREA, PANEL, abrir, base, boton, caduca, comprobador, crearCuenta, entrar, entrarEnPanel, estadoDe, estados, hacerSocio, idDe, ir, nuevoContexto, psql, recorrer, sufijo, textoDe } from './recorridos.mjs';

const SECCION = `${AREA}/asociacion`;
const PUBLICACIONES = `${PANEL}/publicaciones`;
const ACTA = `Acta ficticia ${sufijo}`;
const PDF = Buffer.from(`%PDF-1.4\n% ${sufijo}\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[]/Count 0>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n`);
const enEstado = (pg, nombre) => pg.locator(`.area-admin-estado button:has-text("${nombre}")`);
async function confirmar(pg, aviso) {
  await pg.locator('.area-dialogo-botones .button:not(.secondary)').click();
  await pg.waitForSelector(`.area-admin-aviso-accion:has-text("${aviso}")`);
}

/** La asociación la prepara; nadie más la ve. */
async function prepara(panel, ana) {
  const c = comprobador('un acta en borrador');
  const pg = await abrir(panel, PUBLICACIONES, 'a:has-text("Crear publicación")');
  await pg.click('a:has-text("Crear publicación")');
  await pg.waitForSelector('#publicacion-tipo');
  await pg.selectOption('#publicacion-tipo', 'documento');
  await pg.fill('#publicacion-titulo', ACTA);
  await pg.setInputFiles('#publicacion-archivo', { name: 'acta-ficticia.pdf', mimeType: 'application/pdf', buffer: PDF });
  await pg.waitForSelector('.area-track-archivo:has-text("acta-ficticia.pdf")');
  await pg.selectOption('#publicacion-categoria', 'acta');
  await pg.fill('#publicacion-ejercicio', String(new Date().getFullYear()));
  await boton(pg, 'Guardar borrador').click();
  await pg.waitForURL(/publicaciones\/\d+$/);
  await enEstado(pg, 'Publicar').waitFor();
  const id = idDe(pg);
  const archivo = `/api/area/archivos/${psql(`SELECT adjunto_id FROM publicaciones WHERE id = ${id}`)}`;
  const suya = await abrir(ana, SECCION, '.area-asociacion');
  c.que(!(await textoDe(suya, 'main')).includes(ACTA), 'el borrador se ve en el área');
  await ir(suya, `${SECCION}/${id}`, 'text=Esta publicación no existe');
  c.que((await estadoDe(ana, archivo)) === 404, 'el PDF del borrador se puede descargar');
  await suya.close();
  c.fin('guardada con su PDF, y en el área ni se ve ni se descarga');
  return { pg, id, archivo };
}

/** Publicada: se descarga con una sesión de socio, y solo con ella. */
async function publica({ pg, id, archivo }, ana, nora) {
  const c = comprobador('se publica y se descarga');
  await enEstado(pg, 'Publicar').click();
  await confirmar(pg, 'Publicada. Ya se ve.');
  const suya = await abrir(ana, AREA, `main a[href="${SECCION}"]`);
  await suya.click(`main a[href="${SECCION}"]`);
  await suya.waitForSelector(`#publicacion-${id}`);
  const [descarga] = await Promise.all([suya.waitForEvent('download'), suya.click(`#publicacion-${id} button:has-text("Descargar")`)]);
  c.que((await readFile(await descarga.path())).equals(PDF), 'el PDF no llega idéntico');
  c.que(descarga.suggestedFilename() === 'acta-ficticia.pdf', `se guarda como «${descarga.suggestedFilename()}»`);
  await suya.click(`#publicacion-${id} h3 a`);
  await suya.waitForSelector('.area-publicacion');

  const nadie = await nuevoContexto();
  c.que((await estadoDe(nadie, archivo)) === 401, 'sin sesión se descarga');
  const acceso = await nadie.newPage();
  await acceso.goto(`${base}${SECCION}/${id}`);
  await acceso.waitForURL(/\/acceso\?destino=/);
  await nadie.close();
  c.que((await estadoDe(nora, archivo)) === 404, 'quien no es socia la descarga con el enlace');
  const ajena = await abrir(nora, SECCION, '.area-asociacion');
  const lee = await textoDe(ajena, 'main');
  c.que(!lee.includes(ACTA) && lee.includes('contenido para sus socios'), 'a quien no es socia no se le explica que hay contenido para socios');
  await ajena.close();
  c.fin('llega idéntica a quien es socia; sin sesión lleva al acceso y sin cuota el enlace no existe');
  return suya;
}

/** Retirada con la página abierta: el enlace que se tenía deja de servir. */
async function retira({ pg, id, archivo }, suya, ana) {
  const c = comprobador('se retira');
  await enEstado(pg, 'Retirar').click();
  await pg.fill('#motivo-texto', 'Motivo inventado');
  await confirmar(pg, 'Retirada. Ya no se ve.');
  await suya.click('.area-publicacion button:has-text("Descargar")');
  await suya.waitForSelector('text=Este documento ya no está disponible.');
  c.que((await estadoDe(ana, archivo)) === 404, 'el enlace anterior sigue descargando el PDF');
  await ir(suya, `${SECCION}/${id}`, 'text=Esta publicación no existe');
  await ir(suya, SECCION, '.area-asociacion');
  c.que(!(await textoDe(suya, 'main')).includes(ACTA), 'sigue en la lista');
  await Promise.all([suya.close(), pg.close()]);
  c.fin('la página que estaba abierta lo dice al descargar, y el enlace anterior ya no sirve');
}

await recorrer('Recorrido 5 · Un acta de la asociación', { modulos: ['asociacion'] }, async () => {
  const cuentas = [await crearCuenta('Ana'), await crearCuenta('Nora')];
  const [ana, nora, panel] = await Promise.all([entrar(cuentas[0], 360), entrar(cuentas[1]), entrarEnPanel()]);
  await hacerSocio(panel, cuentas[0]);
  const acta = await prepara(panel, ana);
  const abierta = await publica(acta, ana, nora);
  await estados(ana, [
    { ruta: SECCION, lista: `#publicacion-${acta.id}`, vacio: 'No hay ningún documento de este ejercicio.' },
    { ruta: `${SECCION}/${acta.id}`, lista: '.area-publicacion', inexistente: [`${SECCION}/999999999`, 'Esta publicación no existe'] },
  ]);
  await estados(panel, [
    { ruta: PUBLICACIONES, lista: `a[href="${PUBLICACIONES}/${acta.id}"]`, vacio: 'Todavía no hay ninguna publicación.' },
    { ruta: `${PUBLICACIONES}/${acta.id}`, lista: '#publicacion-ver-vista', inexistente: [`${PUBLICACIONES}/999999999`, 'Esta publicación no existe.'] },
  ]);
  await retira(acta, abierta, ana);
  await caduca(ana, cuentas[0], SECCION, '.area-asociacion .area-formulario');
});
