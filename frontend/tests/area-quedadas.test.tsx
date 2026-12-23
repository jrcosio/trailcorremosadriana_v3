/**
 * Feature 020 · Quedadas: la agenda, la ficha, la plaza, el formulario y los inscritos del corredor
 * (US2 a US9), y sus secciones del panel (US1 y US10). Vitest corre sin jsdom: se prueban las
 * funciones puras y el marcado estático (BASE_COMUN §11); el uso real, en
 * `scripts/verificar-area-quedadas.mjs`. Las personas y los lugares de aquí son de prueba.
 */
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup as pintar } from 'react-dom/server';
import { clavePantalla, conQuedada } from '@/area/Area';
import BotonTrack from '@/area/componentes/BotonTrack';
import FormularioQuedada from '@/area/componentes/FormularioQuedada';
import { FalloParcial, ListaNombres, TablaParticipantes, textoConfirmadas } from '@/area/componentes/InscritosQuedada';
import { destinoSeguro } from '@/area/lib/destino';
import {
  AUDIENCIAS,
  avisoConInscritos,
  campoDeQuedada,
  CAMPOS_QUEDADA,
  conSiguientes,
  cuerpoQuedada,
  datosDe,
  errorMotivo,
  explicaMotivo,
  fechaCorta,
  fechaLarga,
  horaDeFormulario,
  leerDistancia,
  leerEntero,
  quedadaVacia,
  textoPlazas,
  textoSinNombre,
  textoTamano,
  TEXTOS_QUEDADAS as T,
  validarQuedada,
  type Agenda,
  type DatosQuedada,
  type Quedada,
  type QuedadaAgenda,
} from '@/area/lib/quedadas';
import { CuerpoEditor, QuedadaGuardada, type DatosEditor } from '@/area/pantallas/EditorQuedada';
import { CancelarQuedada, CuerpoFicha, TuPlaza } from '@/area/pantallas/FichaQuedada';
import { CuerpoAgenda } from '@/area/pantallas/Quedadas';
import AreaAdmin from '@/components/admin/area/AreaAdmin';
import { DatosQuedadaPanel, EstadoQuedada, TablaPlazas, trasLiberar } from '@/components/admin/area/FichaQuedada';
import type { CuentaPanel } from '@/components/admin/area/lib/api';
import { filtrosOrganizadoresDeUrl, filtrosQuedadasDeUrl, noDesignable, textoOrganizador, urlDeOrganizadores, urlDeQuedadas, type Designacion, type QuedadaPanel } from '@/components/admin/area/lib/quedadas';
import { CuentasEncontradas, SinOrganizadores, TablaOrganizadores } from '@/components/admin/area/Organizadores';
import { SinQuedadas, TablaQuedadas } from '@/components/admin/area/Quedadas';
import { BloqueQuedadas, enlaceCuotas } from '@/components/admin/area/Resumen';

const nada = () => {};
const texto = (html: string) => html.replace(/<[^>]+>/g, ' ').replace(/&nbsp;| /g, ' ').replace(/\s+/g, ' ');
const nunca = () => new Promise<never>(nada);

const FILA: QuedadaAgenda = { id: 7, titulo: 'Subida de prueba', inicio: '2027-07-10T07:00:00.000Z', punto_encuentro: 'Plaza de prueba', distancia_km: 12.5, desnivel_m: 850, dificultad: 'media', inscritos: 7, aforo: 12, situacion: 'abierta', apuntado: false, organizo: false };
const FICHA: Quedada = {
  ...FILA,
  descripcion: 'Salida de prueba',
  limite_inscripcion: '2027-07-09T18:00:00.000Z',
  responsable: 'Persona de Prueba',
  recorrido: 'Por la senda de prueba',
  ritmo: 'Tranquilo',
  recomendaciones: 'Lleva agua',
  audiencia: 'socios',
  motivo_cancelacion: null,
  motivo_no: null,
  puede_apuntarse: true,
  puede_cancelar: false,
  ve_inscritos: true,
  gpx: { id: 31, nombre: 'prueba.gpx', tamano: 120_400 },
  ruta: null,
  editable: true,
  version: null,
};
const APUNTADO: Partial<Quedada> = { apuntado: true, puede_apuntarse: false, puede_cancelar: true, inscritos: 8 };
const agenda = (elementos: QuedadaAgenda[], resto: Partial<Agenda> = {}): Agenda => ({ elementos, total: elementos.length, limite: 25, desplazamiento: 0, socio: true, organizador: false, ...resto });
const verAgenda = (datos: Agenda, pasadas = false) => pintar(<CuerpoAgenda resultado={{ tipo: 'ok', datos }} pasadas={pasadas} />);
const verFicha = (cambios: Partial<Quedada> = {}) => pintar(<CuerpoFicha id="7" resultado={{ tipo: 'ok', datos: { ...FICHA, ...cambios } }} />);
const verPlaza = (cambios: Partial<Quedada> = {}) => pintar(<TuPlaza quedada={{ ...FICHA, ...cambios }} />);

