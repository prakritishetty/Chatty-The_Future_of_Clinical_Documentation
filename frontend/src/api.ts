export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

type Body = object | FormData | undefined;

async function request<T>(method: string, path: string, body?: Body): Promise<T> {
  const url = path.startsWith('/api/') ? path : `/api${path}`;
  const headers: Record<string, string> = { 'X-Chatty': '1' };
  let payload: BodyInit | undefined;
  if (body instanceof FormData) {
    payload = body;
  } else if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }
  let res: Response;
  try {
    res = await fetch(url, { method, headers, body: payload, credentials: 'same-origin' });
  } catch {
    throw new ApiError(0, 'You seem to be offline. Check the connection and try again.');
  }
  if (res.status === 401 && !url.startsWith('/api/auth/')) {
    window.dispatchEvent(new Event('chatty:signed-out'));
  }
  if (!res.ok) {
    let message = `Something went wrong (${res.status})`;
    try {
      const j = await res.json();
      if (typeof j.detail === 'string') message = j.detail;
      else if (Array.isArray(j.detail)) message = j.detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join('; ');
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, message);
  }
  const type = res.headers.get('content-type') || '';
  return (type.includes('application/json') ? res.json() : res.text()) as Promise<T>;
}

export const api = {
  get: <T>(path: string) => request<T>('GET', path),
  post: <T>(path: string, body: Body = {}) => request<T>('POST', path, body),
  put: <T>(path: string, body: Body = {}) => request<T>('PUT', path, body),
  patch: <T>(path: string, body: Body = {}) => request<T>('PATCH', path, body),
  del: <T>(path: string) => request<T>('DELETE', path),
};

export function formData(fields: Record<string, string | number | boolean | Blob | null | undefined>): FormData {
  const fd = new FormData();
  for (const [key, value] of Object.entries(fields)) {
    if (value === null || value === undefined || value === '') continue;
    if (value instanceof Blob) fd.append(key, value, value instanceof File ? value.name : `${key}.bin`);
    else fd.append(key, String(value));
  }
  return fd;
}

export function errorText(e: unknown): string {
  return e instanceof Error ? e.message : 'Something went wrong';
}
