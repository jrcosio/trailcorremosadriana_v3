/**
 * Carnet del socio (feature 014, US2, FR-017–FR-020; lámina 02).
 *
 * Muestra el logotipo, «N.º de socio 0042», el nombre y los apellidos, la modalidad, el estado en
 * palabras, «Válida hasta» en hora peninsular, el QR y «Corremos por Adriana». No usa fórmulas con
 * género porque el género no se guarda (FR-018).
 *
 * El QR llega del servidor como el trazado de un único `<path>` (research R11): se pinta en un
 * `<svg>` propio, sin `innerHTML`, sin estilos en línea y sin recursos externos (CSP). «Ampliar
 * QR» lo muestra grande en el `Dialogo` de la 013 (foco atrapado, Esc y foco devuelto, FR-020).
 */
import { useState } from 'react';
import { Maximize2 } from 'lucide-react';
import { LogoImg } from '@/components/Logo';
import Dialogo from './Dialogo';
import { fechaHoraPeninsular, numeroSocio } from '../lib/formato';
import type { Carnet as DatosCarnet } from '../lib/cuenta';
import { TEXTOS } from '../lib/textos';

type QR = DatosCarnet['qr'];

/** Matriz del QR en blanco y negro, con su zona tranquila incluida en el trazado. */
export function CodigoQR({ qr, clase }: { qr: QR; clase: string }) {
  return (
    <svg className={clase} viewBox={`0 0 ${qr.tamano} ${qr.tamano}`} role="img" aria-label={TEXTOS.codigoQR} shapeRendering="crispEdges">
      <rect width={qr.tamano} height={qr.tamano} fill="#fff" />
      <path d={qr.trazado} fill="#000" />
    </svg>
  );
}

/** Montañas del pie del carnet (lámina 02): decorativas, con los colores en `area.css`. */
function Montes() {
  return (
    <svg className="area-carnet-montes" viewBox="0 0 400 48" preserveAspectRatio="none" aria-hidden="true" focusable="false">
      <path className="area-carnet-monte-fondo" d="M0 30 50 14l45 14 60-22 55 20 50-12 60 18 40-10 40 8v20H0z" />
      <path className="area-carnet-monte-frente" d="M0 40 60 26l55 12 70-16 65 18 55-10 55 12 40-6v12H0z" />
    </svg>
  );
}

/** Marcado del carnet. `ampliado` permite probar el diálogo con `renderToStaticMarkup`. */
export function VistaCarnet({ carnet, ampliado = false, onAmpliar, onCerrar }: { carnet: DatosCarnet; ampliado?: boolean; onAmpliar?: () => void; onCerrar?: () => void }) {
  const nombre = `${carnet.nombre} ${carnet.apellidos}`.trim();
  return (
    <>
      <section className="area-carnet" aria-label={TEXTOS.carnetSocio}>
        <div className="area-carnet-cabecera">
          <span className="area-carnet-logo">
            <LogoImg en="cabecera" />
          </span>
          <p className="area-carnet-numero">
            {TEXTOS.numeroDeSocio} <strong>{numeroSocio(carnet.numero)}</strong>
          </p>
        </div>
        <div className="area-carnet-cuerpo">
          <div className="area-carnet-datos">
            <p className="area-carnet-nombre">{nombre}</p>
            <p className="area-carnet-etiquetas">
              <span className="area-carnet-etiqueta">{carnet.plan.nombre}</span>
              <span className="area-carnet-etiqueta area-carnet-activa">{TEXTOS.activa}</span>
            </p>
            <p className="area-carnet-vigencia">
              {TEXTOS.validaHasta} <time dateTime={carnet.vigente_hasta}>{fechaHoraPeninsular(carnet.vigente_hasta)}</time>
            </p>
          </div>
          <CodigoQR qr={carnet.qr} clase="area-carnet-qr" />
        </div>
        <div className="area-carnet-pie">
          <button type="button" className="button secondary area-carnet-ampliar" onClick={onAmpliar}>
            <Maximize2 aria-hidden="true" />
            {TEXTOS.ampliarQR}
          </button>
          <p className="area-carnet-lema">{TEXTOS.corremosPorAdriana}</p>
        </div>
        <Montes />
      </section>
      <Dialogo abierto={ampliado} titulo={TEXTOS.codigoQR} onCerrar={onCerrar ?? (() => {})}>
        <CodigoQR qr={carnet.qr} clase="area-carnet-qr-grande" />
        <p>{TEXTOS.codigoQRTexto}</p>
        <div className="area-dialogo-botones">
          <button type="button" className="button" onClick={onCerrar}>
            {TEXTOS.cerrar}
          </button>
        </div>
      </Dialogo>
    </>
  );
}

export default function Carnet({ carnet }: { carnet: DatosCarnet }) {
  const [ampliado, setAmpliado] = useState(false);
  return <VistaCarnet carnet={carnet} ampliado={ampliado} onAmpliar={() => setAmpliado(true)} onCerrar={() => setAmpliado(false)} />;
}
