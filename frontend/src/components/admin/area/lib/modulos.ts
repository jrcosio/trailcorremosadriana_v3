/**
 * Los módulos del área vistos desde el panel (feature 025 · US6, FR-018, FR-025 y FR-026): qué
 * estados tiene cada uno, a qué afectan y qué se avisa en su sección. Los estados viven en los
 * ajustes del área; quien los hace cumplir es el servidor.
 */
import type { ClaveModulo, EstadoModulo } from '@/area/lib/modulos';
import type { AccesoPasaporte } from '@/area/lib/pasaporte';
import type { SeccionArea } from '../secciones';

export type CampoModulo = 'registro_estado' | 'cuota_estado' | 'ventajas_estado' | 'entrenamientos_estado' | 'articulos_estado' | 'asociacion_estado';
/** Como los guarda el servidor: el Pasaporte ya decía quién lo usa (019) y añade su pausa. */
export type EstadosModulos = Record<CampoModulo, EstadoModulo> & { pasaporte_acceso: AccesoPasaporte; pasaporte_en_pausa: boolean };

type Opcion = readonly [estado: EstadoModulo, texto: string];
export type ModuloPanel = {
  clave: ClaveModulo;
  titulo: string;
  /** Cada estado y a qué afecta. Sin ellas, el Pasaporte, que tiene su propio grupo. */
  opciones: readonly Opcion[];
  /** Lo que se confirma al cerrarlo. */
  alCerrar: string;
  /** Lo que se dice en su sección mientras no está abierto. */
  aviso: { cerrado: string; pausa?: string };
};

const NO_SE_VE = 'en el área dice «Disponible próximamente»';
export const PAUSA_PASAPORTE = 'Se consulta el historial y se descargan los diplomas, pero no se envían solicitudes ni respuestas.';

export const MODULOS_PANEL: readonly ModuloPanel[] = [
  {
    clave: 'registro',
    titulo: 'Cuentas nuevas',
    opciones: [
      ['abierto', 'Cualquiera puede crear su cuenta.'],
      ['cerrado', 'Nadie puede registrarse. Entrar, recuperar la contraseña y aceptar una invitación siguen funcionando.'],
    ],
    alCerrar: 'Nadie podrá registrarse. Quien ya tiene cuenta entra como siempre, y puedes seguir invitando desde «Cuentas».',
    aviso: { cerrado: 'Las cuentas nuevas están cerradas: nadie puede registrarse. Puedes crear cuentas e invitar desde aquí.' },
  },
  {
    clave: 'cuota',
    titulo: 'Contratación de la cuota',
    opciones: [
      ['abierto', 'Se puede pagar la cuota y activar la renovación, si los pagos están activos en el servidor.'],
      ['cerrado', 'Nadie empieza un pago ni activa una renovación. Lo ya empezado o contratado sigue adelante.'],
    ],
    alCerrar: 'Los pagos empezados y las renovaciones contratadas siguen adelante.',
    aviso: { cerrado: 'La contratación de la cuota está cerrada: nadie puede pagarla ni activar su renovación. Las altas a mano siguen funcionando.' },
  },
  {
    clave: 'ventajas',
    titulo: 'Ventajas',
    opciones: [
      ['abierto', 'Los socios las ven debajo de su carnet.'],
      ['cerrado', 'Nadie las ve ni se anuncian.'],
    ],
    alCerrar: 'Los socios dejarán de verlas debajo de su carnet.',
    aviso: { cerrado: 'Las ventajas están cerradas: los socios no las ven. Puedes preparar el contenido.' },
  },
  {
    clave: 'pasaporte',
    titulo: 'Pasaporte',
    opciones: [],
    alCerrar: 'Nadie verá su historial ni sus diplomas. Si es por una incidencia, usa «En pausa».',
    aviso: {
      cerrado: 'El Pasaporte está cerrado: los corredores no lo ven. Puedes resolver lo que quede pendiente.',
      pausa: 'El Pasaporte está en pausa: no llegan solicitudes ni respuestas nuevas. Aquí todo sigue funcionando.',
    },
  },
  {
    clave: 'entrenamientos',
    titulo: 'Entrenamientos',
    opciones: [
      ['abierto', 'Las quedadas y la biblioteca de rutas funcionan con normalidad.'],
      ['pausa', 'Se consulta y se puede cancelar, pero nadie se apunta ni crea o cambia nada.'],
      ['cerrado', `Nadie lo ve: ${NO_SE_VE}.`],
    ],
    alCerrar: 'Quien ya participa dejará de ver lo suyo. Si es por una incidencia, usa «En pausa».',
    aviso: {
      cerrado: 'Entrenamientos está cerrado: nadie ve las quedadas ni las rutas en el área. Puedes preparar el contenido.',
      pausa: 'Entrenamientos está en pausa: nadie puede apuntarse ni crear nada desde el área. Aquí todo sigue funcionando.',
    },
  },
  {
    clave: 'articulos',
    titulo: 'Artículos exclusivos',
    opciones: [
      ['abierto', 'Los socios ven las campañas abiertas y piden sus artículos.'],
      ['pausa', 'Se ven y se puede anular un pedido, pero no se hacen pedidos nuevos.'],
      ['cerrado', `Nadie los ve: ${NO_SE_VE}. Quien pidió algo conserva «Mis pedidos».`],
    ],
    alCerrar: 'Nadie verá los artículos; quien pidió alguno lo sigue encontrando en «Mis pedidos». Si es por una incidencia, usa «En pausa».',
    aviso: {
      cerrado: 'Los artículos exclusivos están cerrados: los socios no los ven. Puedes preparar el contenido.',
      pausa: 'Los artículos exclusivos están en pausa: no entran pedidos nuevos. Aquí todo sigue funcionando.',
    },
  },
  {
    clave: 'asociacion',
    titulo: 'Asociación',
    opciones: [
      ['abierto', 'Cada persona ve el boletín, los documentos y las cuentas que le corresponden.'],
      ['cerrado', `Nadie la ve: ${NO_SE_VE}.`],
    ],
    alCerrar: 'Nadie verá el boletín, los documentos ni las cuentas.',
    aviso: { cerrado: 'La sección de la asociación está cerrada: nadie la ve en el área. Puedes preparar el contenido.' },
  },
];