const ESCRITO: DatosQuedada = { ...datosDe(FICHA), gpx: null };
const verFormulario = (props: Partial<Parameters<typeof FormularioQuedada>[0]> = {}) => pintar(<FormularioQuedada inicial={ESCRITO} nueva volver="/volver" onGuardar={nunca} onSubir={nunca} rutas={{ listar: nunca, ver: nunca, copiarTrack: nunca }} {...props} />);
const AHORA = new Date('2027-07-01T10:00:00Z');

describe('rutas con identificador (R17)', () => {
  it.each([
    ['/area-penasagra/entrenamientos/7', { id: '7', editar: false }],
    ['/area-penasagra/entrenamientos/7/', { id: '7', editar: false }],
    ['/area-penasagra/entrenamientos/1234567890/editar', { id: '1234567890', editar: true }],
  ])('%s abre su pantalla', (ruta, esperado) => expect(conQuedada(ruta)).toEqual(esperado));

  it.each(['/area-penasagra/entrenamientos', '/area-penasagra/entrenamientos/nueva', '/area-penasagra/entrenamientos/0', '/area-penasagra/entrenamientos/07', '/area-penasagra/entrenamientos/12345678901', '/area-penasagra/entrenamientos/7/otra', '/area-penasagra/entrenamientos/7/editar/mas', '/area-penasagra/pagos/7'])('%s no es una quedada', (ruta) => expect(conQuedada(ruta)).toBeNull());

  it('la agenda y el alta siguen siendo pantallas fijas', () => {
    expect(clavePantalla('/area-penasagra/entrenamientos')).toBe('entrenamientos');
    expect(clavePantalla('/area-penasagra/entrenamientos/nueva')).toBe('entrenamientos/nueva');
  });

  it('tras entrar se vuelve a la quedada', () => {
    for (const ruta of ['/area-penasagra/entrenamientos/7', '/area-penasagra/entrenamientos/7/editar']) expect(destinoSeguro(ruta)).toBe(ruta);
  });
});

describe('formatos', () => {
  it('la fecha y la hora son peninsulares, en verano y en invierno', () => {
    expect(fechaLarga('2027-07-10T07:00:00.000Z')).toBe('sábado, 10 de julio de 2027, a las 9:00');
    expect(fechaLarga('2027-01-16T08:30:00.000Z')).toBe('sábado, 16 de enero de 2027, a las 9:30');
    expect(fechaCorta('2027-07-10T07:00:00.000Z')).toMatch(/^sáb, 10 jul 2027 · 9:00$/);
  });

  it('la hora que se edita es la que se guarda', () => {
    expect(horaDeFormulario('2027-07-10T07:00:00.000Z')).toBe('2027-07-10T09:00');
    expect(horaDeFormulario('2027-01-16T23:00:00.000Z')).toBe('2027-01-17T00:00');
    expect(horaDeFormulario(null)).toBe('');
  });

  it('las plazas, con aforo y sin él', () => {
    expect(textoPlazas({ inscritos: 7, aforo: 12 })).toBe('7 de 12 plazas ocupadas');
    expect(textoPlazas({ inscritos: 1, aforo: 1 })).toBe('1 de 1 plaza ocupada');
    expect(textoPlazas({ inscritos: 1, aforo: null })).toBe('1 persona apuntada, sin límite de plazas');
    expect(textoPlazas({ inscritos: 0, aforo: null })).toBe('0 personas apuntadas, sin límite de plazas');
  });

  it('el tamaño del track', () => {
    expect(textoTamano(120_400)).toBe('120 kB');
    expect(textoTamano(12)).toBe('1 kB');
    expect(textoTamano(1_440_000)).toBe('1,4 MB');
  });
});

