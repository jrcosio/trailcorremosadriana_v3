/**
 * Mis pagos (Feature 015 · US5 (research R17): historial de pagos con su estado y su recibo. Provisional en la base.)
 */
import { CabeceraArea, CuerpoArea } from '../componentes/Pagina';

export default function MisPagos() {
  return (
    <>
      <CabeceraArea titulo="Mis pagos" miga="Mis pagos" />
      <CuerpoArea>{null}</CuerpoArea>
    </>
  );
}
