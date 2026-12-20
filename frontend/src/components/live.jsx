// Real-time layer: tracks background jobs (research, drafting) across pages and reloads,
// keeps live counts for the sidebar, and tells pages when data changed so they refresh.
import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, getToken } from '../api'
import { Bar, useToast } from './ui'

const LiveCtx = createContext(null)
export const useLive = () => useContext(LiveCtx)
const KEY = 'leadora_jobs'
const RUNNING = ['Queued', 'Running']

/** Re-run `fn` every `ms` and whenever background work finishes. */
export function useAutoRefresh(fn, ms = 20000) {
  const { version } = useLive()
  const ref = useRef(fn)
  useEffect(() => { ref.current = fn })
  useEffect(() => { ref.current() }, [version])
  useEffect(() => {
    const t = setInterval(() => { if (!document.hidden) ref.current() }, ms)
    return () => clearInterval(t)
  }, [ms])
}

export function LiveProvider({ children }) {
  const toast = useToast()
  const [jobs, setJobs] = useState(() => { try { return JSON.parse(localStorage.getItem(KEY)) || [] } catch { return [] } })
  const [version, setVersion] = useState(0)
  const [counts, setCounts] = useState({ review: 0, followUps: 0 })
  const bump = useCallback(() => setVersion((v) => v + 1), [])

  useEffect(() => { localStorage.setItem(KEY, JSON.stringify(jobs)) }, [jobs])

  const startJob = useCallback((job, label) => {
    setJobs((l) => [...l.filter((j) => j.id !== job.id), { ...job, label }])
  }, [])
  const dismiss = (id) => setJobs((l) => l.filter((j) => j.id !== id))

  // Poll running jobs every 2 s.
  const jobsRef = useRef(jobs)
  useEffect(() => { jobsRef.current = jobs })
  const runningKey = jobs.filter((j) => RUNNING.includes(j.status)).map((j) => j.id).join()
  useEffect(() => {
    if (!runningKey) return
    const t = setInterval(async () => {
      for (const j of jobsRef.current.filter((x) => RUNNING.includes(x.status))) {
        try {
          const n = await api(`/jobs/${j.id}`)
          setJobs((l) => l.map((x) => (x.id === j.id ? { ...x, ...n } : x)))
          if (!RUNNING.includes(n.status)) {
            bump()
            if (j.label === 'Discovering') {
              const added = Object.values(n.items || {}).filter((m) => String(m).startsWith('Added')).length
              if (n.status === 'Failed') toast(`Finding new leads failed. ${Object.values(n.items || {}).join(' ').slice(0, 160)}`, 'error')
              else toast(added ? `${added} new lead(s) found and added. Look for the "Discovered" badge.` : 'Search finished, but no new companies matched your ICP.')
              continue
            }
            const what = j.label === 'Drafting' ? 'Email drafting' : j.label === 'Contacts' ? 'Email search' : 'Research'
            if (n.status === 'Failed') toast(`${what} failed for ${n.failed} of ${n.total}. Open the lead to see why.`, 'error')
            else toast(`${what} finished: ${n.done} of ${n.total} done${n.failed ? `, ${n.failed} failed` : ''}.`)
          }
        } catch { /* keep trying */ }
      }
    }, 2000)
    return () => clearInterval(t)
  }, [runningKey, bump, toast])

  // Live counts for the sidebar.
  const loadCounts = useCallback(async () => {
    if (!getToken()) return
    try {
      const [ready, fix, due] = await Promise.all([
        api('/drafts?status=ReadyForReview'), api('/drafts?status=NeedsFix'), api('/follow-ups?due=today')])
      setCounts({ review: ready.length + fix.length, followUps: due.length })
    } catch { /* offline: keep last counts */ }
  }, [])
  useEffect(() => { loadCounts() }, [version, loadCounts])
  useEffect(() => { const t = setInterval(() => { if (!document.hidden) loadCounts() }, 20000); return () => clearInterval(t) }, [loadCounts])

  const busy = runningKey !== ''
  return (
    <LiveCtx.Provider value={{ startJob, version, bump, counts, busy, jobs }}>
      {children}
      <JobTray jobs={jobs} onDismiss={dismiss} />
    </LiveCtx.Provider>
  )
}

function JobTray({ jobs, onDismiss }) {
  if (!jobs.length) return null
  return (
    <div aria-live="polite" className="fixed bottom-4 right-4 z-40 w-80 space-y-2">
      {jobs.map((j) => {
        const live = RUNNING.includes(j.status)
        const pct = j.total ? ((j.done + j.failed) / j.total) * 100 : 0
        const what = j.label === 'Drafting' ? 'Drafting emails' : j.label === 'Discovering' ? 'Finding new leads' : j.label === 'Contacts' ? 'Finding emails' : 'Researching leads'
        return (
          <div key={j.id} className="card space-y-2 p-4 text-sm shadow-lg">
            <div className="flex items-center justify-between">
              <span className="font-semibold">{live ? `${what}…` : j.status === 'Failed' ? `${what}: failed` : `${what}: done`}</span>
              {!live && <button className="text-slate hover:text-teal" onClick={() => onDismiss(j.id)} aria-label="Dismiss">✕</button>}
            </div>
            <Bar value={live ? Math.max(pct, 5) : 100} className={j.status === 'Failed' ? 'bg-red-400' : live ? 'animate-pulse bg-teal' : 'bg-teal'} />
            {!live && j.failed > 0 && (
              <ul className="space-y-1 text-xs text-red-700">
                {Object.values(j.items || {}).filter((m) => String(m).startsWith('Failed')).slice(0, 3).map((m, i) => (
                  <li key={i}>{String(m).replace(/^Failed:\s*/, '').slice(0, 140)}</li>
                ))}
              </ul>
            )}
            <div className="flex justify-between text-xs text-slate">
              <span>{j.done} of {j.total} done{j.failed ? ` · ${j.failed} failed` : ''}</span>
              {live ? <span>Runs in the background; you can keep working.</span>
                : j.label === 'Drafting' ? <Link className="font-semibold text-teal underline" to="/review" onClick={() => onDismiss(j.id)}>Open review queue</Link> : null}
            </div>
          </div>
        )
      })}
    </div>
  )
}
