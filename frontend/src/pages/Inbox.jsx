import { useEffect, useState } from 'react'
import { api } from '../api'

const LABELS = ['Interested', 'Not now', 'Objection', 'Referral', 'Unsubscribe', 'Out of office']
const STYLE = { Interested: 'bg-lime text-teal', 'Not now': 'bg-amber-200', Objection: 'bg-red-100 text-red-800',
  Referral: 'bg-sky-100', Unsubscribe: 'bg-red-200 text-red-900', 'Out of office': 'bg-slate/20' }

export default function Inbox() {
  const [replies, setReplies] = useState([])
  const [followUps, setFollowUps] = useState([])
  const [leads, setLeads] = useState([])
  const [form, setForm] = useState({ lead_id: '', text: '' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const load = () => { api('/replies').then(setReplies); api('/follow-ups').then(setFollowUps) }
  useEffect(() => { load(); api('/leads?size=200').then((l) => setLeads(l.filter((x) => x.status !== 'New'))) }, [])

  async function add(e) {
    e.preventDefault(); setBusy(true); setError('')
    try { await api(`/leads/${form.lead_id}/replies`, { method: 'POST', body: { text: form.text } }); setForm({ lead_id: '', text: '' }); load() }
    catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  async function relabel(r, label) { await api(`/replies/${r.id}`, { method: 'PATCH', body: { label } }); load() }
  async function done(f) { await api(`/follow-ups/${f.id}/done`, { method: 'POST' }); load() }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Inbox</h1>
      <form onSubmit={add} className="card space-y-2">
        <h2 className="font-semibold">Log a reply</h2>
        <p className="text-sm text-slate">Paste the prospect's reply. Leadora labels it and updates the lead.</p>
        <select className="input" value={form.lead_id} onChange={(e) => setForm({ ...form, lead_id: e.target.value })} required>
          <option value="">Choose the lead…</option>{leads.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
        </select>
        <textarea className="input h-24" placeholder="Reply text" value={form.text} onChange={(e) => setForm({ ...form, text: e.target.value })} required />
        <button className="btn" disabled={busy}>{busy ? 'Classifying…' : 'Add reply'}</button>
        {error && <p className="text-sm text-red-700">{error}</p>}
      </form>

      <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
        <div className="card space-y-3">
          <h2 className="font-semibold">Replies</h2>
          {replies.length === 0 && <p className="text-sm text-slate">No replies yet.</p>}
          {replies.map((r) => (
            <div key={r.id} className="border-t border-slate/10 pt-2 text-sm">
              <div className="flex items-center justify-between"><b>{r.company_name}</b>
                <select className={`rounded px-2 py-0.5 text-xs ${STYLE[r.label]}`} value={r.label} onChange={(e) => relabel(r, e.target.value)}>
                  {LABELS.map((l) => <option key={l}>{l}</option>)}</select></div>
              <p className="mt-1 whitespace-pre-wrap">{r.text}</p>
              <p className="text-xs text-slate">{r.overridden ? 'Label set by you' : `${Math.round(r.confidence * 100)}% sure: ${r.rationale}`}</p>
            </div>
          ))}
        </div>
        <div className="card space-y-2">
          <h2 className="font-semibold">Follow-ups</h2>
          {followUps.length === 0 && <p className="text-sm text-slate">No open follow-ups.</p>}
          {followUps.map((f) => (
            <div key={f.id} className="flex items-center justify-between text-sm">
              <span>{f.company_name}<br /><span className="text-xs text-slate">step {f.step}, due {new Date(f.due_at).toLocaleDateString()}</span></span>
              <button className="underline" onClick={() => done(f)}>Done</button>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
