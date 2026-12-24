/**
 * Lo que ve quien llega por su dirección a un módulo cerrado, o a una pantalla para crear algo en
 * uno en pausa (feature 025 · US6, FR-020 y FR-021). No se pide nada al servidor.
 */
import Estado from '../componentes/Estado';
import { CabeceraArea, CuerpoArea } from '../componentes/Pagina';
import { RUTA_PEDIDOS, TEXTOS_ARTICULOS } from '../lib/articulos';
import { INICIO_AREA } from '../lib/destino';
import { MODULOS_AREA, TEXTOS_MODULOS, textoPausa, type ModuloConAltas, type ModuloConPantallas } from '../lib/textosModulos';
import { TEXTOS } from '../lib/textos';

export function ModuloCerrado({ clave }: { clave: ModuloConPantallas }) {
  const { titulo, cerrado } = MODULOS_AREA[clave];
  return (
    <>
      <CabeceraArea titulo={titulo} miga={titulo} />
      <CuerpoArea>
        <Estado tipo="vacio" titulo={TEXTOS.disponibleProximamente} mensaje={cerrado}>
          <div className="area-enlaces area-centrado">
            <a className="button" href={INICIO_AREA}>
              {TEXTOS.volverAlInicio}
            </a>
            {/* Lo ya pedido se consulta siempre (FR-024). */}
            {clave === 'articulos' && (
              <a className="button secondary" href={RUTA_PEDIDOS}>
                {TEXTOS_ARTICULOS.verMisPedidos}
              </a>
            )}
          </div>
        </Estado>
      </CuerpoArea>
    </>
  );
}

export function AltaEnPausa({ clave }: { clave: ModuloConAltas }) {
  const { titulo, inicio, volver } = MODULOS_AREA[clave];
  return (
    <>
      <CabeceraArea titulo={titulo} miga={titulo} />
      <CuerpoArea>
        <Estado tipo="vacio" titulo={TEXTOS_MODULOS.enPausa} mensaje={textoPausa(clave)}>
          <a className="button" href={inicio}>
            {volver}
          </a>
        </Estado>
      </CuerpoArea>
    </>
  );
}
