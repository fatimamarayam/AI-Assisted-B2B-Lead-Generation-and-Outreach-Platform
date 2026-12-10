// Pages reached from an emailed link or from the login screen, without being logged in.
// FR-M01-06 password reset (single-use link, 30 minutes) and FR-M01-05 accepting a team invite.
import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, setToken } from '../api'

function Shell({ title, intro, children }) {
  useEffect(() => { document.title = `${title} · Leadora` }, [title])
  return (
    <div className="flex min-h-screen items-center justify-center bg-teal p-4">
      <div className="card w-full max-w-sm space-y-4">
        <div className="text-center">
          <img src="/leadora_icon.svg" alt="" className="mx-auto h-12 w-12" />
          <h1 className="mt-2 text-2xl font-bold">{title}</h1>
          {intro && <p className="mt-1 text-sm text-slate">{intro}</p>}
        </div>
        {children}
      </div>
    </div>
  )
}

function PasswordField({ value, onChange, label = 'New password' }) {
  const [show, setShow] = useState(false)
  return (
    <label className="label">{label}
      <div className="relative mt-1">
        <input className="input pr-16" type={show ? 'text' : 'password'} autoComplete="new-password" value={value}
          onChange={onChange} required minLength={8} aria-describedby="pw-hint" />
        <button type="button" className="absolute right-2 top-1/2 -translate-y-1/2 rounded px-2 text-xs text-slate hover:text-teal"
          onClick={() => setShow(!show)} aria-pressed={show}>{show ? 'Hide' : 'Show'}</button>
      </div>
      <span id="pw-hint" className="hint block">At least 8 characters, with a letter and a digit.</span>
    </label>
  )
}

export function ForgotPassword() {
  const [email, setEmail] = useState('')
  const [done, setDone] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(e) {
    e.preventDefault(); setError(''); setBusy(true)
    try { const r = await api('/auth/forgot-password', { method: 'POST', body: { email } }); setDone(r.message) }
    catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  return (
    <Shell title="Forgot password" intro="Enter your work email. We send a link to choose a new password.">
      {done ? (
        <>
          <p role="status" className="rounded bg-lime/20 p-3 text-sm">{done}</p>
          <p className="hint">No email? Check spam, or ask your workspace admin. Without email settings, the link is written to the server log.</p>
        </>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <label className="label">Work email<input className="input mt-1" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus /></label>
          {error && <p role="alert" className="rounded bg-red-50 p-2 text-sm text-red-700">{error}</p>}
          <button className="btn w-full" disabled={busy}>{busy ? 'Please wait…' : 'Send reset link'}</button>
        </form>
      )}
      <p className="text-center text-sm text-slate"><Link className="underline" to="/login">Back to log in</Link></p>
    </Shell>
  )
}

export function ResetPassword() {
  const [params] = useSearchParams()
  const token = params.get('token') || ''
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const navigate = useNavigate()
  async function submit(e) {
    e.preventDefault(); setError(''); setBusy(true)
    try {
      const { access_token } = await api('/auth/reset-password', { method: 'POST', body: { token, password } })
      setToken(access_token); navigate('/')
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  if (!token) return <Shell title="Link missing" intro="Open the link from the email again, or ask for a new one."><Link className="btn w-full" to="/forgot-password">Ask for a new link</Link></Shell>
  return (
    <Shell title="Choose a new password" intro="The link works once and expires 30 minutes after it was sent.">
      <form onSubmit={submit} className="space-y-4">
        <PasswordField value={password} onChange={(e) => setPassword(e.target.value)} />
        {error && <p role="alert" className="rounded bg-red-50 p-2 text-sm text-red-700">{error} <Link className="underline" to="/forgot-password">Get a new link</Link></p>}
        <button className="btn w-full" disabled={busy}>{busy ? 'Saving…' : 'Save and log in'}</button>
      </form>
    </Shell>
  )
}

export function AcceptInvite() {
  const [params] = useSearchParams()
  const token = params.get('token') || ''
  const [form, setForm] = useState({ name: '', password: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const navigate = useNavigate()
  async function submit(e) {
    e.preventDefault(); setError(''); setBusy(true)
    try {
      const { access_token } = await api('/auth/accept-invite', { method: 'POST', body: { token, ...form } })
      setToken(access_token); localStorage.removeItem('leadora_jobs'); navigate('/')
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  return (
    <Shell title="Join your team" intro="You were invited to a Leadora workspace. You join as a Sales User.">
      <form onSubmit={submit} className="space-y-4">
        <label className="label">Your name<input className="input mt-1" autoComplete="name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required autoFocus /></label>
        <PasswordField label="Password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        {error && <p role="alert" className="rounded bg-red-50 p-2 text-sm text-red-700">{error}</p>}
        <button className="btn w-full" disabled={busy || !token}>{busy ? 'Please wait…' : 'Join workspace'}</button>
      </form>
    </Shell>
  )
}
