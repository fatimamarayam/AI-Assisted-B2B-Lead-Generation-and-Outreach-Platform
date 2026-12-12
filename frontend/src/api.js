// Small wrapper around fetch: adds the JWT and turns API errors into readable messages.
const BASE = '/api/v1'

export function getToken() { return localStorage.getItem('leadora_token') }
export function setToken(t) { t ? localStorage.setItem('leadora_token', t) : localStorage.removeItem('leadora_token') }

export async function api(path, { method = 'GET', body } = {}) {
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
  const form = new FormData()
  form.append('file', file)
  const res = await fetch(BASE + path, { method: 'POST', headers: { Authorization: `Bearer ${getToken()}` }, body: form })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(data?.error?.message || 'Upload failed.')
  return data
}

export async function download(path, filename) {
  const res = await fetch(BASE + path, { headers: { Authorization: `Bearer ${getToken()}` } })
  if (!res.ok) throw new Error('Download failed.')
  const url = URL.createObjectURL(await res.blob())
  const a = document.createElement('a'); a.href = url; a.download = filename; a.click(); URL.revokeObjectURL(url)
}
