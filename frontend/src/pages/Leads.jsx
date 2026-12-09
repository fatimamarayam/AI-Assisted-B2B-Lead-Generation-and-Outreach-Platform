import { useEffect, useState } from 'react'
import { api } from '../api'

const TIER_STYLE = {
  Hot: 'bg-lime text-teal', Warm: 'bg-amber-200 text-amber-900',
  Cold: 'bg-slate/20 text-slate', Disqualified: 'bg-red-100 text-red-800',
}
const EMPTY = { name: '', website: '', industry: '', country: '', city: '', employees: '', ownership: '' }

export default function Leads() {
  const [leads, setLeads] = useState([])
  const [icps, setIcps] = useState([])
  const [icpId, setIcpId] = useState('')
  const [scores, setScores] = useState({})
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState('')
  const [detail, setDetail] = useState(null)

  const load = () => api('/leads').then(setLeads).catch((e) => setError(e.message))
  useEffect(() => {
    load()
    api('/icps').then((l) => { setIcps(l); if (l[0]) setIcpId(l[0].id) }).catch(() => {})
  }, [])

  useEffect(() => {
    if (!icpId) return
    leads.forEach((l) => api(`/leads/${l.id}/score?icp_id=${icpId}`)
      .then((s) => setScores((prev) => ({ ...prev, [l.id]: s }))).catch(() => {}))
  }, [icpId, leads])

  async function add(e) {
    e.preventDefault(); setError('')
    const body = Object.fromEntries(Object.entries(form).filter(([, v]) => v !== ''))
    if (body.employees) body.employees = Number(body.employees)
    try { await api('/leads', { method: 'POST', body }); setForm(EMPTY); load() } catch (err) { setError(err.message) }
  }

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const sorted = [...leads].sort((a, b) => (scores[b.id]?.fit_score ?? -1) - (scores[a.id]?.fit_score ?? -1))

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Leads</h1>
        <label className="text-sm">Score against{' '}
          <select className="input inline-block w-auto" value={icpId} onChange={(e) => setIcpId(e.target.value)}>
            {icps.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
          </select>
        </label>
      </div>

      <form onSubmit={add} className="card grid gap-2 sm:grid-cols-4">
        <input className="input" placeholder="Company name *" value={form.name} onChange={set('name')} required />
        <input className="input" placeholder="Website" value={form.website} onChange={set('website')} />
        <input className="input" placeholder="Industry (e.g. Hospital)" value={form.industry} onChange={set('industry')} />
        <input className="input" placeholder="Country" value={form.country} onChange={set('country')} />
        <input className="input" placeholder="City" value={form.city} onChange={set('city')} />
        <input className="input" type="number" placeholder="Employees" value={form.employees} onChange={set('employees')} />
        <input className="input" placeholder="Ownership (Private…)" value={form.ownership} onChange={set('ownership')} />
        <button className="btn">Add lead</button>
        {error && <p className="text-sm text-red-700 sm:col-span-4">{error}</p>}
      </form>

      <div className="card overflow-x-auto p-0">
        <table className="w-full text-sm">
          <thead className="bg-mist text-left text-slate">
            <tr><th className="p-3">Company</th><th>Location</th><th>Industry</th><th>FitScore</th><th>Tier</th><th>Completeness</th></tr>
          </thead>
          <tbody>
            {sorted.length === 0 && <tr><td colSpan="6" className="p-4 text-slate">No leads yet. Add one above.</td></tr>}
            {sorted.map((l) => {
              const s = scores[l.id]
              return (
                <tr key={l.id} className="cursor-pointer border-t border-slate/10 hover:bg-mist/50" onClick={() => setDetail(s ? { lead: l, score: s } : null)}>
                  <td className="p-3 font-medium">{l.name}<div className="text-xs text-slate">{l.domain}</div></td>
                  <td>{[l.city, l.country].filter(Boolean).join(', ')}</td>
                  <td>{l.industry}</td>
                  <td className="font-semibold">{s ? s.fit_score.toFixed(0) : '…'}</td>
                  <td>{s && <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${TIER_STYLE[s.tier]}`}>{s.tier}</span>}
                    {s?.needs_research && <span className="ml-1 text-xs text-amber-700">Needs research</span>}</td>
                  <td>{s ? `${Math.round(s.completeness * 100)}%` : ''}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      {detail && (
        <div className="card">
          <div className="flex justify-between">
            <h2 className="font-semibold">Why {detail.lead.name} scored {detail.score.fit_score.toFixed(0)}</h2>
            <button className="text-sm underline" onClick={() => setDetail(null)}>Close</button>
          </div>
          <ul className="mt-2 space-y-1 text-sm">
            {detail.score.reasons.map((r, i) => (
              <li key={i} className={r.direction === '+' ? 'text-green-800' : 'text-red-800'}>
                {r.direction === '+' ? '▲' : '▼'} {r.detail} ({r.direction}{r.points.toFixed(1)} pts)
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
