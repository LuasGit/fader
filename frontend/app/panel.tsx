'use client';

import { Activity, Archive, Bell, Box, Check, ClipboardList, GitBranch, History, Inbox, LogOut, Plus, RefreshCw, ScrollText, SlidersHorizontal, UserRound, X } from 'lucide-react';
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { FlowAdmin, Inventory } from './operations';
import { NoticeBell } from './notice-bell';
import { Audit } from './audit';
import { Users } from './users';
import { api, ApiError, roleLabels, screens, starts, type Detail, type Equipment, type Field, type Flow, type Identity, type Notices, type RouteStep, type Task, type TaskNotice } from './workflow';

const sections = {
  entrada: { title: 'Bandeja de entrada', description: 'Trámites pendientes de atención para tu rol.', icon: Inbox },
  salida: { title: 'Bandeja de salida', description: 'Consulta los trámites que iniciaste y los pasos que ya atendiste.', icon: Archive },
  iniciar: { title: 'Nuevo trámite', description: 'Elige un flujo disponible para iniciar una solicitud.', icon: Plus },
  inventario: { title: 'Inventario', description: 'Consulta la condición de los equipos de sonido.', icon: Box },
  flujos: { title: 'Administración de flujos', description: 'Consulta recorridos y publica versiones de tus flujos lineales.', icon: GitBranch },
  auditoria: { title: 'Auditoría', description: 'Revisa quién intervino en un trámite y cuándo cambió de paso.', icon: ScrollText },
  usuarios: { title: 'Usuarios', description: 'Gestiona las cuentas y sus roles en Fader.', icon: UserRound },
};
type Section = keyof typeof sections;
type Selection = { ticket: number } | { flow: Flow };
const emptyNotices: Notices = { sin_leer: 0, avisos: [] };
const dateFormat = new Intl.DateTimeFormat('es-BO', {
  dateStyle: 'short', timeStyle: 'short', timeZone: 'America/La_Paz',
});
const moneyFormat = new Intl.NumberFormat('es-BO', { style: 'currency', currency: 'BOB' });

function role(value: string) { return roleLabels[value] ?? value; }
function date(value: string) { return dateFormat.format(new Date(value)); }
function fail(error: unknown) { return error instanceof Error ? error.message : 'Vuelve a intentar.'; }

function Brand() {
  return <div className="brand"><span className="brand-icon"><SlidersHorizontal size={23} /></span><strong>Fader</strong></div>;
}

function Login({ onLogin, initialError }: { onLogin: (identity: Identity) => void; initialError: string }) {
  const [error, setError] = useState(initialError);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      onLogin(await api<Identity>('/auth/login', { usuario: fields.get('usuario'), clave: fields.get('clave') }));
    } catch (err) {
      setError(fail(err));
    } finally {
      setBusy(false);
    }
  }

  return <main className="login">
    <section className="login-art">
      <Brand />
      <div className="levels" aria-hidden="true">{[15, 32, 50, 30, 65, 89, 61, 36, 55, 29, 14].map((level, i) =>
        <span key={i} style={{height: level + '%'}} />
      )}</div>
      <div className="art-text"><Activity size={25} /><p>Gestión de equipos<br />de sonido</p></div>
    </section>
    <section className="login-content">
      <div className="login-inner">
        <h1>Iniciar sesión</h1>
        <p>Usa tu cuenta para acceder a tus trámites.</p>
        <form onSubmit={submit} className="form-stack">
          <label>Usuario<input name="usuario" autoComplete="username" maxLength={80} required /></label>
          <label>Contraseña<input name="clave" type="password" autoComplete="current-password" maxLength={256} required /></label>
          {error && <p role="alert" className="error">{error}</p>}
          <button className="primary" disabled={busy}>{busy ? 'Ingresando…' : 'Ingresar'}</button>
        </form>
      </div>
    </section>
  </main>;
}

