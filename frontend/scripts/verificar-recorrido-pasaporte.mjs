// Feature 025 · US1 (US1.3 y US1.7): un resultado de la clasificación pasa a ser de quien lo corrió.
// Uso (desde frontend/, con el Compose de desarrollo en marcha):
//   ADMIN_USUARIO=… ADMIN_PASSWORD=… node scripts/verificar-recorrido-pasaporte.mjs [url-base]
//
// La prueba, sus ediciones (2091 y 2092) y sus resultados son ficticios. Se ejecuta SOLO (recorridos.mjs).
import { AREA, APELLIDOS, PANEL, abrir, boton, caduca, comprobador, crearCuenta, dockerCon, entrar, entrarEnPanel, estadoDe, estados, ir, recorrer, sembrarPrueba, sufijo, textoDe } from './recorridos.mjs';

const PASAPORTE = `${AREA}/pasaporte`;
const SECCION = `${PANEL}/vinculaciones`;
const SLUG = `ficticia-${sufijo}`;
const PRUEBA = `Prueba ficticia ${sufijo}`;
const [ANTIGUA, NUEVA] = [2091, 2092];
const CLASE = `${SLUG}-${NUEVA}`;
const MOTIVO = `Ese resultado ya es de otra persona ${sufijo}`;
const CABECERA = 'Puesto,Dorsal,Nombre,Tiempo,Categoría,Club,Sexo,Estado';
const FILAS = ['1,301,Ficticia Primera,02:30:00,Senior,Club ficticio,Femenino,Finalizado', '2,302,Ana Ficticia Peña,02:41:30,Veterana,Club ficticio,Femenino,Finalizado', '3,303,Ficticio Tercero,02:50:00,Senior,Club ficticio,Masculino,Finalizado'];
const CSV = [CABECERA, ...FILAS].join('\n');
/** El mismo fichero, corregido en otra fila y con una más: la de Ana no cambia. */
const CSV_OTRA_VEZ = [CABECERA, FILAS[0], FILAS[1], '3,303,Ficticio Tercero,02:49:30,Senior,Club ficticio,Masculino,Finalizado', '4,304,Ficticia Cuarta,03:05:00,Senior,Club ficticio,Femenino,Finalizado'].join('\n');

const importar = (anio, csv) => dockerCon(['compose', 'exec', '-T', 'api', 'python', '-m', 'app.cli', 'importar-clasificacion', '--carrera', SLUG, '--edicion', String(anio), '--titulo', `${PRUEBA} · ${anio}`, '--archivo', 'ficticia.csv', '--publicar'], csv);

async function solicita(ctx, dorsal) {
  const pg = await abrir(ctx, PASAPORTE, `main a[href="${PASAPORTE}/vincular"]`);
  const vacio = (await textoDe(pg, 'main')).includes('Aún no tienes participaciones');
  await pg.click(`main a[href="${PASAPORTE}/vincular"]`);
  await pg.waitForSelector('#vincular-anio');
  await pg.selectOption('#vincular-anio', String(NUEVA));
  await pg.selectOption('#vincular-clasificacion', CLASE);
  await pg.fill('#vincular-dorsal', dorsal);
  await boton(pg, 'Enviar la solicitud').click();
  await pg.waitForSelector('text=Solicitud enviada');
  return { pg, vacio };
}

/** Pide su resultado desde el móvil. */
async function pide(ana) {
  const c = comprobador('pide su resultado');
  const { pg, vacio } = await solicita(ana, '302');
  c.que(vacio, 'sin nada vinculado no lo explica');
  await ir(pg, PASAPORTE, '#solicitudes');
  c.que((await textoDe(pg, '#solicitudes')).includes('Pendiente'), 'la solicitud no aparece pendiente');
  c.que((await pg.locator('.area-tabla, .area-diploma').count()) === 0, 'aparece en el historial antes de aprobarla');
  await pg.close();
  c.fin('sin participaciones al principio; la solicitud queda pendiente y no cuenta todavía');
}

/** La organización la abre desde el listado, elige la fila y la aprueba. */
async function aprueba(panel) {
  const c = comprobador('la organización la aprueba');
  const pg = await abrir(panel, SECCION, `tr:has-text("ana-${sufijo}") a`);
  await pg.click(`tr:has-text("ana-${sufijo}") a`);
  await pg.waitForSelector('#vinculo-evidencia');
  const ficha = await textoDe(pg, 'main');
  for (const t of [`Ana ${APELLIDOS}`, '302', 'Ana Ficticia Peña']) c.que(ficha.includes(t), `la ficha no dice «${t}»`);
  await pg.check('.area-admin-resultado > .area-admin-filas input[name="vinculo-fila"]');
  await pg.check('#vinculo-evidencia');
  await boton(pg, 'Aprobar y vincular').click();
  await pg.waitForSelector('.area-admin-decidir .success-message');
  const ruta = new URL(pg.url()).pathname;
  await pg.close();
  c.fin('con la fila de la clasificación y la casilla de haberlo comprobado');
  return ruta;
}

/** Ya es suyo: historial y diploma. */
async function historial(ana, cuando) {
  const c = comprobador(`su historial ${cuando}`);
  const pg = await abrir(ana, PASAPORTE, '.area-tabla');
  const fila = await textoDe(pg, '.area-tabla tbody tr');
  for (const t of [String(NUEVA), PRUEBA, '302', '02:41:30', '2.º', 'Finalizado']) c.que(fila.includes(t), `no dice «${t}»: ${fila}`);
  c.que((await textoDe(pg, '.area-cifras')).includes('27 km'), 'no suma los kilómetros');
  const [respuesta, descarga] = await Promise.all([pg.waitForResponse('**/diploma'), pg.waitForEvent('download'), pg.click('.area-diploma button')]);
  c.que(/^diploma-2092-[a-z0-9-]+\.pdf$/.test(descarga.suggestedFilename()), `el diploma se llama «${descarga.suggestedFilename()}»`);
  await pg.close();
  c.fin('puesto, tiempo, kilómetros y diploma en PDF');
  return new URL(respuesta.url()).pathname;
}

