import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { bestContact } from '../components/Contacts'
import SequenceSettings from '../components/Sequence'
import { useAutoRefresh, useLive } from '../components/live'
import { Badge, EmptyState, PageHeader, Spinner, useDialog, useToast } from '../components/ui'

// A campaign groups leads for one outreach push: draft, approve, send, and see who replied (M08).
const STAGES = [['No draft', 'bg-slate/15 text-slate'], ['Draft', 'bg-amber-200 text-amber-900'], ['Approved', 'bg-teal text-white'],
  ['Queued', 'bg-sky-100 text-sky-900'], ['Sent', 'bg-teal/10 text-teal'], ['Failed', 'bg-red-100 text-red-800'], ['Replied', 'bg-lime text-teal']]
const STAGE_CLASS = Object.fromEntries(STAGES)
const STAGE_HINT = {
  'No draft': 'Select it and click "Draft emails".', Draft: 'Approve it in Review first.', Approved: 'Ready: type the address and send.',
  Queued: 'Waiting to send (60 s gap between emails).', Sending: 'Sending now.', Sent: 'Delivered to the mail server.', Failed: 'Sending failed. Fix email settings and retry.',
  Blocked: 'The recipient opted out.', Replied: 'They answered. See the Inbox.',
}

function CampaignDetail({ c, leads, onChanged }) {
  const toast = useToast()
  const dialog = useDialog()
  const { startJob, busy: jobBusy } = useLive()
  const [p, setP] = useState(null)
  const [to, setTo] = useState({})
  const [sel, setSel] = useState([])
  const [pick, setPick] = useState([])
  const [q, setQ] = useState('')
  const [busy, setBusy] = useState('')

  const load = useCallback(() => api(`/campaigns/${c.id}/progress`).then((d) => {
    setP(d)
    setTo((old) => ({ ...Object.fromEntries(d.rows.filter((r) => r.to_email).map((r) => [r.lead_id, r.to_email])), ...old }))
    // prefill each lead's best verified contact (Hunter-style contacts) where no address is set yet
    d.rows.filter((r) => !r.to_email).forEach((r) => api(`/leads/${r.lead_id}/contacts`).then((l) => {
      const b = bestContact(l)
      if (b) setTo((old) => (old[r.lead_id] ? old : { ...old, [r.lead_id]: b.email }))
    }).catch(() => {}))
  }).catch((e) => toast(e.message, 'error')), [c.id, toast])
  useAutoRefresh(load, 10000)

  const rows = p?.rows || []
  const ready = rows.filter((r) => r.stage === 'Approved')
  const toggle = (id) => setSel(sel.includes(id) ? sel.filter((x) => x !== id) : [...sel, id])

  async function draft() {
    const ids = sel.length ? sel : rows.filter((r) => r.stage === 'No draft').map((r) => r.lead_id)
    if (!ids.length) return toast('Every lead already has a draft.', 'error')
    try {
      const j = await api('/drafts', { method: 'POST', body: { lead_ids: ids, campaign_id: c.id } })
      startJob(j, 'Drafting'); toast(`Writing ${ids.length} email(s). Approve them in Review, then send from here.`); setSel([])
    } catch (e) { toast(e.message, 'error') }
  }

  async function sendNow() {
    const chosen = (sel.length ? ready.filter((r) => sel.includes(r.lead_id)) : ready)
    const missing = chosen.filter((r) => !to[r.lead_id]?.includes('@'))
    if (!chosen.length) return toast('No approved emails to send. Approve drafts in Review first.', 'error')
    if (missing.length) return toast(`Type an email address for ${missing.map((r) => r.name).join(', ')}.`, 'error')
    const ok = await dialog.confirm({ title: `Send ${chosen.length} email(s) now?`, okText: 'Send',
      message: `To ${chosen.map((r) => `${r.name} (${to[r.lead_id]})`).join(', ')}. Emails go out one by one, 60 seconds apart, from your email settings. Sent emails cannot be called back.` })
    if (!ok) return
    setBusy('send')
    try {
      const r = await api(`/campaigns/${c.id}/send`, { method: 'POST', body: { recipients: Object.fromEntries(chosen.map((x) => [x.lead_id, to[x.lead_id].trim()])) } })
      const done = await api('/messages/process', { method: 'POST' }).catch(() => null)
      toast(`${r.queued} queued${done?.sent ? `, ${done.sent} sent` : ''}.${r.skipped.length ? ` Skipped: ${r.skipped.map((s) => s.reason).join('; ')}.` : ''}`)
      setSel([]); load()
    } catch (e) { toast(e.message, 'error') } finally { setBusy('') }
  }

  async function retry(r) {
    try { await api(`/messages/${r.message_id}/retry`, { method: 'POST' }); await api('/messages/process', { method: 'POST' }); toast(`Retrying ${r.name}.`); load() }
    catch (e) { toast(e.message, 'error') }
  }
  async function removeLead(r) {  // FR-M08-01: the lead stays in Leads, it only leaves this campaign
    try { await api(`/campaigns/${c.id}/leads/${r.lead_id}`, { method: 'DELETE' }); toast(`${r.name} removed from ${c.name}.`); load(); onChanged() }
    catch (e) { toast(e.message, 'error') }
  }
  async function addLeads() {
    try { await api(`/campaigns/${c.id}/leads`, { method: 'POST', body: { lead_ids: pick } }); toast(`${pick.length} lead(s) added.`); setPick([]); load(); onChanged() }
    catch (e) { toast(e.message, 'error') }
  }

  const inCampaign = new Set(rows.map((r) => r.lead_id))
  const others = leads.filter((l) => !inCampaign.has(l.id) && (!q || l.name.toLowerCase().includes(q.toLowerCase())))
  if (!p) return <p className="mt-4 text-sm text-slate"><Spinner /> Loading…</p>
  return (
    <div className="mt-4 space-y-4 border-t border-slate/10 pt-4">
      <SequenceSettings c={c} onChanged={onChanged} />
      <div className="grid grid-cols-3 gap-2 sm:grid-cols-7" aria-label="Progress">
        {STAGES.map(([k, cls]) => (
          <div key={k} className="rounded-md bg-mist/60 p-2 text-center">
            <div className="text-lg font-bold">{p.counts[k] ?? 0}</div><div className={`mt-0.5 inline-block rounded-full px-1.5 text-[11px] ${cls}`}>{k}</div>
          </div>))}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <button className="btn-ghost" disabled={jobBusy || c.status !== 'Active'} onClick={draft}
          title="Write a personal email for the selected leads (or every lead without a draft)">Draft emails{sel.length ? ` (${sel.length})` : ''}</button>
        <Link className="btn-ghost" to="/review">Approve in Review</Link>
        <button className="btn" disabled={!!busy || c.status !== 'Active' || !ready.length} onClick={sendNow}>
          {busy === 'send' && <Spinner />}Send {sel.length ? 'selected' : `all approved (${ready.length})`} now</button>
        {c.status === 'Paused' && <span className="text-sm text-amber-700">Paused: queued emails wait until you resume.</span>}
      </div>

      {rows.length === 0 ? <p className="text-sm text-slate">No leads in this campaign yet. Add some below.</p> : (
        <div className="-mx-5 overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="bg-mist/60"><tr>
              <th className="th w-8"><span className="sr-only">Select</span></th><th className="th">Lead</th><th className="th">Stage</th>
              <th className="th">Send to</th><th className="th">Last activity</th><th className="th"><span className="sr-only">Actions</span></th></tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.lead_id} className="border-t border-slate/10">
                  <td className="td"><input type="checkbox" className="h-4 w-4 accent-teal" checked={sel.includes(r.lead_id)} onChange={() => toggle(r.lead_id)} aria-label={`Select ${r.name}`} /></td>
                  <td className="td"><div className="font-medium">{r.name}</div>{r.subject && <div className="max-w-56 truncate text-xs text-slate" title={r.subject}>{r.subject}</div>}</td>
                  <td className="td"><span className={`inline-block whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-semibold ${STAGE_CLASS[r.stage] || 'bg-slate/15 text-slate'}`} title={STAGE_HINT[r.stage]}>{r.stage}</span>
                    {r.reply_label && <div className="mt-0.5"><Badge value={r.reply_label} /></div>}</td>
                  <td className="td">{r.stage === 'Approved'
                    ? <input className="input w-52" type="email" placeholder="info@company.com" value={to[r.lead_id] || ''} aria-label={`Email address for ${r.name}`}
                        onChange={(e) => setTo({ ...to, [r.lead_id]: e.target.value })} />
                    : <span className="text-slate">{r.to_email || '-'}</span>}</td>
                  <td className="td text-xs text-slate">{r.sent_at ? new Date(r.sent_at).toLocaleString() : STAGE_HINT[r.stage]}
                    {r.error && r.stage !== 'Sent' && <div className="text-red-700">{r.error}</div>}</td>
                  <td className="td whitespace-nowrap text-right">
                    {r.stage === 'Failed' && <button className="mr-2 text-xs underline" onClick={() => retry(r)}>Retry</button>}
                    <button className="text-xs text-red-700 underline" onClick={() => removeLead(r)} aria-label={`Remove ${r.name} from ${c.name}`}>Remove</button>
                  </td>
                </tr>))}
            </tbody>
          </table>
        </div>)}

      <details className="rounded-md border border-slate/10 p-3">
        <summary className="cursor-pointer text-sm font-semibold">Add leads to this campaign</summary>
        <input className="input mt-2 w-full sm:w-64" type="search" placeholder="Search leads…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search leads to add" />
        <div className="mt-2 max-h-56 space-y-1 overflow-y-auto rounded-md border border-slate/10 p-2">
          {others.length === 0 && <p className="text-sm text-slate">No other leads. <Link className="underline" to="/leads">Add leads</Link></p>}
          {others.map((l) => (
            <label key={l.id} className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-teal" checked={pick.includes(l.id)}
              onChange={() => setPick(pick.includes(l.id) ? pick.filter((x) => x !== l.id) : [...pick, l.id])} />{l.name}<Badge value={l.status} className="ml-auto" /></label>))}
        </div>
        <button className="btn mt-2" disabled={!pick.length} onClick={addLeads}>Add {pick.length || ''} selected</button>
      </details>
    </div>
  )
}

