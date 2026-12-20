import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, download } from '../api'
import FitScoreChart from '../components/FitScoreChart'
import { useAutoRefresh } from '../components/live'
import { PageHeader, useToast } from '../components/ui'

const TIER_COLOR = { Hot: 'bg-lime', Warm: 'bg-amber-300', Cold: 'bg-slate/40', Disqualified: 'bg-red-300' }

export default function Dashboard() {
  const toast = useToast()
  const [campaigns, setCampaigns] = useState([])
  const [campaignId, setCampaignId] = useState('')
  const [funnel, setFunnel] = useState(null)
  const [stats, setStats] = useState(null)
  const [due, setDue] = useState([])
  const [setup, setSetup] = useState(null)
  const [updated, setUpdated] = useState(null)

  const load = useCallback(() => {
    api('/campaigns').then(setCampaigns).catch(() => {})
    api('/dashboard/stats').then(setStats).catch(() => {})
    api('/follow-ups?due=today').then(setDue).catch(() => {})
    Promise.all([api('/icps'), api('/leads'), api('/profile').catch(() => null), api('/drafts')])
      .then(([i, l, p, d]) => setSetup({ icp: i.length > 0, profile: !!p?.services?.length, leads: l.length > 0,
        researched: l.some((x) => x.status !== 'New'), drafted: d.length > 0, approved: d.some((x) => ['Approved', 'Sent'].includes(x.status)) }))
      .catch(() => {})
    setUpdated(new Date())
  }, [])
  useAutoRefresh(load, 30000)
  useEffect(() => {
    api(`/dashboard/funnel${campaignId ? `?campaign_id=${campaignId}` : ''}`).then(setFunnel).catch(() => {})
  }, [campaignId, updated])

  const max = funnel ? Math.max(1, funnel.stages[0].count) : 1
  const totalTier = stats ? Math.max(1, Object.values(stats.tiers).reduce((a, b) => a + b, 0)) : 1
  const steps = setup && [
    ['Create an ICP (who you sell to)', setup.icp, '/icps'],
    ['Fill in your business profile and services', setup.profile, '/settings'],
    ['Add or import leads', setup.leads, '/leads'],
    ['Research a lead with AI', setup.researched, '/leads'],
    ['Draft a personal email', setup.drafted, '/leads'],
    ['Review and approve it', setup.approved, '/review'],
  ]
  const left = steps?.filter((s) => !s[1]).length

  async function exportCsv() {
    try { await download('/leads-export.csv', 'leadora_leads.csv'); toast('Leads exported as CSV.') } catch (e) { toast(e.message, 'error') }
  }

  return (
    <div>
      <PageHeader title="Dashboard" subtitle={`Your pipeline at a glance. ${updated ? `Updated ${updated.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}, refreshes automatically.` : ''}`}
        actions={<button className="btn-ghost" onClick={exportCsv}>Export leads (CSV)</button>} />

      <div className="space-y-6">
        {steps && left > 0 && (
          <section className="card" aria-label="Getting started">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-semibold">Getting started</h2>
              <span className="text-sm text-slate">{steps.length - left} of {steps.length} done</span>
            </div>
            <ol className="grid gap-2 sm:grid-cols-2">
              {steps.map(([label, done, to], i) => (
                <li key={label} className="flex items-center gap-3 text-sm">
                  <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${done ? 'bg-lime text-teal' : 'bg-mist text-slate'}`} aria-hidden="true">{done ? '✓' : i + 1}</span>
                  {done ? <span className="text-slate line-through">{label}</span> : <Link className="font-medium underline" to={to}>{label}</Link>}
                </li>
              ))}
            </ol>
          </section>
        )}

        {stats?.counters && (
          <section aria-label="Usage" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {[['Leads', stats.counters.leads, '/leads'], ['Contacts found', stats.counters.contacts, '/leads'],
              ['Verified emails', stats.counters.verified, '/email-verifier'], ['Emails sent', stats.counters.sent, '/campaigns']].map(([label, n, to]) => (
              <Link key={label} to={to} className="card block p-4 transition hover:border-teal/40">
                <div className="text-xs uppercase tracking-wide text-slate">{label}</div>
                <div className="mt-1 text-2xl font-bold text-teal">{n.toLocaleString()}</div>
              </Link>))}
          </section>)}

        <section className="card" aria-label="Fit score per lead">
          <div className="mb-1 flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="font-semibold">Fit score per lead</h2>
            {stats?.leads?.length > 0 && <span className="text-sm text-slate">{stats.tiers.Hot} hot · {stats.tiers.Warm} warm · {stats.leads.length} scored</span>}
          </div>
          <p className="hint mb-3">How well each lead matches your ICP (0 to 100). 75 and above is Hot, 50 to 74 is Warm. Click a lead to see why.</p>
          {stats?.leads?.length ? <FitScoreChart leads={stats.leads} />
            : stats && !stats.icp_id ? <p className="text-sm text-slate"><Link className="underline" to="/icps">Create an ICP</Link> to score your leads.</p>
              : <p className="text-sm text-slate">No leads yet. <Link className="underline" to="/leads">Add leads</Link> to see their scores here.</p>}
        </section>

        {funnel && (
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            {[['Leads', funnel.stages[0]?.count ?? 0], ['Reply rate', `${Math.round(funnel.reply_rate * 100)}%`],
              ['Positive replies', `${Math.round(funnel.positive_reply_rate * 100)}%`], ['Follow-ups due today', due.length]].map(([k, v]) => (
              <div key={k} className="card"><div className="text-xs uppercase tracking-wide text-slate">{k}</div><div className="mt-1 text-2xl font-bold">{v}</div></div>
            ))}
          </div>
        )}

        <section className="card">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="font-semibold">Pipeline funnel</h2>
            <select className="input w-auto" value={campaignId} onChange={(e) => setCampaignId(e.target.value)} aria-label="Campaign">
              <option value="">All leads</option>
              {campaigns.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </div>
          {funnel?.stages.map((s) => (
            <div key={s.stage} className="mb-2 flex items-center gap-3 text-sm">
              <div className="w-28 shrink-0 text-slate sm:w-44">{s.stage}</div>
              <div className="h-6 flex-1 rounded bg-mist" role="img" aria-label={`${s.stage}: ${s.count}`}>
                <div className="h-6 rounded bg-teal transition-all" style={{ width: `${(s.count / max) * 100}%` }} />
              </div>
              <div className="w-10 text-right font-semibold">{s.count}</div>
            </div>
          ))}
        </section>

        <div className="grid gap-4 md:grid-cols-2">
          <section className="card">
            <h2 className="mb-3 font-semibold">Lead tiers</h2>
            {stats && Object.entries(stats.tiers).map(([t, n]) => (
              <div key={t} className="mb-1 flex items-center gap-2 text-sm">
                <span className={`h-3 w-3 rounded-full ${TIER_COLOR[t]}`} aria-hidden="true" /><span className="flex-1">{t}</span><b>{n}</b>
                <span className="w-10 text-right text-slate">{Math.round((n / totalTier) * 100)}%</span>
              </div>
            ))}
            {stats && !stats.icp_id && <p className="text-sm text-slate"><Link className="underline" to="/icps">Create an ICP</Link> to see tiers.</p>}
          </section>
          <section className="card">
            <h2 className="mb-3 font-semibold">Top trigger events</h2>
            {stats?.top_triggers.length ? stats.top_triggers.map((t) => (
              <div key={t.type} className="flex justify-between text-sm"><span>{t.type.replaceAll('_', ' ')}</span><b>{t.count}</b></div>
            )) : <p className="text-sm text-slate">None yet. Research some leads to find news like expansions or new hires.</p>}
          </section>
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          <section className="card md:col-span-2">
            <h2 className="mb-3 font-semibold">Campaign results</h2>
            {stats?.campaigns?.length ? (
              <table className="w-full text-sm">
                <thead><tr className="text-left text-xs uppercase tracking-wide text-slate">
                  <th className="pb-2">Campaign</th><th className="pb-2 text-right">Sent</th><th className="pb-2 text-right">Replied</th>
                  <th className="pb-2 text-right">Reply rate</th><th className="pb-2 text-right">Positive</th></tr></thead>
                <tbody>
                  {stats.campaigns.map((c) => (
                    <tr key={c.campaign_id || c.name} className="border-t border-slate/10">
                      <td className="py-1.5">{c.name}</td><td className="text-right">{c.sent}</td><td className="text-right">{c.replied}</td>
                      <td className="text-right font-semibold">{Math.round(c.reply_rate * 100)}%</td>
                      <td className="text-right">{Math.round(c.positive_reply_rate * 100)}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : <p className="text-sm text-slate">No campaign emails sent yet. <Link className="underline" to="/campaigns">Open campaigns</Link></p>}
          </section>
          <section className="card">
            <h2 className="mb-3 font-semibold">Follow-ups due today</h2>
            {due.length ? due.map((f) => <div key={f.id} className="text-sm">{f.company_name} <span className="text-slate">(step {f.step})</span></div>)
              : <p className="text-sm text-slate">Nothing due today.</p>}
            <Link to="/inbox" className="mt-3 inline-block text-sm font-medium underline">Open inbox</Link>
          </section>
        </div>
      </div>
    </div>
  )
}
