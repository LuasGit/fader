'use client';

import { useEffect, useState, type FormEvent } from 'react';
import { api, roleLabels } from './workflow';

type TaskAudit = {
  id: number; ticket: number; flujo: string; nombre_flujo: string; version: number; proceso: string;
  descripcion: string; rol: string; actor: string | null; iniciador: string; creada: string;
  atendida: string | null; destino: string | null; respuesta: boolean | null;
};
type ChangeAudit = {
  id: number; fecha: string; actor: string; rol: string; accion: string; recurso: string;
  referencia: string; version: number | null;
};
type AuditPage = { registros: (TaskAudit | ChangeAudit)[]; total: number; pagina: number; limite: number };
type Mode = 'tareas' | 'cambios';
type Filters = Record<string, string>;

const labels: Record<string, string> = {
  registrar: 'Equipo registrado', publicar: 'Flujo publicado', versionar: 'Versión publicada',
  archivar: 'Flujo archivado', eliminar: 'Flujo eliminado',
  crear_usuario: 'Usuario creado', editar_usuario: 'Usuario actualizado', desactivar_usuario: 'Usuario desactivado',
};
const initialQuery = { filters: {} as Filters, page: 1 };

export function Audit({ refresh, formatDate }: { refresh: number; formatDate: (value: string) => string }) {
  const [mode, setMode] = useState<Mode>('tareas');
  const [draft, setDraft] = useState<Filters>({});
  const [query, setQuery] = useState(initialQuery);
  const [results, setResults] = useState<AuditPage>();
  const [flows, setFlows] = useState<{ flujo: string; nombre: string }[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    void api<typeof flows>('/admin/flujos').then(items => { if (active) setFlows(items); }).catch(() => {});
    return () => { active = false; };
  }, [refresh]);

  useEffect(() => {
    let active = true;
    const params = new URLSearchParams(query.filters);
    params.set('pagina', String(query.page));
    setLoading(true);
    setResults(undefined);
    setError('');
    void api<AuditPage>('/admin/auditoria/' + mode + '?' + params).then(data => {
      if (active) setResults(data);
    }).catch((err: Error) => { if (active) setError(err.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [mode, query, refresh]);

  function setField(key: string, value: string) {
    setDraft(current => ({ ...current, [key]: value }));
  }

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setQuery({ filters: Object.fromEntries(Object.entries(draft).filter(([, value]) => value.trim())), page: 1 });
  }

  function changeMode(value: Mode) {
    setMode(value);
    setDraft({});
    setQuery(initialQuery);
    setResults(undefined);
  }

  function filterTicket(ticket: number) {
    const filters = { ticket: String(ticket) };
    setDraft(filters);
    setQuery({ filters, page: 1 });
  }

  const count = results?.total ?? 0;
  return <div className="audit">
    <nav aria-label="Vistas de auditoría" className="audit-nav">
      <button className="secondary" aria-pressed={mode === 'tareas'} onClick={() => changeMode('tareas')}>Trámites</button>
      <button className="secondary" aria-pressed={mode === 'cambios'} onClick={() => changeMode('cambios')}>Cambios administrativos</button>
    </nav>
    <form className="records audit-filters" onSubmit={search}>
      {mode === 'tareas' ? <>
        <label>Ticket<input type="number" min={1} step={1} placeholder="N.º de ticket" value={draft.ticket ?? ''} onChange={event => setField('ticket', event.target.value)} /></label>
        <label>Flujo<select value={draft.flujo ?? ''} onChange={event => setField('flujo', event.target.value)}>
          <option value="">Todos los flujos</option>{flows.map(flow => <option key={flow.flujo} value={flow.flujo}>{flow.nombre}</option>)}
        </select></label>
        <label>Rol<select value={draft.rol ?? ''} onChange={event => setField('rol', event.target.value)}>
          <option value="">Todos los roles</option>{Object.entries(roleLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select></label>
        <label>Estado<select value={draft.estado ?? ''} onChange={event => setField('estado', event.target.value)}>
          <option value="">Todos los estados</option><option value="pendiente">Pendiente</option><option value="atendida">Atendida</option>
        </select></label>
      </> : <label>Recurso<select value={draft.recurso ?? ''} onChange={event => setField('recurso', event.target.value)}>
        <option value="">Todos los recursos</option><option value="flujo">Flujo</option><option value="equipo">Equipo</option><option value="usuario">Usuario</option>
      </select></label>}
      <label>Usuario que actuó<input maxLength={80} value={draft.actor ?? ''} onChange={event => setField('actor', event.target.value)} /></label>
      <label>{mode === 'tareas' ? 'Entrada desde' : 'Desde'}<input type="date" value={draft.desde ?? ''} onChange={event => setField('desde', event.target.value)} /></label>
      <label>{mode === 'tareas' ? 'Entrada hasta' : 'Hasta'}<input type="date" min={draft.desde || undefined} value={draft.hasta ?? ''} onChange={event => setField('hasta', event.target.value)} /></label>
      <div className="audit-actions">
        <button className="primary">Filtrar</button>
        <button className="secondary" type="button" onClick={() => { setDraft({}); setQuery({ ...initialQuery }); }}>Limpiar</button>
      </div>
    </form>
    {error && <p role="alert" className="error">{error}</p>}
    <section className="records" aria-label={mode === 'tareas' ? 'Historial de trámites' : 'Registro administrativo'}>
      {loading ? <p className="list-empty" role="status">Consultando auditoría…</p> : results?.registros.length ? <>
        <div className="audit-scroll" tabIndex={0} aria-label="Tabla desplazable">
          {mode === 'tareas' ? <table className="audit-table">
            <thead><tr><th>Ticket y flujo</th><th>Proceso</th><th>Responsable</th><th>Entrada</th><th>Atención</th><th>Destino</th></tr></thead>
            <tbody>{(results.registros as TaskAudit[]).map(row => <tr key={row.id}>
              <td><button className="audit-link" type="button" aria-label={'Ver recorrido del ticket ' + row.ticket} onClick={() => filterTicket(row.ticket)}>#{row.ticket}</button>
                <strong>{row.nombre_flujo} <span className="audit-meta">v{row.version}</span></strong>
                <span className="audit-meta">Inició {row.iniciador}</span></td>
              <td><span className="ticket-id">{row.proceso}</span><strong>{row.descripcion}</strong></td>
              <td><span>{row.actor ?? 'Sin atender'}</span><span className="audit-meta">{roleLabels[row.rol] ?? row.rol}</span></td>
              <td><time dateTime={row.creada}>{formatDate(row.creada)}</time></td>
              <td>{row.atendida ? <time dateTime={row.atendida}>{formatDate(row.atendida)}</time> : <span className="chip">Pendiente</span>}</td>
              <td>{row.destino ?? '—'}{typeof row.respuesta === 'boolean' && <span className="audit-meta">{row.respuesta ? 'Sí' : 'No'}</span>}</td>
            </tr>)}</tbody>
          </table> : <table className="audit-table audit-changes">
            <thead><tr><th>Acción</th><th>Referencia</th><th>Usuario</th><th>Fecha</th></tr></thead>
            <tbody>{(results.registros as ChangeAudit[]).map(row => <tr key={row.id}>
              <td><strong>{labels[row.accion] ?? row.accion}</strong></td>
              <td><span>{row.referencia}</span>{row.version !== null && <span className="audit-meta">Versión {row.version}</span>}</td>
              <td><strong>{row.actor}</strong><span className="audit-meta">{roleLabels[row.rol] ?? row.rol}</span></td>
              <td><time dateTime={row.fecha}>{formatDate(row.fecha)}</time></td>
            </tr>)}</tbody>
          </table>}
        </div>
        <div className="audit-pagination">
          <span>{(query.page - 1) * results.limite + 1}–{Math.min(query.page * results.limite, count)} de {count}</span>
          <div className="audit-actions">
            <button className="secondary" disabled={query.page === 1} onClick={() => setQuery({ ...query, page: query.page - 1 })}>Anterior</button>
            <button className="secondary" disabled={query.page * results.limite >= count} onClick={() => setQuery({ ...query, page: query.page + 1 })}>Siguiente</button>
          </div>
        </div>
      </> : !error && <p className="list-empty">No hay registros para estos filtros.</p>}
    </section>
  </div>;
}

