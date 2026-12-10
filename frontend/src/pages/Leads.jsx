import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import ImportWizard from '../components/ImportWizard'
import { useAutoRefresh, useLive } from '../components/live'
import { Badge, Bar, Drawer, EmptyState, PageHeader, Spinner, useDialog, useToast } from '../components/ui'

const EMPTY = { name: '', website: '', industry: '', country: '', city: '', employees: '', ownership: '' }
const FIELDS = [
  ['name', 'Company name', 'e.g. RAK Hospital', true], ['website', 'Website', 'e.g. rakhospital.com'],
  ['industry', 'Industry', 'e.g. Hospital'], ['country', 'Country', 'e.g. United Arab Emirates'],
  ['city', 'City', 'e.g. Ras Al Khaimah'], ['employees', 'Employees', 'e.g. 500'], ['ownership', 'Ownership', 'e.g. Private'],
]

export default function Leads() {
  const toast = useToast()
  const dialog = useDialog()
  const { startJob, busy } = useLive()
  const [leads, setLeads] = useState([])
  const [loaded, setLoaded] = useState(false)
  const [icps, setIcps] = useState([])
  const [icpId, setIcpId] = useState('')
  const [scores, setScores] = useState({})
  const [form, setForm] = useState(EMPTY)
  const [showAdd, setShowAdd] = useState(false)
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')
  const [detail, setDetail] = useState(null)
  const [facts, setFacts] = useState(null)
  const [selected, setSelected] = useState([])
  const [query, setQuery] = useState('')
  const [tier, setTier] = useState('')

  const load = useCallback(() => api('/leads').then((l) => { setLeads(l); setLoaded(true) })
    .catch((e) => toast(e.message, 'error')), [toast])
  useAutoRefresh(load, 15000)
  useEffect(() => { api('/icps').then((l) => { setIcps(l); if (l[0]) setIcpId(l[0].id) }).catch(() => {}) }, [])

  useEffect(() => {
    if (!icpId) return
    leads.forEach((l) => api(`/leads/${l.id}/score?icp_id=${icpId}`)
      .then((s) => setScores((prev) => ({ ...prev, [l.id]: s }))).catch(() => {}))
  }, [icpId, leads])

  async function run(path, label) {
    try {
      const j = await api(path, { method: 'POST', body: { lead_ids: selected } })
      startJob(j, label)
      toast(`${label === 'Drafting' ? 'Drafting' : 'Research'} started for ${selected.length} lead(s). It runs in the background.`)
      setSelected([]); load()
    } catch (err) { toast(err.message, 'error') }
  }

  async function openDetail(l) {
    setDetail(l); setFacts(null)
    setFacts(await api(`/leads/${l.id}/facts`).catch(() => []))
  }
  const toggle = (id) => setSelected(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id])

  async function add(e) {
    e.preventDefault(); setFormError(''); setSaving(true)
    const body = Object.fromEntries(Object.entries(form).filter(([, v]) => v !== ''))
    if (body.employees) body.employees = Number(body.employees)
    try {
      await api('/leads', { method: 'POST', body })
      toast(`${body.name} added. Select it and click Research to find facts.`)
      setForm(EMPTY); setShowAdd(false); load()
    } catch (err) { setFormError(err.message) } finally { setSaving(false) }
  }

  async function removeSelected() {
    const names = leads.filter((l) => selected.includes(l.id)).map((l) => l.name).join(', ')
    const ok = await dialog.confirm({ title: `Delete ${selected.length} lead(s)?`, danger: true, okText: 'Delete',
      message: `${names}. Their facts, drafts and history are deleted too. This cannot be undone.` })
    if (!ok) return
    try {
      for (const id of selected) await api(`/leads/${id}`, { method: 'DELETE' })
      toast(`Deleted ${selected.length} lead(s).`); setSelected([]); setDetail(null); load()
    } catch (err) { toast(err.message, 'error') }
  }

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const q = query.trim().toLowerCase()
  const visible = [...leads]
    .filter((l) => !q || [l.name, l.domain, l.city, l.country, l.industry].some((v) => v?.toLowerCase().includes(q)))
    .filter((l) => !tier || scores[l.id]?.tier === tier)
    .sort((a, b) => (scores[b.id]?.fit_score ?? -1) - (scores[a.id]?.fit_score ?? -1))
  const allChecked = visible.length > 0 && visible.every((l) => selected.includes(l.id))
  const score = detail && scores[detail.id]

  return (
    <div>
      <PageHeader title="Leads" subtitle="Add companies, research them with AI and see how well each one fits your ICP."
        actions={<>
          <label className="flex items-center gap-2 text-sm text-slate">Score against
            <select className="input w-auto" value={icpId} onChange={(e) => setIcpId(e.target.value)} aria-label="ICP used for scoring">
              {icps.length === 0 && <option value="">No ICP yet</option>}
              {icps.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
            </select>
          </label>
          <button className="btn" onClick={() => setShowAdd(!showAdd)} aria-expanded={showAdd}>{showAdd ? 'Close form' : '+ Add lead'}</button>
        </>} />

      <div className="space-y-6">
        {showAdd && (
          <form onSubmit={add} className="card space-y-4" aria-label="Add a lead">
            <h2 className="font-semibold">Add a lead</h2>
            <div className="grid gap-3 sm:grid-cols-3">
              {FIELDS.map(([k, label, ph, req]) => (
                <label key={k} className="label">{label}{req && <span className="text-red-700"> *</span>}
                  <input className="input mt-1" placeholder={ph} value={form[k]} onChange={set(k)} required={req}
                    type={k === 'employees' ? 'number' : 'text'} min={k === 'employees' ? 0 : undefined} autoFocus={k === 'name'} />
                </label>
              ))}
            </div>
            <p className="hint">Only the name is required. Research fills in the rest from the company's website, with a source for every fact.</p>
            {formError && <p role="alert" className="rounded bg-red-50 p-2 text-sm text-red-700">{formError}</p>}
            <div className="flex gap-2">
              <button className="btn" disabled={saving}>{saving && <Spinner />}Add lead</button>
              <button type="button" className="btn-ghost" onClick={() => { setShowAdd(false); setForm(EMPTY) }}>Cancel</button>
            </div>
          </form>
        )}

        <ImportWizard onDone={load} />

        <div className="card p-0">
          <div className="flex flex-wrap items-center gap-2 border-b border-slate/10 p-3">
            <input className="input w-64" type="search" placeholder="Search name, city, industry…" value={query}
              onChange={(e) => setQuery(e.target.value)} aria-label="Search leads" />
            <select className="input w-auto" value={tier} onChange={(e) => setTier(e.target.value)} aria-label="Filter by tier">
              <option value="">All tiers</option>{['Hot', 'Warm', 'Cold', 'Disqualified'].map((t) => <option key={t}>{t}</option>)}
            </select>
            <div className="ml-auto flex flex-wrap items-center gap-2">
              <span className="text-sm text-slate" aria-live="polite">{selected.length ? `${selected.length} selected` : `${visible.length} lead(s)`}</span>
              <button className="btn" disabled={!selected.length || busy} onClick={() => run('/research', 'Research')}
                title={busy ? 'Wait for the running job to finish' : 'Find facts with sources for the selected leads'}>Research</button>
              <button className="btn-ghost" disabled={!selected.length || busy} onClick={() => run('/drafts', 'Drafting')}
                title="Write a personal email for each selected lead. Nothing is sent until you approve it.">Draft email</button>
              <button className="btn-ghost text-red-700" disabled={!selected.length || busy} onClick={removeSelected}>Delete</button>
            </div>
          </div>

          {!loaded ? <div className="p-6 text-sm text-slate"><Spinner /> Loading leads…</div>
            : leads.length === 0 ? (
              <div className="p-6"><EmptyState title="No leads yet"
                text="Add one company with + Add lead, or import a CSV / Excel file with many companies."
                action={<button className="btn" onClick={() => setShowAdd(true)}>+ Add lead</button>} /></div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="bg-mist/60">
                    <tr>
                      <th className="th w-10"><input type="checkbox" aria-label="Select all visible leads" checked={allChecked}
                        onChange={() => setSelected(allChecked ? [] : visible.map((l) => l.id))} /></th>
                      <th className="th">Company</th><th className="th">Location</th><th className="th">Status</th>
                      <th className="th w-36">Fit score</th><th className="th">Tier</th><th className="th">Data</th>
                    </tr>
                  </thead>
                  <tbody>
                    {visible.length === 0 && <tr><td colSpan="7" className="td text-slate">No leads match your search.</td></tr>}
                    {visible.map((l) => {
                      const s = scores[l.id]
                      return (
                        <tr key={l.id} className={`border-t border-slate/10 hover:bg-mist/40 ${selected.includes(l.id) ? 'bg-lime/10' : ''}`}>
                          <td className="td"><input type="checkbox" aria-label={`Select ${l.name}`} checked={selected.includes(l.id)} onChange={() => toggle(l.id)} /></td>
                          <td className="td">
                            <button className="text-left font-semibold hover:underline" onClick={() => openDetail(l)}>{l.name}</button>
                            <div className="text-xs text-slate">{l.domain || 'no website'}{l.industry ? ` · ${l.industry}` : ''}</div>
                          </td>
                          <td className="td">{[l.city, l.country].filter(Boolean).join(', ') || <span className="text-slate">unknown</span>}</td>
                          <td className="td"><Badge value={l.status} /></td>
                          <td className="td">{s ? <div className="flex items-center gap-2"><b className="w-7">{s.fit_score.toFixed(0)}</b><Bar value={s.fit_score} /></div> : <Spinner className="text-slate" />}</td>
                          <td className="td"><Badge value={s?.tier} />{s?.needs_research && <div className="text-xs text-amber-700">Needs research</div>}</td>
                          <td className="td text-slate">{s ? `${Math.round(s.completeness * 100)}%` : ''}</td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
        </div>
      </div>

      {detail && (
        <Drawer title={detail.name} onClose={() => setDetail(null)}>
          <div className="space-y-6 text-sm">
            <div className="flex flex-wrap gap-2"><Badge value={detail.status} /><Badge value={score?.tier} />
              {detail.domain && <a className="text-xs underline" href={`https://${detail.domain}`} target="_blank" rel="noreferrer">{detail.domain} ↗</a>}</div>
            {score && (
              <section>
                <h3 className="mb-2 font-semibold">Fit score {score.fit_score.toFixed(0)} / 100</h3>
                <Bar value={score.fit_score} />
                <ul className="mt-3 space-y-1">
                  {score.reasons.map((r, i) => (
                    <li key={i} className={`flex justify-between gap-3 ${r.direction === '+' ? 'text-green-800' : 'text-red-800'}`}>
                      <span>{r.direction === '+' ? '▲' : '▼'} {r.detail}</span><span className="whitespace-nowrap">{r.direction}{r.points.toFixed(1)}</span>
                    </li>
                  ))}
                </ul>
                <p className="hint">Data completeness {Math.round(score.completeness * 100)}%. Unknown values lower the score; research can fill them.</p>
              </section>
            )}
            <section>
              <h3 className="mb-2 font-semibold">Researched facts</h3>
              {facts === null ? <p className="text-slate"><Spinner /> Loading…</p>
                : facts.length === 0 ? <p className="text-slate">No facts yet. Select this lead in the table and click Research.</p> : (
                  <ul className="space-y-3">
                    {facts.map((f) => (
                      <li key={f.id} className="rounded-md border border-slate/10 p-3">
                        <div className="flex justify-between gap-2">
                          <span className="text-xs uppercase tracking-wide text-slate">{f.field.replaceAll('_', ' ')}</span>
                          {f.source_url?.startsWith('http') && <a className="text-xs underline" href={f.source_url} target="_blank" rel="noreferrer">source ↗</a>}
                        </div>
                        <div className="font-medium">{f.value}{f.origin === 'user' && <span className="ml-1 text-xs text-amber-700">(entered by you)</span>}</div>
                        {f.quote && <blockquote className="mt-1 border-l-2 border-lime pl-2 text-xs text-slate">“{f.quote.slice(0, 220)}{f.quote.length > 220 ? '…' : ''}”</blockquote>}
                      </li>
                    ))}
                  </ul>
                )}
            </section>
          </div>
        </Drawer>
      )}
    </div>
  )
}
