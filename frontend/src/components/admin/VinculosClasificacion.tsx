/**
 * Avisos del Pasaporte en Clasificaciones (feature 019 · US6, FR-039, research R19): cuántas
 * vinculaciones hay en revisión, y qué pasa si se sustituye o se borra una clasificación con
 * resultados vinculados. Con el área apagada, sin vinculaciones o si falla, no pinta nada.
 */
import { useCallback, useEffect, useState } from 'react';
import { apiFetch } from '@/lib/api';

export type RecuentoVinculos = { en_revision: number; vigentes: Record<string, number> };
const NINGUNO: RecuentoVinculos = { en_revision: 0, vigentes: {} };

export function useVinculos(activa: boolean) {
  const [recuento, setRecuento] = useState<RecuentoVinculos>(NINGUNO);
  const cargar = useCallback(async () => {
    if (!activa) return;
    try {
      const r = await apiFetch('/api/admin/area/vinculos-resultado');
      if (r.ok) setRecuento((await r.json()) as RecuentoVinculos);
    } catch {
      // Es un aviso de más: si no llega, la clasificación se edita igual.
    }
  }, [activa]);
  useEffect(() => {
    void cargar();
  }, [cargar]);
  return { recuento, cargar };
}

export function AvisoEnRevision({ cuantas }: { cuantas: number }) {
  if (!cuantas) return null;
  return (
    <p className="info-bar aviso-vinculos" role="status">
      <span>
        {cuantas === 1 ? 'Hay 1 resultado del Pasaporte que hay que volver a comprobar' : `Hay ${cuantas} resultados del Pasaporte que hay que volver a comprobar`} porque su clasificación ha cambiado. <a href="/admin/area-penasagra/vinculaciones?situacion=en_revision">Revisarlos</a>
      </span>
    </p>
  );
}

const cuantos = (n: number) => (n === 1 ? '1 resultado vinculado a un Pasaporte' : `${n} resultados vinculados a un Pasaporte`);
const consecuencia = (n: number) => (n === 1 ? 'dejará de contar y no tendrá diploma hasta que lo vuelvas a comprobar' : 'dejarán de contar y no tendrán diploma hasta que los vuelvas a comprobar');

/** Antes de sustituir el CSV o de cambiar la carrera o la edición. */
export function AvisoAlSustituir({ vigentes = 0 }: { vigentes?: number }) {
  if (!vigentes) return null;
  return (
    <p className="info-bar wide">
      <span>
        Esta clasificación tiene {cuantos(vigentes)}. Si importas otro CSV o cambias la carrera o la edición, {consecuencia(vigentes)}.
      </span>
    </p>
  );
}

export function AvisoAlBorrar({ vigentes = 0 }: { vigentes?: number }) {
  if (!vigentes) return null;
  return (
    <p>
      Tiene {cuantos(vigentes)}: {consecuencia(vigentes)} en otra clasificación de la misma carrera y edición.
    </p>
  );
}
