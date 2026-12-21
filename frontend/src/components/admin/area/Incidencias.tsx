/**
 * Incidencias del panel (feature 015 · US8 (research R18): lista con filtro de estado y «Resolver» con una nota). Provisional en la base.
 */
export default function Incidencias({ onSinSesion }: { onSinSesion: () => void }) {
  void onSinSesion;
  return (
    <section className="admin-card">
      <div className="admin-card-head">
        <h3>Incidencias</h3>
      </div>
    </section>
  );
}