export default function Campaigns() {
  const toast = useToast()
  const [campaigns, setCampaigns] = useState(null)
  const [icps, setIcps] = useState([])
  const [leads, setLeads] = useState([])
  const [form, setForm] = useState({ name: '', icp_id: '' })
  const [open, setOpen] = useState(null)

  const load = useCallback(() => api('/campaigns').then(setCampaigns).catch((e) => toast(e.message, 'error')), [toast])
  useEffect(() => { load(); api('/icps').then(setIcps).catch(() => {}); api('/leads?size=200').then(setLeads).catch(() => {}) }, [load])

  async function create(e) {
    e.preventDefault()
    try {
      const c = await api('/campaigns', { method: 'POST', body: { name: form.name, icp_id: form.icp_id || null } })
      toast(`Campaign "${form.name}" created. Add leads to it below.`); setForm({ name: '', icp_id: '' }); setOpen(c.id); load()
    } catch (err) { toast(err.message, 'error') }
  }
  async function setStatus(c, status, done) {
    try { await api(`/campaigns/${c.id}`, { method: 'PATCH', body: { status } }); toast(done); load() }
    catch (err) { toast(err.message, 'error') }
  }

  return (
    <div>
      <PageHeader title="Campaigns" subtitle="Group leads for one outreach push: draft, approve, send, and see who replied." />
      <div className="space-y-6">
        <form onSubmit={create} className="card flex flex-wrap items-end gap-3" aria-label="New campaign">
          <label className="label min-w-0 flex-1 basis-56">Campaign name<span className="text-red-700"> *</span>
            <input className="input mt-1" placeholder="e.g. UAE hospitals Q1" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required /></label>
          <label className="label">ICP
            <select className="input mt-1 w-auto" value={form.icp_id} onChange={(e) => setForm({ ...form, icp_id: e.target.value })}>
              <option value="">No ICP</option>{icps.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
            </select></label>
          <button className="btn">Create campaign</button>
        </form>

        {campaigns === null ? <p className="text-sm text-slate"><Spinner /> Loading…</p>
          : campaigns.length === 0 ? <EmptyState title="No campaigns yet" text="Create one above, then add researched leads to it." />
          : campaigns.map((c) => (
            <div key={c.id} className="card">
              <div className="flex flex-wrap items-center gap-2 sm:gap-3">
                <button className="min-w-0 flex-1 text-left font-semibold" aria-expanded={open === c.id} onClick={() => setOpen(open === c.id ? null : c.id)}>
                  <span aria-hidden="true" className="mr-2 inline-block w-3 text-slate">{open === c.id ? '▾' : '▸'}</span>{c.name}</button>
                <span className="text-sm text-slate">{c.lead_ids.length} leads</span>
                {c.status !== 'Paused' && <Badge value={c.status} />}
                {c.status === 'Paused' && <span className="rounded-full bg-amber-200 px-2 py-0.5 text-xs font-semibold text-amber-900">Paused</span>}
                {c.status === 'Active' && <button className="btn-ghost px-3 py-1.5" onClick={() => setStatus(c, 'Paused', `${c.name} paused. Queued emails wait.`)}>Pause</button>}
                {c.status === 'Paused' && <button className="btn-ghost px-3 py-1.5" onClick={() => setStatus(c, 'Active', `${c.name} resumed.`)}>Resume</button>}
                <button className="btn-ghost px-3 py-1.5" onClick={() => setStatus(c, c.status === 'Archived' ? 'Active' : 'Archived', c.status === 'Archived' ? `${c.name} restored.` : `${c.name} archived.`)}>
                  {c.status === 'Archived' ? 'Restore' : 'Archive'}</button>
              </div>
              {open === c.id && <CampaignDetail c={c} leads={leads} onChanged={load} />}
            </div>
          ))}
      </div>
    </div>
  )
}
