import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'

export default function Dashboard() {
  const [counts, setCounts] = useState({ icps: 0, leads: 0 })
  useEffect(() => {
    Promise.all([api('/icps'), api('/leads')]).then(([i, l]) => setCounts({ icps: i.length, leads: l.length })).catch(() => {})
  }, [])
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Dashboard</h1>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="card"><div className="text-sm text-slate">ICPs</div><div className="text-3xl font-bold">{counts.icps}</div></div>
        <div className="card"><div className="text-sm text-slate">Leads</div><div className="text-3xl font-bold">{counts.leads}</div></div>
      </div>
      <div className="card">
        <h2 className="font-semibold">Getting started</h2>
        <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm text-slate">
          <li><Link className="underline" to="/icps">Create an ICP</Link> (start from the UAE healthcare template).</li>
          <li><Link className="underline" to="/leads">Add a few leads</Link> and check their FitScore.</li>
        </ol>
        <p className="mt-3 text-xs text-slate">Funnel and charts arrive with M10 in a later sprint.</p>
      </div>
    </div>
  )
}
