// All talking to the backend happens here.

const KEY = 'twiggy-token'
export const getToken = () => localStorage.getItem(KEY)
export const setToken = (token) => (token ? localStorage.setItem(KEY, token) : localStorage.removeItem(KEY))

export class ApiError extends Error {
  constructor(status, code, message) {
    super(message)
    this.status = status
    this.code = code
  }
}

async function send(method, path, body, signal) {
  const headers = {}
  const recording = body instanceof Blob
  if (body) headers['Content-Type'] = recording ? body.type : 'application/json'
  if (getToken()) headers.Authorization = `Bearer ${getToken()}`
  const response = await fetch(`/api${path}`, { method, headers, signal, body: recording ? body : body && JSON.stringify(body) })
  if (response.ok) return response
  const data = await response.json().catch(() => ({}))
  // Our own errors have .error; FastAPI's input checks have a .detail list.
  const field = data.detail?.[0]
  const message = data.error?.message || (field && `${field.loc.at(-1)}: ${field.msg}`) || 'Something went wrong. Please try again.'
  throw new ApiError(response.status, data.error?.code, message)
}

export async function api(method, path, body) {
  const response = await send(method, path, body)
  return response.status === 204 ? null : response.json()
}

// Reads a server-sent event stream. EventSource cannot send our auth header, so we use fetch.
export async function stream(method, path, body, onEvent, signal) {
  const response = await send(method, path, body, signal)
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) return
    buffer += value
    const parts = buffer.split('\n\n')
    buffer = parts.pop()
    for (const part of parts) if (part.startsWith('data:')) onEvent(JSON.parse(part.slice(5)))
  }
}
