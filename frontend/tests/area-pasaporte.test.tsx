/**
 * Feature 019 · Pasaporte: el historial y las solicitudes del corredor (US1, US4, US5 y US8), la
 * revisión en el panel (US2, US3 y US7), los avisos de Clasificaciones (US6) y el enlace público
 * (US9). Vitest corre sin jsdom: se prueban las funciones puras y el marcado estático (BASE_COMUN
 * §11); el uso real, en `scripts/verificar-area-pasaporte.mjs`. Las personas de aquí son de prueba.
 */
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import Destinos from '@/area/componentes/Destinos';
import { ConModulos } from '@/area/componentes/Modulo';
import SolicitudesVinculo, { falloDeRespuesta, FormularioRespuesta } from '@/area/componentes/SolicitudesVinculo';
import {
  ESTADOS_SOLICITUD,
  nombreArchivo,
  siguientePaso,
  SOLICITUD_VACIA,
  textoDiferencia,
  textoFaltan,
  textoKm,
  textoRitmo,
  TEXTOS_PASAPORTE,
  validarSolicitud,
  type Historial,
  type OpcionEdicion,
  type Participacion,
  type Pasaporte,
  type Solicitud,
} from '@/area/lib/pasaporte';
import { TODO_ABIERTO } from '@/area/lib/modulos';
import { DESTINOS, destinosCon } from '@/area/lib/textos';
import { AvisoPasaporte, InicioSinSesion } from '@/area/pantallas/Inicio';
import { BotonDiploma, CuerpoPasaporte, Marcas, NoCuentan, PasaporteAbierto, Resumen as ResumenCorredor, TablaParticipaciones } from '@/area/pantallas/Pasaporte';
import { CuerpoVincular, FormularioVincular, SolicitudEnviada } from '@/area/pantallas/VincularParticipacion';
import { TextoPasaporte } from '@/components/EnlacePasaporte';
import AreaAdmin from '@/components/admin/area/AreaAdmin';
import { formularioDeAjustes, VistaAjustes } from '@/components/admin/area/Ajustes';
import { ACCESOS_PASAPORTE } from '@/components/admin/area/BloqueModulos';
import { AvisoGuardar } from '@/components/admin/area/comun';
import { TablaAuditoria } from '@/components/admin/area/FichaCuenta';
import { avisoDecision, Decidir, DialogoTexto, OtrasSolicitudes, ResultadoOficial, Solicitante, TablaContraste } from '@/components/admin/area/FichaVinculacion';
import { enlaceCuotas, Pasaporte as BloquePasaporte } from '@/components/admin/area/Resumen';
import type { AjustesPanel, RegistroAuditoria } from '@/components/admin/area/lib/api';
import {
  contrastar,
  DECISIONES,
  errorTexto,
  FILTRO_SITUACION,
  filtrosVinculosDeUrl,
  LO_LEERA,
  motivoSinClasificacion,
  NO_BASTA,
  resumenContraste,
  resumenFila,
  SOLO_ADMINISTRACION,
  urlDeVinculos,
  type FilaOficial,
  type VinculoFicha,
  type VinculoFila,
} from '@/components/admin/area/lib/vinculaciones';
import { SinVinculaciones, TablaVinculaciones } from '@/components/admin/area/Vinculaciones';
import { AvisoAlBorrar, AvisoAlSustituir, AvisoEnRevision } from '@/components/admin/VinculosClasificacion';
import { TODO_ABIERTO_PANEL } from './ajustes';

const nada = () => {};
const pintar = renderToStaticMarkup;
const texto = (html: string) => html.replace(/<[^>]+>/g, ' ').replace(/&nbsp;/g, ' ').replace(/\s+/g, ' ');

const PARTICIPACION: Participacion = { id: 3, anio: 2026, prueba: 'Trail de prueba', km: 27, desnivel: 1700, dorsal: '101', tiempo: '03:00:00', puesto: 12, categoria: 'Veterana', puesto_categoria: 3, ritmo: 400, estado: 'Finalizado', terminada: true, diploma: true };
const SIN_DATOS: Participacion = { ...PARTICIPACION, id: 4, anio: 2025, km: null, desnivel: null, tiempo: '', puesto: null, categoria: '', puesto_categoria: null, ritmo: null, estado: '', terminada: false, diploma: false };
const HISTORIAL: Historial = {
  resumen: { ediciones: 1, pruebas: 1, km: 27, sin_km: 0, desnivel: 1700, sin_desnivel: 0 },
  participaciones: [PARTICIPACION],
  en_pausa: [],
  marcas: [],
};
const VACIO: Historial = { resumen: { ediciones: 0, pruebas: 0, km: null, sin_km: 0, desnivel: null, sin_desnivel: 0 }, participaciones: [], en_pausa: [], marcas: [] };
const SOLICITUD: Solicitud = { id: 7, anio: 2026, prueba: 'Trail de prueba', dorsal: '101', comentario: 'Corrí con el club', estado: 'pendiente', en_revision: false, motivo: null, aclaraciones: [], creado_en: '2026-12-20T10:00:00Z', resuelta_en: null, version: 1 };
const EDICIONES: OpcionEdicion[] = [
  {
    anio: '2026',
    pruebas: [
      { clasificacion: 'trail-2026', prueba: 'Trail de prueba', km: 27.5, ya_pedida: false },
      { clasificacion: 'speed-2026', prueba: 'Speed de prueba', km: null, ya_pedida: true },
    ],
  },
];
const conAcceso = (extra: Partial<Pasaporte> = {}) => ({ acceso: 'cuentas', puede_solicitar: true, disponible: true, ...HISTORIAL, ...extra }) as Pasaporte;
const pantalla = (pasaporte: Pasaporte, solicitudes: Solicitud[] = []) => pintar(<CuerpoPasaporte resultado={{ tipo: 'ok', datos: { pasaporte, solicitudes } }} />);