function DynamicForm({ fields, equipment, label, onSubmit }: {
  fields: Field[]; equipment: Equipment[]; label: string; onSubmit: (values: object) => Promise<void>;
}) {
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const values: Record<string, unknown> = {};
    for (const field of fields) {
      const value = String(form.get(field.key) ?? '');
      if (field.kind === 'multiple') {
        const ids = form.getAll(field.key).map(Number);
        if (!ids.length) { setError('Selecciona al menos un equipo.'); return; }
        values[field.key] = ids;
      } else if (field.kind === 'number' || field.kind === 'equipment') values[field.key] = Number(value);
      else if (field.kind === 'boolean') values[field.key] = value === 'true';
      else if (value || !field.optional) values[field.key] = value;
    }
    setError('');
    setBusy(true);
    try { await onSubmit(values); } catch (err) { setError(fail(err)); } finally { setBusy(false); }
  }
  return <form onSubmit={submit} className="form-stack">
    {fields.map((field) => {
      if (field.kind === 'boolean' || field.kind === 'multiple') {
        return <fieldset key={field.key} className="choices"><legend>{field.label}</legend>
          {field.kind === 'boolean' ? ['true', 'false'].map((value) => <label key={value}>
            <input type="radio" name={field.key} value={value} required />{value === 'true' ? 'Sí' : 'No'}
          </label>) : equipment.length ? equipment.map((item) => <label key={item.id}>
            <input type="checkbox" name={field.key} value={item.id} />{item.codigo} · {item.nombre}
          </label>) : <p>No hay equipos en el catálogo.</p>}
        </fieldset>;
      }
      return <label key={field.key}>{field.label}{field.optional ? ' (opcional)' : ''}
        {field.kind === 'note' ? <textarea name={field.key} rows={3} required={!field.optional} /> :
          field.kind === 'equipment' ? <select name={field.key} required defaultValue="">
            <option value="">Selecciona un equipo</option>
            {equipment.map(item => <option key={item.id} value={item.id}>{item.codigo} · {item.nombre}</option>)}
          </select> :
          <input name={field.key} type={field.kind === 'number' || field.kind === 'date' ? field.kind : 'text'}
            min={field.kind === 'number' ? 0 : undefined} step={field.kind === 'number' ? 1 : undefined} required={!field.optional} />}
      </label>;
    })}
    {error && <p role="alert" className="error">{error}</p>}
    <button className="primary" disabled={busy}>{busy ? 'Guardando…' : label}</button>
  </form>;
}

const valueLabels: Record<string, string> = {
  ci: 'Cédula de identidad', referencia_documental: 'Referencia documental', codigo_cliente: 'Código de cliente',
  garantia_extra: 'Garantía extra', desde: 'Fecha de inicio', hasta: 'Primer día libre', equipo_id: 'ID del equipo',
  monto_centavos: 'Monto', recibo: 'Recibo', retenida_hasta: 'Fin de la retención',
  anticipo_requerido_centavos: 'Anticipo requerido', anticipo_registrado_centavos: 'Anticipo registrado',
  saldo_centavos: 'Saldo', reembolso_centavos: 'Reembolso', dano_centavos: 'Daños',
  referencia_contrato: 'Referencia del contrato', mano_obra_centavos: 'Mano de obra',
};
function formatValue(key: string, value: unknown) {
  if (typeof value === 'boolean') return value ? 'Sí' : 'No';
  if (typeof value === 'number' && key.endsWith('_centavos')) return moneyFormat.format(value / 100);
  if (key === 'retenida_hasta' && typeof value === 'string') return date(value);
  if (key === 'equipos' && Array.isArray(value)) return value.map((item: Equipment) => item.nombre).join(', ');
  if (typeof value === 'string') return key === 'estado' ? value.replaceAll('_', ' ') : value;
  return typeof value === 'number' ? String(value) : '';
}
function Facts({ facts }: { facts: Record<string, unknown> }) {
  return <dl className="facts">{Object.entries(facts).filter(([, value]) => value != null && value !== '').map(([key, value]) =>
    <div key={key}><dt>{valueLabels[key] ?? key.replace(/_centavos$/, '').replaceAll('_', ' ')}</dt><dd>{formatValue(key, value)}</dd></div>
  )}</dl>;
}

