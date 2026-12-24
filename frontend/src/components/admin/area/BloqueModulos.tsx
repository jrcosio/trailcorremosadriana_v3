/**
 * «Módulos», en los ajustes del área (feature 025 · US6, FR-018 y FR-026): abrir, poner en pausa o
 * cerrar cada parte, con lo que supone cada estado, y la confirmación de lo que se cierra.
 */
import type { ReactNode } from 'react';
import type { AccesoPasaporte } from '@/area/lib/pasaporte';
import { Confirmacion } from './ConfirmarEnvio';
import { conEstado, ESTADOS_TEXTO, MODULOS_PANEL, PAUSA_PASAPORTE, type EstadosModulos, type Retirada } from './lib/modulos';

/** Quién usa el Pasaporte, y qué supone (feature 019, FR-001 a FR-003). */
export const ACCESOS_PASAPORTE: readonly [AccesoPasaporte, string, string][] = [
  ['cuentas', 'Abierto a todas las cuentas', 'Cualquier corredor con el correo verificado, sea socio o no.'],
  ['socios', 'Solo para socios', 'Quien ha sido socio consulta su historial y sus diplomas; para pedir más, su membresía tiene que estar activa.'],
  ['cerrado', 'Cerrado', 'Nadie lo ve: en el área dice «Disponible próximamente». Lo ya vinculado se conserva.'],
];

type PropsOpcion = { grupo: string; valor: string; titulo: string; texto: string; elegida: boolean; onElegir: () => void };

function Opcion({ grupo, valor, titulo, texto, elegida, onElegir }: PropsOpcion) {
  return (
    <label>
      <input type="radio" name={`ajustes-${grupo}`} value={valor} checked={elegida} onChange={onElegir} />
      <span>
        <strong>{titulo}</strong>
        <small>{texto}</small>
      </span>
    </label>
  );
}

function Grupo({ clave, titulo, children }: { clave: string; titulo: string; children: ReactNode }) {
  return (
    <fieldset id={`ajustes-${clave}`} className="area-admin-reenviables area-admin-acceso area-admin-modulo">
      <legend>{titulo}</legend>
      {children}
    </fieldset>
  );
}

export default function BloqueModulos({ estados: e, onCambio }: { estados: EstadosModulos; onCambio: (e: EstadosModulos) => void }) {
  return (
    <section id="modulos" className="admin-card" aria-labelledby="ajustes-modulos">
      <h3 id="ajustes-modulos">Módulos</h3>
      <p>Qué partes del Área Peñasagra se pueden usar. El cambio vale desde que se guarda. El panel funciona igual en todos los casos.</p>
      {MODULOS_PANEL.map(({ clave, titulo, opciones }) =>
        clave === 'pasaporte' ? (
          <Grupo key={clave} clave={clave} titulo={titulo}>
            {ACCESOS_PASAPORTE.map(([valor, nombre, texto]) => (
              <Opcion key={valor} grupo={clave} valor={valor} titulo={nombre} texto={texto} elegida={e.pasaporte_acceso === valor} onElegir={() => onCambio({ ...e, pasaporte_acceso: valor })} />
            ))}
            <label className="area-admin-pausa">
              <input
                type="checkbox"
                id="ajustes-pasaporte-pausa"
                checked={e.pasaporte_en_pausa}
                disabled={e.pasaporte_acceso === 'cerrado'}
                onChange={(ev) => onCambio({ ...e, pasaporte_en_pausa: ev.target.checked })}
              />
              <span>
                <strong>{ESTADOS_TEXTO.pausa}</strong>
                <small>{PAUSA_PASAPORTE}</small>
              </span>
            </label>
          </Grupo>
        ) : (
          <Grupo key={clave} clave={clave} titulo={titulo}>
            {opciones.map(([estado, texto]) => (
              <Opcion key={estado} grupo={clave} valor={estado} titulo={ESTADOS_TEXTO[estado]} texto={texto} elegida={e[`${clave}_estado`] === estado} onElegir={() => onCambio(conEstado(e, clave, estado))} />
            ))}
          </Grupo>
        ),
      )}
    </section>
  );
}

export function ConfirmarModulos({ cambios, enviando, onConfirmar, onCerrar }: { cambios: Retirada[]; enviando: boolean; onConfirmar: () => void; onCerrar: () => void }) {
  return (
    <Confirmacion titulo="¿Aplicar los cambios?" enviando={enviando} boton="Aplicar los cambios" haciendo="Guardando…" volver="Cancelar" onConfirmar={onConfirmar} onCerrar={onCerrar}>
      <ul className="area-admin-retiradas">
        {cambios.map((c) => (
          <li key={c.clave}>
            <strong>
              {c.titulo}: pasa a «{ESTADOS_TEXTO[c.estado]}».
            </strong>{' '}
            {c.texto}
          </li>
        ))}
      </ul>
    </Confirmacion>
  );
}