describe('US3 · agenda (FR-006, FR-010)', () => {
  it('cada quedada lleva a su ficha con lo que hace falta para decidir', () => {
    const html = verAgenda(agenda([FILA]));
    expect(html).toContain('href="/area-penasagra/entrenamientos/7"');
    const t = texto(html);
    for (const dato of ['sáb, 10 jul 2027 · 9:00', 'Subida de prueba', 'Plaza de prueba', '12,5 km', '850 m', 'Dificultad media', '7 de 12 plazas ocupadas', 'Abierta']) expect(t).toContain(dato);
    expect(t).not.toContain(T.teHasApuntado);
  });

  it('marca las propias y las canceladas, en palabras', () => {
    const t = texto(verAgenda(agenda([{ ...FILA, apuntado: true, organizo: true }, { ...FILA, id: 8, situacion: 'cancelada' }])));
    for (const marca of ['Tienes plaza', 'La organizas', 'Cancelada']) expect(t).toContain(marca);
  });

  it.each(['cancelada', 'realizada'] as const)('en una %s, la plaza se dice en pasado', (situacion) => {
    const t = texto(verAgenda(agenda([{ ...FILA, situacion, apuntado: true }])));
    expect(t).toContain('Tenías plaza');
    expect(t).not.toContain('Tienes plaza');
  });

  it('próximas y pasadas dicen cuál se ve', () => {
    expect(verAgenda(agenda([FILA]))).toContain('<a href="/area-penasagra/entrenamientos" aria-current="page">Próximas</a>');
    expect(verAgenda(agenda([FILA]), true)).toContain('<a href="/area-penasagra/entrenamientos?ver=pasadas" aria-current="page">Pasadas</a>');
  });

  it('solo un organizador puede organizar', () => {
    expect(verAgenda(agenda([]))).not.toContain('/entrenamientos/nueva');
    expect(verAgenda(agenda([], { organizador: true }))).toContain('href="/area-penasagra/entrenamientos/nueva"');
  });

  it('a quien no es socio se le explica y se le enlaza su membresía', () => {
    const html = verAgenda(agenda([], { socio: false }));
    expect(html).toContain(T.soloAbiertas);
    expect(html).toContain('href="/area-penasagra/membresia"');
    expect(verAgenda(agenda([]))).not.toContain(T.soloAbiertas);
  });

  it('vacía, dice qué lista es', () => {
    expect(verAgenda(agenda([]))).toContain(T.sinProximas);
    expect(verAgenda(agenda([]), true)).toContain(T.sinPasadas);
  });

  it('pagina solo si hay más', () => {
    expect(verAgenda(agenda([FILA]))).not.toContain(T.paginas);
    const html = verAgenda(agenda([FILA], { total: 60, desplazamiento: 25 }));
    expect(html).toContain(T.paginas);
    expect(html).not.toContain('disabled=""');
  });

  it('carga, error, sesión caducada y acceso denegado', () => {
    const ver = (resultado: Parameters<typeof CuerpoAgenda>[0]['resultado']) => pintar(<CuerpoAgenda resultado={resultado} pasadas={false} onReintentar={nada} />);
    expect(ver(null)).toContain('aria-busy="true"');
    expect(ver({ tipo: 'red', mensaje: 'Sin conexión.' })).toContain('Reintentar');
    expect(ver({ tipo: 'sin_sesion', mensaje: '' })).toContain('destino=%2Farea-penasagra%2Fentrenamientos');
    expect(ver({ tipo: 'denegado', mensaje: 'No puedes.' })).toContain('No puedes.');
  });
});

describe('US3 · ficha (FR-009)', () => {
  it('muestra cada dato', () => {
    const t = texto(verFicha());
    for (const dato of ['Salida de prueba', 'sábado, 10 de julio de 2027, a las 9:00', 'viernes, 9 de julio de 2027, a las 20:00', 'Plaza de prueba', 'Persona de Prueba', 'Por la senda de prueba', '12,5 km', '850 m', 'Media', 'Tranquilo', 'Lleva agua', '7 de 12 plazas ocupadas', 'Descargar GPX', 'prueba.gpx']) expect(t).toContain(dato);
  });

  it('un dato opcional vacío no se muestra', () => {
    const t = texto(verFicha({ descripcion: '', recomendaciones: '', limite_inscripcion: null, gpx: null, aforo: null }));
    for (const rotulo of [T.recomendaciones, T.limite, T.descargarGpx]) expect(t).not.toContain(rotulo);
    expect(t).toContain('7 personas apuntadas, sin límite de plazas');
  });

  it('quien solo la ve por su plaza no ve ni pide quién va (FR-008)', () => {
    expect(verFicha()).toContain(T.quienVa);
    expect(verFicha({ ...APUNTADO, ve_inscritos: false, gpx: null })).not.toContain(T.quienVa);
  });

  it('la que no existe y la que no se puede ver se explican igual', () => {
    const html = pintar(<CuerpoFicha id="7" resultado={{ tipo: 'no_disponible' }} />);
    expect(html).toContain(T.noExiste);
    expect(html).toContain('href="/area-penasagra/entrenamientos"');
  });

  it('carga, error y sesión caducada, con vuelta a la ficha', () => {
    expect(pintar(<CuerpoFicha id="7" resultado={null} />)).toContain('aria-busy="true"');
    expect(pintar(<CuerpoFicha id="7" resultado={{ tipo: 'red', mensaje: 'Sin conexión.' }} onReintentar={nada} />)).toContain('Reintentar');
    expect(pintar(<CuerpoFicha id="7" resultado={{ tipo: 'sin_sesion', mensaje: '' }} />)).toContain('destino=%2Farea-penasagra%2Fentrenamientos%2F7');
  });

  it('si la sesión caduca al pedir los nombres o el listado, se vuelve a entrar en vez de reintentar', () => {
    const html = pintar(<FalloParcial id={7} resultado={{ tipo: 'sin_sesion', mensaje: 'Sesión no válida.' }} onReintentar={nada} />);
    expect(html).toContain('/acceso?destino=%2Farea-penasagra%2Fentrenamientos%2F7');
    expect(html).not.toContain('Reintentar');
    expect(pintar(<FalloParcial id={7} resultado={{ tipo: 'red', mensaje: 'Sin conexión.' }} onReintentar={nada} />)).toContain('>Reintentar</button>');
  });
});