function RouteContext({ recorrido, closed }: { recorrido: Detail['recorrido']; closed: boolean }) {
  const { anterior, siguientes, siguientes_de_tu_rol: own } = recorrido;
  function stepText(step: RouteStep) {
    return <><strong>{step.descripcion}</strong><span>{step.tipo === 'F' ? 'Cierre del trámite' : role(step.rol)}</span></>;
  }
  return <section className="route-context" aria-label="Recorrido del trámite">
    <div><h3>Paso anterior</h3>{anterior ? <>
      {stepText(anterior)}
      {anterior.actor && <span>Atendido por {anterior.actor}</span>}
    </> : <span>Sin pasos anteriores.</span>}</div>
    <div><h3>{siguientes.length > 1 ? 'Posibles pasos siguientes' : 'Siguiente paso'}</h3>
      {siguientes.length ? <ul>{siguientes.map(step => <li key={step.proceso + String(step.respuesta)}>
        {typeof step.respuesta === 'boolean' && <span className="route-answer">{step.respuesta ? 'Sí' : 'No'}</span>}
        <div>{stepText(step)}</div>
      </li>)}</ul> : <span>{closed ? 'El trámite está cerrado.' : 'Por definir.'}</span>}
    </div>
    {!closed && <div><h3>Próxima intervención de tu rol</h3>
      {own.length ? <ul>{own.map(step => <li key={step.proceso}><strong>{step.descripcion}</strong></li>)}</ul> :
        <span>No hay otro paso previsto para tu rol.</span>}
    </div>}
  </section>;
}

