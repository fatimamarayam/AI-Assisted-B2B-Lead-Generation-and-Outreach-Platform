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
    <div className="flex min-h-screen">
      <aside className="flex w-56 flex-col bg-teal p-4 text-white">
        <div className="mb-8 flex items-center gap-2 text-xl font-bold">
          <img src="/leadora_icon.svg" alt="" className="h-8 w-8" /><span>Leadora<span className="text-lime">.</span></span>
        </div>
        <nav className="flex flex-1 flex-col gap-1">
          {NAV.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === '/'}
              className={({ isActive }) => `rounded-md px-3 py-2 text-sm ${isActive ? 'bg-lime font-semibold text-teal' : 'text-white/80 hover:bg-white/10'}`}>
              {label}
            </NavLink>
          ))}
        </nav>
        {me && (
          <div className="border-t border-white/20 pt-3 text-xs text-white/70">
            <div className="font-semibold text-white">{me.name}</div>
            <div>{me.workspace_name} ({me.role})</div>
            <button onClick={logout} className="mt-2 underline">Log out</button>
          </div>
        )}
      </aside>
      <main className="flex-1 p-8"><Outlet /></main>
    </div>
  )
}