describe('US4 y US8 · tu plaza (FR-011, FR-017)', () => {
  it('ofrece solo lo que se puede hacer', () => {
    expect(verPlaza()).toContain('>Me apunto</button>');
    expect(verPlaza()).not.toContain('Cancelar mi plaza');
    const apuntado = verPlaza(APUNTADO);
    expect(apuntado).toContain('>Cancelar mi plaza</button>');
    expect(apuntado).toContain(T.plazaConfirmada);
    expect(apuntado).not.toContain('Me apunto');
  });

  it('cancelar la plaza pide confirmación', () => {
    const html = pintar(<TuPlaza quedada={{ ...FICHA, ...APUNTADO }} confirmando />);
    expect(html).toContain('role="dialog"');
    expect(html).toContain(T.confirmarCancelarPlaza);
    expect(html).toContain(T.conservarPlaza);
  });

  it.each([
    ['completa', 'completa', 'no quedan plazas'],
    ['cerrada', 'cerrada', 'El plazo para apuntarse terminó el viernes, 9 de julio de 2027, a las 20:00.'],
    ['realizada', 'realizada', 'ya se ha realizado'],
    ['cancelada', 'cancelada', 'se ha cancelado'],
    ['abierta', 'solo_socios', 'necesitas una membresía activa'],
  ] as const)('%s: %s se explica y no ofrece el alta', (situacion, motivo_no, explica) => {
    const html = verPlaza({ situacion, motivo_no, puede_apuntarse: false });
    expect(texto(html)).toContain(explica);
    expect(html).not.toContain('Me apunto');
    expect(html.includes('href="/area-penasagra/membresia"')).toBe(motivo_no === 'solo_socios');
  });

  it('sin límite propio, el plazo terminó a la hora de salida', () => {
    expect(explicaMotivo('cerrada', { limite_inscripcion: null, inicio: FILA.inicio })).toContain('10 de julio de 2027, a las 9:00');
  });

  it('pasada o cancelada: dice que tenía plaza y no ofrece nada', () => {
    const html = verPlaza({ ...APUNTADO, situacion: 'realizada', puede_cancelar: false });
    expect(html).toContain(T.estuviste);
    expect(html).not.toContain('<button');
  });

  it('un rechazo se lee junto a la situación', () => {
    const html = pintar(<TuPlaza quedada={{ ...FICHA, situacion: 'completa', motivo_no: 'completa', puede_apuntarse: false, inscritos: 12 }} fallo={{ mensaje: 'La quedada está completa: no quedan plazas.', recargar: true }} />);
    expect(html).toContain('role="alert"');
    expect(html).toContain('12 de 12 plazas ocupadas');
  });
});

describe('US5 · track (FR-042)', () => {
  it('se descarga con un botón, y su error se lee al lado', () => {
    const html = pintar(<BotonTrack track={{ id: 31, nombre: 'prueba.gpx', tamano: 120_400 }} error={T.trackNoDisponible} />);
    expect(html).not.toContain('href=');
    expect(html).toContain('prueba.gpx · 120 kB');
    expect(html).toContain(T.trackNoDisponible);
  });
});

describe('US6 · organizar la propia quedada (FR-030, FR-032)', () => {
  it('solo quien la organiza ve el listado y las acciones', () => {
    expect(verFicha()).not.toContain(T.tuQuedada);
    const html = verFicha({ organizo: true, version: 2 });
    for (const algo of [T.tuQuedada, T.listado, 'href="/area-penasagra/entrenamientos/7/editar"', T.cancelarQuedada]) expect(html).toContain(algo);
  });

  it('cancelada o pasada, conserva el listado y no las acciones', () => {
    const html = verFicha({ organizo: true, version: 3, editable: false, situacion: 'cancelada', motivo_no: 'cancelada', puede_apuntarse: false, motivo_cancelacion: 'Alerta por viento' });
    expect(html).toContain(T.listado);
    expect(html).toContain('Alerta por viento');
    expect(html).not.toContain('/editar"');
    expect(html).not.toContain(T.cancelarQuedada);
  });

  it('el listado dice el estado y cuándo se apuntó, con cada celda rotulada', () => {
    const html = pintar(
      <TablaParticipantes
        participantes={[
          { id: 1, nombre: 'Persona de Prueba', estado: 'confirmada', inscrita_en: '2027-07-01T10:00:00.000Z', cancelada_en: null },
          { id: 2, nombre: 'Otra de Prueba', estado: 'cancelada', inscrita_en: '2027-07-01T10:00:00.000Z', cancelada_en: '2027-07-02T10:00:00.000Z' },
        ]}
      />,
    );
    expect(html).toContain('role="rowheader"');
    expect(html.match(/data-rotulo="Estado"/g)).toHaveLength(2);
    expect(texto(html)).toContain('Cancelada el 02/07/2027, 12:00');
    expect(textoConfirmadas(1)).toBe('1 plaza confirmada');
    expect(textoConfirmadas(3)).toBe('3 plazas confirmadas');
  });

  it('si entre dos páginas cambian las plazas, el listado se pide otra vez: no puede faltar nadie', () => {
    const fila = (id: number) => ({ id, nombre: `Persona ${id}`, estado: 'confirmada' as const, inscrita_en: '2027-07-01T10:00:00.000Z', cancelada_en: null });
    const pagina = (ids: number[], confirmadas = 3, total = 3) => ({ elementos: ids.map(fila), confirmadas, total, limite: 2, desplazamiento: 0 });
    expect(conSiguientes(pagina([1, 2]), pagina([3]))?.elementos.map((p) => p.id)).toEqual([1, 2, 3]);
    // La 1 anula: la 3 sube a la primera página y aquí llega otra vez la 1.
    expect(conSiguientes(pagina([1, 2]), pagina([1], 2))).toBeNull();
    expect(conSiguientes(pagina([1, 2]), pagina([3, 4], 4, 4))).toBeNull();
    // Una anula y otra recupera la suya: las cuentas casan, pero llega una repetida.
    expect(conSiguientes(pagina([1, 2]), pagina([2]))).toBeNull();
  });

  it('con la versión anticuada, el diálogo ofrece recargar en lugar de cancelar', () => {
    const dialogo = (fallo: { mensaje: string; recargar?: boolean } | null) => pintar(<CancelarQuedada quedada={{ ...FICHA, organizo: true, version: 2 }} abierto onCerrar={nada} fallo={fallo} />);
    expect(dialogo(null)).toContain(`type="submit" class="button">${T.cancelarQuedada}`);
    const anticuada = dialogo({ mensaje: 'Otra persona ha modificado estos datos.', recargar: true });
    expect(anticuada).toContain('>Recargar</button>');
    expect(anticuada).not.toContain('type="submit"');
  });

  it('el motivo va de 3 a 500 caracteres', () => {
    expect(errorMotivo('  no ')).toBe(T.faltaMotivo);
    expect(errorMotivo('x'.repeat(501))).toBe(T.faltaMotivo);
    expect(errorMotivo('Alerta por viento')).toBeNull();
  });
});

