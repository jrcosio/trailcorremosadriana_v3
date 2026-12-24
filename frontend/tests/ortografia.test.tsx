/**
 * Feature 012 · US11 (decisión P13 del propietario): «PEÑASAGRA» con Ñ y textos bien escritos.
 * Cubre los errores que encontró la revisión ortográfica (research.md R11), para que no vuelvan.
 */
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import Site from '@/components/Site';
import { mapClassification, parseCsv } from '@/lib/classifications';
import { etiquetaSubida, informacionDe, invitacionVacia, nombreLista } from '@/lib/textosPanel';
import { AUDIENCIAS, avisoConInscritos, explicaMotivo, quedadaVacia, SITUACIONES_QUEDADA, TEXTOS_QUEDADAS, validarQuedada } from '@/area/lib/quedadas';
import { avisoDelTrack, RUTA_VACIA, TEXTOS_RUTAS, textoRutaAplicada, textoSustituye, TRAMOS, validarRuta } from '@/area/lib/rutas';
import { FILTRO_SITUACION as FILTRO_QUEDADAS, textoOrganizador } from '@/components/admin/area/lib/quedadas';
import { ESTADOS_RUTA, FILTRO_ESTADO as FILTRO_RUTAS } from '@/components/admin/area/lib/rutas';
import { rangoPedidos, TEXTOS_ARTICULOS, textoMiPedido, textoPlazo } from '@/area/lib/articulos';
import { ARTICULO_VACIO, CAMPANA_VACIA, FILTRO_CAMPANAS, FILTRO_PEDIDOS, validarArticulo, validarCampana, type CampanaPanel } from '@/components/admin/area/lib/articulos';
import { textosDe } from '@/components/admin/area/FichaCampana';
import { CATEGORIAS, TEXTOS_ASOCIACION, TIPOS } from '@/area/lib/asociacion';
import FormularioPublicacion from '@/components/admin/area/FormularioPublicacion';
import { AUDIENCIAS as AUDIENCIAS_PUBLICACION, ESTADOS as ESTADOS_PUBLICACION, publicacionVacia, quienLaVera, validar as validarPublicacion } from '@/components/admin/area/lib/publicaciones';
import { concepto, DESTINOS, ESTADOS_PAGO, TEXTOS } from '@/area/lib/textos';
import { SECCIONES_AREA } from '@/components/admin/area/secciones';
import { CAUSAS_EN_PAUSA, ESTADOS_SOLICITUD, siguientePaso, TEXTOS_PASAPORTE } from '@/area/lib/pasaporte';
import { ENLACE_PASAPORTE, PREGUNTA_PASAPORTE } from '@/area/lib/rotulos';
import { ANTES_DE_INFORMAR } from '@/components/admin/area/Ajustes';
import { ACCESOS_PASAPORTE } from '@/components/admin/area/BloqueModulos';
import { MODULOS_PANEL, PAUSA_PASAPORTE } from '@/components/admin/area/lib/modulos';
import { MODULOS_AREA, TEXTOS_MODULOS } from '@/area/lib/textosModulos';
import { HECHO as HECHO_ENVIO } from '@/components/admin/area/FichaEnvio';
import FormularioEnvio from '@/components/admin/area/FormularioEnvio';
import { AUDIENCIAS as AUDIENCIAS_ENVIO, CATEGORIAS as CATEGORIAS_ENVIO, envioVacio, errorCuando, ESTADOS as ESTADOS_ENVIO, EXPLICA_AUDIENCIA, EXPLICA_CATEGORIA, PUBLICACION_SOLO_SOCIOS, textoMotivo, textoRecuento, textoSalida, validar as validarEnvio } from '@/components/admin/area/lib/envios';
import { DECISIONES, FALTA_EVIDENCIA, FALTA_FILA, FALTA_TEXTO, LO_LEERA, motivoSinClasificacion, NO_BASTA, SITUACIONES, SOLO_ADMINISTRACION } from '@/components/admin/area/lib/vinculaciones';
import { TEXTOS_VERIFICADOR, textoLimite } from '@/area/pantallas/Verificador';
import { textoCondiciones, textoInicio } from '@/area/pantallas/Membresia';
import { errorFiltros, SIN_FILTROS, textoExportar } from '@/components/admin/area/Socios';
import { CONFLICTO_FICHA, EFECTO_DESACTIVA, EFECTO_NO_REACTIVA, EFECTO_REVOCAR_VIGENTE, TEXTOS_ACCION_SOCIO } from '@/components/admin/area/FichaSocio';
import { NOTA_PLANES, textoAutomatica, textoContratacion, textoImporte } from '@/components/admin/area/Planes';
import { AYUDA_PRECIO_RECURRENTE, AYUDA_PRECIO_UNICO, CONFLICTO_PLAN, NOTA_PAGO_EN_LINEA, validarPlan } from '@/components/admin/area/EditorPlan';
import { INVITACION_PENDIENTE, TEXTO_INVITAR, validarInvitar } from '@/components/admin/area/Cuentas';
import { condicionesTexto, TEXTO_PENDIENTE, TEXTOS_ACCION } from '@/components/admin/area/FichaCuenta';
import { validarPeriodo } from '@/components/admin/area/Resumen';
import { TEXTOS_RENOVACION, textoAceptacion, textoCadaCargo, textoIntento, textoPrimerCargo } from '@/area/lib/renovacion';
import { AYUDA_RESINCRONIZAR, CANCELACION_PENDIENTE, EFECTOS_ACCIONES, SIN_SUSCRIPCION, TODO_AL_DIA } from '@/components/admin/area/BloqueSuscripcion';
import { nombreAccion, TIPOS_INCIDENCIA } from '@/components/admin/area/lib/formato';

