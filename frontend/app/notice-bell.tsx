'use client';

import { Bell, CheckCheck } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { api, type Notices, type TaskNotice } from './workflow';

export function NoticeBell({ notices, onOpenTask, onRead, formatDate }: {
  notices: Notices;
  onOpenTask: (notice: TaskNotice) => void;
  onRead: () => void;
  formatDate: (value: string) => string;
}) {
  const [open, setOpen] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const container = useRef<HTMLDivElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    function dismiss(event: PointerEvent) {
      if (event.target instanceof Node && !container.current?.contains(event.target)) setOpen(false);
    }
    function escape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setOpen(false);
        toggle.current?.focus();
      }
    }
    document.addEventListener('pointerdown', dismiss);
    document.addEventListener('keydown', escape);
    return () => {
      document.removeEventListener('pointerdown', dismiss);
      document.removeEventListener('keydown', escape);
    };
  }, [open]);

  async function markAll() {
    setBusy(true);
    setError('');
    try {
      await api('/avisos/leer-todos', {});
      onRead();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Intenta marcar los avisos otra vez.');
    } finally {
      setBusy(false);
    }
  }

  const unread = notices.sin_leer;
  return <div className="notice-center" ref={container}>
    <button className="bell-button" type="button" ref={toggle}
      aria-label={unread ? 'Avisos: ' + unread + ' sin leer' : 'Avisos'}
      aria-expanded={open} aria-controls="notice-list"
      onClick={() => { setOpen(!open); setError(''); }}>
      <Bell size={20} />
      {unread > 0 && <span className="notice-count" aria-hidden="true">{unread > 99 ? '99+' : unread}</span>}
    </button>
    {open && <section className="notice-popover" id="notice-list" aria-label="Avisos de tareas">
      <header className="notice-heading">
        <h2>Avisos</h2>
        {unread > 0 && <button type="button" className="read-all" disabled={busy} onClick={markAll}>
          <CheckCheck size={17} /> Marcar todos como leídos
        </button>}
      </header>
      {error && <p role="alert" className="error notice-error">{error}</p>}
      {notices.avisos.length ? <ul className="notice-list">
        {notices.avisos.map(item => <li key={item.tarea_id}>
          <button type="button" className="notice-item" data-unread={!item.leido_en} onClick={() => {
            setOpen(false);
            toggle.current?.focus();
            onOpenTask(item);
          }}>
            <span className="notice-marker" aria-hidden="true" />
            <span className="notice-copy"><strong>{item.descripcion}</strong>
              <span>Ticket #{item.ticket_id} · <time dateTime={item.creada}>{formatDate(item.creada)}</time></span>
              {!item.leido_en && <span className="sr-only">Sin leer</span>}
            </span>
          </button>
        </li>)}
      </ul> : <p className="notice-empty">No tienes avisos de tareas pendientes.</p>}
    </section>}
  </div>;
}

