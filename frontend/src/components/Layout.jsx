import { useEffect, useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { api, setToken } from '../api'
import { LiveProvider, useLive } from './live'

// Grouped by the order of the workflow (SRS: ICP → leads → research → review → send → replies).
const NAV = [
  ['Overview', [['/', 'Dashboard']]],
  ['Prospecting', [['/icps', 'ICPs'], ['/leads', 'Leads']]],
  ['Outreach', [['/review', 'Review queue', 'review'], ['/campaigns', 'Campaigns'], ['/inbox', 'Inbox', 'followUps']]],
  ['Workspace', [['/settings', 'Settings']]],
]

export default function Layout() {
  return <LiveProvider><Shell /></LiveProvider>
}

function Shell() {
  const [me, setMe] = useState(null)
  const navigate = useNavigate()
  const { counts, busy } = useLive()
  useEffect(() => { api('/me').then(setMe).catch(() => navigate('/login')) }, [navigate])

  const logout = () => { setToken(null); localStorage.removeItem('leadora_jobs'); navigate('/login') }

  return (
    // Three columns: fixed sidebar | fixed-width content | free space (left empty on purpose).
    <div className="grid min-h-screen grid-cols-[15rem_minmax(0,68rem)_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-lime focus:px-3 focus:py-2 focus:text-teal">
        Skip to content</a>
      <aside className="sticky top-0 flex h-screen flex-col bg-teal px-4 py-6 text-white">
        <div className="mb-6 flex items-center gap-2 px-2 text-lg font-bold tracking-tight">
          <img src="/leadora_icon.svg" alt="" className="h-7 w-7" /><span>Leadora<span className="text-lime">.</span></span>
        </div>
        <nav aria-label="Main" className="flex flex-1 flex-col gap-4 overflow-y-auto">
          {NAV.map(([group, items]) => (
            <div key={group}>
              <div className="mb-1 px-3 text-[11px] font-semibold uppercase tracking-wider text-white/45">{group}</div>
              <div className="flex flex-col gap-0.5">
                {items.map(([to, label, countKey]) => (
                  <NavLink key={to} to={to} end={to === '/'}
                    className={({ isActive }) => `flex items-center justify-between rounded-md px-3 py-2 text-sm transition-colors ${isActive ? 'bg-white/10 font-semibold text-white shadow-[inset_3px_0_0_var(--color-lime)]' : 'text-white/75 hover:bg-white/5 hover:text-white'}`}>
                    <span>{label}</span>
                    {countKey && counts[countKey] > 0 && (
                      <span className="rounded-full bg-lime px-2 text-xs font-bold text-teal" aria-label={`${counts[countKey]} waiting`}>{counts[countKey]}</span>
                    )}
                  </NavLink>
                ))}
              </div>
            </div>
          ))}
        </nav>
        {busy && (
          <div className="mb-3 flex items-center gap-2 rounded-md bg-white/10 px-3 py-2 text-xs text-white/80" role="status">
            <span className="h-2 w-2 animate-pulse rounded-full bg-lime" />AI is working in the background
          </div>
        )}
        {me && (
          <div className="flex items-center gap-3 border-t border-white/10 px-2 pt-4 text-xs">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-lime font-bold text-teal" aria-hidden="true">
              {me.name?.[0]?.toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <div className="truncate font-semibold text-white">{me.name}</div>
              <div className="truncate text-white/55">{me.workspace_name} · {me.role}</div>
            </div>
            <button onClick={logout} className="rounded px-1 text-white/70 hover:text-white">Log out</button>
          </div>
        )}
      </aside>
      <main id="main" tabIndex={-1} className="min-w-0 border-r border-slate/10 bg-white/40 px-10 py-8 outline-none"><Outlet /></main>
      <div aria-hidden="true" />
    </div>
  )
}
