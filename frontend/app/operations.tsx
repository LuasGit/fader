'use client';

import { Archive, ArrowDown, ArrowUp, GitBranch, LockKeyhole, Plus, Trash2, X } from 'lucide-react';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { api, mutate, roleLabels, type Equipment } from './workflow';

type FlowRow = { flujo: string; version: number; nombre: string; protegido: boolean; archivado: boolean };
type Step = { proceso: string; tipo: string; descripcion: string; rol: string; pantalla: string | null;
  pregunta: string | null; si: string | null; no: string | null };
type FlowDetail = FlowRow & { pasos: Step[]; versiones: number[] };
type DraftStep = { key: number; descripcion: string; rol: string; pantalla: string };
type Draft = { flujo: string; nombre: string; rol_inicio: string; resultado: string; pasos: DraftStep[] };

function message(error: unknown) {
  return error instanceof Error ? error.message : 'Vuelve a intentar.';
}

function RoleSelect({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return <select value={value} onChange={event => onChange(event.target.value)}>
    {Object.entries(roleLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
  </select>;
}

export function FlowAdmin({ refresh, onChange }: { refresh: number; onChange: () => void }) {
  const [rows, setRows] = useState<FlowRow[]>([]);
  const [selection, setSelection] = useState<FlowDetail | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const key = useRef(0);
  const activeRequest = useRef(0);

  async function load() {
    setRows(await api<FlowRow[]>('/admin/flujos'));
    setLoaded(true);
  }

  useEffect(() => { void load().catch(err => setError(message(err))); }, [refresh]);

  function close() {
    activeRequest.current++;
    setSelection(null);
    setDraft(null);
    setConfirm(false);
    setError('');
  }

  async function open(slug: string, version?: number) {
    const id = ++activeRequest.current;
    setDraft(null);
    setConfirm(false);
    setError('');
    setNotice('');
    try {
      const item = await api<FlowDetail>('/admin/flujos/' + slug + (version ? '?version=' + version : ''));
      if (activeRequest.current === id) setSelection(item);
    } catch (err) { if (activeRequest.current === id) setError(message(err)); }
  }

  function create() {
    close();
    setNotice('');
    setEditing(false);
    setDraft({ flujo: '', nombre: '', rol_inicio: 'encargado', resultado: 'Trámite completado',
      pasos: [{ key: ++key.current, descripcion: '', rol: 'encargado', pantalla: 'confirmacion' }] });
  }

  function edit(flow: FlowDetail) {
    setEditing(true);
    setConfirm(false);
    setDraft({
      flujo: flow.flujo, nombre: flow.nombre, rol_inicio: flow.pasos.find(step => step.tipo === 'I')?.rol ?? 'encargado',
      resultado: flow.pasos.find(step => step.tipo === 'F')?.descripcion ?? 'Trámite completado',
      pasos: flow.pasos.filter(step => step.tipo === 'P').map(step => ({
        key: ++key.current, descripcion: step.descripcion, rol: step.rol, pantalla: step.pantalla ?? 'confirmacion',
      })),
    });
  }

  function stepChange(index: number, patch: Partial<DraftStep>) {
    setDraft(current => current && {
      ...current, pasos: current.pasos.map((step, position) => index === position ? { ...step, ...patch } : step),
    });
  }

  function move(index: number, distance: number) {
    setDraft(current => {
      if (!current) return current;
      const steps = [...current.pasos];
      const [step] = steps.splice(index, 1);
      steps.splice(index + distance, 0, step);
      return { ...current, pasos: steps };
    });
  }

  async function publish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft) return;
    const { flujo, pasos, ...fields } = draft;
    const payload = { ...fields, pasos: pasos.map(({ descripcion, rol, pantalla }) => ({ descripcion, rol, pantalla })) };
    setBusy(true);
    setError('');
    try {
      const saved = editing
        ? await mutate<FlowRow>('PUT', '/admin/flujos/' + flujo, payload)
        : await mutate<FlowRow>('POST', '/admin/flujos', { flujo, ...payload });
      setDraft(null);
      onChange();
      await Promise.all([open(saved.flujo), load()]);
      setNotice('Versión ' + saved.version + ' publicada.');
    } catch (err) { setError(message(err)); } finally { setBusy(false); }
  }

  async function remove() {
    if (!selection) return;
    setBusy(true);
    setError('');
    try {
      const result = await mutate<{ accion: string }>('DELETE', '/admin/flujos/' + selection.flujo);
      close();
      setNotice(result.accion === 'archivado' ? 'Flujo archivado. Los tickets existentes siguen disponibles.' : 'Flujo eliminado.');
      onChange();
      await load();
    } catch (err) { setError(message(err)); } finally { setBusy(false); }
  }

  const latest = selection && Math.max(...selection.versiones) === selection.version;
  return <>
    <div className="operations-toolbar"><button className="primary" onClick={create} disabled={busy}><Plus size={18} /> Crear flujo</button></div>
    {error && <p className="error" role="alert">{error}</p>}
    {notice && <p className="notice" role="status">{notice}</p>}
    <div className={selection || draft ? 'work-grid with-detail' : 'work-grid'}>
      <div className="records">
        {!loaded && <p className="list-empty">Cargando flujos…</p>}
        {loaded && !rows.length && <p className="list-empty">Todavía no hay flujos.</p>}
        {rows.map(flow => <button key={flow.flujo} className="flow-row" disabled={busy}
          aria-pressed={selection?.flujo === flow.flujo} onClick={() => void open(flow.flujo)}>
          {flow.protegido ? <LockKeyhole size={19} /> : flow.archivado ? <Archive size={19} /> : <GitBranch size={19} />}
          <strong>{flow.nombre}</strong><span>{flow.protegido ? 'Protegido' : flow.archivado ? 'Archivado' : 'Versión ' + flow.version}</span>
        </button>)}
      </div>
      {(selection || draft) && <section className="detail" aria-label={draft ? 'Editor de flujo' : 'Definición del flujo'}>
        <div className="detail-top"><span>{draft ? 'Editor de flujo' : selection?.flujo}</span>
          <button className="icon-button" aria-label="Cerrar detalle" disabled={busy} onClick={close}><X size={19} /></button>
        </div>
        {draft ? <>
          <h2>{editing ? 'Publicar una versión' : 'Crear flujo lineal'}</h2>
          <form className="form-stack" onSubmit={publish}>
            <fieldset disabled={busy} className="editor-fields">
              {!editing && <label>Código del flujo<input value={draft.flujo} onChange={e => setDraft({ ...draft, flujo: e.target.value })} required pattern="[a-z][a-z0-9_]{2,79}" placeholder="revision_inventario" /></label>}
              <label>Nombre del flujo<input value={draft.nombre} onChange={e => setDraft({ ...draft, nombre: e.target.value })} required minLength={2} maxLength={120} /></label>
              <label>Rol que puede iniciarlo<RoleSelect value={draft.rol_inicio} onChange={rol_inicio => setDraft({ ...draft, rol_inicio })} /></label>
              <ol className="step-editor">
                {draft.pasos.map((step, index) => <li key={step.key}>
                  <div className="step-heading"><strong>Paso {index + 1}</strong>
                    <div className="step-actions">
                      <button type="button" className="icon-button" aria-label={'Subir paso ' + (index + 1)} disabled={index === 0} onClick={() => move(index, -1)}><ArrowUp size={17} /></button>
                      <button type="button" className="icon-button" aria-label={'Bajar paso ' + (index + 1)} disabled={index === draft.pasos.length - 1} onClick={() => move(index, 1)}><ArrowDown size={17} /></button>
                      <button type="button" className="icon-button" aria-label={'Quitar paso ' + (index + 1)} disabled={draft.pasos.length === 1} onClick={() => setDraft({ ...draft, pasos: draft.pasos.filter(item => item.key !== step.key) })}><Trash2 size={17} /></button>
                    </div>
                  </div>
                  <label>Acción<input value={step.descripcion} onChange={e => stepChange(index, { descripcion: e.target.value })} required minLength={2} maxLength={120} /></label>
                  <label>Rol responsable<RoleSelect value={step.rol} onChange={rol => stepChange(index, { rol })} /></label>
                  <label>Pantalla<select value={step.pantalla} onChange={e => stepChange(index, { pantalla: e.target.value })}>
                    <option value="confirmacion">Confirmación</option><option value="nota">Nota</option>
                  </select></label>
                </li>)}
              </ol>
              <button type="button" className="secondary" disabled={draft.pasos.length === 50} onClick={() => setDraft({
                ...draft, pasos: [...draft.pasos, { key: ++key.current, descripcion: '', rol: draft.rol_inicio, pantalla: 'confirmacion' }],
              })}><Plus size={17} /> Agregar paso</button>
              <label>Resultado al cerrar<input value={draft.resultado} onChange={e => setDraft({ ...draft, resultado: e.target.value })} required minLength={2} maxLength={120} /></label>
            </fieldset>
            <button className="primary" disabled={busy}>{busy ? 'Publicando…' : 'Publicar'}</button>
          </form>
        </> : selection && <>
          <h2>{selection.nombre}</h2>
          <span className="chip">{selection.protegido ? 'Solo lectura' : selection.archivado ? 'Archivado' : 'Publicado'}</span>
          <div className="version-choice"><label htmlFor="def-version">Versión</label><select id="def-version" value={selection.version} onChange={e => void open(selection.flujo, Number(e.target.value))}>
            {selection.versiones.map(version => <option key={version} value={version}>{version}</option>)}
          </select></div>
          <ol className="definition-list">{selection.pasos.map(step => <li key={step.proceso}>
            <span className="ticket-id">{step.proceso} · {roleLabels[step.rol]}</span>
            <strong>{step.descripcion}</strong>
            {step.si && <span>Sí: {step.si} · No: {step.no}</span>}
          </li>)}</ol>
          {!selection.protegido && latest && <div className="action-row">
            <button className="secondary" disabled={busy} onClick={() => edit(selection)}>{selection.archivado ? 'Crear nueva versión' : 'Editar versión'}</button>
            {!selection.archivado && !confirm && <button className="secondary danger" disabled={busy} onClick={() => setConfirm(true)}>Retirar flujo</button>}
          </div>}
          {confirm && <div className="confirm-box">
            <p>Si tiene tickets se archivará. Si nunca se usó, se eliminará.</p>
            <div className="action-row"><button className="secondary" disabled={busy} onClick={() => setConfirm(false)}>Cancelar</button>
              <button className="secondary danger" disabled={busy} onClick={() => void remove()}>Confirmar retiro</button></div>
          </div>}
        </>}
      </section>}
    </div>
  </>;
}

const conditionLabels: Record<string, string> = {
  disponible: 'Disponible', mantenimiento: 'En mantenimiento', baja: 'Dado de baja', revision: 'En revisión',
};

export function Inventory({ canAdd, refresh }: { canAdd: boolean; refresh: number }) {
  const [rows, setRows] = useState<Equipment[]>([]);
  const [filter, setFilter] = useState('');
  const [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [loaded, setLoaded] = useState(false);
  const load = async () => { setRows(await api<Equipment[]>('/equipos')); setLoaded(true); };

  useEffect(() => { void load().catch(err => setError(message(err))); }, [refresh]);

  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    setBusy(true);
    setError('');
    try {
      await api('/equipos', data);
      setCreating(false);
      await load();
      setNotice('Equipo registrado.');
    } catch (err) { setError(message(err)); } finally { setBusy(false); }
  }

  const query = filter.trim().toLocaleLowerCase('es');
  const matching = rows.filter(row => (row.codigo + ' ' + row.nombre).toLocaleLowerCase('es').includes(query));
  return <>
    <div className="operations-toolbar">
      <label>Buscar equipos<input value={filter} onChange={e => setFilter(e.target.value)} placeholder="Código o nombre" /></label>
      {canAdd && <button className="primary" disabled={busy || creating} onClick={() => { setCreating(true); setNotice(''); }}><Plus size={18} /> Registrar equipo</button>}
    </div>
    {error && <p className="error" role="alert">{error}</p>}
    {notice && <p className="notice" role="status">{notice}</p>}
    <div className={creating ? 'work-grid with-detail' : 'work-grid'}>
      <div className="records">
        <div className="equipment-list">
          <div className="table-label"><span>Equipo</span><span>Estado</span></div>
          {matching.map(row => <div className="equipment-row" key={row.id}>
            <div><span className="ticket-id">{row.codigo}</span><strong>{row.nombre}</strong></div>
            <span className={'chip equipment-status status-' + row.estado}>{conditionLabels[row.estado ?? ''] ?? row.estado}</span>
          </div>)}
          {!matching.length && <p className="list-empty">{!loaded ? 'Cargando inventario…' : query ? 'No hay equipos con esa búsqueda.' : 'No hay equipos registrados.'}</p>}
        </div>
      </div>
      {creating && <section className="detail" aria-label="Registrar equipo">
        <div className="detail-top"><span>Inventario</span><button className="icon-button" aria-label="Cerrar formulario" disabled={busy} onClick={() => setCreating(false)}><X size={19} /></button></div>
        <h2>Registrar equipo</h2>
        <form className="form-stack" onSubmit={add}>
          <label>Código<input name="codigo" required maxLength={40} /></label>
          <label>Nombre<input name="nombre" required minLength={2} maxLength={120} /></label>
          <button className="primary" disabled={busy}>{busy ? 'Registrando…' : 'Guardar equipo'}</button>
        </form>
      </section>}
    </div>
  </>;
}

