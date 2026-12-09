import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, download } from '../api'

const TIER_COLOR = { Hot: 'bg-lime', Warm: 'bg-amber-300', Cold: 'bg-slate/40', Disqualified: 'bg-red-300' }

export default function Dashboard() {
  const [campaigns, setCampaigns] = useState([])
  const [campaignId, setCampaignId] = useState('')
  const [funnel, setFunnel] = useState(null)
  const [stats, setStats] = useState(null)
  const [due, setDue] = useState([])

  useEffect(() => {
    api('/campaigns').then(setCampaigns).catch(() => {})
    api('/dashboard/stats').then(setStats).catch(() => {})
    api('/follow-ups?due=today').then(setDue).catch(() => {})
  }, [])
  useEffect(() => {
    api(`/dashboard/funnel${campaignId ? `?campaign_id=${campaignId}` : ''}`).then(setFunnel).catch(() => {})
  }, [campaignId])

  const max = funnel ? Math.max(1, funnel.stages[0].count) : 1
  const totalTier = stats ? Math.max(1, Object.values(stats.tiers).reduce((a, b) => a + b, 0)) : 1

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Dashboard</h1>
        <button className="btn-ghost" onClick={() => download('/leads-export.csv', 'leadora_leads.csv')}>Export leads (CSV)</button>
      </div>

      <div className="card">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="font-semibold">Pipeline funnel</h2>
          <select className="input w-auto" value={campaignId} onChange={(e) => setCampaignId(e.target.value)}>
            <option value="">All leads</option>
            {campaigns.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </div>
        {funnel && funnel.stages.map((s) => (
          <div key={s.stage} className="mb-2 flex items-center gap-3 text-sm">
            <div className="w-44 text-slate">{s.stage}</div>
            <div className="h-6 flex-1 rounded bg-mist">
              <div className="h-6 rounded bg-teal" style={{ width: `${(s.count / max) * 100}%` }} />
            </div>
            <div className="w-10 text-right font-semibold">{s.count}</div>
          </div>
        ))}
        {funnel && <p className="mt-2 text-sm text-slate">Reply rate {Math.round(funnel.reply_rate * 100)}% · Positive replies {Math.round(funnel.positive_reply_rate * 100)}%</p>}
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <div className="card">
          <h2 className="mb-2 font-semibold">Lead tiers</h2>
          {stats && Object.entries(stats.tiers).map(([t, n]) => (
            <div key={t} className="mb-1 flex items-center gap-2 text-sm">
              <span className={`h-3 w-3 rounded-full ${TIER_COLOR[t]}`} /><span className="flex-1">{t}</span><b>{n}</b>
              <span className="w-10 text-right text-slate">{Math.round((n / totalTier) * 100)}%</span>
            </div>
          ))}
          {stats && !stats.icp_id && <p className="text-sm text-slate">Create an ICP to see tiers.</p>}
        </div>
        <div className="card">
          <h2 className="mb-2 font-semibold">Top trigger events</h2>
          {stats?.top_triggers.length ? stats.top_triggers.map((t) => (
            <div key={t.type} className="flex justify-between text-sm"><span>{t.type.replace('_', ' ')}</span><b>{t.count}</b></div>
          )) : <p className="text-sm text-slate">None yet. Research some leads.</p>}
        </div>
        <div className="card">
          <h2 className="mb-2 font-semibold">Follow-ups due</h2>
          {due.length ? due.map((f) => <div key={f.id} className="text-sm">{f.company_name} (step {f.step})</div>)
            : <p className="text-sm text-slate">Nothing due today.</p>}
          <Link to="/inbox" className="mt-2 inline-block text-sm underline">Open inbox</Link>
        </div>
      </div>
    </div>
  )
}