export function Panel() {
  const [identity, setIdentity] = useState<Identity | null | undefined>(undefined);
  const [section, setSection] = useState<Section>('entrada');
  const [tasks, setTasks] = useState<{ entrada: Task[]; salida: Task[] }>({ entrada: [], salida: [] });
  const [flows, setFlows] = useState<Flow[]>([]);
  const [selection, setSelection] = useState<Selection | null>(null);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [equipment, setEquipment] = useState<Equipment[]>([]);
  const [loading, setLoading] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [live, setLive] = useState(false);
  const [notices, setNotices] = useState<Notices>(emptyNotices);
  const [newNotice, setNewNotice] = useState<TaskNotice | null>(null);
  const [refreshOperations, setRefreshOperations] = useState(0);
  const sequence = useRef(0);
  const latestNotice = useRef<number | null>(null);

  const reload = useCallback(async (quiet = false) => {
    const request = ++sequence.current;
    if (!quiet) { setLoading(true); setError(''); }
    try {
      const [entrada, salida, items, inbox] = await Promise.all([
        api<Task[]>('/bandejas/entrada'), api<Task[]>('/bandejas/salida'), api<Flow[]>('/flujos'),
        api<Notices>('/avisos').catch(() => null),
      ]);
      if (request !== sequence.current) return;
      setTasks({ entrada, salida });
      setFlows(items);
      if (inbox) {
        const previous = latestNotice.current;
        const newest = inbox.avisos.reduce((highest, item) => Math.max(highest, item.tarea_id), previous ?? 0);
        const fresh = inbox.avisos.find(item => !item.leido_en && previous !== null && item.tarea_id > previous);
        latestNotice.current = newest;
        setNotices(inbox);
        if (fresh) setNewNotice(fresh);
      }
    } catch (err) {
      if (request !== sequence.current) return;
      if (err instanceof ApiError && err.status === 401) {
        setIdentity(null);
        setSelection(null);
        setDetail(null);
        setTasks({ entrada: [], salida: [] });
        setFlows([]);
        latestNotice.current = null;
        setNotices(emptyNotices);
        setNewNotice(null);
      } else if (!quiet) setError(fail(err));
    } finally { if (!quiet) setLoading(false); }
  }, []);

  useEffect(() => {
    if (!newNotice) return;
    const timer = window.setTimeout(() => setNewNotice(null), 7000);
    return () => window.clearTimeout(timer);
  }, [newNotice]);

  useEffect(() => {
    api<Identity>('/auth/me').then(setIdentity).catch((err) => {
      if (!(err instanceof ApiError && err.status === 401)) setError(fail(err));
      setIdentity(null);
    });
  }, []);
  useEffect(() => { if (identity) void reload(); }, [identity, reload]);
  useEffect(() => {
    if (!identity) return;
    const events = new EventSource('/api/eventos');
    let timer: number | undefined;
    events.addEventListener('cambio', () => {
      setLive(true);
      window.clearTimeout(timer);
      timer = window.setTimeout(() => void reload(true), 180);
    });
    events.addEventListener('sesion', () => { events.close(); void reload(true); });
    events.onerror = () => setLive(false);
    const reconcile = () => { if (!document.hidden) void reload(true); };
    const interval = window.setInterval(reconcile, 30000);
    document.addEventListener('visibilitychange', reconcile);
    return () => {
      events.close();
      window.clearTimeout(timer);
      window.clearInterval(interval);
      document.removeEventListener('visibilitychange', reconcile);
      setLive(false);
    };
  }, [identity, reload]);

  useEffect(() => {
    if (!selection) return;
    let active = true;
    setDetail(null);
    setEquipment([]);
    setDetailLoading(true);
    const request = async () => {
      if ('ticket' in selection) {
        const item = await api<Detail>('/tickets/' + selection.ticket);
        const catalog = item.pendiente?.pantalla === 'alternativa_alquiler'
          ? await api<Equipment[]>('/equipos/catalogo') : [];
        if (active) { setDetail(item); setEquipment(catalog); }
      } else {
        const fields = starts[selection.flow.flujo] ?? [];
        if (!fields.some(field => field.kind === 'equipment' || field.kind === 'multiple')) return;
        const maintenance = selection.flow.flujo === 'mantenimiento_equipo';
        const catalog = await api<Equipment[]>(maintenance ? '/equipos' : '/equipos/catalogo');
        if (active) setEquipment(maintenance ? catalog.filter(item => item.estado === 'disponible' || item.estado === 'revision') : catalog);
      }
    };
    void request().catch(err => { if (active) setError(fail(err)); })
      .finally(() => { if (active) setDetailLoading(false); });
    return () => { active = false; };
  }, [selection]);

  function navigate(key: Section) {
    setSection(key);
    setSelection(null);
    setNotice('');
    setError('');
  }

  async function logout() {
    try {
      await api('/auth/logout', {}, 'logout');
      sequence.current++;
      setTasks({ entrada: [], salida: [] });
      setFlows([]);
      latestNotice.current = null;
      setNotices(emptyNotices);
      setNewNotice(null);
      navigate('entrada');
      setIdentity(null);
    } catch (err) { setError(fail(err)); }
  }

  async function openNotice(item: TaskNotice) {
    setNewNotice(null);
    navigate('entrada');
    setSelection({ ticket: item.ticket_id });
    if (item.leido_en) return;
    try {
      await api('/avisos/' + item.tarea_id + '/leer', {});
    } catch (err) {
      if (err instanceof ApiError && err.status !== 404) setError(fail(err));
    } finally {
      void reload(true);
    }
  }

  async function start(flow: Flow, values: object) {
    const result = await api<{ ticket_id: number; tarea: Task }>('/flujos/' + flow.flujo + '/tickets', values);
    setSection(result.tarea.rol === identity?.rol ? 'entrada' : 'salida');
    setNotice('Trámite creado.');
    await reload();
    setSelection({ ticket: result.ticket_id });
  }

  async function finish(task: Task, values: object) {
    const result = await api<{ resultado: string | null; rol_siguiente: string | null; siguiente: RouteStep }>('/tareas/' + task.id + '/atender', values);
    setNotice(result.resultado ? 'Trámite cerrado. ' + result.resultado :
      'Siguiente paso: ' + result.siguiente.descripcion + ' (' + role(result.rol_siguiente ?? '') + ').');
    await reload();
    setSelection({ ticket: task.ticket_id });
  }

  if (identity === undefined) return <main className="loading"><Brand /><p role="status">Comprobando sesión…</p></main>;
  if (identity === null) return <Login initialError={error} onLogin={setIdentity} />;

  const sectionInfo = sections[section];
  const rows = section === 'entrada' || section === 'salida' ? tasks[section] : [];
  const adminSection = (key: Section) => key === 'flujos' || key === 'auditoria' || key === 'usuarios';
  const operations = section === 'inventario' || adminSection(section);
  const actionable = section === 'entrada' && detail?.pendiente &&
    tasks.entrada.some(task => task.id === detail.pendiente?.id) ? detail.pendiente : null;
  const form = actionable?.modo_pantalla === 'confirmacion' ? [] : actionable ? screens[actionable.pantalla] : undefined;
  const ticketShown = selection && 'ticket' in selection && detail?.ticket_id === selection.ticket ? detail : null;

  return <div className="shell">
    <aside className="rail">
      <Brand />
      <nav aria-label="Panel">{(Object.entries(sections) as [Section, typeof sectionInfo][]).filter(([key]) =>
        (!adminSection(key) || identity.rol === 'administrador') &&
        (key !== 'inventario' || identity.rol !== 'cliente')
      ).map(([key, item]) =>
        <button key={key} onClick={() => navigate(key)} aria-current={section === key ? 'page' : undefined}>
          <item.icon size={19} /><span>{item.title}</span>
        </button>
      )}</nav>
      <button className="signout" onClick={logout}><LogOut size={18} /> Cerrar sesión</button>
    </aside>
    <main className="workspace">
      <header className="masthead">
        <div className="top-status"><span className="app-label">Panel de trámites</span>
          {live && <span title="Bandejas en tiempo real" className="live-label"><i /> En vivo</span>}</div>
        <div className="header-tools">
          <NoticeBell notices={notices} onOpenTask={item => void openNotice(item)}
            onRead={() => void reload(true)} formatDate={date} />
          <div className="identity"><span className="avatar"><UserRound size={18} /></span><div><strong>{identity.usuario}</strong><span>{role(identity.rol)}</span></div></div>
        </div>
      </header>
      <section className="content">
        <div className="heading-row">
          <div><h1>{sectionInfo.title}</h1><p>{sectionInfo.description}</p></div>
          <button className="secondary refresh" disabled={loading} onClick={async () => {
            if (operations) { setRefreshOperations(value => value + 1); return; }
            await reload();
            setSelection(current => current && 'ticket' in current ? { ...current } : current);
          }}><RefreshCw size={17} /> {loading ? 'Actualizando…' : 'Actualizar'}</button>
        </div>
        {error && <p className="error" role="alert">{error}</p>}
        {notice && <p className="notice" role="status"><Check size={18} />{notice}</p>}
        {section === 'flujos' && <FlowAdmin refresh={refreshOperations} onChange={() => void reload(true)} />}
        {section === 'inventario' && <Inventory canAdd={identity.rol === 'administrador'} refresh={refreshOperations} />}
        {section === 'auditoria' && <Audit refresh={refreshOperations} formatDate={date} />}
        {section === 'usuarios' && <Users refresh={refreshOperations} onSessionChange={() => window.location.reload()} />}
        {!operations && <div className={selection ? 'work-grid with-detail' : 'work-grid'}>
          <div className="records">
          {section === 'iniciar' ?
            flows.length ? <div className="flow-list">{flows.map(flow =>
              <button key={flow.flujo} className="flow-row" onClick={() => setSelection({ flow })}>
                <Box size={21} /><strong>{flow.nombre}</strong><span>Elegir</span>
              </button>
            )}</div> : <Empty icon={ClipboardList} title={loading ? 'Consultando flujos…' : 'Sin flujos disponibles'}
              message="Aquí aparecerán los flujos que puedes iniciar con tu rol." /> :
            rows.length ? <div className="task-table">
              <div className="table-label"><span>Trámite</span><span>{section === 'entrada' ? 'Recibido' : 'Fecha'}</span></div>
              {rows.map(task => <button className="task-row" key={task.id}
                aria-pressed={ticketShown?.ticket_id === task.ticket_id}
                onClick={() => { setSelection({ ticket: task.ticket_id }); setNotice(''); }}>
                <div><span className="ticket-id">#{task.ticket_id} / {task.proceso}{task.tipo_registro === 'inicio' ? ' · Iniciado' : ''}</span><strong>{task.descripcion}</strong></div>
                <time dateTime={task.atendida ?? task.creada}>{date(task.atendida ?? task.creada)}</time>
              </button>)}
            </div> : <Empty icon={sectionInfo.icon} title={loading ? 'Consultando bandeja…' : 'La bandeja está vacía'}
              message={section === 'entrada' ? 'Los trámites asignados aparecerán aquí.' : 'Los trámites que inicies y las tareas que atiendas quedarán registrados aquí.'} />}
          </div>
          {selection && <section className="detail" aria-label="Detalle del trámite">
            <div className="detail-top"><span>{'flow' in selection ? 'Nuevo trámite' : 'Ticket #' + selection.ticket}</span>
              <button className="icon-button" aria-label="Cerrar detalle" onClick={() => setSelection(null)}><X size={19} /></button>
            </div>
            {detailLoading ? <p role="status">Cargando detalle…</p> : 'flow' in selection ? <>
              <h2>{selection.flow.nombre}</h2>
              <DynamicForm key={selection.flow.flujo} fields={starts[selection.flow.flujo] ?? []}
                equipment={equipment} label="Crear trámite" onSubmit={values => start(selection.flow, values)} />
            </> : ticketShown ? <>
              <h2>{ticketShown.resultado ?? ticketShown.pendiente?.descripcion ?? 'Detalle del trámite'}</h2>
              <span className="chip">{ticketShown.fin ? 'Cerrado' : role(ticketShown.pendiente?.rol ?? '')}</span>
              <RouteContext recorrido={ticketShown.recorrido} closed={Boolean(ticketShown.fin)} />
              {Object.keys(ticketShown.expediente).length > 0 &&
                <Facts facts={{ ...ticketShown.expediente, codigo_cliente: ticketShown.codigo_cliente, garantia_extra: ticketShown.garantia_extra }} />}
              {ticketShown.reserva && <Facts facts={ticketShown.reserva} />}
              {ticketShown.alquiler && <Facts facts={ticketShown.alquiler} />}
              {ticketShown.equipo && <Facts facts={ticketShown.equipo} />}
              {ticketShown.datos_mantenimiento?.map((item, index) =>
                <details key={index}><summary>Datos de {item.proceso}</summary><Facts facts={item.datos} /></details>)}
              {actionable && <div className="task-form">
                {actionable.pregunta && actionable.pregunta !== actionable.descripcion && <p>{actionable.pregunta}</p>}
                {form ? <DynamicForm key={actionable.id} fields={form} equipment={equipment} label="Enviar al siguiente paso"
                  onSubmit={values => finish(actionable, values)} /> :
                  <p>Este paso usa un formulario que aún no está disponible en el panel.</p>}
              </div>}
              <details className="history" open>
                <summary><History size={17} /> Historial ({ticketShown.historial.length})</summary>
                <ol>{ticketShown.historial.map(task => <li key={task.id}>
                  <strong>{task.descripcion}{task.respuesta !== null ? (task.respuesta ? ' · Sí' : ' · No') : ''}</strong>
                  <span>{role(task.rol)}{task.actor ? ' · ' + task.actor : ''} · {task.atendida && date(task.atendida)}</span>
                  {ticketShown.notas?.find(note => note.tarea_id === task.id)?.nota && <span className="history-note">
                    {ticketShown.notas.find(note => note.tarea_id === task.id)?.nota}
                  </span>}
                </li>)}</ol>
              </details>
            </> : <p>No se pudo cargar el trámite.</p>}
          </section>}
        </div>}
      </section>
      {newNotice && <div className="task-toast">
        <Bell size={19} />
        <button type="button" onClick={() => void openNotice(newNotice)}>
          <span role="status">Nueva tarea<span className="sr-only">: {newNotice.descripcion}</span></span>
          <strong>{newNotice.descripcion}</strong>
        </button>
        <button className="icon-button" type="button" aria-label="Descartar aviso emergente" onClick={() => setNewNotice(null)}><X size={18} /></button>
      </div>}
    </main>
  </div>;
}

function Empty({ icon: Icon, title, message }: { icon: typeof Inbox; title: string; message: string }) {
  return <div className="empty"><span><Icon size={25} /></span><h2>{title}</h2><p>{message}</p></div>;
}