describe('Pasaporte: quién entra (FR-001, FR-002)', () => {
  it('cerrado: «Disponible próximamente», sin formulario ni solicitudes', () => {
    const html = pantalla({ acceso: 'cerrado', puede_solicitar: false, disponible: false });
    expect(html).toContain('Disponible próximamente');
    expect(html).not.toContain('/vincular');
  });

  it('solo socios: lo dice y lleva a Mi membresía', () => {
    const html = pantalla({ acceso: 'socios', puede_solicitar: false, disponible: false });
    expect(html).toContain(TEXTOS_PASAPORTE.soloSocios);
    expect(html).toContain('href="/area-penasagra/membresia"');
  });

  it('un antiguo socio consulta y descarga, pero no pide más', () => {
    const html = pantalla(conAcceso({ acceso: 'socios', puede_solicitar: false }));
    expect(html).toContain(TEXTOS_PASAPORTE.descargarDiploma);
    expect(html).toContain(TEXTOS_PASAPORTE.solicitarSocios);
    expect(html).not.toContain('href="/area-penasagra/pasaporte/vincular"');
  });

  it('carga, error, sesión caducada y sin permiso (FR-049)', () => {
    expect(pintar(<CuerpoPasaporte resultado={null} />)).toContain(TEXTOS_PASAPORTE.cargando);
    const error = pintar(<CuerpoPasaporte resultado={{ tipo: 'red', mensaje: 'Sin conexión.' }} onReintentar={nada} />);
    expect(error).toContain('Sin conexión.');
    expect(error).toContain('Reintentar');
    expect(pintar(<CuerpoPasaporte resultado={{ tipo: 'sin_sesion', mensaje: '' }} />)).toContain('destino=%2Farea-penasagra%2Fpasaporte');
    expect(pintar(<CuerpoPasaporte resultado={{ tipo: 'denegado', mensaje: 'Confirma tu correo.' }} />)).toContain('Confirma tu correo.');
  });
});

describe('Vincular una participación (US1)', () => {
  it('edición, prueba, dorsal e información, sin documentos', () => {
    const html = pintar(<FormularioVincular ediciones={EDICIONES} inicial={{ ...SOLICITUD_VACIA, anio: '2026' }} />);
    expect(html).toContain('Trail de prueba (27,5 km)');
    expect(html).toMatch(/<option value="speed-2026" disabled="">Speed de prueba · ya la tienes o la has pedido<\/option>/);
    expect(texto(html)).toContain('No incluyas documentos de identidad ni datos de otras personas.');
    expect(html).not.toContain('type="file"');
    // Hasta elegir la edición no hay pruebas que elegir.
    expect(pintar(<FormularioVincular ediciones={EDICIONES} />)).toMatch(/<select id="vincular-clasificacion"[^>]*disabled=""/);
  });

  it('dice qué falta en cada campo', () => {
    expect(validarSolicitud(SOLICITUD_VACIA)).toEqual({ anio: 'Elige la edición en la que corriste.', clasificacion: 'Elige la prueba que corriste.', dorsal: 'Escribe tu dorsal.' });
    const bien = { anio: '2026', clasificacion: 'trail-2026', dorsal: ' 101 ', comentario: '' };
    expect(validarSolicitud(bien)).toEqual({});
    expect(Object.keys(validarSolicitud({ ...bien, dorsal: '1'.repeat(31), comentario: 'x'.repeat(1001) }))).toEqual(['dorsal', 'comentario']);
    const html = pintar(<FormularioVincular ediciones={EDICIONES} inicial={bien} errores={{ dorsal: 'No está.' }} general="No se ha enviado." />);
    expect(html).toContain('aria-describedby="vincular-dorsal-ayuda vincular-dorsal-error"');
    expect(html).toContain('value=" 101 "');
    expect(html).toContain('No se ha enviado.');
  });

  it('enviada: qué pasa ahora y que no llega ningún correo (FR-013)', () => {
    const html = texto(pintar(<SolicitudEnviada solicitud={SOLICITUD} />));
    expect(html).toContain('Trail de prueba · 2026 · Dorsal 101');
    expect(html).toContain('no te enviaremos ningún correo');
  });

  it('sin clasificaciones, o sin poder pedir, lo explica', () => {
    const ver = (p: Pasaporte, ediciones: OpcionEdicion[]) => pintar(<CuerpoVincular resultado={{ tipo: 'ok', datos: { pasaporte: p, ediciones } }} />);
    expect(ver(conAcceso(), [])).toContain(TEXTOS_PASAPORTE.sinPruebas);
    expect(ver(conAcceso(), EDICIONES)).toContain('<form');
    for (const p of [conAcceso({ puede_solicitar: false }), { acceso: 'cerrado', puede_solicitar: false, disponible: false } as Pasaporte]) expect(ver(p, EDICIONES)).not.toContain('<form');
  });
});

