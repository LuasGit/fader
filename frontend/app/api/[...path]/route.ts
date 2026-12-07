const allowed = [
  /^auth\/(login|me|logout)$/,
  /^flujos$/,
  /^flujos\/[a-z][a-z0-9_]{2,79}\/tickets$/,
  /^bandejas\/(entrada|salida)$/,
  /^tickets\/\d+$/,
  /^tareas\/\d+\/atender$/,
  /^equipos(\/catalogo)?$/,
  /^eventos$/,
  /^avisos(\/leer-todos|\/\d+\/leer)?$/,
  /^admin\/flujos(\/[a-z][a-z0-9_]{2,79})?$/,
  /^admin\/auditoria\/(tareas|cambios)$/,
  /^admin\/usuarios(\/\d+)?$/,
];

async function forward(request: Request, context: { params: Promise<{ path: string[] }> }) {
  const path = (await context.params).path.join('/');
  if (!allowed.some((pattern) => pattern.test(path))) {
    return Response.json({ detail: 'Ruta no disponible' }, { status: 404 });
  }

  const headers = new Headers();
  for (const name of ['cookie', 'content-type', 'x-workflow-request']) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }

  const api = process.env.WORKFLOW_API_URL ?? 'http://127.0.0.1:8000';
  const url = new URL('/' + path, api);
  url.search = new URL(request.url).search;
  const stream = path === 'eventos';
  try {
    const upstream = await fetch(url, {
      method: request.method,
      headers,
      body: request.method === 'GET' || request.method === 'DELETE' ? undefined : await request.text(),
      cache: 'no-store',
      redirect: 'manual',
      signal: stream ? request.signal : AbortSignal.any([request.signal, AbortSignal.timeout(12000)]),
    });
    const responseHeaders = new Headers({ 'Cache-Control': 'no-store' });
    const type = upstream.headers.get('content-type');
    if (type) responseHeaders.set('Content-Type', type);
    if (stream) responseHeaders.set('X-Accel-Buffering', 'no');
    for (const cookie of upstream.headers.getSetCookie()) responseHeaders.append('Set-Cookie', cookie);
    return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
  } catch {
    return Response.json({ detail: 'La API no responde. Intenta de nuevo.' }, { status: 502 });
  }
}

export { forward as GET, forward as POST, forward as PUT, forward as DELETE };

