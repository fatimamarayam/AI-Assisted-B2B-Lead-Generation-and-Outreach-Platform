// FR-M01-05 team invites and FR-M06-04 per-workspace tier thresholds. Only the Workspace Admin can change them.
import { useEffect, useState } from 'react'
import { api } from '../api'
import { Badge, Spinner, useDialog, useToast } from './ui'

export function TeamSettings({ isAdmin }) {
  const toast = useToast()
  const dialog = useDialog()
  const [team, setTeam] = useState(null)
  const [email, setEmail] = useState('')
  const [link, setLink] = useState('')
  const [busy, setBusy] = useState(false)
  const load = () => api('/team').then(setTeam).catch((e) => toast(e.message, 'error'))
  useEffect(() => { load() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  async function invite(e) {
    e.preventDefault(); setBusy(true); setLink('')
    try {
      const r = await api('/team/invites', { method: 'POST', body: { email } })
      setLink(r.link); setEmail(''); load(); toast(`Invite created for ${r.email}. It is valid for 7 days.`)
    } catch (err) { toast(err.message, 'error') } finally { setBusy(false) }
  }
  async function cancel(i) {
    if (!(await dialog.confirm({ title: 'Cancel this invite?', message: `${i.email} can no longer use the link.`, okText: 'Cancel invite', danger: true }))) return
    try { await api(`/team/invites/${i.id}`, { method: 'DELETE' }); toast('Invite cancelled.'); load() } catch (err) { toast(err.message, 'error') }
  }
  async function copy() {
    try { await navigator.clipboard.writeText(link); toast('Invite link copied.') } catch { toast('Select the link and copy it.', 'error') }
  }

  return (
    <section className="space-y-4" aria-label="Team">
      <h2 className="text-lg font-semibold">Team</h2>
      <p className="text-sm text-slate">Everyone in the workspace sees the same leads. Invited people join as Sales Users.</p>
      <div className="card space-y-4">
        {team === null ? <p className="text-sm text-slate"><Spinner /> Loading…</p> : (
          <table className="w-full text-sm">
            <caption className="sr-only">Workspace members and open invites</caption>
            <thead><tr className="text-left text-xs uppercase tracking-wide text-slate"><th className="py-1">Name</th><th>Email</th><th>Role</th><th><span className="sr-only">Actions</span></th></tr></thead>
            <tbody>
              {team.members.map((m) => (
                <tr key={m.id} className="border-t border-slate/10"><td className="py-2 font-medium">{m.name}</td><td>{m.email}</td>
                  <td><Badge value={m.role === 'admin' ? 'Admin' : 'Sales user'} /></td><td /></tr>))}
              {team.invites.map((i) => (
                <tr key={i.id} className="border-t border-slate/10 text-slate"><td className="py-2 italic">Invited</td><td>{i.email}</td>
                  <td className="text-xs">until {new Date(i.expires_at).toLocaleDateString()}</td>
                  <td className="text-right">{isAdmin && <button className="text-xs text-red-700 underline" onClick={() => cancel(i)}>Cancel</button>}</td></tr>))}
            </tbody>
          </table>
        )}
        {isAdmin ? (
          <form onSubmit={invite} className="flex flex-wrap items-end gap-2 border-t border-slate/10 pt-4">
            <label className="label min-w-64 flex-1">Invite by email
              <input className="input mt-1" type="email" placeholder="colleague@company.com" value={email} onChange={(e) => setEmail(e.target.value)} required /></label>
            <button className="btn" disabled={busy}>{busy && <Spinner />}Send invite</button>
          </form>
        ) : <p className="hint">Only the workspace admin can invite people.</p>}
        {link && (
          <div className="rounded-md bg-mist p-3 text-sm" role="status">
            <p className="font-medium">Invite link (also emailed if email sending is set up):</p>
            <div className="mt-1 flex gap-2"><input className="input text-xs" readOnly value={link} onFocus={(e) => e.target.select()} aria-label="Invite link" />
              <button type="button" className="btn-ghost" onClick={copy}>Copy</button></div>
          </div>
        )}
      </div>
    </section>
  )
}

export function ScoringSettings({ isAdmin }) {
  const toast = useToast()
  const [t, setT] = useState(null)
  const [saving, setSaving] = useState(false)
  useEffect(() => { api('/settings/scoring').then(setT).catch(() => {}) }, [])
  if (!t) return null
  const bad = Number(t.warm_threshold) >= Number(t.hot_threshold)

  async function save(e) {
    e.preventDefault(); setSaving(true)
    try {
      await api('/settings/scoring', { method: 'PUT', body: { hot_threshold: Number(t.hot_threshold), warm_threshold: Number(t.warm_threshold) } })
      toast('Tier thresholds saved. Scores and tiers update everywhere.')
    } catch (err) { toast(err.message, 'error') } finally { setSaving(false) }
  }
  return (
    <form onSubmit={save} className="space-y-4" aria-label="Lead tiers">
      <h2 className="text-lg font-semibold">Lead tiers</h2>
      <p className="text-sm text-slate">A lead's FitScore (0 to 100) puts it in a tier. Defaults: Hot from 75, Warm from 50, Cold below.</p>
      <div className="card flex flex-wrap items-end gap-4">
        <label className="label">Hot from<input type="number" min="1" max="100" className="input mt-1 w-28" value={t.hot_threshold}
          onChange={(e) => setT({ ...t, hot_threshold: e.target.value })} disabled={!isAdmin} /></label>
        <label className="label">Warm from<input type="number" min="0" max="99" className="input mt-1 w-28" value={t.warm_threshold}
          onChange={(e) => setT({ ...t, warm_threshold: e.target.value })} disabled={!isAdmin} aria-invalid={bad} aria-describedby="tier-hint" /></label>
        {isAdmin && <button className="btn" disabled={saving || bad}>{saving && <Spinner />}Save tiers</button>}
        <p id="tier-hint" className={`w-full text-xs ${bad ? 'text-red-700' : 'text-slate'}`}>
          {bad ? 'Warm must be lower than Hot.' : isAdmin ? 'Leads under 50% data completeness are never Hot (they need research first).' : 'Only the workspace admin can change tiers.'}</p>
      </div>
    </form>
  )
}