describe('Solicitudes del corredor (US1 y US8, FR-010 a FR-012)', () => {
  const lista = (s: Partial<Solicitud>, puede = true) => pintar(<SolicitudesVinculo solicitudes={[{ ...SOLICITUD, ...s }]} puedeSolicitar={puede} />);

  it('cuatro estados, cada uno con su siguiente paso', () => {
    expect(Object.values(ESTADOS_SOLICITUD)).toEqual(['Pendiente', 'Requiere información', 'Aprobada', 'Rechazada']);
    for (const estado of ['pendiente', 'requiere_informacion', 'aprobada', 'rechazada'] as const) {
      const html = texto(lista({ estado }));
      expect(html).toContain(ESTADOS_SOLICITUD[estado]);
      expect(html).toContain(siguientePaso({ estado, en_revision: false }));
    }
    expect(siguientePaso({ estado: 'aprobada', en_revision: true })).toContain('La clasificación ha cambiado');
  });

  it('la que pide una aclaración se contesta ahí mismo', () => {
    const pregunta = { pregunta: '¿Con qué club?', pedida_en: '2026-12-21T10:00:00Z', respuesta: null, respondida_en: null };
    const html = lista({ estado: 'requiere_informacion', aclaraciones: [pregunta] });
    expect(html).toContain('¿Con qué club?');
    expect(html).toContain('<textarea id="respuesta-7"');
    expect(lista({ estado: 'pendiente', aclaraciones: [{ ...pregunta, respuesta: 'Con el de Cosío', respondida_en: '2026-12-21T12:00:00Z' }] })).not.toContain('<textarea');
    // Con «solo socios», sin membresía activa no se responde: se dice cómo.
    expect(lista({ estado: 'requiere_informacion', aclaraciones: [pregunta] }, false)).toContain(TEXTOS_PASAPORTE.responderSocios);
  });

  it('si la respuesta no se guarda, dice por qué y, si ha cambiado, ofrece recargar', () => {
    const conflicto = falloDeRespuesta({ tipo: 'conflicto', mensaje: 'Esta solicitud ha cambiado.' });
    expect(conflicto).toEqual({ mensaje: 'Esta solicitud ha cambiado.', recargar: true });
    expect(pintar(<FormularioRespuesta solicitud={SOLICITUD} fallo={conflicto} />)).toContain('Recargar');
    expect(falloDeRespuesta({ tipo: 'red', mensaje: '' }).mensaje).not.toBe('');
  });

  it('la rechazada enseña el motivo y se puede volver a presentar', () => {
    const html = lista({ estado: 'rechazada', motivo: 'El dorsal es de otra persona' });
    expect(html).toContain('El dorsal es de otra persona');
    expect(html).toContain('href="/area-penasagra/pasaporte/vincular"');
    expect(lista({ estado: 'rechazada' }, false)).not.toContain('/vincular');
  });

  it('el inicio avisa solo si alguna espera respuesta', () => {
    expect(pintar(<AvisoPasaporte porResponder={0} />)).toBe('');
    expect(pintar(<AvisoPasaporte porResponder={1} />)).toContain('href="/area-penasagra/pasaporte#solicitudes"');
    expect(texto(pintar(<AvisoPasaporte porResponder={2} />))).toContain(TEXTOS_PASAPORTE.esperanTuRespuesta);
  });
});

