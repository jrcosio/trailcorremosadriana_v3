/**
 * El estado de los módulos dentro de las pantallas del área (feature 025 · US6, research R5).
 * `Area.tsx` lo pone; fuera de ella (el panel o una prueba) todo cuenta como abierto.
 */
import { createContext, useContext, type ReactNode } from 'react';
import { CirclePause } from 'lucide-react';
import { TODO_ABIERTO, type ClaveModulo, type Modulos } from '../lib/modulos';
import { textoPausa, type ModuloConPantallas } from '../lib/textosModulos';

const Todos = createContext<Modulos>(TODO_ABIERTO);
const DeLaPantalla = createContext<ModuloConPantallas | null>(null);

export function ConModulos({ modulos, pantalla = null, children }: { modulos: Modulos; pantalla?: ModuloConPantallas | null; children: ReactNode }) {
  return (
    <Todos.Provider value={modulos}>
      <DeLaPantalla.Provider value={pantalla}>{children}</DeLaPantalla.Provider>
    </Todos.Provider>
  );
}

export function useModulos(): Modulos {
  return useContext(Todos);
}

/** En pausa se consulta y se sale, pero no se ofrece nada nuevo (FR-021). */
export function useEnPausa(clave: ClaveModulo): boolean {
  return useModulos()[clave] === 'pausa';
}

/** Encabeza cada pantalla de un módulo en pausa: se sabe antes de rellenar nada. */
export function AvisoPausa() {
  const modulos = useModulos();
  const pantalla = useContext(DeLaPantalla);
  if (pantalla === null || modulos[pantalla] !== 'pausa') return null;
  return (
    <p className="info-bar area-aviso">
      <CirclePause size={18} aria-hidden="true" />
      <span>{textoPausa(pantalla)}</span>
    </p>
  );
}
