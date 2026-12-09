import { useEffect, useState } from 'react'
import { api } from '../api'

export default function Campaigns() {
  const [campaigns, setCampaigns] = useState([])
  const [icps, setIcps] = useState([])
  const [leads, setLeads] = useState([])
  const [form, setForm] = useState({ name: '', icp_id: '' })
  const [open, setOpen] = useState(null)
  const [pick, setPick] = useState([])
  const [error, setError] = useState('')

  const load = () => api('/campaigns').then(setCampaigns).catch((e) => setError(e.message))
  useEffect(() => { load(); api('/icps').then(setIcps); api('/leads?size=200').then(setLeads) }, [])
  const byId = Object.fromEntries(leads.map((l) => [l.id, l]))

  async function create(e) {
    e.preventDefault(); setError('')
    try { await api('/campaigns', { method: 'POST', body: { name: form.name, icp_id: form.icp_id || null } }); setForm({ name: '', icp_id: '' }); load() }
    catch (err) { setError(err.message) }
  }
  async function addLeads(c) {
    await api(`/campaigns/${c.id}/leads`, { method: 'POST', body: { lead_ids: pick } }); setPick([]); load()
  }
  async function archive(c) { await api(`/campaigns/${c.id}`, { method: 'PATCH', body: { status: c.status === 'Active' ? 'Archived' : 'Active' } }); load() }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Campaigns</h1>
      <form onSubmit={create} className="card flex flex-wrap gap-2">
        <input className="input flex-1" placeholder="Campaign name (e.g. UAE hospitals Q1)" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
        <select className="input w-auto" value={form.icp_id} onChange={(e) => setForm({ ...form, icp_id: e.target.value })}>
          <option value="">No ICP</option>{icps.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
        </select>
        <button className="btn">Create campaign</button>
        {error && <p className="w-full text-sm text-red-700">{error}</p>}
      </form>
      {campaigns.map((c) => (
        <div key={c.id} className="card">
          <div className="flex items-center justify-between">
            <button className="text-left font-semibold" onClick={() => setOpen(open === c.id ? null : c.id)}>{c.name}</button>
            <div className="flex items-center gap-3 text-sm text-slate">{c.lead_ids.length} leads · {c.status}
              <button className="underline" onClick={() => archive(c)}>{c.status === 'Active' ? 'Archive' : 'Restore'}</button></div>
          </div>
          {open === c.id && (
            <div className="mt-3 grid gap-4 md:grid-cols-2">
              <div><h3 className="text-sm font-semibold">In this campaign</h3>
                {c.lead_ids.map((id) => <div key={id} className="text-sm">{byId[id]?.name} <span className="text-slate">({byId[id]?.status})</span></div>)}</div>
              <div><h3 className="text-sm font-semibold">Add leads</h3>
                <div className="max-h-48 overflow-y-auto">
                  {leads.filter((l) => !c.lead_ids.includes(l.id)).map((l) => (
                    <label key={l.id} className="flex gap-2 text-sm"><input type="checkbox" checked={pick.includes(l.id)}
                      onChange={() => setPick(pick.includes(l.id) ? pick.filter((x) => x !== l.id) : [...pick, l.id])} />{l.name}</label>))}
                </div>
                <button className="btn mt-2" disabled={!pick.length} onClick={() => addLeads(c)}>Add {pick.length || ''}</button></div>
            </div>
          )}
        </div>
      ))}
    </div>
  )
}