describe('Historial (US4)', () => {
  it('los datos oficiales, con el ritmo redondeado y el puesto de su categoría', () => {
    const html = texto(pintar(<TablaParticipaciones participaciones={[PARTICIPACION]} />));
    for (const dato of ['2026', 'Trail de prueba', '27 km', '101', '03:00:00', '12.º', '3.º', 'Veterana', '6:40 min/km', 'Finalizado']) expect(html).toContain(dato);
    expect(textoRitmo(359.6)).toBe('6:00 min/km');
  });

  it('lo que falta es una raya con su lectura, nunca un cero (FR-030)', () => {
    const html = pintar(<TablaParticipaciones participaciones={[SIN_DATOS]} />);
    // Tiempo, puesto, categoría, ritmo y estado; el diploma, con su porqué.
    expect(html.match(/<span class="area-oculto">Sin dato<\/span>/g)).toHaveLength(5);
    expect(html).toContain(TEXTOS_PASAPORTE.sinDiploma);
    expect(html).not.toMatch(/>0<|0 km|NaN|null/);
    // Con categoría pero sin puesto fiable, solo la categoría (FR-026).
    expect(texto(pintar(<TablaParticipaciones participaciones={[{ ...PARTICIPACION, puesto_categoria: null }]} />))).toMatch(/12\.º Veterana/);
  });

  it('el resumen suma lo conocido y dice qué falta (FR-028)', () => {
    const html = texto(pintar(<ResumenCorredor resumen={{ ediciones: 2, pruebas: 3, km: 41.5, sin_km: 1, desnivel: null, sin_desnivel: 3 }} />));
    expect(html).toContain('41,5 km Falta el dato de 1 prueba.');
    expect(html).toContain('Desnivel positivo — Sin dato Falta el dato de 3 pruebas.');
    expect(textoFaltan(0)).toBe('');
    expect(textoKm(67.5)).toBe('67,5 km');
  });

  it('sin nada, invita; sin ninguna terminada, no hay cifras a cero', () => {
    expect(pintar(<PasaporteAbierto historial={VACIO} solicitudes={[]} puedeSolicitar />)).toContain(TEXTOS_PASAPORTE.sinParticipaciones);
    const abandono = pintar(<PasaporteAbierto historial={{ ...VACIO, participaciones: [SIN_DATOS] }} solicitudes={[]} puedeSolicitar />);
    expect(abandono).toContain('<table');
    expect(abandono).not.toContain(TEXTOS_PASAPORTE.ediciones);
    expect(pintar(<PasaporteAbierto historial={VACIO} solicitudes={[SOLICITUD]} puedeSolicitar />)).toContain(TEXTOS_PASAPORTE.esperandoPrimera);
  });

  it('las que no cuentan van aparte y dicen por qué, sin tiempo ni puesto (FR-031)', () => {
    const html = texto(pintar(<NoCuentan enPausa={[{ id: 1, anio: 2026, prueba: 'Trail de prueba', dorsal: '101', causa: 'en_revision' }, { id: 2, anio: 2025, prueba: 'Speed', dorsal: '8', causa: 'sin_publicar' }]} />));
    expect(html).toContain('la organización tiene que confirmar tu resultado');
    expect(html).toContain('no está publicada en este momento');
    expect(pintar(<NoCuentan enPausa={[]} />)).toBe('');
  });

  it('las marcas dicen la diferencia en palabras (FR-029)', () => {
    expect(textoDiferencia(-600, 2022)).toBe('10 min menos que en 2022');
    expect(textoDiferencia(3725, 2022)).toBe('1 h 2 min 5 s más que en 2022');
    expect(textoDiferencia(0, 2022)).toBe('El mismo tiempo que en 2022');
    const html = texto(pintar(<Marcas marcas={[{ prueba: 'Trail de prueba', km: 27, mejor: { anio: 2026, tiempo: '03:00:00' }, evolucion: [{ anio: 2025, tiempo: '03:10:00', diferencia: null }, { anio: 2026, tiempo: '03:00:00', diferencia: -600 }] }]} />));
    expect(html).toContain('Mejor marca: 03:00:00 (2026)');
    expect(html).toContain('10 min menos que en 2025');
    expect(pintar(<Marcas marcas={[]} />)).toBe('');
  });
});

describe('Diploma (US5)', () => {
  it('un botón que dice de qué prueba es, con el error a su lado', () => {
    const html = pintar(<BotonDiploma participacion={PARTICIPACION} error="Ahora no se puede." />);
    expect(html).toContain('aria-label="Descargar diploma: Trail de prueba, 2026"');
    expect(html).toMatch(/role="alert">Ahora no se puede\./);
    expect(html).not.toContain('href=');
  });

  it('solo se usa el nombre de archivo que pone el servidor', () => {
    expect(nombreArchivo('attachment; filename="diploma-2026-trail-27k.pdf"')).toBe('diploma-2026-trail-27k.pdf');
    for (const raro of [null, '', 'attachment; filename="../../x.pdf"', 'attachment; filename="diploma-2026.exe"']) expect(nombreArchivo(raro)).toBe('diploma.pdf');
  });
});

