// Contacts and email verification (Hunter-style): used by the lead panel, Review, Campaigns and the Email verifier page.
import { useEffect, useState } from 'react'
import { api } from '../api'
import { Spinner, useDialog, useToast } from './ui'

export const STATUS = {
  valid: ['Valid', 'bg-green-100 text-green-900'],
  accept_all: ['Accept-all', 'bg-amber-100 text-amber-900'],
  unknown: ['Unknown', 'bg-slate/15 text-slate'],
  unverified: ['Not verified', 'bg-slate/10 text-slate'],
  invalid: ['Invalid', 'bg-red-100 text-red-900'],
  disposable: ['Disposable', 'bg-sky-100 text-sky-900'],
  webmail: ['Webmail', 'bg-sky-100 text-sky-900'],
}
export const CHECKS = [['syntax', 'Valid format'], ['disposable', 'Not a temporary mailbox'], ['webmail', 'Company address (not Gmail etc.)'],
  ['mx', 'Domain receives email (MX)'], ['smtp', 'Mail server accepts this mailbox'], ['accept_all', 'Server does not accept every address']]

export function checkResult(k, v) {
  if (k === 'disposable' || k === 'webmail' || k === 'accept_all') return v == null ? null : !v
  if (k === 'smtp') return v == null ? null : v < 300
  return !!v
}

export function StatusBadge({ status, checks, score }) {
  const [label, cls] = STATUS[status] || STATUS.unverified
  const tip = checks ? CHECKS.map(([k, l]) => { const r = checkResult(k, checks[k]); return `${r == null ? '?' : r ? '✓' : '✗'} ${l}` }).join('\n') : undefined
  return <span className={`whitespace-nowrap rounded px-1.5 py-0.5 text-xs font-medium ${cls}`} title={tip}>{label}{score != null ? ` · ${score}%` : ''}</span>
}

export const STATUS_HELP = {
  invalid: 'This address bounces. Pick another contact.',
  disposable: 'Temporary mailbox. Pick another contact.',
  unknown: "The mail server couldn't confirm this mailbox. It may still work.",
  unverified: 'Not verified yet. Verify it before sending.',
  accept_all: 'The server accepts every address, so this one cannot be confirmed.',
}

/* Best address to send to: first valid personal, then accept-all/unknown personal, then generic. Never invalid/disposable. */
export function bestContact(contacts) {
  const ok = (contacts || []).filter((c) => c.email && !['invalid', 'disposable'].includes(c.email_status))
  const rank = (c) => (c.email_type === 'personal' ? 0 : 10) + ({ valid: 0, webmail: 1, accept_all: 2, unknown: 3, unverified: 4 }[c.email_status] ?? 5)
  return [...ok].sort((a, b) => rank(a) - rank(b) || b.confidence - a.confidence)[0] || null
}

function Copy({ text }) {
  const [done, setDone] = useState(false)
  return <button type="button" className="text-xs text-slate underline" aria-label={`Copy ${text}`}
    onClick={() => navigator.clipboard?.writeText(text).then(() => { setDone(true); setTimeout(() => setDone(false), 1500) })}>{done ? 'Copied' : 'Copy'}</button>
}

const pageLabel = (u) => { try { const x = new URL(u); return x.hostname.replace(/^www\./, '') + (x.pathname.replace(/\/$/, '') || '/') } catch { return u } }

