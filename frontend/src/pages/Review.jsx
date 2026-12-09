import { useEffect, useState } from 'react'
import { api } from '../api'

const STATUS_STYLE = { NeedsFix: 'bg-amber-200 text-amber-900', ReadyForReview: 'bg-lime text-teal',
  Approved: 'bg-teal text-white', Rejected: 'bg-red-100 text-red-800', Failed: 'bg-red-100 text-red-800', Generating: 'bg-slate/20 text-slate' }

export default function Review() {
  const [drafts, setDrafts] = useState([])
  const [leads, setLeads] = useState({})
  const [current, setCurrent] = useState(null)
  const [facts, setFacts] = useState([])
  const [text, setText] = useState({ subject: '', body: '' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [to, setTo] = useState('')
  const [sendMsg, setSendMsg] = useState('')

  async function load() {
    const [d, l] = await Promise.all([api('/drafts'), api('/leads?size=200')])
    setDrafts(d); setLeads(Object.fromEntries(l.map((x) => [x.id, x])))
  }
  useEffect(() => { load().catch((e) => setError(e.message)) }, [])

  async function open(d) {
    setCurrent(d); setText({ subject: d.subject, body: d.body }); setError('')
    setFacts(await api(`/leads/${d.company_id}/facts`).catch(() => []))
  }

  async function act(path, body) {
    setBusy(true); setError('')
    try {
      const d = await api(`/drafts/${current.id}${path}`, { method: path ? 'POST' : 'PUT', body })
      setCurrent(d); setText({ subject: d.subject, body: d.body }); load()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  async function send() {
    setBusy(true); setError(''); setSendMsg('')
    try {
      await api(`/drafts/${current.id}/send`, { method: 'POST', body: { to_email: to } })
      const r = await api('/messages/process', { method: 'POST' })
      setSendMsg(r.sent ? 'Sent.' : 'Queued. It will be sent within a minute.')
      setCurrent(await api(`/drafts/${current.id}`)); load()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  const editable = current && ['NeedsFix', 'ReadyForReview'].includes(current.status)
  const changed = current && (text.subject !== current.subject || text.body !== current.body)
  const used = facts.filter((f) => current?.facts_used.includes(f.id))

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Review queue</h1>
      <p className="text-sm text-slate">Nothing is sent until you approve it.</p>
      <div className="grid gap-4 lg:grid-cols-[260px_1fr_280px]">
        <div className="card space-y-1 p-2">
          {drafts.length === 0 && <p className="p-2 text-sm text-slate">No drafts yet. Select leads and click "Draft email".</p>}
          {drafts.map((d) => (
            <button key={d.id} onClick={() => open(d)} className={`w-full rounded p-2 text-left text-sm ${current?.id === d.id ? 'bg-mist' : 'hover:bg-mist/60'}`}>
              <div className="font-medium">{leads[d.company_id]?.name || 'Lead'}</div>
              <span className={`rounded-full px-2 py-0.5 text-xs ${STATUS_STYLE[d.status]}`}>{d.status}</span>
            </button>
          ))}
        </div>

        {current ? (
          <div className="card space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="font-semibold">{leads[current.company_id]?.name}</h2>
              <span className="text-xs text-slate">version {current.version} · {current.tone}</span>
            </div>
            {current.error && <p className="text-sm text-red-700">{current.error}</p>}
            <label className="block text-sm text-slate">Subject
              <input className="input mt-1" value={text.subject} disabled={!editable} onChange={(e) => setText({ ...text, subject: e.target.value })} /></label>
            <label className="block text-sm text-slate">Body
              <textarea className="input mt-1 h-56" value={text.body} disabled={!editable} onChange={(e) => setText({ ...text, body: e.target.value })} /></label>
            {current.unsupported.length > 0 && (
              <div className="rounded border border-amber-400 bg-amber-50 p-2 text-sm">
                <b>Fact check:</b> {current.unsupported.join(' ')} Fix the text or regenerate.
              </div>
            )}
            {error && <p className="text-sm text-red-700">{error}</p>}
            {editable && (
              <div className="flex flex-wrap gap-2">
                <button className="btn" disabled={busy || changed || current.status !== 'ReadyForReview'} onClick={() => act('/approve')}>Approve</button>
                <button className="btn-ghost" disabled={busy || !changed} onClick={() => act('', text)}>Save edit</button>
                <button className="btn-ghost" disabled={busy} onClick={() => act('/regenerate', { instruction: prompt('Any instruction for the new version? (optional)') || '' })}>
                  {busy ? 'Working…' : 'Regenerate'}</button>
                <button className="btn-ghost" disabled={busy} onClick={() => act('/reject', { reason: prompt('Reason for rejecting? (optional)') || '' })}>Reject</button>
              </div>
            )}
            {current.status === 'Approved' && (
              <div className="flex flex-wrap items-center gap-2 rounded bg-mist p-2">
                <span className="text-sm">Approved. Send to:</span>
                <input className="input w-72" type="email" placeholder="generic company email, e.g. info@…" value={to} onChange={(e) => setTo(e.target.value)} />
                <button className="btn" disabled={busy || !to} onClick={send}>Send</button>
              </div>)}
            {current.status === 'Sent' && <p className="text-sm text-teal">Sent. {sendMsg}</p>}
          </div>
        ) : <div className="card text-sm text-slate">Select a draft to review it.</div>}

        <div className="card space-y-3 text-sm">
          <h3 className="font-semibold">Facts used</h3>
          {used.length === 0 && <p className="text-slate">None.</p>}
          {used.map((f) => (
            <div key={f.id}><div>{f.value}</div>
              {f.source_url.startsWith('http') && <a className="text-xs underline" href={f.source_url} target="_blank" rel="noreferrer">source</a>}</div>
          ))}
          {current?.needs?.length > 0 && <>
            <h3 className="pt-2 font-semibold">Needs selected</h3>
            {current.needs.map((n, i) => <div key={i}>{n.need}<div className="text-xs text-slate">matches: {n.matching_service}</div></div>)}
          </>}
        </div>
      </div>
    </div>
  )
}