describe('Accesos al Pasaporte (US9)', () => {
  it('el destino es un enlace solo cuando está abierto', () => {
    const cerrado = { ...TODO_ABIERTO, pasaporte: 'cerrado' } as const;
    expect(destinosCon(TODO_ABIERTO)).toEqual(DESTINOS);
    expect(pintar(<Destinos destinos={destinosCon(TODO_ABIERTO)} />)).toContain('href="/area-penasagra/pasaporte"');
    expect(pintar(<Destinos destinos={destinosCon(cerrado)} />)).not.toContain('/pasaporte"');
    expect(pintar(<InicioSinSesion />)).toContain('href="/area-penasagra/pasaporte"');
    expect(
      pintar(
        <ConModulos modulos={cerrado}>
          <InicioSinSesion />
        </ConModulos>,
      ),
    ).not.toContain('/pasaporte"');
  });

  it('las clasificaciones enlazan solo cuando está abierto', () => {
    expect(pintar(<TextoPasaporte abierto={false} />)).toBe('');
    const html = pintar(<TextoPasaporte abierto />);
    expect(html).toContain('href="/area-penasagra/pasaporte"');
    expect(html).toContain('¿Has corrido con nosotros?');
  });
});

// ── Panel ───────────────────────────────────────────────────────────────────────────────────

const FILA: FilaOficial = { id: 90, puesto: 12, dorsal: '101', nombre: 'Persona De Prueba', tiempo: '03:00:00', categoria: 'Veterana', club: 'Club de prueba', sexo: 'Femenino', estado: 'Finalizado', vinculada: null };
const FICHA: VinculoFicha = {
  id: 7,
  situacion: 'pendiente',
  estado: 'pendiente',
  version: 1,
  anio: 2026,
  prueba: 'Trail de prueba',
  dorsal: '101',
  comentario: 'Corrí\ncon el club',
  nota_interna: null,
  motivo: null,
  creado_en: '2026-12-20T10:00:00Z',
  resuelta_en: null,
  resuelta_por: null,
  cuenta: { id: 5, nombre: 'Persona', apellidos: 'De Prueba', correo: 'persona@prueba.example', telefono: '', estado: 'activa' },
  aclaraciones: [],
  clasificacion: { id: 'trail-2026', titulo: 'Trail 2026', publicada: true, importada_en: '2026-09-01T10:00:00Z' },
  candidata: FILA,
  otras: [],
  vinculo: null,
};
const COPIA = { dorsal: '101', nombre: 'Persona De Prueba', tiempo: '03:00:00', puesto: 12, categoria: 'Veterana', estado: 'Finalizado' };
const VINCULO: NonNullable<VinculoFicha['vinculo']> = { id: 30, estado: 'vigente', version: 1, copia: COPIA, importada_en_origen: '2026-09-01T10:00:00Z', aprobado_por: 'revision', aprobado_en: '2026-12-21T10:00:00Z', en_revision_desde: null };
const APROBADA: VinculoFicha = { ...FICHA, situacion: 'aprobada', estado: 'aprobada', version: 2, resuelta_en: '2026-12-21T10:00:00Z', resuelta_por: 'revision', vinculo: VINCULO, candidata: { ...FILA, vinculada: { solicitud_id: 7, cuenta: 'Persona De Prueba' } } };
const EN_REVISION: VinculoFicha = { ...APROBADA, situacion: 'en_revision', candidata: { ...FILA, tiempo: '03:05:00', puesto: 14 }, vinculo: { ...VINCULO, estado: 'en_revision', en_revision_desde: '2026-12-22T10:00:00Z' } };
const NADIE = { fila: null, evidencia: false, nota: null };

