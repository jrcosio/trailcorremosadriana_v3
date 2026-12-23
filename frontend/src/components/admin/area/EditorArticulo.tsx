/**
 * Un artículo de la campaña (feature 022 · US1, FR-004 y FR-006). Los pedidos ya hechos conservan el
 * nombre, el precio y la variante con los que se hicieron.
 */
import { useEffect, useRef } from 'react';
import Campo, { AreaTexto, Casilla, Selector } from '@/area/componentes/Campo';
import { useEnvio } from '@/area/componentes/envio';
import { ErrorFormulario } from '@/area/componentes/Pagina';
import type { Modalidad } from '@/area/lib/articulos';
import type { Resultado } from './lib/api';
import { ARTICULO_VACIO, campoDeArticulo, CAMPOS_ARTICULO, cuerpoArticulo, datosDeArticulo, LIMITES, validarArticulo, type ArticuloPanel, type CuerpoArticulo } from './lib/articulos';
import CampoImagen from './CampoImagen';

type Props = {
  /** Nulo: uno nuevo. */
  articulo: ArticuloPanel | null;
  onGuardar: (cuerpo: CuerpoArticulo) => Promise<Resultado<unknown>>;
  onCerrar: () => void;
  onRecargar?: () => void;
  onSinSesion: () => void;
};

export default function EditorArticulo({ articulo: a, onGuardar, onCerrar, onRecargar, onSinSesion }: Props) {
  const nuevo = a === null;
  const titulo = useRef<HTMLHeadingElement>(null);
  useEffect(() => titulo.current?.focus(), []);
  const { datos, errores, fallo, enviando, ocupado, setOcupado, cambiar, ponerError, texto, alEnviar } = useEnvio(
    { inicial: a ? datosDeArticulo(a) : ARTICULO_VACIO, nueva: nuevo, volver: '', onGuardar },
    { id: (c) => `articulo-${c}`, campos: CAMPOS_ARTICULO, validar: validarArticulo, cuerpo: cuerpoArticulo, campoDe: campoDeArticulo },
  );
  return (
    <form className="admin-card area-admin-formulario" noValidate onSubmit={alEnviar} aria-busy={enviando || undefined} aria-labelledby="articulo-editor">
      <h3 id="articulo-editor" ref={titulo} tabIndex={-1}>
        {a ? `Editar «${a.nombre}»` : 'Artículo nuevo'}
      </h3>
      {a !== null && a.pedidos > 0 && <p>Los pedidos ya hechos conservan el nombre, el precio y la variante con los que se hicieron.</p>}
      <Campo etiqueta="Nombre" required maxLength={LIMITES.nombre} {...texto('nombre')} />
      <CampoImagen
        id="articulo-foto"
        etiqueta="Foto"
        valor={datos.foto}
        error={errores.foto}
        onCambio={(foto) => {
          cambiar('foto', foto);
          ponerError('foto', '');
        }}
        onSubiendo={setOcupado}
        onSinSesion={onSinSesion}
      />
      <AreaTexto etiqueta="Descripción" opcional rows={3} maxLength={LIMITES.descripcionArticulo} {...texto('descripcion')} />
      <div className="area-pareja">
        <Selector id="articulo-modalidad" etiqueta="Modalidad" required value={datos.modalidad} error={errores.modalidad} onChange={(e) => cambiar('modalidad', e.target.value as Modalidad | '')}>
          <option value="">Elige una</option>
          <option value="gratis">Gratis para los socios</option>
          <option value="de_pago">De pago</option>
        </Selector>
        {datos.modalidad === 'de_pago' && <Campo etiqueta="Precio en euros" required inputMode="decimal" maxLength={8} ayuda="El precio final, desde 0,50 €. Por ejemplo, 25 o 12,50." {...texto('precio')} />}
      </div>
      <AreaTexto etiqueta="Variantes" opcional rows={4} ayuda="Una por línea: tallas, colores… Vacío, no hay que elegir ninguna." {...texto('variantes')} />
      <Campo etiqueta="Orden" opcional={nuevo} inputMode="numeric" maxLength={4} ayuda={nuevo ? 'Primero, los números más bajos. Vacío, va el último.' : 'Primero, los números más bajos.'} {...texto('orden')} />
      <Casilla id="articulo-se_ofrece" etiqueta="Se ofrece a los socios" ayuda="Sin marcar, no sale en el catálogo ni se puede pedir. Los pedidos ya hechos siguen adelante." checked={datos.se_ofrece} error={errores.se_ofrece} onChange={(e) => cambiar('se_ofrece', e.target.checked)} />
      <ErrorFormulario mensaje={fallo?.mensaje ?? ''} />
      <div className="area-enlaces area-envio">
        <button type="submit" className="button" disabled={enviando || ocupado}>
          {enviando ? 'Guardando…' : nuevo ? 'Añadir el artículo' : 'Guardar el artículo'}
        </button>
        {fallo?.recargar && onRecargar && (
          <button type="button" className="button secondary" onClick={onRecargar}>
            Recargar los datos
          </button>
        )}
        <button type="button" className="button secondary" onClick={onCerrar} disabled={enviando}>
          Volver sin guardar
        </button>
      </div>
    </form>
  );
}
