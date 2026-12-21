/**
 * Cuotas y pagos del panel (feature 015 · US7 (research R18): listado con filtros, alerta de incidencia y exportación). Provisional en la base.
 */
export default function Pagos({ onSinSesion }: { onSinSesion: () => void }) {
  void onSinSesion;
  return (
    <section className="admin-card">
      <div className="admin-card-head">
        <h3>Cuotas y pagos</h3>
      </div>
    </section>
  );
}