export const ESTADOS_TEXTO: Record<EstadoModulo, string> = { abierto: 'Abierto', pausa: 'En pausa', cerrado: 'Cerrado' };

const campo = (clave: Exclude<ClaveModulo, 'pasaporte'>): CampoModulo => `${clave}_estado`;

/** Solo los estados, de entre todos los ajustes. */
export function estadosDe(a: EstadosModulos): EstadosModulos {
  const { registro_estado, cuota_estado, ventajas_estado, pasaporte_acceso, pasaporte_en_pausa, entrenamientos_estado, articulos_estado, asociacion_estado } = a;
  return { registro_estado, cuota_estado, ventajas_estado, pasaporte_acceso, pasaporte_en_pausa, entrenamientos_estado, articulos_estado, asociacion_estado };
}

export function estadoDe(e: EstadosModulos, clave: ClaveModulo): EstadoModulo {
  if (clave !== 'pasaporte') return e[campo(clave)];
  if (e.pasaporte_acceso === 'cerrado') return 'cerrado';
  return e.pasaporte_en_pausa ? 'pausa' : 'abierto';
}

/** El cambio de una opción; el Pasaporte tiene los suyos. */
export function conEstado(e: EstadosModulos, clave: Exclude<ClaveModulo, 'pasaporte'>, estado: EstadoModulo): EstadosModulos {
  return { ...e, [campo(clave)]: estado };
}

export type Retirada = { clave: ClaveModulo; titulo: string; estado: Exclude<EstadoModulo, 'abierto'>; texto: string };

/** Lo que se cierra o se pone en pausa, y a qué afecta: se confirma antes de guardar (FR-026). */
export function retiradas(antes: EstadosModulos, ahora: EstadosModulos): Retirada[] {
  return MODULOS_PANEL.flatMap((m) => {
    const estado = estadoDe(ahora, m.clave);
    if (estado === 'abierto' || estado === estadoDe(antes, m.clave)) return [];
    const pausa = m.clave === 'pasaporte' ? PAUSA_PASAPORTE : (m.opciones.find(([e]) => e === 'pausa')?.[1] ?? '');
    return [{ clave: m.clave, titulo: m.titulo, estado, texto: estado === 'pausa' ? pausa : m.alCerrar }];
  });
}

/** De qué módulo es cada sección del panel. Las demás no dependen de ninguno. */
export const MODULO_DE_SECCION: Partial<Record<SeccionArea['ruta'], ClaveModulo>> = {
  cuentas: 'registro',
  planes: 'cuota',
  ventajas: 'ventajas',
  campanas: 'articulos',
  pedidos: 'articulos',
  publicaciones: 'asociacion',
  vinculaciones: 'pasaporte',
  quedadas: 'entrenamientos',
  rutas: 'entrenamientos',
  organizadores: 'entrenamientos',
};

/** Lo que se dice en la sección; nulo si su módulo está abierto. */
export function avisoDeModulo(e: EstadosModulos, clave: ClaveModulo): string | null {
  const estado = estadoDe(e, clave);
  const modulo = MODULOS_PANEL.find((m) => m.clave === clave);
  return estado === 'abierto' ? null : (modulo?.aviso[estado] ?? null);
}