describe('US7 · quién va (FR-029, FR-031)', () => {
  it('nombres y cuántas personas más, sin decir quiénes', () => {
    const html = pintar(<ListaNombres inscritos={{ inscritos: 4, nombres: ['Ana P.', 'Ana P.'], sin_nombre: 2, total: 2 }} />);
    expect(html.match(/<li>Ana P\.<\/li>/g)).toHaveLength(2);
    expect(html).toContain('y 2 personas más');
    expect(html).toContain(T.consentimiento);
  });

  it('nadie, o nadie que acepte figurar', () => {
    expect(pintar(<ListaNombres inscritos={{ inscritos: 0, nombres: [], sin_nombre: 0, total: 0 }} />)).toContain(T.nadieTodavia);
    const html = pintar(<ListaNombres inscritos={{ inscritos: 1, nombres: [], sin_nombre: 1, total: 0 }} />);
    expect(html).toContain('<p>1 persona</p>');
    expect(html).not.toContain('<ul');
    expect(textoSinNombre(1, true)).toBe('y 1 persona más');
  });

  it('con más nombres de los que caben, se piden los siguientes', () => {
    const muchos = { inscritos: 150, nombres: Array.from({ length: 100 }, (_, i) => `Persona ${i}`), sin_nombre: 20, total: 130 };
    expect(pintar(<ListaNombres inscritos={muchos} onMas={nada} />)).toContain(T.verMas);
  });
});

