import { useState } from 'react'
import { api } from '../api'
import { CHECKS, STATUS_HELP, StatusBadge, checkResult } from '../components/Contacts'
import { PageHeader, Spinner, useToast } from '../components/ui'

const SUMMARY = {
  valid: 'The mail server confirmed this mailbox. Safe to send.',
  webmail: 'A personal webmail address (Gmail, Outlook…). It works, but it is not a company address.',
  ...STATUS_HELP,
}

export default function EmailVerifier() {
  const toast = useToast()
  const [email, setEmail] = useState('')
  const [busy, setBusy] = useState(false)
  const [res, setRes] = useState(null)
  async function go(e) {
    e.preventDefault(); setBusy(true); setRes(null)
    try { setRes(await api('/emails/verify', { method: 'POST', body: { email: email.trim() } })) } catch (err) { toast(err.message, 'error') } finally { setBusy(false) }
  }
  return (
    <div className="mx-auto max-w-2xl">
      <PageHeader title="Email verifier" subtitle="Check an address before you send to it. Bounced emails hurt your sender reputation." />
      <form onSubmit={go} className="card flex flex-col gap-3 sm:flex-row sm:items-end">
        <label className="label flex-1">Email address
          <input className="input mt-1" type="email" required autoFocus value={email} onChange={(e) => setEmail(e.target.value)} placeholder="name@company.com" /></label>
        <button className="btn" disabled={busy}>{busy && <Spinner />}{busy ? 'Checking…' : 'Verify'}</button>
      </form>
      {res && (
        <section className="card mt-4 space-y-4" aria-live="polite">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="break-all text-lg font-bold">{res.email}</span>
            <StatusBadge status={res.status} score={res.score} />
          </div>
          <p className="text-sm">{SUMMARY[res.status]}</p>
          <ul className="grid gap-2 sm:grid-cols-2">
            {CHECKS.map(([k, label]) => {
              const r = checkResult(k, res.checks?.[k])
              return (
                <li key={k} className="flex items-center gap-2 rounded-md border border-slate/10 p-2 text-sm">
                  <span aria-hidden="true" className={`flex h-5 w-5 items-center justify-center rounded-full text-xs ${r == null ? 'bg-slate/15 text-slate' : r ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'}`}>{r == null ? '?' : r ? '✓' : '✗'}</span>
                  <span>{label}{r == null && <span className="text-slate"> (not checked)</span>}</span>
                </li>)
            })}
          </ul>
          {res.checks?.smtp == null && res.checks?.mx && <p className="hint">The mailbox check needs port 25. Many office and campus networks block it, or the mail server refuses checks from them. The result is then Unknown.</p>}
        </section>)}
    </div>
  )
}
