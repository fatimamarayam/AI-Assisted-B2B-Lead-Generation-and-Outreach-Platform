import { useEffect, useState } from 'react'
import { api } from '../api'

const EMPTY = { host: 'smtp.gmail.com', port: 587, username: '', password: '', use_tls: true,
  sender_name: '', sender_email: '', company_address: '', daily_limit: 50,
  imap_enabled: false, imap_host: '', imap_port: 993, imap_username: '', imap_password: '' }

export default function SmtpSettings() {
  const [s, setS] = useState(EMPTY)
  const [saved, setSaved] = useState(false)
  const [testTo, setTestTo] = useState('')
  const [msg, setMsg] = useState('')
  const [imap, setImap] = useState(null)
  useEffect(() => { api('/settings/smtp').then((d) => { if (d) { setS({ ...EMPTY, ...d, password: '', imap_password: '' }); setSaved(d.password_set); setImap(d) } }).catch(() => {}) }, [])
  const set = (k) => (e) => setS({ ...s, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })

  async function save(e) {
    e.preventDefault(); setMsg('')
    try { const d = await api('/settings/smtp', { method: 'PUT', body: { ...s, port: Number(s.port), daily_limit: Number(s.daily_limit), imap_port: Number(s.imap_port), password: s.password || null, imap_password: s.imap_password || null } }); setImap(d); setSaved(true); setMsg('Saved.') }
    catch (err) { setMsg(err.message) }
  }
  const sandbox = /sandbox/i.test(s.host)
  function preset(kind) {
    if (kind === 'gmail') {
      const fromSandbox = sandbox
      setS({ ...s, host: 'smtp.gmail.com', port: 587, use_tls: true, imap_host: 'imap.gmail.com', imap_port: 993,
        username: fromSandbox ? '' : s.username, sender_email: fromSandbox ? '' : s.sender_email, password: '' })
      if (fromSandbox) setSaved(false)
      setMsg('Gmail filled in. Type the Gmail address as username and sender email, and its 16-letter App Password, then Save.')
    } else {
      setS({ ...s, host: 'sandbox.smtp.mailtrap.io', port: 2525, use_tls: true, imap_enabled: false })
      setMsg('Mailtrap sandbox: emails are caught in Mailtrap and never reach real people.')
    }
  }
  async function test() {
    setMsg('Sending test…')
    try { await api('/settings/smtp/test', { method: 'POST', body: { to_email: testTo } }); setMsg(sandbox ? 'Test email caught by the sandbox. Open Mailtrap to see it (it does not reach the real inbox).' : `Test email sent to ${testTo}. Check that inbox (and its spam folder).`) }
    catch (err) { setMsg(err.message) }
  }

  return (
    <form onSubmit={save} autoComplete="off" className="max-w-3xl space-y-3">
      <h2 className="text-xl font-bold">Email sending (SMTP)</h2>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="text-slate">Quick setup:</span>
        <button type="button" className="btn-ghost px-3 py-1" onClick={() => preset('gmail')}>Gmail (sends real emails)</button>
        <button type="button" className="btn-ghost px-3 py-1" onClick={() => preset('mailtrap')}>Mailtrap sandbox (testing only)</button>
      </div>
      {sandbox ? (
        <p role="alert" className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
          <b>Test mode:</b> this is a sandbox server. Emails are caught in Mailtrap and <b>never reach real inboxes</b>. To send real emails, click "Gmail (sends real emails)".</p>
      ) : <p className="text-sm text-slate">Gmail needs 2-Step Verification and an App Password (Google Account &gt; Security &gt; App passwords). Gmail allows about 500 emails a day.</p>}
      <div className="card grid gap-3 sm:grid-cols-2">
        <label className="text-sm">SMTP host<input className="input mt-1" value={s.host} onChange={set('host')} required /></label>
        <label className="text-sm">Port<input type="number" className="input mt-1" value={s.port} onChange={set('port')} /></label>
        <label className="text-sm">SMTP username (mailbox address, not your Leadora login)<input className="input mt-1" name="smtp-username" autoComplete="off" placeholder="e.g. yourcompany@gmail.com" value={s.username} onChange={set('username')} /></label>
        <label className="text-sm">SMTP password (Gmail: 16-letter app password)<input type="password" className="input mt-1" name="smtp-app-password" autoComplete="new-password" placeholder={saved ? '(saved, leave empty to keep)' : 'app password, not your Leadora password'} value={s.password} onChange={set('password')} /></label>
        <label className="text-sm">Sender name<input className="input mt-1" value={s.sender_name} onChange={set('sender_name')} required /></label>
        <label className="text-sm">Sender email<input type="email" className="input mt-1" value={s.sender_email} onChange={set('sender_email')} required /></label>
        <label className="text-sm sm:col-span-2">Company address (shown in the email footer)<input className="input mt-1" value={s.company_address} onChange={set('company_address')} /></label>
        <label className="text-sm">Daily send limit<input type="number" className="input mt-1" value={s.daily_limit} onChange={set('daily_limit')} /></label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={s.use_tls} onChange={set('use_tls')} />Use TLS</label>
      </div>
      <div className="card space-y-3">
        <label className="flex items-center gap-2 font-semibold"><input type="checkbox" checked={s.imap_enabled} onChange={set('imap_enabled')} />Read replies automatically (IMAP)</label>
        <p className="hint">Leadora checks this mailbox every 5 minutes, finds answers to the emails it sent, labels them and stops follow-ups. The mailbox is opened read-only: nothing is marked as read, moved or deleted. Mailtrap's sandbox has no IMAP; use the real mailbox (Gmail: imap.gmail.com, port 993, same app password).</p>
        {s.imap_enabled && (
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-sm">IMAP host<input className="input mt-1" placeholder="imap.gmail.com" value={s.imap_host} onChange={set('imap_host')} required /></label>
            <label className="text-sm">Port<input type="number" className="input mt-1" value={s.imap_port} onChange={set('imap_port')} /></label>
            <label className="text-sm">IMAP username<input className="input mt-1" name="imap-username" autoComplete="off" placeholder="empty = same as SMTP" value={s.imap_username} onChange={set('imap_username')} /></label>
            <label className="text-sm">IMAP password<input type="password" className="input mt-1" name="imap-app-password" autoComplete="new-password" placeholder={imap?.imap_password_set ? '(saved, leave empty to keep)' : 'empty = same as SMTP'} value={s.imap_password} onChange={set('imap_password')} /></label>
          </div>
        )}
        {imap?.imap_checked_at && (
          <p className={`text-sm ${imap.imap_error ? 'text-red-700' : 'text-slate'}`} role="status">
            Last check {new Date(imap.imap_checked_at).toLocaleString()}: {imap.imap_error ? `failed (${imap.imap_error})` : 'OK'}
          </p>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <button className="btn">Save email settings</button>
        <input className="input w-full sm:w-64" type="email" placeholder="Send a test to…" value={testTo} onChange={(e) => setTestTo(e.target.value)} />
        <button type="button" className="btn-ghost" disabled={!testTo || !saved} onClick={test}>Send test</button>
        <span className="text-sm text-slate">{msg}</span>
      </div>
    </form>
  )
}