describe('US2 · formulario: lectura y validación (FR-021 a FR-023)', () => {
  it('una quedada nueva trae el responsable y la audiencia de socios', () => {
    const d = quedadaVacia('Persona de Prueba');
    expect(d.responsable).toBe('Persona de Prueba');
    expect(d.audiencia).toBe('socios');
    expect(quedadaVacia('x'.repeat(200)).responsable).toHaveLength(120);
  });

  it('pide todo lo obligatorio y nada de lo opcional', () => {
    expect(Object.keys(validarQuedada(quedadaVacia(), true, AHORA)).sort()).toEqual(['desnivel_m', 'dificultad', 'distancia_km', 'inicio', 'punto_encuentro', 'recorrido', 'responsable', 'ritmo', 'titulo']);
    expect(validarQuedada({ ...ESCRITO, descripcion: '', recomendaciones: '', limite_inscripcion: '', aforo: '' }, true, AHORA)).toEqual({});
  });

  it('las distancias y los desniveles, como se escriben aquí', () => {
    for (const [t, n] of [['12', 12], ['12,5', 12.5], [' 12.50 ', 12.5], ['0,01', 0.01], ['1,234', null], ['-3', null], ['doce', null], ['', null]] as const) expect(leerDistancia(t)).toBe(n);
    for (const [t, n] of [['1700', 1700], ['1.700', 1700], ['0', 0], ['20.000', 20_000], ['1,5', null], ['1.70', null], ['', null]] as const) expect(leerEntero(t)).toBe(n);
  });

  it.each([
    ['distancia_km', '0'],
    ['distancia_km', '300,01'],
    ['desnivel_m', '20.001'],
    ['aforo', '0'],
    ['aforo', '501'],
    ['aforo', '2,5'],
    ['titulo', 'ab'],
    ['titulo', 'x'.repeat(121)],
    ['recorrido', 'x'.repeat(1001)],
    ['descripcion', 'x'.repeat(2001)],
    ['recomendaciones', 'x'.repeat(1001)],
    ['inicio', '2027-07-01T12:00'],
    ['inicio', '0027-07-10T09:00'],
    ['inicio', '2101-01-01T00:00'],
    ['limite_inscripcion', '0027-07-09T20:00'],
    ['limite_inscripcion', '2027-07-10T09:01'],
  ] as const)('%s no admite «%s»', (campo, valor) => {
    expect(Object.keys(validarQuedada({ ...ESCRITO, limite_inscripcion: '', [campo]: valor }, true, AHORA))).toEqual([campo]);
  });

  it('un plazo vencido no vale al crear y sí al editar', () => {
    const d = { ...ESCRITO, limite_inscripcion: '2027-06-30T20:00' };
    expect(Object.keys(validarQuedada(d, true, AHORA))).toEqual(['limite_inscripcion']);
    expect(validarQuedada(d, false, AHORA)).toEqual({});
    // Con el año a medio escribir no es un plazo vencido, tampoco al editar.
    expect(Object.keys(validarQuedada({ ...d, limite_inscripcion: '0027-06-30T20:00' }, false, AHORA))).toEqual(['limite_inscripcion']);
  });

  it('el límite puede ser la misma hora de salida', () => {
    expect(validarQuedada({ ...ESCRITO, limite_inscripcion: ESCRITO.inicio }, true, AHORA)).toEqual({});
  });

  it('envía todos los campos, limpios y con su tipo', () => {
    expect(cuerpoQuedada({ ...ESCRITO, titulo: '  Subida de prueba ', aforo: '', limite_inscripcion: '', desnivel_m: '1.700', gpx: FICHA.gpx })).toEqual({
      titulo: 'Subida de prueba',
      descripcion: 'Salida de prueba',
      inicio: '2027-07-10T09:00',
      limite_inscripcion: null,
      punto_encuentro: 'Plaza de prueba',
      responsable: 'Persona de Prueba',
      recorrido: 'Por la senda de prueba',
      distancia_km: 12.5,
      desnivel_m: 1700,
      dificultad: 'media',
      ritmo: 'Tranquilo',
      recomendaciones: 'Lleva agua',
      aforo: null,
      audiencia: 'socios',
      gpx_id: 31,
      ruta_id: null,
    });
  });

  it('un error del servidor va a su campo', () => {
    expect(campoDeQuedada('Revisa el campo «fecha y hora de salida»: tiene que ser posterior a este momento.')).toBe('inicio');
    expect(campoDeQuedada('Hay 5 personas apuntadas: tiene que haber al menos 5 plazas.')).toBe('aforo');
    expect(campoDeQuedada('Hay 1 persona apuntada: tiene que haber al menos 1 plaza.')).toBe('aforo');
    expect(campoDeQuedada('Revisa el campo «track GPX»: vuelve a elegir el archivo.')).toBe('gpx');
    expect(campoDeQuedada('Otra persona ha modificado estos datos. Recarga la página antes de guardar.')).toBeNull();
  });
});

describe('US2 · formulario: lo que se ve (FR-021, FR-023, FR-045)', () => {
  it('cada campo tiene su etiqueta', () => {
    const html = verFormulario();
    for (const campo of CAMPOS_QUEDADA) if (campo !== 'audiencia') expect(html).toMatch(new RegExp(`(for|id)="quedada-${campo}"`));
    expect(html.match(/<fieldset/g)).toHaveLength(4);
    expect(html).toContain('type="datetime-local"');
    expect(html).toContain('inputMode="decimal"');
  });

  it('avisa de quién verá al responsable, de qué cambia la audiencia y del track', () => {
    const t = texto(verFormulario());
    for (const aviso of [T.responsableAyuda, AUDIENCIAS.socios.explica, AUDIENCIAS.cuentas.explica, T.trackAyuda]) expect(t).toContain(aviso);
    expect(verFormulario()).toMatch(/id="quedada-audiencia-socios"[^>]*checked=""/);
  });

  it('los errores van con su campo y lo escrito sigue ahí', () => {
    const html = verFormulario({ errores: { titulo: 'Escribe el título.', gpx: T.trackGrande }, fallo: { mensaje: 'Sin conexión.' } });
    expect(html).toMatch(/id="quedada-titulo" aria-invalid="true" aria-describedby="quedada-titulo-error"/);
    expect(html).toContain('aria-describedby="quedada-gpx-ayuda quedada-gpx-error"');
    expect(html).toContain('Sin conexión.');
    expect(html).toContain('value="Subida de prueba"');
  });

  it('con la sesión caducada se entra en otra pestaña y lo escrito sigue ahí', () => {
    const fallo = { mensaje: T.sesionCaducadaRellenando, entrar: true };
    const html = verFormulario({ acceso: '/area-penasagra/acceso?destino=x', fallo });
    expect(html).toMatch(/href="\/area-penasagra\/acceso\?destino=x" target="_blank" rel="noopener"/);
    expect(html).toContain('value="Subida de prueba"');
    // El panel tiene su propio aviso: nunca enlaza al acceso del corredor.
    expect(verFormulario({ fallo })).not.toContain('/acceso');
  });

  it('con un track elegido, lo dice y deja cambiarlo o quitarlo', () => {
    const html = verFormulario({ inicial: { ...ESCRITO, gpx: FICHA.gpx } });
    for (const algo of ['prueba.gpx', T.cambiarTrack, T.quitarTrack]) expect(html).toContain(algo);
    expect(verFormulario()).toContain(T.elegirTrack);
  });
});

