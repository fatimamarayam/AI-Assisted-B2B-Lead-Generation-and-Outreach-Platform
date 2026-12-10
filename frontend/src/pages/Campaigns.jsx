import { useEffect, useState } from 'react'
import { api } from '../api'
import { Badge, EmptyState, PageHeader, Spinner, useToast } from '../components/ui'

export default function Campaigns() {
  const toast = useToast()
  const [campaigns, setCampaigns] = useState(null)
  const [icps, setIcps] = useState([])
  const [leads, setLeads] = useState([])
  const [form, setForm] = useState({ name: '', icp_id: '' })
  const [open, setOpen] = useState(null)
  const [pick, setPick] = useState([])

  const load = () => api('/campaigns').then(setCampaigns).catch((e) => toast(e.message, 'error'))
  useEffect(() => { load(); api('/icps').then(setIcps).catch(() => {}); api('/leads?size=200').then(setLeads).catch(() => {}) }, [])
  const byId = Object.fromEntries(leads.map((l) => [l.id, l]))

  async function create(e) {
    e.preventDefault()
    try {
      await api('/campaigns', { method: 'POST', body: { name: form.name, icp_id: form.icp_id || null } })
      toast(`Campaign "${form.name}" created. Open it to add leads.`); setForm({ name: '', icp_id: '' }); load()
    } catch (err) { toast(err.message, 'error') }
  }
  async function addLeads(c) {
    try { await api(`/campaigns/${c.id}/leads`, { method: 'POST', body: { lead_ids: pick } }); toast(`${pick.length} lead(s) added to ${c.name}.`); setPick([]); load() }
    catch (err) { toast(err.message, 'error') }
  }
  async function removeLead(c, id) {  // FR-M08-01: the lead stays in Leads, it only leaves this campaign
    try { await api(`/campaigns/${c.id}/leads/${id}`, { method: 'DELETE' }); toast(`${byId[id]?.name || 'Lead'} removed from ${c.name}.`); load() }
    catch (err) { toast(err.message, 'error') }
  }
  async function archive(c) {
    try {
      await api(`/campaigns/${c.id}`, { method: 'PATCH', body: { status: c.status === 'Active' ? 'Archived' : 'Active' } })
      toast(c.status === 'Active' ? `${c.name} archived.` : `${c.name} restored.`); load()
    } catch (err) { toast(err.message, 'error') }
  }

  return (
    <div>
      <PageHeader title="Campaigns" subtitle="Group leads for one outreach push and track each group's funnel on the dashboard." />
      <div className="space-y-6">
        <form onSubmit={create} className="card flex flex-wrap items-end gap-3" aria-label="New campaign">
          <label className="label min-w-64 flex-1">Campaign name<span className="text-red-700"> *</span>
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
              <div className="flex items-center justify-between gap-3">
                <button className="flex-1 text-left font-semibold" aria-expanded={open === c.id} onClick={() => { setOpen(open === c.id ? null : c.id); setPick([]) }}>
                  <span aria-hidden="true" className="mr-2 inline-block w-3 text-slate">{open === c.id ? '▾' : '▸'}</span>{c.name}</button>
                <span className="text-sm text-slate">{c.lead_ids.length} leads</span><Badge value={c.status} />
                <button className="btn-ghost" onClick={() => archive(c)}>{c.status === 'Active' ? 'Archive' : 'Restore'}</button>
              </div>
              {open === c.id && (
                <div className="mt-4 grid gap-6 border-t border-slate/10 pt-4 md:grid-cols-2">
                  <div><h3 className="mb-2 text-sm font-semibold">In this campaign</h3>
                    {c.lead_ids.length === 0 && <p className="text-sm text-slate">No leads yet.</p>}
                    {c.lead_ids.map((id) => (
                      <div key={id} className="flex items-center justify-between gap-2 py-0.5 text-sm">
                        <span className="flex-1">{byId[id]?.name}</span><Badge value={byId[id]?.status} />
                        <button className="text-xs text-red-700 underline" onClick={() => removeLead(c, id)} aria-label={`Remove ${byId[id]?.name} from ${c.name}`}>Remove</button>
                      </div>))}</div>
                  <div><h3 className="mb-2 text-sm font-semibold">Add leads</h3>
                    <div className="max-h-56 space-y-1 overflow-y-auto rounded-md border border-slate/10 p-2">
                      {leads.filter((l) => !c.lead_ids.includes(l.id)).map((l) => (
                        <label key={l.id} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={pick.includes(l.id)}
                          onChange={() => setPick(pick.includes(l.id) ? pick.filter((x) => x !== l.id) : [...pick, l.id])} />{l.name}</label>))}
                    </div>
                    <button className="btn mt-2" disabled={!pick.length} onClick={() => addLeads(c)}>Add {pick.length || ''} selected</button></div>
                </div>
              )}
            </div>
          ))}
      </div>
    </div>
  )
}