describe('panel: listado de vinculaciones (US2, FR-014)', () => {
  const fila: VinculoFila = { id: 7, situacion: 'pendiente', anio: 2026, prueba: 'Trail de prueba', dorsal: '101', cuenta: { id: 5, nombre: 'Persona De Prueba', correo: 'persona@prueba.example', estado: 'activa' }, creado_en: '2026-12-20T10:00:00Z', respondida: true };

  it('cada fila lleva a su ficha y dice si han respondido', () => {
    const html = pintar(<TablaVinculaciones filas={[fila, { ...fila, id: 8, situacion: 'en_revision', respondida: false }]} />);
    expect(html).toContain('href="/admin/area-penasagra/vinculaciones/7"');
    expect(html.match(/Ha respondido/g)).toHaveLength(1);
    expect(html).toContain('<span class="status-pill draft">En revisión</span>');
  });

  it('los filtros van en la dirección y lo desconocido se ignora', () => {
    expect(filtrosVinculosDeUrl('?situacion=en_revision&q=101&desplazamiento=25')).toEqual({ situacion: 'en_revision', q: '101', desplazamiento: 25 });
    expect(filtrosVinculosDeUrl('?situacion=otra&desplazamiento=-3')).toEqual({ situacion: '', q: '', desplazamiento: 0 });
    for (const [situacion] of FILTRO_SITUACION) expect(filtrosVinculosDeUrl(new URL(urlDeVinculos({ situacion, q: '', desplazamiento: 0 }), 'https://x.test').search).situacion).toBe(situacion);
    expect(urlDeVinculos({ situacion: '', q: ' ', desplazamiento: 0 })).toBe('/admin/area-penasagra/vinculaciones');
  });

  it('sin nada por atender lo dice; con filtros, que no coincide nada', () => {
    expect(pintar(<SinVinculaciones f={filtrosVinculosDeUrl('')} />)).toContain('No hay nada por atender.');
    expect(pintar(<SinVinculaciones f={filtrosVinculosDeUrl('?q=x')} />)).toContain('No hay vinculaciones que coincidan.');
  });

  it('la sección existe, admite una ficha y con el área apagada no está', () => {
    const abrir = (path: string, activa = true) => pintar(<AreaAdmin path={path} previewOnly={false} areaActiva={activa} onSinSesion={nada} />);
    expect(abrir('/admin/area-penasagra/vinculaciones')).toContain('Cargando vinculaciones…');
    expect(abrir('/admin/area-penasagra/vinculaciones/7')).toContain('Cargando la vinculación…');
    expect(abrir('/admin/area-penasagra/vinculaciones/7/8')).toContain('Esta sección no existe.');
    expect(abrir('/admin/area-penasagra/vinculaciones', false)).toContain('Esta sección no está disponible.');
  });
});

describe('panel: ficha para decidir (US2 y US3, FR-015 a FR-020)', () => {
  it('la fila del dorsal se ve, pero no viene elegida, y se recuerda que no basta', () => {
    const html = pintar(<ResultadoOficial e={FICHA} elegida={null} />);
    expect(html).toContain('Persona De Prueba');
    expect(html).toContain(NO_BASTA);
    expect(html).toContain('type="radio"');
    expect(html).not.toContain('checked=""');
    expect(html).toContain('Buscar otra fila');
    expect(pintar(<ResultadoOficial e={FICHA} elegida={FILA} />)).toContain('checked=""');
  });

  it('la que ya es de otra cuenta dice de quién y no se puede elegir', () => {
    const html = pintar(<ResultadoOficial e={{ ...FICHA, candidata: { ...FILA, vinculada: { solicitud_id: 3, cuenta: 'Otra Persona' } } }} elegida={null} />);
    expect(html).toMatch(/type="radio"[^>]*disabled=""/);
    expect(texto(html)).toContain('Ya está vinculada a Otra Persona.');
    expect(html).toContain('href="/admin/area-penasagra/vinculaciones/3"');
  });

  it('las otras solicitudes del mismo dorsal, con su estado', () => {
    const html = pintar(<OtrasSolicitudes e={{ ...FICHA, otras: [{ id: 9, cuenta: 'Otra Persona', situacion: 'pendiente' }] }} />);
    expect(texto(html)).toContain('Otra Persona · Pendiente');
    expect(html).toContain('href="/admin/area-penasagra/vinculaciones/9"');
    expect(pintar(<OtrasSolicitudes e={FICHA} />)).toBe('');
  });

  it('el solicitante, lo que contó y la conversación, sin ejecutar nada de lo escrito', () => {
    const html = pintar(<Solicitante e={{ ...FICHA, comentario: '<img src=x>', aclaraciones: [{ pregunta: '¿Club?', pedida_en: '2026-12-21T10:00:00Z', respuesta: null, respondida_en: null, pedida_por: 'revision' }] }} />);
    expect(html).toContain('&lt;img src=x&gt;');
    expect(texto(html)).toContain('Pregunta de revision');
    expect(html).toContain('Sin respuesta todavía.');
    expect(html).toContain('href="/admin/area-penasagra/cuentas/5"');
  });

  it('aprobar pide la casilla; aclarar solo si está pendiente', () => {
    const html = pintar(<Decidir e={FICHA} d={NADIE} />);
    expect(texto(html)).toContain('Fila elegida: ninguna todavía');
    expect(html).toContain('id="vinculo-evidencia" type="checkbox"');
    expect(html).toContain(SOLO_ADMINISTRACION);
    for (const boton of ['Aprobar y vincular', 'Pedir una aclaración', 'Rechazar']) expect(html).toContain(boton);
    const espera = pintar(<Decidir e={{ ...FICHA, situacion: 'requiere_informacion', estado: 'requiere_informacion' }} d={NADIE} />);
    expect(espera).not.toContain('Pedir una aclaración');
    expect(espera).toContain('Rechazar');
    const conErrores = pintar(<Decidir e={FICHA} d={{ ...NADIE, fila: FILA }} errores={{ evidencia: 'Falta.' }} />);
    expect(texto(conErrores)).toContain('Fila elegida: Persona De Prueba, dorsal 101');
    expect(conErrores).toContain('aria-describedby="vinculo-evidencia-error"');
  });

  it('sin clasificación publicada no se puede vincular, pero sí rechazar', () => {
    for (const clasificacion of [null, { ...FICHA.clasificacion!, publicada: false }]) {
      const e = { ...FICHA, clasificacion, candidata: null };
      expect(motivoSinClasificacion(clasificacion)).toBeTruthy();
      expect(pintar(<ResultadoOficial e={e} elegida={null} />)).not.toContain('Buscar otra fila');
      const html = pintar(<Decidir e={e} d={NADIE} />);
      expect(html).not.toContain('Aprobar y vincular');
      expect(html).toContain('Rechazar');
    }
  });

  it('los textos para el solicitante, de 3 a 500, y la pantalla dice quién los lee (FR-018)', () => {
    expect([errorTexto('  ab '), errorTexto('x'.repeat(501))].every(Boolean)).toBe(true);
    expect(errorTexto('abc')).toBeNull();
    for (const cual of ['pedir_aclaracion', 'rechazar', 'retirar'] as const) {
      const html = pintar(<DialogoTexto cual={cual} texto="" error={null} enviando={false} onTexto={nada} onConfirmar={nada} onCerrar={nada} />);
      expect(html).toContain(LO_LEERA);
      expect(html).toContain(DECISIONES[cual].titulo);
    }
    expect(pintar(<DialogoTexto cual={null} texto="" error={null} enviando={false} onTexto={nada} onConfirmar={nada} onCerrar={nada} />)).toBe('');
  });

  it('una resuelta enseña quién y por qué, y solo la vinculada se puede retirar', () => {
    const rechazada = pintar(<Decidir e={{ ...FICHA, situacion: 'rechazada', estado: 'rechazada', motivo: 'No eres tú', nota_interna: 'Llamé', resuelta_en: '2026-12-21T10:00:00Z', resuelta_por: 'revision' }} d={NADIE} />);
    expect(texto(rechazada)).toContain('Resuelta el 21 dic 2026, 11:00 por revision.');
    expect(rechazada).toContain('No eres tú');
    expect(rechazada).toContain('Llamé');
    expect(rechazada).not.toContain('<button');
    const aprobada = pintar(<Decidir e={APROBADA} d={NADIE} />);
    expect(aprobada).toContain('Retirar la vinculación');
    expect(aprobada).not.toContain('Aprobar y vincular');
    expect(texto(pintar(<ResultadoOficial e={APROBADA} elegida={null} />))).toContain('Comprobado el 21 dic 2026, 11:00 por revision');
  });

  it('cualquier conflicto dice su motivo y ofrece recargar', () => {
    const aviso = avisoDecision({ tipo: 'conflicto', mensaje: 'Ese resultado ya está vinculado a la cuenta de Otra Persona.' });
    expect(pintar(<AvisoGuardar aviso={aviso} onRecargar={nada} />)).toMatch(/Otra Persona.*Recargar los datos/);
    expect(avisoDecision({ tipo: 'error', mensaje: 'Revisa el campo.' }).tipo).toBe('error');
  });
});