describe('US9 · editar (FR-024, FR-026, FR-027)', () => {
  const editor = (datos: Partial<DatosEditor>) => pintar(<CuerpoEditor id="7" resultado={{ tipo: 'ok', datos: { inicial: datosDe(FICHA), quedada: { ...FICHA, organizo: true, version: 2 }, organizador: true, ...datos } }} />);

  it('trae lo guardado y avisa de que editar no avisa', () => {
    const html = editor({});
    expect(html).toContain('value="2027-07-10T09:00"');
    expect(html).toContain('value="12,5"');
    expect(html).toContain(avisoConInscritos(7));
    expect(html).toContain('>Guardar los cambios</button>');
    expect(html).toContain('href="/area-penasagra/entrenamientos/7"');
  });

  it('sin inscritos no hay nada que avisar', () => {
    expect(avisoConInscritos(0)).toBe('');
    expect(avisoConInscritos(1)).toContain('Hay 1 persona con plaza. La conserva y no');
    expect(editor({ quedada: { ...FICHA, organizo: true, version: 2, inscritos: 0 } })).not.toContain('info-bar');
  });

  it('un conflicto ofrece recargar', () => {
    expect(verFormulario({ nueva: false, onRecargar: nada, fallo: { mensaje: 'Otra persona ha modificado estos datos.', recargar: true } })).toContain('>Recargar</button>');
  });

  it('pasada o cancelada, no se edita', () => {
    const html = editor({ quedada: { ...FICHA, organizo: true, editable: false } });
    expect(html).toContain(T.noEditable);
    expect(html).not.toContain('<form');
  });

  it('sin designación se explica quién las organiza', () => {
    for (const quedada of [null, FICHA]) {
      const html = editor({ quedada, organizador: false });
      expect(html).toContain(T.noOrganizas);
      expect(html).not.toContain('<form');
    }
  });

  it('guardada, lleva a la ficha', () => {
    expect(pintar(<QuedadaGuardada quedada={FICHA} nueva />)).toContain(T.publicada);
    const html = pintar(<QuedadaGuardada quedada={FICHA} nueva={false} />);
    expect(html).toContain(T.guardada);
    expect(html).toContain('href="/area-penasagra/entrenamientos/7"');
  });
});

const DESIGNACION: Designacion = { id: 4, cuenta: { id: 9, nombre: 'Persona de Prueba', correo: 'prueba@example.test', estado: 'activa' }, concedida_en: '2027-01-10T09:00:00.000Z', concedida_por: 'admin', revocada_en: null, revocada_por: null, motivo: null, proximas: 2 };
const CUENTA: CuentaPanel = { id: 9, nombre: 'Persona', apellidos: 'de Prueba', correo: 'prueba@example.test', estado: 'activa', verificada: true, creado_en: '2027-01-01T09:00:00.000Z', ultimo_acceso_en: null, invitacion_pendiente: false };

describe('US1 · panel: organizadores (FR-001 a FR-005)', () => {
  it('solo se ofrece designar a quien se puede', () => {
    expect(noDesignable(CUENTA)).toBeNull();
    const html = pintar(<CuentasEncontradas total={3} cuentas={[CUENTA, { ...CUENTA, id: 10, estado: 'suspendida' }, { ...CUENTA, id: 11, verificada: false }]} />);
    expect(html.match(/<button/g)).toHaveLength(1);
    expect(html).toContain('aria-label="Designar a Persona de Prueba"');
    expect(html).toContain('Está suspendida');
    expect(html).toContain('No ha confirmado su correo');
  });

  it('sin coincidencias, o con más de las que se ven', () => {
    expect(pintar(<CuentasEncontradas total={0} cuentas={[]} />)).toContain('No hay ninguna cuenta que coincida.');
    expect(pintar(<CuentasEncontradas total={30} cuentas={[CUENTA]} />)).toContain('Se ven 1 de 30.');
  });

  it('vigentes, con sus próximas; revocadas, con su motivo', () => {
    const vigentes = pintar(<TablaOrganizadores filas={[DESIGNACION]} revocadas={false} />);
    expect(vigentes).toContain('2 próximas');
    expect(vigentes).toContain('aria-label="Revocar a Persona de Prueba"');
    const revocadas = pintar(<TablaOrganizadores filas={[{ ...DESIGNACION, revocada_en: '2027-02-10T09:00:00.000Z', revocada_por: 'admin', motivo: 'Fin de temporada' }]} revocadas />);
    expect(revocadas).toContain('Fin de temporada');
    expect(revocadas).not.toContain('<button');
    expect(pintar(<SinOrganizadores revocadas={false} />)).toContain('Todavía no hay organizadores.');
  });

  it('el filtro vive en la dirección', () => {
    expect(urlDeOrganizadores({ estado: 'revocadas', desplazamiento: 0 })).toBe('/admin/area-penasagra/organizadores?estado=revocadas');
    expect(filtrosOrganizadoresDeUrl('estado=otra&desplazamiento=-2')).toEqual({ estado: 'vigentes', desplazamiento: 0 });
  });
});

