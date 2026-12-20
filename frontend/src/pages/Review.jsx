import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { STATUS_HELP, StatusBadge, useBestContact } from '../components/Contacts'
import { useAutoRefresh, useLive } from '../components/live'
import { Badge, EmptyState, PageHeader, Spinner, useDialog, useToast } from '../components/ui'

const FILTERS = [['open', 'To review'], ['Approved', 'Approved'], ['Sent', 'Sent'], ['Rejected', 'Rejected'], ['', 'All']]

export default function Review() {
  const toast = useToast()
  const dialog = useDialog()
  const { bump } = useLive()
  const [drafts, setDrafts] = useState([])
  const [loaded, setLoaded] = useState(false)
  const [leads, setLeads] = useState({})
  const [filter, setFilter] = useState('open')
  const [current, setCurrent] = useState(null)
  const [facts, setFacts] = useState([])
  const [text, setText] = useState({ subject: '', body: '' })
  const [busy, setBusy] = useState('')
  const [to, setTo] = useState('')
  const best = useBestContact(current?.status === 'Approved' ? current.company_id : null)
  // prefill To with the lead's best contact (first valid personal, then accept-all/unknown, then generic)
  useEffect(() => { if (best?.email) setTo((t) => t || best.email) }, [best])
  const [maxWords, setMaxWords] = useState(150)

  const load = useCallback(async () => {
    const [d, l] = await Promise.all([api('/drafts'), api('/leads?size=200')])
    setDrafts(d); setLeads(Object.fromEntries(l.map((x) => [x.id, x]))); setLoaded(true)
  }, [])
  useAutoRefresh(() => load().catch((e) => toast(e.message, 'error')), 15000)
  useEffect(() => { api('/profile').then((p) => p?.max_words && setMaxWords(p.max_words)).catch(() => {}) }, [])

  const changed = current && (text.subject !== current.subject || text.body !== current.body)

  // sequence follow-ups carry "Follow-up N" in their history (backend sequences.py)
  const followupStep = (d) => (d.history || []).map((h) => /^Follow-up (\d+)/.exec(h.note || '')?.[1]).find(Boolean)
  async function runFollowups() {
    setBusy('followups')
    try { const r = await api('/follow-ups/run', { method: 'POST' }); toast(r.drafted ? `${r.drafted} follow-up draft(s) added to the queue.` : 'No follow-ups are due yet.'); load() }
    catch (e) { toast(e.message, 'error') } finally { setBusy('') }
  }

  async function open(d) {
    if (changed && !(await dialog.confirm({ title: 'Discard your changes?', message: 'You edited this email but did not save it.', okText: 'Discard', danger: true }))) return
    setCurrent(d); setText({ subject: d.subject, body: d.body }); setTo('')
    setFacts(await api(`/leads/${d.company_id}/facts`).catch(() => []))
  }

  async function act(path, body, done) {
    setBusy(path || 'save')
    try {
      const d = await api(`/drafts/${current.id}${path}`, { method: path ? 'POST' : 'PUT', body })
      setCurrent(d); setText({ subject: d.subject, body: d.body }); load(); bump(); toast(done)
    } catch (e) { toast(e.message, 'error') } finally { setBusy('') }
  }

  async function regenerate() {
    const instruction = await dialog.prompt({ title: 'Write a new version', label: 'Instruction for the AI (optional)',
      placeholder: 'e.g. Shorter, and mention their new cardiac centre', okText: 'Regenerate' })
    if (instruction === null) return
    act('/regenerate', { instruction }, 'New version written. Check it before approving.')
  }
  async function reject() {
    const reason = await dialog.prompt({ title: 'Reject this email?', label: 'Reason (optional, helps the team)', okText: 'Reject', danger: true })
    if (reason === null) return
    act('/reject', { reason }, 'Email rejected.')
  }

  async function send() {
    const ok = await dialog.confirm({ title: 'Send this email now?', message: `It goes to ${to} from your email settings. Sent emails cannot be called back. Click "Keep as draft" to send it later.`, okText: 'Send now', cancelText: 'Keep as draft' })
    if (!ok) return
    setBusy('send')
    try {
      await api(`/drafts/${current.id}/send`, { method: 'POST', body: { to_email: to } })
      const r = await api('/messages/process', { method: 'POST' })
      toast(r.sent ? `Sent to ${to}.` : 'Queued. It will be sent within a minute (daily limit and 60 s gap apply).')
      setCurrent(await api(`/drafts/${current.id}`)); load(); bump()
    } catch (e) { toast(e.message, 'error') } finally { setBusy('') }
  }

  const shown = drafts.filter((d) => (filter === 'open' ? ['ReadyForReview', 'NeedsFix', 'Generating'].includes(d.status) : !filter || d.status === filter))
  const editable = current && ['NeedsFix', 'ReadyForReview'].includes(current.status)
  const used = facts.filter((f) => current?.facts_used.includes(f.id))
  const words = text.body.trim() ? text.body.trim().split(/\s+/).length : 0

  return (
    <div>
      <PageHeader title="Review queue" subtitle="Every email is checked by you before it can be sent. Nothing leaves Leadora without your approval."
        actions={<button className="btn-ghost" disabled={!!busy} onClick={runFollowups} title="Write the follow-ups that are due now (normally every 15 minutes)">{busy === 'followups' && <Spinner />}Generate due follow-ups now</button>} />
      <div className="grid gap-4 lg:grid-cols-[240px_1fr_250px]">
        <div className="card space-y-2 p-2">
          <div role="tablist" aria-label="Filter drafts" className="flex flex-wrap gap-1 p-1">
            {FILTERS.map(([v, l]) => (
              <button key={v} role="tab" aria-selected={filter === v} onClick={() => setFilter(v)}
                className={`rounded-full px-3 py-1 text-xs min-h-6 ${filter === v ? 'bg-teal text-white' : 'bg-mist text-teal hover:bg-mist/70'}`}>{l}</button>
            ))}
          </div>
          {!loaded && <p className="p-2 text-sm text-slate"><Spinner /> Loading…</p>}
          {loaded && shown.length === 0 && <p className="p-2 text-sm text-slate">Nothing here. Draft emails from the <Link className="underline" to="/leads">Leads</Link> page.</p>}
          {shown.map((d) => (
            <button key={d.id} onClick={() => open(d)} aria-current={current?.id === d.id}
              className={`w-full rounded-md p-2 text-left text-sm ${current?.id === d.id ? 'bg-mist ring-1 ring-teal/20' : 'hover:bg-mist/60'}`}>
              <div className="truncate font-medium">{leads[d.company_id]?.name || 'Lead'}</div>
              <div className="truncate text-xs text-slate">{d.subject || '…'}</div>
              <Badge value={d.status} className="mt-1" />{followupStep(d) && <span className="ml-1 mt-1 inline-block rounded-full bg-violet-100 px-2 py-0.5 text-[11px] font-semibold text-violet-900">Follow-up {followupStep(d)}</span>}
            </button>
          ))}
        </div>

        {current ? (
          <div className="card space-y-4">
            <div className="flex items-center justify-between gap-2">
              <h2 className="font-semibold">{leads[current.company_id]?.name}</h2>
              <div className="flex items-center gap-2 text-xs text-slate"><Badge value={current.status} />version {current.version} · {current.tone}</div>
            </div>
            {current.error && <p role="alert" className="rounded bg-red-50 p-2 text-sm text-red-700">{current.error}</p>}
            <label className="label">Subject
              <input className="input mt-1" value={text.subject} disabled={!editable} onChange={(e) => setText({ ...text, subject: e.target.value })} /></label>
            <label className="label">Body
              <textarea className="input mt-1 h-64 leading-relaxed" value={text.body} disabled={!editable} onChange={(e) => setText({ ...text, body: e.target.value })} /></label>
            <div className="flex justify-between text-xs">
              <span className={words > maxWords ? 'font-semibold text-red-700' : 'text-slate'}>{words} / {maxWords} words</span>
              {changed && <span className="font-semibold text-amber-700">Unsaved changes</span>}
            </div>
            {current.unsupported.length > 0 && (
              <div role="alert" className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm">
                <b>Fact check found problems:</b>
                <ul className="ml-5 mt-1 list-disc">{current.unsupported.map((u, i) => <li key={i}>{u}</li>)}</ul>
                <p className="mt-1 text-slate">Fix the text and save, or regenerate. You can approve only after the check passes.</p>
              </div>
            )}
            {editable && (
              <div className="flex flex-wrap gap-2 border-t border-slate/10 pt-4">
                <button className="btn" disabled={!!busy || changed || current.status !== 'ReadyForReview'}
                  title={changed ? 'Save your edit first' : current.status !== 'ReadyForReview' ? 'Fix the fact-check problems first' : 'Approve for sending'}
                  onClick={() => act('/approve', undefined, 'Approved. You can send it now.')}>{busy === '/approve' && <Spinner />}Approve</button>
                <button className="btn-ghost" disabled={!!busy || !changed} onClick={() => act('', text, 'Edit saved and fact-checked again.')}>{busy === 'save' && <Spinner />}Save edit</button>
                {changed && <button className="btn-ghost" onClick={() => setText({ subject: current.subject, body: current.body })}>Undo changes</button>}
                <button className="btn-ghost" disabled={!!busy} onClick={regenerate}>{busy === '/regenerate' && <Spinner />}{busy === '/regenerate' ? 'Writing…' : 'Regenerate'}</button>
                <button className="btn-ghost ml-auto text-red-700" disabled={!!busy} onClick={reject}>Reject</button>
              </div>
            )}
            {current.status === 'Approved' && (
              <form className="flex flex-wrap items-end gap-2 rounded-md bg-mist p-3" onSubmit={(e) => { e.preventDefault(); send() }}>
                <p className="w-full text-sm"><b>✓ Approved.</b> Nothing has been sent yet. Type the address and click Send now, or send it later from Campaigns together with other leads.</p>
                <label className="label min-w-0 flex-1 basis-56">Send to
                  <input className="input mt-1" type="email" required placeholder="generic company address, e.g. info@company.com" value={to} onChange={(e) => setTo(e.target.value)} />
                </label>
                {best && to === best.email && (
                  <p className="w-full text-xs">{best.name || 'Company inbox'}{best.title ? ` · ${best.title}` : ''} <StatusBadge status={best.email_status} />
                    {STATUS_HELP[best.email_status] && <span className="ml-1 text-amber-800">{STATUS_HELP[best.email_status]}</span>}</p>)}
                {best === null && <p className="w-full text-xs text-slate">No contacts for this lead yet. Open the lead and use Contacts to find a verified address.</p>}
                <button className="btn" disabled={!!busy || !to}>{busy === 'send' && <Spinner />}Send</button>
              </form>)}
            {current.status === 'Sent' && <p className="rounded-md bg-teal/10 p-3 text-sm text-teal">This email was sent. Replies are logged in the Inbox.</p>}
          </div>
        ) : (
          <div className="card"><EmptyState title="Select an email" text="Pick a draft from the list to read it, check its facts and approve, edit, regenerate or reject it." /></div>
        )}

        <div className="card space-y-4 text-sm">
          <section>
            <h3 className="mb-2 font-semibold">Facts used</h3>
            {!current ? <p className="text-slate">The facts an email relies on show here when you open it.</p> : used.length === 0 ? <p className="text-slate">No researched fact is used in this email.</p> : used.map((f) => (
              <div key={f.id} className="mb-2 rounded-md border border-slate/10 p-2">
                <div className="text-xs uppercase tracking-wide text-slate">{f.field.replaceAll('_', ' ')}</div>
                <div>{f.value}</div>
                {f.source_url?.startsWith('http') && <a className="text-xs underline" href={f.source_url} target="_blank" rel="noreferrer">source ↗</a>}
              </div>
            ))}
          </section>
          {current?.needs?.length > 0 && (
            <section>
              <h3 className="mb-2 font-semibold">Why this email</h3>
              {current.needs.map((n, i) => <div key={i} className="mb-2">{n.need}<div className="text-xs text-slate">Service: {n.matching_service}</div></div>)}
            </section>
          )}
        </div>
      </div>
    </div>
  )
}
