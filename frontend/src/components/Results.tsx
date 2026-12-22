import { useState } from 'react';
import { ChevronRight, Mountain, ShieldCheck, Trophy } from 'lucide-react';
import type { SiteData } from '@/lib/data';
import { classificationRaces, visibleClassifications } from '@/lib/classifications';
import ClassificationTable from './ClassificationTable';
import EnlacePasaporte from './EnlacePasaporte';
const SIN_FILAS: never[] = [];
export default function Results({ d, anio }: { d: SiteData; anio?: string }) {
  const [year, setYear] = useState(anio && /^20\d\d$/.test(anio) ? anio : ''), [race, setRace] = useState('');
  const results = visibleClassifications(d.results), races = classificationRaces(d.races);
  const options = [...new Map([...races.map(r => [r.id, r.title] as const), ...results.map(r => [r.raceId, r.race] as const)]).entries()];
  const shown = results.filter(r => (!year || r.year === year) && (!race || r.raceId === race)).sort((a, b) => b.year.localeCompare(a.year));
  return <><div className="page-head"><div className="container"><div className="breadcrumb"><a href="/">Inicio</a><ChevronRight size={14}/><span>CLASIFICACIONES</span></div><span className="eyebrow">CLASIFICACIONES</span><h1>Cada esfuerzo cuenta.</h1><p>Resultados oficiales por carrera y edición. Encuentra tu dorsal y vuelve a la meta.</p></div><Mountain className="head-mountain" size={230}/></div><section className="container section"><div className="filters"><label>Edición<select value={year} onChange={e => setYear(e.target.value)}><option value="">Todas</option>{[...new Set(results.map(r => r.year))].sort().reverse().map(y => <option key={y}>{y}</option>)}</select></label><label>Carrera<select value={race} onChange={e => setRace(e.target.value)}><option value="">Todas</option>{options.map(([id, title]) => <option key={id} value={id}>{title}</option>)}</select></label></div>{shown.length ? shown.map(r => <article className="classification-card" key={r.id}><header><span className="eyebrow">EDICIÓN {r.year} · {r.race}</span><h2>{r.title}</h2><p>{r.participants ?? r.rows?.length ?? 0} participantes</p></header><ClassificationTable key={r.id} classificationId={r.id} rows={r.rows ?? SIN_FILAS} label={`${r.race} ${r.year}`} /></article>) : <div className="empty-state"><Trophy size={35} /><h2>{results.length ? 'No hay resultados para estos filtros.' : 'La meta también estará aquí.'}</h2><p>{results.length ? 'Selecciona otra carrera o edición.' : 'La organización publicará aquí las clasificaciones oficiales de cada carrera.'}</p></div>}<div className="info-bar"><ShieldCheck /><p>Solo se muestran resultados publicados por la organización.<EnlacePasaporte /></p></div></section></>;
}