describe('panel: volver a comprobar (US7, FR-037 y FR-038)', () => {
  it('señala cada diferencia, también en palabras', () => {
    const filas = contrastar(COPIA, EN_REVISION.candidata!);
    expect(filas.filter((f) => f.cambia).map((f) => f.dato)).toEqual(['Tiempo', 'Puesto']);
    expect(resumenContraste(filas)).toBe('Ha cambiado: tiempo, puesto.');
    expect(resumenContraste(contrastar(COPIA, COPIA))).toBe('Todos los datos coinciden con los que se aprobaron.');
    const html = pintar(<TablaContraste copia={COPIA} fila={{ ...COPIA, puesto: null }} />);
    expect(texto(html)).toContain('Puesto 12 — Ha cambiado');
    expect(html.match(/<strong>Ha cambiado/g)).toHaveLength(1);
  });

  it('la fila propuesta tampoco viene elegida, y se confirma con la casilla', () => {
    const html = pintar(<ResultadoOficial e={EN_REVISION} elegida={null} />);
    expect(html).not.toContain('checked=""');
    expect(html).toContain('Lo que se aprobó');
    expect(html).toContain('Ha cambiado: tiempo, puesto.');
    const decidir = pintar(<Decidir e={EN_REVISION} d={NADIE} />);
    for (const boton of ['Confirmar el resultado', 'Retirar la vinculación']) expect(decidir).toContain(boton);
    expect(decidir).toContain('id="vinculo-evidencia"');
    expect(decidir).not.toContain('Rechazar');
  });

  it('si el dorsal ya no está, lo dice y deja buscar', () => {
    const html = pintar(<ResultadoOficial e={{ ...EN_REVISION, candidata: null }} elegida={null} />);
    expect(html).toContain('Ninguna fila de la clasificación tiene el dorsal 101.');
    expect(html).toContain('Buscar otra fila');
    expect(html).not.toContain('<table');
  });

  it('una fila se resume con lo que se sabe', () => {
    expect(resumenFila(FILA)).toBe('Dorsal 101 · Puesto 12 · 03:00:00 · Veterana · Femenino · Club de prueba · Finalizado');
    expect(resumenFila({ ...FILA, puesto: null, dorsal: '', tiempo: '', categoria: '', club: '', sexo: '', estado: 'Retirada' })).toBe('Sin dorsal · Sin puesto · Sin tiempo · Retirada');
  });
});