const PANEL: QuedadaPanel = { ...FICHA, organizador: { cuenta_id: 9, nombre: 'Persona de Prueba', vigente: true }, cancelada_en: null, editable: true, version: 1, creado_en: '2027-06-01T09:00:00.000Z', actualizado_en: '2027-06-01T09:00:00.000Z' };

describe('US10 · panel: quedadas (FR-035 a FR-039)', () => {
  it('el listado dice quién gestiona cada una', () => {
    const t = texto(pintar(<TablaQuedadas filas={[PANEL, { ...PANEL, id: 8, organizador: null, aforo: null }, { ...PANEL, id: 9, organizador: { cuenta_id: 9, nombre: 'Persona de Prueba', vigente: false } }]} />));
    for (const algo of ['7 de 12', '7, sin límite', 'La administración', 'ya no puede organizar']) expect(t).toContain(algo);
    expect(textoOrganizador(null)).toBe('La administración');
  });

  it('los filtros van y vuelven por la dirección', () => {
    expect(filtrosQuedadasDeUrl('situacion=proximas')).toEqual({ q: '', situacion: '', desplazamiento: 0 });
    expect(urlDeQuedadas({ q: ' prueba ', situacion: 'sin_organizador', desplazamiento: 25 })).toBe('/admin/area-penasagra/quedadas?q=prueba&situacion=sin_organizador&desplazamiento=25');
    expect(filtrosQuedadasDeUrl('situacion=inventada').situacion).toBe('');
    expect(pintar(<SinQuedadas f={{ q: '', situacion: '', desplazamiento: 0 }} />)).toContain('No hay ninguna quedada próxima.');
  });

  it('la ficha ofrece cancelar y liberar solo mientras se puede', () => {
    expect(pintar(<EstadoQuedada q={PANEL} />)).toContain(T.cancelarQuedada);
    expect(pintar(<EstadoQuedada q={{ ...PANEL, editable: false, cancelada_en: '2027-06-02T09:00:00.000Z', motivo_cancelacion: 'Alerta por viento' }} />)).not.toContain(T.cancelarQuedada);
    const plazas = [
      { id: 1, nombre: 'Persona de Prueba', estado: 'confirmada' as const, inscrita_en: '2027-06-01T09:00:00.000Z', cancelada_en: null },
      { id: 2, nombre: 'Otra de Prueba', estado: 'cancelada' as const, inscrita_en: '2027-06-01T09:00:00.000Z', cancelada_en: '2027-06-02T09:00:00.000Z' },
    ];
    expect(pintar(<TablaPlazas filas={plazas} editable />).match(/Liberar la plaza de/g)).toHaveLength(1);
    expect(pintar(<TablaPlazas filas={plazas} editable={false} />)).not.toContain('<button');
  });

  it('liberar una plaza cambia el recuento y no vuelve a montar el formulario', () => {
    const otra = { ...PANEL, inscritos: 6, situacion: 'abierta' as const, version: 2, ritmo: 'Cambiado por otra persona' };
    expect(trasLiberar({ ...PANEL, situacion: 'completa' }, otra)).toEqual({ ...PANEL, inscritos: 6, situacion: 'abierta' });
  });

  it('lo que ya no se edita se consulta entero', () => {
    const t = texto(pintar(<DatosQuedadaPanel q={PANEL} />));
    for (const dato of ['Plaza de prueba', 'Por la senda de prueba', '12,5 km', 'Solo socios']) expect(t).toContain(dato);
  });

  it('el resumen enlaza a los listados que dan el mismo número', () => {
    const quedadas = { proximas: { total: 5, filtro: { situacion: 'proximas' }, listado: 'quedadas' as const }, sin_organizador: { total: 2, filtro: { situacion: 'sin_organizador' }, listado: 'quedadas' as const } };
    expect(enlaceCuotas(quedadas.sin_organizador)).toBe('/admin/area-penasagra/quedadas?situacion=sin_organizador');
    expect(pintar(<BloqueQuedadas q={quedadas} />)).toContain('href="/admin/area-penasagra/quedadas?situacion=proximas"');
  });

  it('en la vista de diseño no se consulta nada (constitución III)', () => {
    for (const ruta of ['quedadas', 'quedadas/nueva', 'quedadas/7', 'organizadores']) {
      const html = pintar(<AreaAdmin path={`/admin/area-penasagra/${ruta}`} previewOnly areaActiva onSinSesion={nada} />);
      expect(html).toContain('Vista de diseño');
      expect(html).not.toContain('Cargando');
    }
  });

  it('las direcciones que sobran no existen', () => {
    for (const ruta of ['organizadores/4', 'quedadas/7/otra']) expect(pintar(<AreaAdmin path={`/admin/area-penasagra/${ruta}`} previewOnly={false} areaActiva onSinSesion={nada} />)).toContain('Esta sección no existe.');
    expect(pintar(<AreaAdmin path="/admin/area-penasagra/quedadas/nueva" previewOnly={false} areaActiva onSinSesion={nada} />)).toContain('Publicar la quedada');
  });
});
