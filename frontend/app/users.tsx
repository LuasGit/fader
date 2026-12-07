'use client';

import { Plus, X } from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { api, mutate, roleLabels } from './workflow';

type Account = { id: number; usuario: string; rol: string; activo: boolean; cuenta_actual: boolean };

export function Users({refresh, onSessionChange}: {refresh: number; onSessionChange: () => void}) {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [query, setQuery] = useState('');
  const [editing, setEditing] = useState<Account | null | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [confirm, setConfirm] = useState(false);

  async function load() {
    setAccounts(await api<Account[]>('/admin/usuarios'));
    setLoaded(true);
  }
  function showError(err: unknown) {
    setError(err instanceof Error ? err.message : 'No se pudo actualizar la cuenta.');
  }
  useEffect(() => { void load().catch(showError); }, [refresh]);

  function open(account: Account | null | undefined) {
    setEditing(account);
    setNotice('');
    setError('');
    setConfirm(false);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body = { usuario: String(form.get('usuario')), rol: editing?.cuenta_actual ? editing.rol : String(form.get('rol')) };
    const clave = String(form.get('clave') ?? '');
    if (clave && clave !== form.get('confirmar')) {
      setError('Las contraseñas deben coincidir.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      if (editing) {
        const saved = await mutate<Account>('PUT', '/admin/usuarios/' + editing.id, {
          ...body, ...(clave ? { clave } : {}), activo: editing.cuenta_actual || form.has('activo'),
        });
        if (editing.cuenta_actual && (clave || saved.usuario !== editing.usuario)) {
          onSessionChange();
          return;
        }
      } else {
        await api('/admin/usuarios', { ...body, clave });
      }
      setNotice(editing ? 'Cuenta actualizada.' : 'Usuario creado.');
      setEditing(undefined);
      await load();
    } catch (err) { showError(err); } finally { setBusy(false); }
  }

  async function deactivate() {
    if (!editing) return;
    setBusy(true);
    setError('');
    try {
      await mutate('DELETE', '/admin/usuarios/' + editing.id);
      setNotice('Cuenta desactivada. Su historial se conserva.');
      setEditing(undefined);
      setConfirm(false);
      await load();
    } catch (err) { showError(err); } finally { setBusy(false); }
  }

  const search = query.trim().toLocaleLowerCase('es');
  const visible = accounts.filter(item => (item.usuario + ' ' + roleLabels[item.rol]).toLocaleLowerCase('es').includes(search));
  return <>
    <div className="operations-toolbar">
      <label>Buscar usuarios<input value={query} onChange={event => setQuery(event.target.value)} placeholder="Usuario o rol" /></label>
      <button className="primary" disabled={busy} onClick={() => open(null)}><Plus size={18} /> Crear usuario</button>
    </div>
    {notice && <p className="notice" role="status">{notice}</p>}
    {error && editing === undefined && <p className="error" role="alert">{error}</p>}
    <div className={editing !== undefined ? 'work-grid with-detail' : 'work-grid'}>
      <div className="records">
        <div className="table-label"><span>Usuario y rol</span><span>Estado</span></div>
        {visible.map(item => <button key={item.id} type="button" className="task-row" disabled={busy}
          aria-pressed={editing?.id === item.id} onClick={() => open(item)}>
          <div><strong>{item.usuario}</strong><span className="ticket-id">{roleLabels[item.rol]}{item.cuenta_actual ? ' · Tu cuenta' : ''}</span></div>
          <span className={item.activo ? 'chip' : 'chip status-baja'}>{item.activo ? 'Activo' : 'Inactivo'}</span>
        </button>)}
        {!visible.length && <p className="list-empty">{loaded ? 'No hay usuarios para esta búsqueda.' : 'Cargando usuarios…'}</p>}
      </div>
      {editing !== undefined && <section className="detail" aria-label={editing ? 'Editar usuario' : 'Crear usuario'}>
        <div className="detail-top"><span>Usuarios</span><button type="button" className="icon-button" aria-label="Cerrar formulario" disabled={busy} onClick={() => open(undefined)}><X size={19} /></button></div>
        <h2>{editing ? 'Editar usuario' : 'Crear usuario'}</h2>
        <form className="form-stack" key={editing?.id ?? 'nuevo'} onSubmit={submit}>
          <label>Nombre de usuario<input name="usuario" defaultValue={editing?.usuario} required maxLength={80} autoComplete="off" /></label>
          <label>Rol<select name="rol" defaultValue={editing?.rol ?? 'cliente'} disabled={editing?.cuenta_actual}>
            {Object.entries(roleLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select></label>
          <label>{editing ? 'Nueva contraseña (opcional)' : 'Contraseña'}<input name="clave" type="password" required={!editing} minLength={12} maxLength={256} autoComplete="new-password" /></label>
          <label>Confirmar contraseña<input name="confirmar" type="password" required={!editing} maxLength={256} autoComplete="new-password" /></label>
          {editing?.cuenta_actual && <p>Si cambias tu usuario o contraseña, vuelve a iniciar sesión.</p>}
          {editing && !editing.cuenta_actual && <fieldset className="choices"><legend>Estado de la cuenta</legend>
            <label><input name="activo" type="checkbox" defaultChecked={editing.activo} />Cuenta activa</label>
          </fieldset>}
          {error && <p className="error" role="alert">{error}</p>}
          <button className="primary" disabled={busy || confirm}>{busy ? 'Guardando…' : editing ? 'Guardar cambios' : 'Guardar usuario'}</button>
        </form>
        {editing?.activo && !editing.cuenta_actual && <div className="action-row">
          {confirm ? <><button className="secondary" disabled={busy} onClick={() => setConfirm(false)}>Cancelar</button>
            <button className="secondary danger" disabled={busy} onClick={() => void deactivate()}>Confirmar desactivación</button></> :
            <button className="secondary danger" disabled={busy} onClick={() => setConfirm(true)}>Desactivar cuenta</button>}
        </div>}
      </section>}
    </div>
  </>;
}
