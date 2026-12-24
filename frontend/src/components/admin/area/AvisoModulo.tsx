/**
 * En cada sección del panel, que su módulo está cerrado o en pausa (feature 025 · US6, FR-025): se
 * puede preparar todo, pero conviene saber que nadie lo ve todavía. Si no se puede consultar, no
 * dice nada: la sección ya cuenta su propio error.
 */
import { CirclePause, LockKeyhole } from 'lucide-react';
import type { ClaveModulo } from '@/area/lib/modulos';
import { RUTA_AJUSTES } from './Ajustes';
import { useDatosPanel } from './comun';
import type { AjustesPanel } from './lib/api';
import { avisoDeModulo, estadoDe, type EstadosModulos } from './lib/modulos';

export function VistaAvisoModulo({ estados, clave }: { estados: EstadosModulos; clave: ClaveModulo }) {
  const texto = avisoDeModulo(estados, clave);
  if (!texto) return null;
  const Icono = estadoDe(estados, clave) === 'pausa' ? CirclePause : LockKeyhole;
  return (
    <p className="area-admin-alerta-bloque area-admin-aviso-modulo">
      <Icono size={16} aria-hidden="true" />
      <span>
        {texto} <a href={`${RUTA_AJUSTES}#modulos`}>Cambiarlo en los ajustes</a>
      </span>
    </p>
  );
}

export default function AvisoModulo({ clave }: { clave: ClaveModulo }) {
  const { estado } = useDatosPanel<AjustesPanel>('/api/admin/area/ajustes', null);
  return estado.tipo === 'ok' ? <VistaAvisoModulo estados={estado.datos} clave={clave} /> : null;
}
