/**
 * Ficha del pago del panel (feature 015 · US7 (research R18): datos, referencias de Stripe, anualidad, avisos e incidencias, sin escritura). Provisional en la base.
 */
export default function FichaPago({ id, onSinSesion }: { id: string; onSinSesion: () => void }) {
  void onSinSesion;
  void id;
  return (
    <section className="admin-card">
      <div className="admin-card-head">
        <h3>Ficha del pago</h3>
      </div>
    </section>
  );
}
