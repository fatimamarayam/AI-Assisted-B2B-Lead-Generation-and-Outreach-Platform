import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, setToken } from '../api'

export default function AuthPage({ mode }) {
  const isRegister = mode === 'register'
  const [form, setForm] = useState({ name: '', email: '', password: '', workspace_name: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const navigate = useNavigate()
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  async function submit(e) {
    e.preventDefault()
    setError(''); setBusy(true)
    try {
      const body = isRegister ? form : { email: form.email, password: form.password }
      const { access_token } = await api(isRegister ? '/auth/register' : '/auth/login', { method: 'POST', body })
      setToken(access_token)
      navigate('/')
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-teal p-4">
      <form onSubmit={submit} className="card w-full max-w-sm space-y-4">
        <div className="text-center">
          <img src="/leadora_icon.svg" alt="" className="mx-auto h-12 w-12" />
          <h1 className="mt-2 text-2xl font-bold">{isRegister ? 'Create your workspace' : 'Welcome back'}</h1>
        </div>
        {isRegister && <input className="input" placeholder="Your name" value={form.name} onChange={set('name')} required />}
        {isRegister && <input className="input" placeholder="Company / workspace name" value={form.workspace_name} onChange={set('workspace_name')} required />}
        <input className="input" type="email" placeholder="Work email" value={form.email} onChange={set('email')} required />
        <input className="input" type="password" placeholder="Password (8+ chars, a letter and a digit)" value={form.password} onChange={set('password')} required />
        {error && <p className="rounded bg-red-50 p-2 text-sm text-red-700">{error}</p>}
        <button className="btn w-full" disabled={busy}>{busy ? 'Please wait…' : isRegister ? 'Sign up' : 'Log in'}</button>
        <p className="text-center text-sm text-slate">
          {isRegister ? <>Have an account? <Link className="underline" to="/login">Log in</Link></>
            : <>New to Leadora? <Link className="underline" to="/register">Create a workspace</Link></>}
        </p>
      </form>
    </div>
  )
}