describe('panel: Clasificaciones, resumen, ajustes y auditoría', () => {
  it('Clasificaciones avisa solo si hay vinculaciones (US6, FR-039)', () => {
    expect(pintar(<AvisoEnRevision cuantas={0} />)).toBe('');
    expect(pintar(<AvisoAlSustituir />)).toBe('');
    expect(pintar(<AvisoAlBorrar vigentes={0} />)).toBe('');
    expect(pintar(<AvisoEnRevision cuantas={3} />)).toContain('href="/admin/area-penasagra/vinculaciones?situacion=en_revision"');
    expect(texto(pintar(<AvisoEnRevision cuantas={1} />))).toContain('Hay 1 resultado del Pasaporte');
    expect(texto(pintar(<AvisoAlSustituir vigentes={2} />))).toContain('tiene 2 resultados vinculados a un Pasaporte. Si importas otro CSV');
    expect(texto(pintar(<AvisoAlBorrar vigentes={1} />))).toContain('dejará de contar y no tendrá diploma');
  });

  it('cada número del resumen abre el listado que lo reproduce (FR-047, SC-010)', () => {
    const indicador = (total: number, situacion: string) => ({ total, filtro: { situacion }, listado: 'vinculaciones' as const });
    const p = { acceso: 'cuentas' as const, en_pausa: false, pendientes: indicador(4, 'pendiente'), en_revision: indicador(1, 'en_revision') };
    expect(enlaceCuotas(p.pendientes)).toBe('/admin/area-penasagra/vinculaciones?situacion=pendiente');
    const html = pintar(<BloquePasaporte p={p} />);
    expect(html).toContain('<strong>4</strong><span>Solicitudes pendientes</span>');
    expect(html).toContain('href="/admin/area-penasagra/vinculaciones?situacion=en_revision"');
    expect(html).toContain('href="/admin/area-penasagra/ajustes"');
    // Feature 025: en pausa lo dice; cerrado, ya no llega nada.
    expect(html).not.toContain('en pausa');
    expect(pintar(<BloquePasaporte p={{ ...p, en_pausa: true }} />)).toContain('en pausa');
    expect(pintar(<BloquePasaporte p={{ ...p, acceso: 'cerrado', en_pausa: true }} />)).not.toContain('en pausa');
  });

  it('los ajustes explican cada valor y marcan el actual (FR-001)', () => {
    const a: AjustesPanel = { ...TODO_ABIERTO_PANEL, dias_aviso: [], aviso_caducidad: false, horas_alerta: 3, pasaporte_acceso: 'socios', informacion_a_socios: false, horario: { desde: '9:00', hasta: '21:00' }, version: 1, actualizado_en: '2026-12-22T10:00:00Z' };
    const html = pintar(<VistaAjustes a={a} f={formularioDeAjustes(a)} />);
    for (const [, titulo, explicacion] of ACCESOS_PASAPORTE) {
      expect(html).toContain(titulo);
      expect(html).toContain(explicacion);
    }
    expect(html.match(/type="radio" name="ajustes-pasaporte"[^>]*checked=""[^>]*/g)).toEqual([expect.stringContaining('value="socios"')]);
  });

  it('la auditoría nombra las acciones y enlaza la ficha', () => {
    const acciones = ['solicitado', 'respondido', 'aprobado', 'aclaracion_pedida', 'rechazado', 'confirmado', 'retirado'].map((a) => `vinculo.${a}`);
    const filas: RegistroAuditoria[] = [...acciones, 'vinculos.en_revision'].map((accion, i) => ({ id: i, creado_en: '2026-12-22T10:00:00Z', actor_tipo: 'administrador', actor_id: 1, actor: 'revision', accion, entidad: 'solicitud_vinculo', entidad_id: '7', motivo: null, datos: {} }));
    const html = pintar(<TablaAuditoria filas={filas} etiqueta="Auditoría" conEntidad />);
    expect(html).not.toMatch(/vinculos?\./);
    expect(html).toContain('href="/admin/area-penasagra/vinculaciones/7"');
  });
});