export function LeadContacts({ lead, facts }) {
  const toast = useToast()
  const dialog = useDialog()
  const [list, setList] = useState(null)
  const [busy, setBusy] = useState('')
  const [form, setForm] = useState({ name: '', title: '' })
  const people = (facts || []).filter((f) => f.field === 'decision_maker').map((f) => f.value)

  const load = () => api(`/leads/${lead.id}/contacts`).then(setList).catch(() => setList([]))
  useEffect(() => { setList(null); load() }, [lead.id]) // eslint-disable-line react-hooks/exhaustive-deps

  async function run(key, fn, okMsg) {
    setBusy(key)
    try { const r = await fn(); if (okMsg) toast(okMsg(r)); await load() } catch (e) { toast(e.message, 'error') } finally { setBusy('') }
  }
  const domainSearch = () => run('domain', () => api(`/leads/${lead.id}/domain-search`, { method: 'POST' }),
    (r) => (r.length ? `Found ${r.length} address(es) on ${lead.domain}.` : `No addresses are published on ${lead.domain}. Try Find email with a name.`))
  const find = (name, title = '') => run(`find:${name}`, () => api(`/leads/${lead.id}/contacts/find`, { method: 'POST', body: { name, title } }),
    (c) => `${c.email} (${(STATUS[c.email_status] || STATUS.unverified)[0]})`)
  const verify = (c) => run(`v:${c.id}`, () => api(`/contacts/${c.id}/verify`, { method: 'POST' }))
  async function remove(c) {
    if (!(await dialog.confirm({ title: 'Delete this contact?', message: `${c.name || c.email}`, okText: 'Delete', danger: true }))) return
    run(`d:${c.id}`, () => api(`/contacts/${c.id}`, { method: 'DELETE' }))
  }
  const has = (name) => list?.some((c) => c.name?.toLowerCase() === name.toLowerCase())

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className="btn" disabled={!lead.domain || !!busy} onClick={domainSearch}
          title={lead.domain ? `Read ${lead.domain} (home, contact, about, team pages)` : 'Add a website first'}>{busy === 'domain' && <Spinner />}Find emails on website</button>
        {!lead.domain && <span className="text-xs text-slate">This lead has no website yet.</span>}
      </div>

      {people.filter((p) => !has(p)).length > 0 && (
        <div className="rounded-md bg-mist/60 p-3">
          <div className="text-xs uppercase tracking-wide text-slate">Decision makers from research</div>
          <ul className="mt-1 space-y-1">{people.filter((p) => !has(p)).map((p) => (
            <li key={p} className="flex items-center justify-between gap-2"><span>{p}</span>
              <button type="button" className="btn-ghost px-2 py-1 text-xs" disabled={!lead.domain || !!busy} onClick={() => find(p)}>{busy === `find:${p}` && <Spinner />}Find email</button></li>))}</ul>
        </div>)}

      <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); find(form.name, form.title); setForm({ name: '', title: '' }) }}>
        <label className="label min-w-0 flex-1 basis-36">Name<input className="input mt-1" required minLength={2} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Raza Siddiqui" /></label>
        <label className="label min-w-0 flex-1 basis-28">Job title<input className="input mt-1" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="e.g. CIO" /></label>
        <button className="btn-ghost" disabled={!lead.domain || !!busy}>Find email</button>
      </form>

      {list === null ? <p className="text-slate"><Spinner /> Loading contacts…</p>
        : list.length === 0 ? <p className="rounded-md border border-dashed border-slate/30 p-4 text-center text-slate">No contacts yet. Search the website or find a person's email above.</p> : (
          <ul className="divide-y divide-slate/10 rounded-md border border-slate/10">
            {list.map((c) => (
              <li key={c.id} className="space-y-1 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium">{c.name || (c.email_type === 'generic' ? 'Company inbox' : 'Unknown name')}{c.title && <span className="font-normal text-slate"> · {c.title}</span>}</span>
                  <StatusBadge status={c.email_status} />
                </div>
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <span className="break-all">{c.email || 'no email'}</span>{c.email && <Copy text={c.email} />}
                  <span className="text-xs text-slate">{c.email_type === 'generic' ? 'Generic' : 'Personal'} · confidence {c.confidence}%</span>
                </div>
                <div className="flex flex-wrap items-center gap-3 text-xs">
                  {c.source_url?.startsWith('http') ? <a className="underline" href={c.source_url} target="_blank" rel="noreferrer">{pageLabel(c.source_url)} ↗</a>
                    : <span className="text-slate">{c.origin === 'pattern' ? "Built from the company's email pattern" : c.origin === 'user' ? 'Added by you' : c.source_url}</span>}
                  <span className="ml-auto flex gap-3">
                    {c.email && <button type="button" className="underline" disabled={!!busy} onClick={() => verify(c)}>{busy === `v:${c.id}` ? <Spinner /> : 'Verify'}</button>}
                    <button type="button" className="text-red-700 underline" disabled={!!busy} onClick={() => remove(c)}>Delete</button>
                  </span>
                </div>
              </li>))}
          </ul>)}
      <p className="hint">Verification asks the company's mail server whether the mailbox exists. No email is sent. Invalid and disposable addresses are never emailed.</p>
    </div>
  )
}

/* Small helper for send forms: loads a lead's contacts and returns the best one */
export function useBestContact(leadId) {
  const [best, setBest] = useState(undefined)
  useEffect(() => {
    if (!leadId) return
    setBest(undefined)
    api(`/leads/${leadId}/contacts`).then((l) => setBest(bestContact(l))).catch(() => setBest(null))
  }, [leadId])
  return best
}
