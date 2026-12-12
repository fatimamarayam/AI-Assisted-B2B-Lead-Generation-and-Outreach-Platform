import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, setToken } from '../api'

export default function AuthPage({ mode }) {
  const isRegister = mode === 'register'
  const [form, setForm] = useState({ name: '', email: '', password: '', workspace_name: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [show, setShow] = useState(false)
  useEffect(() => { document.title = `${isRegister ? 'Sign up' : 'Log in'} · Leadora` }, [isRegister])
  const navigate = useNavigate()
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  async function submit(e) {
    e.preventDefault()
    setError(''); setBusy(true)
    try {
      const body = isRegister ? form : { email: form.email, password: form.password }
      const { access_token } = await api(isRegister ? '/auth/register' : '/auth/login', { method: 'POST', body })
      setToken(access_token)
      localStorage.removeItem('leadora_jobs')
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
        <p className="text-center text-sm text-slate">{isRegister ? 'AI-assisted B2B lead research and outreach.' : 'Log in to your Leadora workspace.'}</p>
        {isRegister && <label className="label">Your name<input className="input mt-1" autoComplete="name" value={form.name} onChange={set('name')} required autoFocus /></label>}
        {isRegister && <label className="label">Company / workspace name<input className="input mt-1" autoComplete="organization" value={form.workspace_name} onChange={set('workspace_name')} required /></label>}
        <label className="label">Work email<input className="input mt-1" type="email" autoComplete="email" value={form.email} onChange={set('email')} required autoFocus={!isRegister} /></label>
        <label className="label">Password
          <div className="relative mt-1">
            <input className="input pr-16" type={show ? 'text' : 'password'} autoComplete={isRegister ? 'new-password' : 'current-password'}
              value={form.password} onChange={set('password')} required minLength={isRegister ? 8 : undefined} aria-describedby={isRegister ? 'pw-hint' : undefined} />
            <button type="button" className="absolute right-2 top-1/2 -translate-y-1/2 rounded px-2 py-1 text-xs text-slate hover:text-teal" onClick={() => setShow(!show)}
              aria-pressed={show}>{show ? 'Hide' : 'Show'}</button>
          </div>
        </label>
        {isRegister && <p id="pw-hint" className="hint -mt-2">At least 8 characters, with a letter and a digit.</p>}
        {!isRegister && <p className="-mt-2 text-right text-sm"><Link className="underline" to="/forgot-password">Forgot password?</Link></p>}
        {!error && !isRegister && new URLSearchParams(location.search).get('expired') && (
          <p role="status" className="rounded bg-amber-50 p-2 text-sm text-amber-800">Your session expired. Please log in again.</p>)}
        {error && <p role="alert" className="rounded bg-red-50 p-2 text-sm text-red-700">{error}</p>}
        <button className="btn w-full" disabled={busy}>{busy ? 'Please wait…' : isRegister ? 'Sign up' : 'Log in'}</button>
        <p className="text-center text-sm text-slate">
          {isRegister ? <>Have an account? <Link className="underline" to="/login">Log in</Link></>
            : <>New to Leadora? <Link className="underline" to="/register">Create a workspace</Link></>}
        </p>
      </form>
    </div>
  )
}