describe('Portada: título (FR-032)', () => {
  it('dice «TRAIL» y «PEÑASAGRA», con Ñ, en dos líneas', () => {
    const html = renderToStaticMarkup(<Site path="/" />);
    expect(html).toContain('<h1>TRAIL<br/><em>PEÑASAGRA</em></h1>');
    expect(html).not.toContain('PENASAGRA');
  });
});

describe('Contacto: textos de ayuda (FR-036)', () => {
  it('las preguntas llevan los signos de apertura y cierre', () => {
    const html = renderToStaticMarkup(<Site path="/contacto" />);
    expect(html).toContain('placeholder="¿Cómo te llamas?"');
    expect(html).toContain('placeholder="¿Sobre qué quieres hablar?"');
  });
});

describe('Panel: textos que dependen de la sección (FR-033)', () => {
  it.each([
    ['noticias', 'noticias', 'Información de la noticia', 'Añade una noticia y publícala cuando esté lista.'],
    ['galeria', 'galería', 'Información del álbum', 'Añade un álbum y publícalo cuando esté listo.'],
    ['recorridos', 'recorridos', 'Información de la prueba', 'Añade una prueba y publícala cuando esté lista.'],
    ['patrocinadores', 'patrocinadores', 'Información del patrocinador', 'Añade un patrocinador y publícalo cuando esté listo.'],
    ['colaboradores', 'colaboradores', 'Información del colaborador', 'Añade un colaborador y publícalo cuando esté listo.'],
  ])('%s', (seccion, lista, informacion, invitacion) => {
    expect(nombreLista(seccion)).toBe(lista);
    expect(informacionDe(seccion)).toBe(informacion);
    expect(invitacionVacia(seccion)).toBe(invitacion);
  });
});

describe('Panel: nombre accesible de las subidas (FR-034)', () => {
  it.each([
    ['Imagen de portada', 'Subir imagen de portada'],
    ['Fotografías del álbum', 'Subir fotografías del álbum'],
    ['Fotografía de la prueba', 'Subir fotografía de la prueba'],
    ['Logotipo', 'Subir logotipo'],
    ['Track GPX', 'Subir track GPX'],
  ])('«%s» → «%s»', (etiqueta, nombre) => {
    expect(etiquetaSubida(etiqueta)).toBe(nombre);
  });
});

