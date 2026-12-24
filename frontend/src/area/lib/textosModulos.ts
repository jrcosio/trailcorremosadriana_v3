/** Cómo se explica en el área que un módulo está cerrado o en pausa (feature 025 · US6). */
import type { ClaveModulo } from './modulos';

type Pantallas = { titulo: string; inicio: string; cerrado: string; pausa?: string; volver?: string };

/** Los que tienen pantallas propias: qué se dice al llegar a una por su dirección. */
export const MODULOS_AREA = {
  entrenamientos: {
    titulo: 'Entrenamientos',
    inicio: '/area-penasagra/entrenamientos',
    cerrado: 'Aquí verás las próximas quedadas de la asociación y su biblioteca de rutas.',
    pausa: 'Los entrenamientos están en pausa. Puedes consultar lo que ya hay y cancelar tu plaza, pero no apuntarte ni crear nada por ahora.',
    volver: 'Volver a Entrenamientos',
  },
  pasaporte: {
    titulo: 'Pasaporte',
    inicio: '/area-penasagra/pasaporte',
    cerrado: 'Aquí podrás reunir tus participaciones en el Trail Peñasagra y descargar tus diplomas.',
    pausa: 'El Pasaporte está en pausa. Puedes consultar tu historial y descargar tus diplomas, pero no enviar solicitudes ni respuestas por ahora.',
    volver: 'Volver al Pasaporte',
  },
  articulos: {
    titulo: 'Artículos exclusivos',
    inicio: '/area-penasagra/articulos-exclusivos',
    cerrado: 'Aquí verás los artículos de la asociación para sus socios.',
    pausa: 'Los artículos exclusivos están en pausa. Puedes verlos y anular un pedido, pero no hacer pedidos nuevos por ahora.',
  },
  asociacion: {
    titulo: 'Asociación',
    inicio: '/area-penasagra/asociacion',
    cerrado: 'Aquí encontrarás el boletín, la documentación y las cuentas de la asociación.',
  },
} as const satisfies Partial<Record<ClaveModulo, Pantallas>>;

export type ModuloConPantallas = keyof typeof MODULOS_AREA;
/** Los que tienen pantallas solo para crear algo, que en pausa no se abren. */
export type ModuloConAltas = 'entrenamientos' | 'pasaporte';

export const TEXTOS_MODULOS = {
  enPausa: 'En pausa',
  registroCerrado: 'Ahora mismo no se pueden crear cuentas nuevas',
  registroCerradoTexto: 'Si ya tienes una cuenta, puedes entrar como siempre.',
} as const;

export function textoPausa(clave: ModuloConPantallas): string {
  const modulo: Pantallas = MODULOS_AREA[clave];
  return modulo.pausa ?? '';
}

/**
 * Si el rechazo del servidor es por el estado del módulo, que pudo cambiar con la página abierta.
 * Reconoce sus frases (`services/modulos.py`; `tests/test_modulos.py` comprueba que encajan).
 */
export function esDeModulo(mensaje: string | undefined): boolean {
  return /en pausa|disponibles? próximamente/.test(mensaje ?? '');
}