/** Otra persona pide el mismo dorsal. */
async function otraPersona(panel, bea, diploma) {
  const c = comprobador('otra persona no se lo queda');
  await (await solicita(bea, '302')).pg.close();
  const pg = await abrir(panel, SECCION, `tr:has-text("bea-${sufijo}") a`);
  await pg.click(`tr:has-text("bea-${sufijo}") a`);
  await pg.waitForSelector('.area-admin-filas');
  c.que((await textoDe(pg, '.area-admin-filas')).includes(`Ya está vinculada a Ana ${APELLIDOS}`), 'el revisor no ve de quién es');
  c.que(await pg.isDisabled('.area-admin-filas input[name="vinculo-fila"]'), 'se puede elegir la fila de otra persona');
  await boton(pg, 'Rechazar').first().click();
  await pg.fill('#vinculo-texto', MOTIVO);
  await pg.locator('.area-dialogo button[type="submit"]').click();
  await pg.waitForSelector('.area-admin-decidir .success-message');
  await pg.close();
  const suya = await abrir(bea, PASAPORTE, '#solicitudes');
  const dice = await textoDe(suya, 'main');
  c.que(dice.includes(MOTIVO) && !dice.includes('Ana'), 'no lee el motivo, o se le dice de quién es');
  c.que((await suya.locator('.area-tabla, .area-diploma').count()) === 0, 'tiene historial o diploma');
  c.que((await estadoDe(bea, diploma)) === 404, 'puede bajar el diploma ajeno');
  await suya.close();
  c.fin('la fila no se puede elegir, se le explica sin decir de quién es, y el diploma ajeno no existe para ella');
}

/**
 * La organización vuelve a importar el fichero, corregido. Toda vinculación queda en revisión, aunque su fila
 * sea idéntica (019, US6): se conserva y se ve, pero no cuenta hasta confirmar la fila nueva.
 */
async function vuelveAImportar(panel, ana, ficha, diploma) {
  const c = comprobador('se vuelve a importar la clasificación');
  const pg = await abrir(panel, `/admin/clasificaciones/${CLASE}`, 'form .info-bar');
  c.que((await textoDe(pg, 'form .info-bar')).includes('1 resultado vinculado'), 'no avisa de que hay un resultado vinculado');
  await pg.setInputFiles('input[type="file"]', { name: 'corregida.csv', mimeType: 'text/csv', buffer: Buffer.from(CSV_OTRA_VEZ) });
  await boton(pg, 'Usar estos resultados').click();
  await pg.waitForSelector('.csv-current');
  await Promise.all([pg.waitForResponse('**/vinculos-resultado'), boton(pg, 'Guardar cambios').click()]);
  await pg.waitForSelector(`a[href="${SECCION}?situacion=en_revision"]`);
  const suya = await abrir(ana, PASAPORTE, '.area-pausa');
  const pausa = await textoDe(suya, '.area-pausa');
  c.que(pausa.includes(PRUEBA) && pausa.includes('la organización tiene que confirmar tu resultado'), `no se le explica: ${pausa}`);
  c.que((await estadoDe(ana, diploma)) === 409, 'en revisión, el diploma se sigue descargando');
  await suya.close();

  await ir(pg, ficha, '#vinculo-evidencia');
  await pg.check('.area-admin-resultado > .area-admin-filas input[name="vinculo-fila"]');
  await pg.check('#vinculo-evidencia');
  await boton(pg, 'Confirmar el resultado').click();
  await pg.waitForSelector('.area-admin-decidir .success-message');
  await pg.close();
  c.fin('avisa antes de sustituir; no se pierde: queda en revisión, se le explica, y vuelve al confirmar la fila nueva');
}

await recorrer('Recorrido 2 · El Pasaporte Peñasagra', { modulos: ['pasaporte'] }, async () => {
  sembrarPrueba(SLUG, PRUEBA, [ANTIGUA, NUEVA]);
  await importar(NUEVA, CSV);
  const cuentas = [await crearCuenta('Ana'), await crearCuenta('Bea')];
  const [ana, bea, panel] = await Promise.all([entrar(cuentas[0], 360), entrar(cuentas[1]), entrarEnPanel()]);
  await pide(ana);
  const ficha = await aprueba(panel);
  const diploma = await historial(ana, 'al aprobarla');
  await vuelveAImportar(panel, ana, ficha, diploma);
  await historial(ana, 'tras volver a importar');
  await otraPersona(panel, bea, diploma);
  await estados(ana, [
    { ruta: PASAPORTE, lista: '.area-tabla', vacio: 'Aún no tienes participaciones' },
    { ruta: `${PASAPORTE}/vincular`, lista: '#vincular-anio', vacio: 'Todavía no hay clasificaciones publicadas' },
  ]);
  await estados(panel, [
    { ruta: `${SECCION}?situacion=aprobada`, lista: `tr:has-text("ana-${sufijo}")`, vacio: 'No hay' },
    { ruta: ficha, lista: '#vinculo-resultado', inexistente: [`${SECCION}/999999999`, 'Esta vinculación no existe.'] },
  ]);
  await caduca(ana, cuentas[0], PASAPORTE, '.area-tabla');
});