describe('CSV: errores de longitud con el campo en español (FR-035)', () => {
  const CABECERA = 'posicion;dorsal;nombre;tiempo;categoria;club;sexo;estado';
  const fila = (celdas: Partial<Record<'categoria' | 'club' | 'tiempo' | 'sexo' | 'estado', string>>) =>
    `1;101;Ana;${celdas.tiempo ?? '1:00:00'};${celdas.categoria ?? 'Senior F'};${celdas.club ?? ''};${celdas.sexo ?? 'F'};${celdas.estado ?? ''}`;
  const error = (texto: string) => {
    const tabla = parseCsv(`${CABECERA}\n${texto}\n`);
    try {
      mapClassification(tabla, { position: 0, bib: 1, name: 2, time: 3, category: 4, club: 5, gender: 6, status: 7 });
    } catch (e) {
      return (e as Error).message;
    }
    return '';
  };
  it.each([
    [{ categoria: 'C'.repeat(151) }, 'Fila de datos 1: «Categoría» admite hasta 150 caracteres.'],
    [{ club: 'C'.repeat(151) }, 'Fila de datos 1: «Club» admite hasta 150 caracteres.'],
    [{ tiempo: '1'.repeat(61) }, 'Fila de datos 1: «Tiempo» admite hasta 60 caracteres.'],
    [{ sexo: 'F'.repeat(61) }, 'Fila de datos 1: «Sexo» admite hasta 60 caracteres.'],
    [{ estado: 'R'.repeat(61) }, 'Fila de datos 1: «Estado» admite hasta 60 caracteres.'],
  ])('%o', (celdas, mensaje) => {
    expect(error(fila(celdas))).toBe(mensaje);
  });
});

/**
 * Feature 013 · Área Peñasagra (FR-049): los textos visibles del área, con tildes, «ñ», signos de
 * apertura y comillas «». Se revisan todos los de `area/lib/textos.ts` y las secciones del panel.
 * Feature 014: también los de la membresía, el carnet, el verificador, los socios y los planes
 * (los que entran en `TEXTOS` y en las secciones se revisan solos).
 */
