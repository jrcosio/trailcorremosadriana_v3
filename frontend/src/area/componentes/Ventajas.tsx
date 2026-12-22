/**
 * Ventajas agrupadas por empresa (feature 018, FR-019–FR-021). Las pinta el inicio del socio y la
 * vista previa del panel: así la asociación ve exactamente lo que verá el socio (research R13).
 *
 * El detalle es un `<details>` nativo: se abre con el teclado y lo entienden los lectores de
 * pantalla sin código propio. Todos los textos se pintan como texto, con sus saltos de línea.
 */
import { useState } from 'react';
import { ExternalLink, Eye, EyeOff } from 'lucide-react';
import { enlaceTelefono, textoHasta, textoVigencia, type EmpresaSocio, type VentajaSocio } from '../lib/ventajas';
import { TEXTOS } from '../lib/textos';

/** El código no se ve hasta pulsar: el carnet se enseña en el mostrador (FR-021). */
export function CodigoVentaja({ codigo, visible, onCambiar }: { codigo: string; visible: boolean; onCambiar: () => void }) {
  return (
    <div className="area-ventaja-codigo">
      <button type="button" className="button secondary" onClick={onCambiar}>
        {visible ? <EyeOff size={16} aria-hidden="true" /> : <Eye size={16} aria-hidden="true" />} {visible ? TEXTOS.ocultarCodigo : TEXTOS.verCodigo}
      </button>
      <p role="status">
        {visible && (
          <>
            {TEXTOS.tuCodigo}: <code>{codigo}</code>
          </>
        )}
      </p>
    </div>
  );
}

function Codigo({ codigo }: { codigo: string }) {
  const [visible, setVisible] = useState(false);
  return <CodigoVentaja codigo={codigo} visible={visible} onCambiar={() => setVisible(!visible)} />;
}

function DetalleVentaja({ v, empresa }: { v: VentajaSocio; empresa: EmpresaSocio }) {
  return (
    <div className="area-ventaja-detalle">
      {v.descripcion && <p className="area-texto-libre">{v.descripcion}</p>}
      {v.codigo && <Codigo codigo={v.codigo} />}
      <dl>
        <div>
          <dt>{TEXTOS.condiciones}</dt>
          <dd className="area-texto-libre">{v.condiciones}</dd>
        </div>
        <div>
          <dt>{TEXTOS.vigencia}</dt>
          <dd>{textoVigencia(v.desde, v.hasta)}</dd>
        </div>
        {v.ambito && (
          <div>
            <dt>{TEXTOS.dondeSeAplica}</dt>
            <dd>{v.ambito}</dd>
          </div>
        )}
        {empresa.direccion && (
          <div>
            <dt>{TEXTOS.direccion}</dt>
            <dd>{empresa.direccion}</dd>
          </div>
        )}
        {empresa.telefono && (
          <div>
            <dt>{TEXTOS.telefono}</dt>
            <dd>
              <a href={enlaceTelefono(empresa.telefono)}>{empresa.telefono}</a>
            </dd>
          </div>
        )}
        {empresa.correo && (
          <div>
            <dt>{TEXTOS.correo}</dt>
            <dd>
              <a href={`mailto:${empresa.correo}`}>{empresa.correo}</a>
            </dd>
          </div>
        )}
        {empresa.descripcion && (
          <div>
            <dt>{TEXTOS.sobreLaEmpresa}</dt>
            <dd className="area-texto-libre">{empresa.descripcion}</dd>
          </div>
        )}
      </dl>
    </div>
  );
}

/** `abiertas`: la vista previa del panel enseña el detalle sin tener que pulsar. */
export default function Ventajas({ empresas, abiertas = false }: { empresas: EmpresaSocio[]; abiertas?: boolean }) {
  return (
    <ul className="area-ventajas-empresas">
      {empresas.map((e) => (
        <li key={e.id}>
          <div className="area-ventajas-empresa">
            {/* El nombre va al lado: la imagen es decorativa, y si no carga no falta nada. */}
            <img src={e.logo} alt="" loading="lazy" />
            <h3>{e.nombre}</h3>
            {e.web && (
              <a className="text-link" href={e.web} target="_blank" rel="noopener noreferrer" aria-label={`${TEXTOS.verWeb}: ${e.nombre} (${TEXTOS.otraPestana})`}>
                {TEXTOS.verWeb} <ExternalLink size={14} aria-hidden="true" />
              </a>
            )}
          </div>
          <ul className="area-ventajas-lista">
            {e.ventajas.map((v) => (
              <li key={v.id}>
                <details open={abiertas || undefined}>
                  <summary>
                    {v.imagen && <img src={v.imagen} alt="" loading="lazy" />}
                    <span className="area-ventaja-resumen">
                      <strong>{v.titulo}</strong>
                      <span className="area-ventaja-valor">{v.valor}</span>
                      <small>{textoHasta(v.hasta)}</small>
                    </span>
                  </summary>
                  <DetalleVentaja v={v} empresa={e} />
                </details>
              </li>
            ))}
          </ul>
        </li>
      ))}
    </ul>
  );
}
