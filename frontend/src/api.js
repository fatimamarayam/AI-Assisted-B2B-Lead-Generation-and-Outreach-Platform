// Small wrapper around fetch: adds the JWT and turns API errors into readable messages.
const BASE = '/api/v1'

// Offline demo build (npm run build:demo): answers come from a saved snapshot, nothing is changed or sent.
export const DEMO = import.meta.env.VITE_DEMO === '1'
const DEMO_MSG = 'This is the offline demo: changes are not saved and nothing is sent. Use the full app on the lab PC for this.'
function demoApi(path, method) {
  if (method !== 'GET') return Promise.reject(Object.assign(new Error(DEMO_MSG), { status: 403 }))
  const snap = window.__LEADORA_DEMO__ || {}
  const hit = snap[path] ?? snap[path.split('?')[0]]
  if (hit !== undefined) return Promise.resolve(JSON.parse(JSON.stringify(hit)))
  return Promise.resolve(/s$|\/(facts|contacts|messages|replies)$/.test(path.split('?')[0]) ? [] : {})
}

export function getToken() { return DEMO ? 'demo' : localStorage.getItem('leadora_token') }
export function setToken(t) { t ? localStorage.setItem('leadora_token', t) : localStorage.removeItem('leadora_token') }

export async function api(path, { method = 'GET', body } = {}) {
  if (DEMO) return demoApi(path, method)
  const headers = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  const res = await fetch(BASE + path, { method, headers, body: body ? JSON.stringify(body) : undefined })
  if (res.status === 401 && !path.startsWith('/auth/')) {
    // Session expired (JWT is valid 24 h): go back to login and say why.
    setToken(null)
    if (!location.pathname.startsWith('/login')) location.assign('/login?expired=1')
  }
  if (res.status === 204) return null
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    const msg = data?.error?.message || data?.detail?.[0]?.msg || 'Something went wrong.'
    const hint = data?.error?.hint
    const err = new Error(hint ? `${msg} ${hint}` : msg)
    err.status = res.status
    err.code = data?.error?.code
    throw err
  }
  return data
}

export async function upload(path, file) {
  if (DEMO) throw new Error(DEMO_MSG)
  const form = new FormData()
  form.append('file', file)
  const res = await fetch(BASE + path, { method: 'POST', headers: { Authorization: `Bearer ${getToken()}` }, body: form })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(data?.error?.message || 'Upload failed.')
  return data
}

export async function download(path, filename) {
  if (DEMO) throw new Error(DEMO_MSG)
  const res = await fetch(BASE + path, { headers: { Authorization: `Bearer ${getToken()}` } })
  if (!res.ok) throw new Error('Download failed.')
  const url = URL.createObjectURL(await res.blob())
  const a = document.createElement('a'); a.href = url; a.download = filename; a.click(); URL.revokeObjectURL(url)
}