describe('Área Peñasagra: textos visibles (FR-049)', () => {
  const textos = [
    ...Object.values(TEXTOS),
    ...DESTINOS.flatMap((d) => [d.titulo, d.descripcion]),
    ...SECCIONES_AREA.flatMap((s) => [s.titulo, s.descripcion]),
    // Feature 019: el Pasaporte del corredor y su revisión en el panel.
    ...Object.values(TEXTOS_PASAPORTE),
    ...Object.values(ESTADOS_SOLICITUD),
    ...Object.values(CAUSAS_EN_PAUSA),
    ...(['pendiente', 'requiere_informacion', 'aprobada', 'rechazada'] as const).map((estado) => siguientePaso({ estado, en_revision: false })),
    siguientePaso({ estado: 'aprobada', en_revision: true }),
    PREGUNTA_PASAPORTE,
    ENLACE_PASAPORTE,
    ...ACCESOS_PASAPORTE.flatMap(([, titulo, texto]) => [titulo, texto]),
    ...Object.values(SITUACIONES),
    // Feature 025: los módulos, en el área y en el panel.
    ...Object.values(TEXTOS_MODULOS),
    ...Object.values(MODULOS_AREA).flatMap((m) => Object.values(m).filter((t) => !t.startsWith('/'))),
    ...MODULOS_PANEL.flatMap((m) => [m.titulo, m.alCerrar, ...m.opciones.map(([, t]) => t), ...Object.values(m.aviso)]),
    PAUSA_PASAPORTE,
    ...Object.values(DECISIONES).flatMap((x) => Object.values(x)),
    ...[FALTA_FILA, FALTA_EVIDENCIA, FALTA_TEXTO, NO_BASTA, LO_LEERA, SOLO_ADMINISTRACION, motivoSinClasificacion(null) ?? ''],
    // Feature 020: las quedadas del corredor y del panel.
    ...Object.values(TEXTOS_QUEDADAS),
    ...Object.values(SITUACIONES_QUEDADA),
    ...Object.values(AUDIENCIAS).flatMap((a) => [a.titulo, a.explica]),
    ...(['cancelada', 'realizada', 'cerrada', 'completa', 'solo_socios'] as const).map((m) => explicaMotivo(m, { limite_inscripcion: null, inicio: '2027-07-10T07:00:00.000Z' })),
    avisoConInscritos(1),
    avisoConInscritos(12),
    ...Object.values(validarQuedada(quedadaVacia(), true)),
    ...FILTRO_QUEDADAS.map(([, t]) => t),
    textoOrganizador(null),
    textoOrganizador({ cuenta_id: 1, nombre: 'Persona de Prueba', vigente: false }),
    ...['organizador.designado', 'organizador.revocado', 'quedada.creada', 'quedada.editada', 'quedada.cancelada', 'quedada.plaza_liberada'].map(nombreAccion),
    // Feature 021: la biblioteca de rutas, del corredor y del panel.
    ...Object.values(TEXTOS_RUTAS),
    // Feature 022: artículos exclusivos, campañas y pedidos.
    ...Object.values(TEXTOS_ARTICULOS),
    textoPlazo('2027-03-31T21:59:00.000Z'),
    textoMiPedido({ id: 1, estado_texto: 'En producción', variante: 'M', por_abrir: false }),
    rangoPedidos(45, 20, 20),
    ...[...FILTRO_CAMPANAS, ...FILTRO_PEDIDOS].map(([, t]) => t),
    ...Object.values(validarCampana(CAMPANA_VACIA, true)),
    ...Object.values(validarCampana({ ...CAMPANA_VACIA, titulo: 'x'.repeat(121), inicio: '2027-03-02T10:00', fin: '2027-03-01T10:00' }, false)),
    ...Object.values(validarArticulo(ARTICULO_VACIO, true)),
    ...Object.values(validarArticulo({ ...ARTICULO_VACIO, nombre: 'x'.repeat(121), modalidad: 'de_pago', variantes: 'S\ns', orden: 'x' }, false)),
    ...(['abrir', 'cerrar', 'borrar'] as const).flatMap((tipo) => {
      const t = textosDe({ inicio: null, pendientes_pago: 2 } as CampanaPanel, { tipo });
      return [t.titulo, ...t.textos, t.boton, t.enviando];
    }),
    // Feature 023: Asociación y sus publicaciones.
    ...[TEXTOS_ASOCIACION, TIPOS, CATEGORIAS, AUDIENCIAS_PUBLICACION, ESTADOS_PUBLICACION].flatMap((t) => Object.values(t)),
    ...(['socios', 'cuentas'] as const).map(quienLaVera),
    ...(['boletin', 'documento', 'resumen_economico'] as const).flatMap((tipo) => [
      ...Object.values(validarPublicacion({ ...publicacionVacia(), tipo, fecha: '', partidas: [{ clave: 1, concepto: '', importe: 'x' }] }, { publicada: true, amplia: true })),
      renderToStaticMarkup(<FormularioPublicacion inicial={{ ...publicacionVacia(), tipo }} nueva onGuardar={async () => ({ tipo: 'no_disponible' })} />).replace(/<[^>]+>/g, ' '),
    ]),
    ...['publicacion.creada', 'publicacion.editada', 'publicacion.publicada', 'publicacion.retirada', 'publicacion.borrada'].map(nombreAccion),
    // Feature 024: los envíos del panel (la página de baja va en `TEXTOS`).
    ...[ESTADOS_ENVIO, CATEGORIAS_ENVIO, AUDIENCIAS_ENVIO, EXPLICA_CATEGORIA, EXPLICA_AUDIENCIA, HECHO_ENVIO].flatMap((t) => Object.values(t)),
    ...[PUBLICACION_SOLO_SOCIOS, ANTES_DE_INFORMAR, textoRecuento(0), textoRecuento(1), textoRecuento(12)],
    ...(['cuenta_no_activa', 'sin_verificar', 'fuera_de_audiencia', 'sin_consentimiento', 'detenido'] as const).flatMap((motivo) => [textoMotivo({ motivo, cuantos: 1 }), textoMotivo({ motivo, cuantos: 12 })]),
    ...[true, false].map((espera) => textoSalida({ sale_en: '2027-06-18T07:00:00.000Z', espera, sigue_en: espera ? '2027-06-19T07:00:00.000Z' : null }, true)),
    ...['', '2000-01-01T10:00', '2099-01-01T10:00'].map((cuando) => errorCuando(cuando) ?? ''),
    ...Object.values(validarEnvio({ ...envioVacio, audiencia: 'modalidad' })),
    ...(['novedades', 'informacion'] as const).map((categoria) => renderToStaticMarkup(<FormularioEnvio inicial={{ ...envioVacio, categoria }} nueva modalidades={[]} publicaciones={[]} onGuardar={async () => ({ tipo: 'no_disponible' })} />).replace(/<[^>]+>/g, ' ')),
    ...['creado', 'editado', 'borrado', 'programado', 'devuelto', 'cancelado', 'iniciado', 'detenido', 'reintentado', 'duplicado', 'probado'].map((a) => nombreAccion(`envio.${a}`)),
    ...Object.values(TRAMOS),
    ...Object.values(ESTADOS_RUTA),
    ...FILTRO_RUTAS.map(([, t]) => t),
    ...Object.values(validarRuta(RUTA_VACIA)),
    ...[null, { distancia_km: 12.4, desnivel_m: null, perfil: null }, { distancia_km: 12.4, desnivel_m: 640, perfil: null }].flatMap((a) => [avisoDelTrack(RUTA_VACIA, a), avisoDelTrack({ ...RUTA_VACIA, distancia_km: '12,4' }, a)]),
    textoSustituye('Ruta de prueba', ['el recorrido', 'la distancia']),
    textoRutaAplicada('Ruta de prueba'),
    ...['ruta.creada', 'ruta.editada', 'ruta.retirada', 'ruta.publicada'].map(nombreAccion),
    // Feature 014 · US3: el verificador no usa `TEXTOS` del área (research R19).
    ...Object.values(TEXTOS_VERIFICADOR),
    textoLimite(1),
    textoLimite(12),
    // Feature 014 · US5: lista de socios y exportación.
    textoExportar(1, false),
    textoExportar(12, true),
    errorFiltros({ ...SIN_FILTROS, alta_desde: '2026-02-01', alta_hasta: '2026-01-31' })?.mensaje ?? '',
    errorFiltros({ ...SIN_FILTROS, vence_desde: '2026-02-01', vence_hasta: '2026-01-31' })?.mensaje ?? '',
    // Feature 014 · US6: acciones de la ficha del socio.
    ...Object.values(TEXTOS_ACCION_SOCIO).flatMap((t) => [t.titulo, t.efecto, t.boton, t.hecho]),
    CONFLICTO_FICHA,
    'Una cuenta dada de baja no admite acciones.',
    // Feature 014 · US7: planes y su editor.
    NOTA_PLANES,
    textoImporte(null),
    textoContratacion({ contratable: false, importe_centimos: null, motivo_no_contratable: null }),
    NOTA_PAGO_EN_LINEA,
    CONFLICTO_PLAN,
    ...Object.values(validarPlan({ nombre: '', descripcion: 'x'.repeat(1001), importe: '0', precio: '', recurrente: '', visible: true, renovacion_manual: true, renovacion_automatica: false })),
    ...Object.values(validarPlan({ nombre: 'Base', descripcion: '', importe: 'doce', precio: 'prod_1', recurrente: 'prod_2', visible: true, renovacion_manual: true, renovacion_automatica: true })),
    // Feature 015 · US9: el precio único del plan.
    AYUDA_PRECIO_UNICO,
    // Feature 014 · US10: crear cuenta e invitar (los textos del área ya van en `TEXTOS`).
    TEXTO_INVITAR,
    INVITACION_PENDIENTE,
    TEXTO_PENDIENTE,
    condicionesTexto({ condiciones_version: null, condiciones_aceptadas_en: null }),
    ...Object.values(TEXTOS_ACCION).flatMap((t) => [t.titulo, t.boton, t.hecho]),
    ...Object.values(validarInvitar({ nombre: '', apellidos: '', correo: '' })),
    'Hemos enviado la invitación a rosa@example.test. El enlace vale durante 7 días.',
    'Puedes registrar su anualidad ya, sin esperar a que active la cuenta.',
    'Abrir la ficha de esa cuenta',
    // Feature 014 · US8: bloque de socios del resumen.
    'Socios vigentes',
    'Caducan en 7 días',
    'Caducan en 30 días',
    'Socios caducados',
    'Socios suspendidos',
    'Altas de socios del periodo',
    'Socios nuevos del 22/11/2026 al 21/12/2026, según cómo se registró su primera anualidad.',
    'Pago en línea',
    'Registradas por administración',
    'Cortesía',
    'Ver el periodo',
    'Calculando…',
    ...Object.values(validarPeriodo({ desde: '', hasta: '' })),
    ...Object.values(validarPeriodo({ desde: '2026-12-22', hasta: '2026-12-21' })),
    // Feature 014 · US9: revocar una anualidad (los textos del diálogo van en `TEXTOS_ACCION_SOCIO`).
    EFECTO_REVOCAR_VIGENTE,
    'Revocar la anualidad del 21/12/2026, 11:32',
    'Esta anualidad ya no existe. La ficha se ha recargado con los datos actuales.',
    'La anualidad ya está revocada. La ficha se ha recargado con los datos actuales.',
    'Sin anualidad en vigor: la siguiente empieza el 21/12/2027, 11:32.',
    // Feature 015 · base: estado de los pagos en palabras y concepto (data-model).
    ...Object.values(ESTADOS_PAGO),
    concepto('Base', 'cuota_alta'),
    concepto('Colaborador', 'cuota_renovacion'),
    // Feature 015 · US1: Mi membresía (los textos fijos van en `TEXTOS`).
    textoInicio('2027-12-21T10:32:00.000Z'),
    textoCondiciones({ version: '2027-01', aceptadas_en: '2027-01-10T09:00:00.000Z' }),
    'Confirma tu correo para poder pagar la cuota.',
    'Tu membresía está suspendida. Contacta con la asociación.',
    'Ya tienes pagada la cuota hasta el 21/12/2028.',
    'El alta en línea está temporalmente indisponible. La asociación puede registrar tu cuota a mano.',
    'Tienes un pago sin terminar. Continúalo o anúlalo antes de empezar otro.',
    'No se ha podido iniciar el pago. Inténtalo de nuevo.',
    'Esta modalidad no está disponible.',
    // Feature 016: renovación automática, reembolsos y conciliación.
    ...Object.values(TEXTOS_RENOVACION),
    textoCadaCargo(2000),
    textoAceptacion(2000),
    textoPrimerCargo('2027-12-21T10:32:00.000Z'),
    textoIntento('2027-12-24T10:32:00.000Z'),
    AYUDA_PRECIO_RECURRENTE,
    textoAutomatica({ renovacion_automatica: true, contratable_automatica: false, motivo_no_contratable_automatica: 'Importe pendiente de aprobación.' }),
    EFECTO_DESACTIVA,
    EFECTO_NO_REACTIVA,
    AYUDA_RESINCRONIZAR,
    CANCELACION_PENDIENTE,
    SIN_SUSCRIPCION,
    TODO_AL_DIA,
    ...EFECTOS_ACCIONES.flat(),
    ...Object.values(TIPOS_INCIDENCIA),
    ...['renovacion.aceptada', 'renovacion.activada', 'renovacion.desactivada', 'renovacion.reanudada', 'renovacion.descartada', 'renovacion.cancelada_en_stripe', 'pago.cobro_fallido', 'pago.reembolsado', 'pago.disputa', 'socio.resincronizado'].map(nombreAccion),
  ];
  const SIN_TILDE = /\b(Area|area|Penasagra|PENASAGRA|contrasena|sesion|todavia|aqui|podras|proximamente|Proximamente|articulos|Articulos|asociacion|contratacion|publicacion|Auditoria|auditoria|accion|tambien|despues|membresia|Membresia|cortesia|Cortesia|numero|Numero|invitacion|Invitacion|renovacion|Renovacion|codigo|Codigo|caduco|Caduco|revision|Revision|campana|Campana|articulo|Articulo|produccion|Produccion|descripcion|Descripcion)\b/;

  it.each(textos)('«%s»', (texto) => {
    expect(texto).not.toMatch(SIN_TILDE);
    expect(texto).not.toContain('"');
    if (texto.includes('?')) expect(texto).toContain('¿');
    if (texto.includes('!')) expect(texto).toContain('¡');
    expect(texto).not.toMatch(/\s[,.;:]/);
  });

  it('nombres fijos', () => {
    expect(TEXTOS.area).toBe('Área Peñasagra');
    expect(TEXTOS.miArea).toBe('Mi área');
    expect(TEXTOS.disponibleProximamente).toBe('Disponible próximamente');
    expect(DESTINOS.map((d) => d.titulo)).toEqual(['Mi perfil y carnet', 'Artículos exclusivos', 'Pasaporte', 'Quedadas', 'Asociación']);
  });
});
