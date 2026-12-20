import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { api, setToken } from '../api'
import { LiveProvider, useLive } from './live'

// Grouped by the order of the workflow (SRS: ICP → leads → research → review → send → replies).
const NAV = [
  ['Overview', [['/', 'Dashboard']]],
  ['Prospecting', [['/icps', 'ICPs'], ['/leads', 'Leads']]],
  ['Outreach', [['/review', 'Review queue', 'review'], ['/campaigns', 'Campaigns'], ['/inbox', 'Inbox', 'followUps']]],
  ['Tools', [['/email-verifier', 'Email verifier']]],
  ['Workspace', [['/settings', 'Settings']]],
]

export default function Layout() {
  return <LiveProvider><Shell /></LiveProvider>
}

function Shell() {
  const [me, setMe] = useState(null)
  const navigate = useNavigate()
  const { counts, busy } = useLive()
  const [menuOpen, setMenuOpen] = useState(false)
  const location = useLocation()
  useEffect(() => { setMenuOpen(false) }, [location.pathname])  // close the mobile menu after navigating
  useEffect(() => { api('/me').then(setMe).catch(() => navigate('/login')) }, [navigate])

  const logout = () => { setToken(null); localStorage.removeItem('leadora_jobs'); navigate('/login') }

  return (
    // Desktop: three columns (fixed sidebar | content | free space). Phone/tablet: top bar + slide-in menu.
    <div className="min-h-screen lg:grid lg:grid-cols-[15rem_minmax(0,68rem)_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-lime focus:px-3 focus:py-2 focus:text-teal">
        Skip to content</a>
      <header className="sticky top-0 z-30 flex items-center justify-between bg-teal px-4 py-3 text-white lg:hidden">
        <div className="flex items-center gap-2 font-bold"><img src="/leadora_icon.svg" alt="" className="h-6 w-6" />Leadora<span className="-ml-2 text-lime">.</span></div>
        <button type="button" onClick={() => setMenuOpen((o) => !o)} aria-expanded={menuOpen} aria-controls="main-menu"
          className="flex h-11 w-11 items-center justify-center rounded-md hover:bg-white/10" aria-label={menuOpen ? 'Close menu' : 'Open menu'}>
          <svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            {menuOpen ? <path d="M6 6l12 12M18 6L6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}</svg>
        </button>
      </header>
      {menuOpen && <div className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={() => setMenuOpen(false)} aria-hidden="true" />}
      <aside id="main-menu" className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col bg-teal px-4 py-6 text-white transition-transform lg:sticky lg:top-0 lg:z-auto lg:h-screen lg:w-auto lg:translate-x-0 ${menuOpen ? 'translate-x-0' : '-translate-x-full'}`}>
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
            <button onClick={logout} className="rounded px-2 py-1.5 text-white/70 hover:bg-white/10 hover:text-white">Log out</button>
          </div>
        )}
      </aside>
      <main id="main" tabIndex={-1} className="min-w-0 border-r border-slate/10 bg-white/40 px-4 py-6 outline-none sm:px-6 lg:px-10 lg:py-8"><Outlet /></main>
      <div aria-hidden="true" className="hidden lg:block" />
    </div>
  )
}
