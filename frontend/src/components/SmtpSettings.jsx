import { useEffect, useState } from 'react'
import { api } from '../api'

const EMPTY = { host: 'sandbox.smtp.mailtrap.io', port: 587, username: '', password: '', use_tls: true,
  sender_name: '', sender_email: '', company_address: '', daily_limit: 50 }

export default function SmtpSettings() {
  const [s, setS] = useState(EMPTY)
  const [saved, setSaved] = useState(false)
  const [testTo, setTestTo] = useState('')
  const [msg, setMsg] = useState('')
  useEffect(() => { api('/settings/smtp').then((d) => { if (d) { setS({ ...EMPTY, ...d, password: '' }); setSaved(d.password_set) } }).catch(() => {}) }, [])
  const set = (k) => (e) => setS({ ...s, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })

  async function save(e) {
    e.preventDefault(); setMsg('')
    try { await api('/settings/smtp', { method: 'PUT', body: { ...s, port: Number(s.port), daily_limit: Number(s.daily_limit), password: s.password || null } }); setSaved(true); setMsg('Saved.') }
    catch (err) { setMsg(err.message) }
  }
  async function test() {
    setMsg('Sending test…')
    try { await api('/settings/smtp/test', { method: 'POST', body: { to_email: testTo } }); setMsg('Test email sent. Check the inbox (or Mailtrap).') }
    catch (err) { setMsg(err.message) }
  }

  return (
    <form onSubmit={save} className="max-w-3xl space-y-3">
      <h2 className="text-xl font-bold">Email sending (SMTP)</h2>
      <p className="text-sm text-slate">For testing use a free Mailtrap sandbox: emails are caught there and never reach real people.</p>
      <div className="card grid gap-3 sm:grid-cols-2">
        <label className="text-sm">SMTP host<input className="input mt-1" value={s.host} onChange={set('host')} required /></label>
        <label className="text-sm">Port<input type="number" className="input mt-1" value={s.port} onChange={set('port')} /></label>
        <label className="text-sm">Username<input className="input mt-1" value={s.username} onChange={set('username')} /></label>
        <label className="text-sm">Password<input type="password" className="input mt-1" placeholder={saved ? '(saved, leave empty to keep)' : ''} value={s.password} onChange={set('password')} /></label>
        <label className="text-sm">Sender name<input className="input mt-1" value={s.sender_name} onChange={set('sender_name')} required /></label>
        <label className="text-sm">Sender email<input type="email" className="input mt-1" value={s.sender_email} onChange={set('sender_email')} required /></label>
        <label className="text-sm sm:col-span-2">Company address (shown in the email footer)<input className="input mt-1" value={s.company_address} onChange={set('company_address')} /></label>
        <label className="text-sm">Daily send limit<input type="number" className="input mt-1" value={s.daily_limit} onChange={set('daily_limit')} /></label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={s.use_tls} onChange={set('use_tls')} />Use TLS</label>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <button className="btn">Save email settings</button>
        <input className="input w-64" type="email" placeholder="Send a test to…" value={testTo} onChange={(e) => setTestTo(e.target.value)} />
        <button type="button" className="btn-ghost" disabled={!testTo || !saved} onClick={test}>Send test</button>
        <span className="text-sm text-slate">{msg}</span>
      </div>
    </form>
  )
}
