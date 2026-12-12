import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { useAutoRefresh, useLive } from '../components/live'
import { EmptyState, PageHeader, Spinner, useToast } from '../components/ui'

const LABELS = ['Interested', 'Not now', 'Objection', 'Referral', 'Unsubscribe', 'Out of office']
const STYLE = { Interested: 'bg-lime text-teal', 'Not now': 'bg-amber-200 text-amber-900', Objection: 'bg-red-100 text-red-800',
  Referral: 'bg-sky-100 text-sky-900', Unsubscribe: 'bg-red-200 text-red-900', 'Out of office': 'bg-slate/20 text-teal' }

export default function Inbox() {
  const toast = useToast()
  const { bump } = useLive()
  const [replies, setReplies] = useState(null)
  const [followUps, setFollowUps] = useState([])
  const [leads, setLeads] = useState([])
  const [form, setForm] = useState({ lead_id: '', text: '' })
  const [busy, setBusy] = useState(false)
  const [checking, setChecking] = useState(false)

  const load = useCallback(() => {
    api('/replies').then(setReplies).catch((e) => toast(e.message, 'error'))
    api('/follow-ups').then(setFollowUps).catch(() => {})
  }, [toast])
  useAutoRefresh(load, 20000)
  useEffect(() => { api('/leads?size=200').then((l) => setLeads(l.filter((x) => x.status !== 'New'))).catch(() => {}) }, [])

  async function add(e) {
    e.preventDefault(); setBusy(true)
    try {
      const r = await api(`/leads/${form.lead_id}/replies`, { method: 'POST', body: { text: form.text } })
      toast(`Reply logged and labelled "${r?.label || 'done'}". Follow-ups for this lead are stopped.`)
      setForm({ lead_id: '', text: '' }); load(); bump()
    } catch (err) { toast(err.message, 'error') } finally { setBusy(false) }
  }
  async function checkNow() {
    setChecking(true)
    try {
      const before = new Set(replies.map((x) => x.id))
      const r = await api('/inbox/check', { method: 'POST' })
      if (r.error) { toast(`Could not read the mailbox: ${r.error}`, 'error'); return }
      toast(r.new_replies ? `${r.new_replies} new repl${r.new_replies === 1 ? 'y' : 'ies'} found and labelled.` : 'Mailbox checked: no new replies.')
      // FR-M09-06: call out interested prospects right away
      if (r.new_replies) {
        const hot = (await api('/replies')).filter((x) => !before.has(x.id) && x.label === 'Interested')
        if (hot.length) toast(`🎉 ${hot.map((x) => x.company_name || x.from_email).join(', ')} ${hot.length === 1 ? 'is' : 'are'} interested! They are now at the top of your Leads list.`)
      }
      load(); bump()
    } catch (err) { toast(err.message, 'error') } finally { setChecking(false) }
  }
  async function relabel(r, label) {
    try { await api(`/replies/${r.id}`, { method: 'PATCH', body: { label } }); toast(`Label changed to ${label}.`); load() } catch (e) { toast(e.message, 'error') }
  }
  async function done(f) {
    try { await api(`/follow-ups/${f.id}/done`, { method: 'POST' }); toast(`Follow-up for ${f.company_name} marked done.`); load(); bump() } catch (e) { toast(e.message, 'error') }
  }

  return (
    <div>
      <PageHeader title="Inbox" subtitle="Replies are read from your mailbox every 5 minutes (turn it on in Settings), or paste one below. Leadora labels each reply and stops follow-ups."
        actions={<button className="btn-ghost" onClick={checkNow} disabled={checking}>{checking && <Spinner />}{checking ? 'Checking mailbox…' : 'Check for new replies'}</button>} />
      <div className="space-y-6">
        <form onSubmit={add} className="card space-y-3" aria-label="Log a reply">
          <h2 className="font-semibold">Log a reply</h2>
          <label className="label">Lead<span className="text-red-700"> *</span>
            <select className="input mt-1" value={form.lead_id} onChange={(e) => setForm({ ...form, lead_id: e.target.value })} required>
              <option value="">Choose the lead…</option>{leads.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
            </select></label>
          <label className="label">Reply text<span className="text-red-700"> *</span>
            <textarea className="input mt-1 h-24" placeholder="Paste the prospect's email reply here" value={form.text} onChange={(e) => setForm({ ...form, text: e.target.value })} required /></label>
          <button className="btn" disabled={busy}>{busy && <Spinner />}{busy ? 'Classifying…' : 'Add reply'}</button>
        </form>

        <div className="grid gap-4 lg:grid-cols-[1fr_300px]">
          <section className="card space-y-3">
            <h2 className="font-semibold">Replies</h2>
            {replies === null ? <p className="text-sm text-slate"><Spinner /> Loading…</p>
              : replies.length === 0 ? <EmptyState title="No replies yet" text="Replies to your sent emails appear here by themselves when reading replies is on, or paste one above." />
              : replies.map((r) => (
                <article key={r.id} className="border-t border-slate/10 pt-3 text-sm">
                  <div className="flex items-center justify-between gap-2"><span><b>{r.company_name}</b>{r.source === 'inbox' && <span className="ml-2 rounded bg-mist px-1.5 text-xs text-teal">from mailbox</span>}<span className="ml-2 text-xs text-slate">{new Date(r.created_at).toLocaleString()}</span></span>
                    <select aria-label={`Label for ${r.company_name}'s reply`} className={`rounded-full px-2 py-0.5 text-xs font-semibold ${STYLE[r.label]}`} value={r.label} onChange={(e) => relabel(r, e.target.value)}>
                      {LABELS.map((l) => <option key={l}>{l}</option>)}</select></div>
                  <p className="mt-1 whitespace-pre-wrap">{r.text}</p>
                  <p className="mt-1 text-xs text-slate">{r.overridden ? 'Label set by you' : `AI is ${Math.round(r.confidence * 100)}% sure: ${r.rationale}`}</p>
                </article>
              ))}
          </section>
          <section className="card space-y-2">
            <h2 className="font-semibold">Follow-ups</h2>
            {followUps.length === 0 && <p className="text-sm text-slate">No open follow-ups.</p>}
            {followUps.map((f) => {
              const overdue = new Date(f.due_at) < new Date()
              return (
                <div key={f.id} className="flex items-center justify-between gap-2 border-t border-slate/10 pt-2 text-sm">
                  <span>{f.company_name}<br /><span className={`text-xs ${overdue ? 'font-semibold text-amber-700' : 'text-slate'}`}>step {f.step} · {overdue ? 'due now' : `due ${new Date(f.due_at).toLocaleDateString()}`}</span></span>
                  <button className="btn-ghost px-3 py-1" onClick={() => done(f)}>Done</button>
                </div>
              )
            })}
          </section>
        </div>
      </div>
    </div>
  )
}
