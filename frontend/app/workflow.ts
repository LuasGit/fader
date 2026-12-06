export type Identity = { usuario: string; rol: string };
export type TaskNotice = { tarea_id: number; ticket_id: number; descripcion: string; creada: string; leido_en: string | null };
export type Notices = { sin_leer: number; avisos: TaskNotice[] };
export type Task = {
  id: number; ticket_id: number; proceso: string; descripcion: string; rol: string;
  pantalla: string; modo_pantalla: 'inicio' | 'confirmacion' | 'formulario'; pregunta: string | null; creada: string; atendida: string | null;
  tipo_registro?: 'inicio';
  actor?: string | null;
  actor_id: number | null; destino: string | null; respuesta: boolean | null;
};
export type Flow = { flujo: string; nombre: string; protegido: boolean };
export type Equipment = { id: number; codigo: string; nombre: string; estado?: string };
export type RouteStep = {
  proceso: string; descripcion: string; rol: string; pantalla: string; tipo?: string;
  respuesta?: boolean | null; actor?: string | null; atendida?: string | null;
};
export type Detail = {
  ticket_id: number; inicio: string; fin: string | null; resultado: string | null;
  pendiente: Task | null; historial: Task[]; expediente: Record<string, unknown>;
  recorrido: { anterior: RouteStep | null; siguientes: RouteStep[]; siguientes_de_tu_rol: RouteStep[] };
  codigo_cliente: string | null; garantia_extra: boolean | null; equipo?: Equipment;
  reserva?: Record<string, unknown>; alquiler?: Record<string, unknown>;
  datos_mantenimiento?: { proceso: string; datos: Record<string, unknown> }[];
  notas?: { tarea_id: number; proceso: string; nota: string }[];
};
export type Field = { key: string; label: string; kind?: 'note' | 'number' | 'date' | 'equipment' | 'multiple' | 'boolean'; optional?: boolean };

const equipment: Field = { key: 'equipo_id', label: 'Equipo', kind: 'equipment' };
const dates: Field[] = [
  { key: 'desde', label: 'Fecha de inicio', kind: 'date' },
  { key: 'hasta', label: 'Primer día libre', kind: 'date' },
];
const money = (key: string, label: string): Field => ({ key, label: label + ' (en centavos)', kind: 'number' });
const note = (key: string, label: string): Field => ({ key, label, kind: 'note' });
const decision: Field[] = [{ key: 'respuesta', label: 'Respuesta', kind: 'boolean' }];
const payment: Field[] = [money('monto_centavos', 'Monto registrado'), { key: 'referencia', label: 'Referencia del pago', optional: true }];

export const starts: Record<string, Field[]> = {
  mantenimiento_equipo: [equipment],
  alquiler_equipos: [equipment, ...dates],
  reserva_evento: [{ key: 'evento', label: 'Nombre del evento' },
    { key: 'equipos', label: 'Equipos solicitados', kind: 'multiple' }, ...dates],
};

export const screens: Record<string, Field[]> = {
  solicitud_cliente: [{key: 'nombre', label: 'Nombre completo'}, {key: 'ci', label: 'Cédula de identidad (CI)'},
    {key: 'referencia_documental', label: 'Referencia de los documentos'}],
  subsanar_documentos: [{key: 'referencia_documental', label: 'Referencia de los documentos corregidos'}],
  decision,
  nota: [note('nota', 'Observaciones')],
  confirmacion: [],
  registrar_falla: [note('falla', 'Falla detectada')],
  diagnosticar_falla: [note('diagnostico', 'Diagnóstico')],
  cotizar_reparacion: [money('repuestos_centavos', 'Repuestos'), money('mano_obra_centavos', 'Mano de obra')],
  registrar_reparacion: [note('reparacion', 'Trabajo realizado')],
  registrar_prueba: [note('prueba', 'Resultado de la prueba')],
  autorizar_baja: [note('motivo_baja', 'Motivo de baja')],
  nueva_fecha_evento: dates,
  cotizar_evento: [money('total_centavos', 'Total cotizado'), note('detalle', 'Detalle de la cotización')],
  responder_cotizacion: decision,
  registrar_anticipo: payment,
  alternativa_alquiler: [equipment, ...dates],
  contrato_alquiler: [money('alquiler_centavos', 'Alquiler'), money('garantia_centavos', 'Garantía'),
    { key: 'referencia_contrato', label: 'Referencia del contrato' }],
  firma_alquiler: [{key: 'referencia_firma', label: 'Referencia de la firma'}],
  cobro_alquiler: payment,
  mantenimiento_alquiler: [note('trabajo_realizado', 'Trabajo realizado')],
  cotizar_danos: [money('dano_centavos', 'Costo del daño'), note('detalle', 'Detalle del daño')],
  liquidar_alquiler: [money('penalidad_centavos', 'Penalidad')],
  cobrar_cargos: payment,
};

export const roleLabels: Record<string, string> = {
  cliente: 'Cliente', encargado: 'Encargado', tecnico: 'Técnico', caja: 'Caja', administrador: 'Administrador',
};

export class ApiError extends Error {
  constructor(readonly status: number, message: string) { super(message); }
}

export async function api<T>(path: string, body?: object, intent = 'workflow'): Promise<T> {
  return body === undefined ? request<T>(path, { cache: 'no-store' }) : mutate<T>('POST', path, body, intent);
}

export function mutate<T>(method: 'POST' | 'PUT' | 'DELETE', path: string, body?: object, intent = 'workflow') {
  return request<T>(path, {
    method,
    headers: { 'Content-Type': 'application/json', 'X-Workflow-Request': intent },
    body: JSON.stringify(body),
  });
}

async function request<T>(path: string, options: RequestInit): Promise<T> {
  const response = await fetch('/api' + path, options);
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.detail;
    const message = Array.isArray(detail)
      ? detail.map((item) => [item.campo ?? item.loc?.at(-1), item.error ?? item.msg].filter(Boolean).join(' · ')).join('. ')
      : detail;
    throw new ApiError(response.status, message || 'No se pudo completar la solicitud.');
  }
  return data as T;
}

