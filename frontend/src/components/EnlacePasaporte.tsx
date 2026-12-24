/**
 * Enlace al Pasaporte en el aviso final de las clasificaciones (feature 019, US9; FR-041).
 *
 * Solo con el área encendida y el Pasaporte abierto (en pausa no se puede vincular, 025): si no, o mientras no se sabe, no se pinta nada
 * y la página queda como siempre. Comparte la consulta de la cabecera (R18). Sin sesión, el área
 * lleva al acceso y vuelve al Pasaporte.
 */
import { useEffect, useState } from 'react';
import { RUTA_PASAPORTE } from '@/area/lib/inicio';
import { ENLACE_PASAPORTE, PREGUNTA_PASAPORTE } from '@/area/lib/rotulos';
import { consultarSesion } from '@/area/lib/sesion';

export function TextoPasaporte({ abierto }: { abierto: boolean }) {
  if (!abierto) return null;
  return (
    <>
      {' '}
      {PREGUNTA_PASAPORTE}{' '}
      <a className="text-link" href={RUTA_PASAPORTE}>
        {ENLACE_PASAPORTE}
      </a>
    </>
  );
}

export default function EnlacePasaporte() {
  const [abierto, setAbierto] = useState(false);
  useEffect(() => {
    let vivo = true;
    void consultarSesion().then((estado) => {
      if (vivo) setAbierto(Boolean(estado?.activa && estado.modulos.pasaporte === 'abierto'));
    });
    return () => {
      vivo = false;
    };
  }, []);
  return <TextoPasaporte abierto={abierto} />;
}
