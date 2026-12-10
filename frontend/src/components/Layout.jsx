import { useEffect, useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { api, setToken } from '../api'

const NAV = [
  ['/', 'Dashboard'], ['/icps', 'ICPs'], ['/leads', 'Leads'], ['/campaigns', 'Campaigns'],
  ['/review', 'Review queue'], ['/inbox', 'Inbox'], ['/settings', 'Settings'],
]

export default function Layout() {
  const [me, setMe] = useState(null)
  const navigate = useNavigate()
  useEffect(() => { api('/me').then(setMe).catch(() => navigate('/login')) }, [navigate])

  const logout = () => { setToken(null); navigate('/login') }

  return (
    // Three columns: fixed sidebar | fixed-width content | free space (left empty on purpose).
    <div className="grid min-h-screen grid-cols-[15rem_minmax(0,68rem)_1fr]">
      <aside className="sticky top-0 flex h-screen flex-col bg-teal px-4 py-6 text-white">
        <div className="mb-8 flex items-center gap-2 px-2 text-lg font-bold tracking-tight">
          <img src="/leadora_icon.svg" alt="" className="h-7 w-7" /><span>Leadora<span className="text-lime">.</span></span>
        </div>
        <div className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-white/40">Workspace</div>
        <nav className="flex flex-1 flex-col gap-0.5">
          {NAV.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === '/'}
              className={({ isActive }) => `rounded-md px-3 py-2 text-sm transition-colors ${isActive ? 'bg-white/10 font-semibold text-white shadow-[inset_3px_0_0_var(--color-lime)]' : 'text-white/70 hover:bg-white/5 hover:text-white'}`}>
              {label}
            </NavLink>
          ))}
        </nav>
        {me && (
          <div className="flex items-center gap-3 border-t border-white/10 px-2 pt-4 text-xs">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-lime font-bold text-teal">
              {me.name?.[0]?.toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <div className="truncate font-semibold text-white">{me.name}</div>
              <div className="truncate text-white/50">{me.workspace_name} · {me.role}</div>
            </div>
            <button onClick={logout} className="text-white/60 hover:text-white" title="Log out">Log out</button>
          </div>
        )}
      </aside>
      <main className="min-w-0 border-r border-slate/10 bg-white/40 px-10 py-8"><Outlet /></main>
      <div aria-hidden="true" />
    </div>
  )
}
