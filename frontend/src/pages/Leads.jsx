import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, download } from '../api'
import ImportWizard from '../components/ImportWizard'
import { LeadContacts, StatusBadge } from '../components/Contacts'
import { useAutoRefresh, useLive } from '../components/live'
import { Badge, Bar, Drawer, EmptyState, PageHeader, Spinner, useDialog, useToast } from '../components/ui'

const EMPTY = { name: '', website: '', industry: '', country: '', city: '', employees: '', ownership: '', region: '', beds: '', budget_usd: '' }
const FIELDS = [
  ['name', 'Company name', 'e.g. RAK Hospital', true], ['website', 'Website', 'e.g. rakhospital.com'],
  ['industry', 'Industry', 'e.g. Hospital'], ['country', 'Country', 'e.g. United Arab Emirates'],
  ['city', 'City', 'e.g. Ras Al Khaimah'], ['employees', 'Employees', 'e.g. 500'], ['ownership', 'Ownership', 'e.g. Private'],
  ['region', 'Region', 'e.g. Ras Al Khaimah (emirate)'], ['beds', 'Beds (hospitals)', 'e.g. 250'], ['budget_usd', 'Est. IT budget (USD/yr)', 'e.g. 500000'],
]

// Fact sources: show the exact page (domain + path) and link with a text fragment so the browser
// scrolls to and highlights the quoted sentence (supervisor feedback, 18 Dec).
function pageLabel(url) {
  try {
    const u = new URL(url)
    const path = decodeURIComponent(u.pathname).replace(/\/$/, '')
    return u.hostname.replace(/^www\./, '') + (path || '/') + (u.search ? u.search.slice(0, 30) : '')
  } catch { return url }
}
function sourceLink(url, quote) {
  if (!quote) return url
  const words = quote.replace(/[“”"…]/g, ' ').replace(/\s+/g, ' ').trim().split(' ')
  if (words.length < 3) return url
  const enc = (t) => encodeURIComponent(t).replace(/-/g, '%2D')
  const start = words.slice(0, 6).join(' ')
  const frag = words.length > 12 ? `${enc(start)},${enc(words.slice(-4).join(' '))}` : enc(words.join(' '))
  return `${url.split('#')[0]}#:~:text=${frag}`
}

// 20 Dec meeting: every fact shows how far to trust its source. Low = third-party (forums, Reddit, aggregators).
const CONF_STYLE = { High: 'bg-green-100 text-green-900', Medium: 'bg-amber-100 text-amber-900', Low: 'bg-red-100 text-red-900', User: 'bg-sky-100 text-sky-900' }
function ConfidenceBadge({ level, reason }) {
  if (!level) return null
  return <span className={`ml-1 rounded px-1.5 text-xs font-medium ${CONF_STYLE[level] || 'bg-mist'}`} title={reason || ''}
    aria-label={`Source confidence ${level}${reason ? `: ${reason}` : ''}`}>{level === 'User' ? 'Entered by you' : `${level} confidence`}</span>
}
const NUMBER_KEYS = ['employees', 'beds', 'budget_usd']
const usd = (n) => (n >= 1e6 ? `$${(n / 1e6).toFixed(n >= 1e7 ? 0 : 1)}M` : n >= 1e3 ? `$${Math.round(n / 1e3)}k` : `$${n}`)

const TIER_STROKE = { Hot: '#84cc16', Warm: '#f59e0b', Cold: '#94a3b8', Disqualified: '#f87171' }
function ScoreGauge({ score, tier }) {
  const v = Math.max(0, Math.min(100, score))
  const r = 52, c = Math.PI * r
  return (
    <svg viewBox="0 0 120 70" className="h-24 w-40 shrink-0" role="img" aria-label={`Fit score ${v.toFixed(0)} out of 100, ${tier}`}>
      <path d="M8 62 A52 52 0 0 1 112 62" fill="none" stroke="#E8F3F1" strokeWidth="12" strokeLinecap="round" />
      <path d="M8 62 A52 52 0 0 1 112 62" fill="none" stroke={TIER_STROKE[tier] || '#94a3b8'} strokeWidth="12" strokeLinecap="round"
        strokeDasharray={`${(v / 100) * c} ${c}`} />
      <text x="60" y="56" textAnchor="middle" className="fill-teal" style={{ fontSize: 26, fontWeight: 700 }}>{v.toFixed(0)}</text>
    </svg>
  )
}

const FACT_FIELDS = [['employees', 'Employees'], ['city', 'City'], ['country', 'Country'], ['industry', 'Industry'],
  ['sub_industry', 'Sub-industry'], ['ownership', 'Ownership'], ['region', 'Region'], ['beds', 'Beds'], ['budget_usd', 'Est. IT budget (USD/yr)'], ['founded_year', 'Founded year'], ['tech_signal', 'Technology signal'],
  ['decision_maker', 'Decision maker'], ['trigger_event', 'Trigger event']]

// FR-M05-07: a person can correct or add a fact; it is marked "entered by you" and wins over the agent's value.
function ManualFact({ leadId, onSaved }) {
  const toast = useToast()
  const [open, setOpen] = useState(false)
  const [f, setF] = useState({ field: 'employees', value: '', source_url: '' })
  const [saving, setSaving] = useState(false)
  async function save(e) {
    e.preventDefault(); setSaving(true)
    try {
      await api(`/leads/${leadId}/facts`, { method: 'POST', body: f })
      toast('Fact saved. It overrides the AI value, and the score is updated.')
      setF({ field: 'employees', value: '', source_url: '' }); setOpen(false); onSaved()
    } catch (err) { toast(err.message, 'error') } finally { setSaving(false) }
  }
  if (!open) return <button className="btn-ghost w-full" onClick={() => setOpen(true)}>Correct or add a fact</button>
  return (
    <form onSubmit={save} className="space-y-3 rounded-md border border-slate/15 bg-mist/40 p-4" aria-label="Correct or add a fact">
      <h3 className="font-semibold">Correct or add a fact</h3>
      <p className="hint -mt-2">Your value is marked "entered by you" and is used instead of the AI's value.</p>
      <label className="label">Field
        <select className="input mt-1" value={f.field} onChange={(e) => setF({ ...f, field: e.target.value })}>
          {FACT_FIELDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select></label>
      <label className="label">Value<span className="text-red-700"> *</span>
        <input className="input mt-1" required value={f.value} onChange={(e) => setF({ ...f, value: e.target.value })}
          type={['employees', 'founded_year', 'beds', 'budget_usd'].includes(f.field) ? 'number' : 'text'} autoFocus /></label>
      <label className="label">Where you found it<span className="text-red-700"> *</span>
        <input className="input mt-1" required placeholder="a link, or e.g. phone call 10 Dec" value={f.source_url} onChange={(e) => setF({ ...f, source_url: e.target.value })} /></label>
      <div className="flex gap-2">
        <button className="btn" disabled={saving}>{saving && <Spinner />}Save fact</button>
        <button type="button" className="btn-ghost" onClick={() => setOpen(false)}>Cancel</button>
      </div>
    </form>
  )
}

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
  // supervisor feedback: choose how to add leads first (manual, file, or the AI agent)
  const [mode, setMode] = useState('')
  const [params, setParams] = useSearchParams()
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')
  const [detail, setDetail] = useState(null)
  const [drawerTab, setDrawerTab] = useState('overview')
  const [facts, setFacts] = useState(null)
  const [selected, setSelected] = useState([])
  const [query, setQuery] = useState('')
  const [tier, setTier] = useState('')
  // FR-M06-07: filter by tier, country, city, industry, status and completeness
  const [flt, setFlt] = useState({ country: '', city: '', industry: '', status: '', minComplete: '' })
  const [history, setHistory] = useState(null)
  // FR-M04-05: find new companies that match the ICP
  const [findLimit, setFindLimit] = useState(10)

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

  async function discover(e) {
    e.preventDefault()
    try {
      const j = await api('/discover', { method: 'POST', body: { limit: Number(findLimit) } })
      startJob(j, 'Discovering')
      toast('Searching the web for companies that match your ICP. It runs in the background.')
      setMode('')
    } catch (err) { toast(err.message, 'error') }
  }

  async function openDetail(l, tab = 'overview') {
    setDetail(l); setFacts(null); setHistory(null); setDrawerTab(tab)
    api(`/leads/${l.id}/messages`).then(setHistory).catch(() => setHistory([]))  // FR-M08-04
    setFacts(await api(`/leads/${l.id}/facts`).catch(() => []))
  }
  // open a lead from a link, e.g. the dashboard chart: /leads?lead=<id>
  const wanted = params.get('lead')
  useEffect(() => {
    if (!wanted || !leads.length) return
    const l = leads.find((x) => x.id === wanted)
    if (l) openDetail(l)
    setParams({}, { replace: true })
  }, [wanted, leads]) // eslint-disable-line react-hooks/exhaustive-deps

  const toggle = (id) => setSelected(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id])

  async function add(e) {
    e.preventDefault(); setFormError(''); setSaving(true)
    const body = Object.fromEntries(Object.entries(form).filter(([, v]) => v !== ''))
    NUMBER_KEYS.forEach((k) => { if (body[k]) body[k] = Number(body[k]) })
    try {
      await api('/leads', { method: 'POST', body })
      toast(`${body.name} added. Select it and click Research to find facts.`)
      setForm(EMPTY); setMode(''); load()
    } catch (err) { setFormError(err.message) } finally { setSaving(false) }
  }

  // Apollo-style bulk enrichment: website search + an email for every decision maker, for each selected lead
  const [enriching, setEnriching] = useState('')
  async function findEmails() {
    const ids = leads.filter((l) => selected.includes(l.id) && l.domain).map((l) => l.id)
    if (!ids.length) return toast('The selected leads have no website. Add one first.', 'error')
    setEnriching('…')
    try {
      startJob(await api('/contacts/bulk-domain-search', { method: 'POST', body: { lead_ids: ids } }), 'Contacts')
      toast(`Searching ${ids.length} website(s) for emails. It runs in the background.`); setSelected([])
    } catch (e) { toast(e.message, 'error') } finally { setEnriching('') }
  }
  // bulk bar: add the selected leads to a campaign
  const [campaigns, setCampaigns] = useState([])
  useEffect(() => { api('/campaigns').then((l) => setCampaigns(l.filter((c) => c.status !== 'Archived'))).catch(() => {}) }, [])
  async function addToCampaign(id) {
    const c = campaigns.find((x) => x.id === id)
    if (!c) return
    try {
      await api(`/campaigns/${id}/leads`, { method: 'POST', body: { lead_ids: selected } })
      toast(`${selected.length} lead(s) added to "${c.name}".`); setSelected([])
    } catch (e) { toast(e.message, 'error') }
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
    .filter((l) => (!flt.country || l.country === flt.country) && (!flt.city || l.city === flt.city)
      && (!flt.industry || l.industry === flt.industry) && (!flt.status || l.status === flt.status)
      && (!flt.minComplete || (scores[l.id]?.completeness ?? 0) * 100 >= Number(flt.minComplete)))
    // FR-M09-06: interested leads first, then best fit
    .sort((a, b) => ((b.status === 'Interested') - (a.status === 'Interested'))
      || ((scores[b.id]?.fit_score ?? -1) - (scores[a.id]?.fit_score ?? -1)))
  const allChecked = visible.length > 0 && visible.every((l) => selected.includes(l.id))
  const score = detail && scores[detail.id]

  // FR-M05-07: the user can remove a wrong fact; the lead and its score are rebuilt from the remaining facts.
  async function refreshDetail() {
    if (!detail) return
    setFacts(await api(`/leads/${detail.id}/facts`).catch(() => []))
    if (icpId) api(`/leads/${detail.id}/score?icp_id=${icpId}`).then((s) => setScores((p) => ({ ...p, [detail.id]: s }))).catch(() => {})
    load()
  }
  async function deleteFact(f) {
    const ok = await dialog.confirm({ title: 'Delete this fact?', danger: true, okText: 'Delete',
      message: `${f.field.replaceAll('_', ' ')}: ${f.value}. The lead's score is recalculated without it.` })
    if (!ok) return
    try { await api(`/leads/${detail.id}/facts/${f.id}`, { method: 'DELETE' }); toast('Fact deleted.'); refreshDetail() }
    catch (err) { toast(err.message, 'error') }
  }

  return (
    <div>
      <PageHeader title="Leads" subtitle="Add companies, research them with AI and see how well each one fits your ICP."
        actions={<>
          <label className="flex w-full min-w-0 items-center sm:w-auto gap-2 text-sm text-slate">Score against
            <select className="input min-w-0 flex-1 sm:w-auto sm:flex-none" value={icpId} onChange={(e) => setIcpId(e.target.value)} aria-label="ICP used for scoring">
              {icps.length === 0 && <option value="">No ICP yet</option>}
              {icps.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
            </select>
          </label>
          <button className="btn-ghost" onClick={() => download('/contacts/export.csv', 'leadora_contacts.csv').then(() => toast('Contacts exported as CSV.')).catch((e) => toast(e.message, 'error'))}>Export contacts (CSV)</button>
        </>} />

      <div className="space-y-6">
        <section aria-label="Add leads">
          <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-slate">Add leads</h2>
          <div className="grid grid-cols-3 gap-2 sm:gap-3">
            {[['manual', '✎', 'Add manually', 'Type one company. Only the name is needed.'],
              ['import', '⇪', 'Upload CSV / Excel', 'Import up to 1,000 companies from a file.'],
              ['agent', '✦', 'Let the AI agent find leads', icps.length ? 'Leadora searches the web for companies that match your ICP.' : 'Create an ICP first, then the agent can search for you.']]
              .map(([k, icon, title, text]) => (
                <button key={k} type="button" onClick={() => setMode(mode === k ? '' : k)} aria-pressed={mode === k}
                  disabled={k === 'agent' && (!icps.length || busy)}
                  className={`card flex flex-col items-center gap-2 p-3 text-center transition sm:flex-row sm:items-start sm:gap-3 sm:p-4 sm:text-left hover:border-teal/40 disabled:cursor-not-allowed disabled:opacity-60 ${mode === k ? 'border-teal ring-2 ring-teal/20' : ''}`}>
                  <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-lg ${mode === k ? 'bg-lime' : 'bg-mist'}`} aria-hidden="true">{icon}</span>
                  <span><span className="block text-xs font-semibold sm:text-base">{title}</span><span className="hidden text-xs text-slate sm:block">{text}</span></span>
                </button>
              ))}
          </div>
        </section>

        {mode === 'agent' && (
          <form onSubmit={discover} className="card flex flex-wrap items-end gap-3" aria-label="Find new leads">
            <div className="min-w-60 flex-1">
              <h2 className="font-semibold">Find new leads</h2>
              <p className="hint">Leadora searches the web using your ICP (industries and cities) and adds companies it has not seen before. They get a "Discovered" badge. Research them next.</p>
            </div>
            <label className="label">How many (1 to 50)
              <input className="input mt-1 w-28" type="number" min="1" max="50" required value={findLimit}
                onChange={(e) => setFindLimit(e.target.value)} autoFocus /></label>
            <button className="btn" disabled={busy}>Start search</button>
            <button type="button" className="btn-ghost" onClick={() => setMode('')}>Cancel</button>
          </form>
        )}

        {mode === 'manual' && (
          <form onSubmit={add} className="card space-y-4" aria-label="Add a lead">
            <h2 className="font-semibold">Add a lead</h2>
            <div className="grid gap-3 sm:grid-cols-3">
              {FIELDS.map(([k, label, ph, req]) => (
                <label key={k} className="label">{label}{req && <span className="text-red-700"> *</span>}
                  <input className="input mt-1" placeholder={ph} value={form[k]} onChange={set(k)} required={req}
                    type={NUMBER_KEYS.includes(k) ? 'number' : 'text'} min={NUMBER_KEYS.includes(k) ? 0 : undefined} autoFocus={k === 'name'} />
                </label>
              ))}
            </div>
            <p className="hint">Only the name is required. Research fills in the rest from the company's website, with a source for every fact.</p>
            {formError && <p role="alert" className="rounded bg-red-50 p-2 text-sm text-red-700">{formError}</p>}
            <div className="flex gap-2">
              <button className="btn" disabled={saving}>{saving && <Spinner />}Add lead</button>
              <button type="button" className="btn-ghost" onClick={() => { setMode(''); setForm(EMPTY) }}>Cancel</button>
            </div>
          </form>
        )}

        {mode === 'import' && <ImportWizard onDone={load} />}

        <div className="card p-0">
          <div className="flex flex-wrap items-center gap-2 border-b border-slate/10 p-3">
            <input className="input w-full sm:w-64" type="search" placeholder="Search name, city, industry…" value={query}
              onChange={(e) => setQuery(e.target.value)} aria-label="Search leads" />
            <select className="input w-auto" value={tier} onChange={(e) => setTier(e.target.value)} aria-label="Filter by tier">
              <option value="">All tiers</option>{['Hot', 'Warm', 'Cold', 'Disqualified'].map((t) => <option key={t}>{t}</option>)}
            </select>
            {[['country', 'All countries'], ['city', 'All cities'], ['industry', 'All industries'], ['status', 'All statuses']].map(([k, all]) => {
              const opts = [...new Set(leads.map((l) => l[k]).filter(Boolean))].sort()
              return opts.length > 0 && (
                <select key={k} className="input w-auto max-w-44" value={flt[k]} onChange={(e) => setFlt({ ...flt, [k]: e.target.value })} aria-label={`Filter by ${k}`}>
                  <option value="">{all}</option>{opts.map((o) => <option key={o}>{o}</option>)}
                </select>)
            })}
            <select className="input w-auto" value={flt.minComplete} onChange={(e) => setFlt({ ...flt, minComplete: e.target.value })} aria-label="Filter by data completeness">
              <option value="">Any completeness</option><option value="50">50% or more</option><option value="75">75% or more</option>
            </select>
            {(tier || query || Object.values(flt).some(Boolean)) && (
              <button className="text-sm underline" onClick={() => { setTier(''); setQuery(''); setFlt({ country: '', city: '', industry: '', status: '', minComplete: '' }) }}>Clear filters</button>)}
            <div className="ml-auto flex flex-wrap items-center gap-2">
              <span className="text-sm text-slate" aria-live="polite">{selected.length ? `${selected.length} selected` : `${visible.length} lead(s)`}</span>
              <button className="btn" disabled={!selected.length || busy} onClick={() => run('/research', 'Research')}
                title={busy ? 'Wait for the running job to finish' : 'Find facts with sources for the selected leads'}>Research</button>
              <button className="btn-ghost" disabled={!selected.length || busy} onClick={() => run('/drafts', 'Drafting')}
                title="Write a personal email for each selected lead. Nothing is sent until you approve it.">Draft email</button>
              <button className="btn-ghost" disabled={!selected.length || busy || !!enriching} onClick={findEmails}
                title="Search each company's website and find emails for its decision makers">{enriching ? <><Spinner />Finding {enriching}</> : 'Find emails'}</button>
              {campaigns.length > 0 && (
                <select className="input w-auto py-2" value="" disabled={!selected.length} onChange={(e) => addToCampaign(e.target.value)} aria-label="Add selected leads to a campaign">
                  <option value="">Add to campaign…</option>{campaigns.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                </select>)}
              <button className="btn-ghost text-red-700" disabled={!selected.length || busy} onClick={removeSelected}>Delete</button>
            </div>
          </div>

          {!loaded ? <div className="space-y-3 p-4" aria-busy="true" aria-label="Loading leads">{[0, 1, 2, 3, 4].map((i) => (
              <div key={i} className="flex animate-pulse items-center gap-4"><div className="h-4 w-4 rounded bg-mist" /><div className="h-4 flex-1 rounded bg-mist" /><div className="h-4 w-24 rounded bg-mist" /><div className="h-4 w-32 rounded bg-mist" /></div>))}</div>
            : leads.length === 0 ? (
              <div className="p-6"><EmptyState title="No leads yet"
                text="Choose one of the three ways above: add one company, upload a file, or let the AI agent find companies for you."
                action={<button className="btn" onClick={() => setMode('manual')}>+ Add a lead</button>} /></div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="bg-mist/60">
                    <tr>
                      <th className="th w-10"><input type="checkbox" className="h-4 w-4 accent-teal" aria-label="Select all visible leads" checked={allChecked}
                        onChange={() => setSelected(allChecked ? [] : visible.map((l) => l.id))} /></th>
                      <th className="th">Company</th><th className="th">Location</th><th className="th">Size / budget</th><th className="th">Email</th><th className="th">Status</th>
                      <th className="th w-36">Fit score</th><th className="th">Tier</th><th className="th">Data</th>
                    </tr>
                  </thead>
                  <tbody>
                    {visible.length === 0 && <tr><td colSpan="9" className="td text-slate">No leads match your search.</td></tr>}
                    {visible.map((l) => {
                      const s = scores[l.id]
                      return (
                        <tr key={l.id} onClick={() => openDetail(l)} className={`cursor-pointer border-t border-slate/10 hover:bg-mist/40 ${selected.includes(l.id) ? 'bg-lime/10' : ''}`}>
                          <td className="td" onClick={(e) => e.stopPropagation()}><input type="checkbox" className="h-4 w-4 accent-teal" aria-label={`Select ${l.name}`} checked={selected.includes(l.id)} onChange={() => toggle(l.id)} /></td>
                          <td className="td">
                            <button className="text-left font-semibold hover:underline" onClick={(e) => { e.stopPropagation(); openDetail(l) }}>{l.name}</button>
                            <div className="text-xs text-slate">{l.origin === 'Discovered' && <Badge value="Discovered" className="mr-1" />}{l.domain || 'no website'}{l.industry ? ` · ${l.industry}` : ''}</div>
                          </td>
                          <td className="td">{[l.city, l.country].filter(Boolean).join(', ') || <span className="text-slate">unknown</span>}</td>
                          <td className="td text-xs">{l.beds ? `${l.beds} beds` : l.employees ? `${l.employees} staff` : <span className="text-slate">unknown</span>}{l.budget_usd ? <div className="text-slate">IT {usd(l.budget_usd)}/yr</div> : null}</td>
                          <td className="td text-xs">{l.best_email ? <div className="flex flex-col items-start gap-1"><span className="max-w-44 truncate" title={l.best_email}>{l.best_email}</span><StatusBadge status={l.best_email_status} /></div>
                            : <button className="underline text-slate" onClick={(e) => { e.stopPropagation(); openDetail(l, 'contacts') }}>Find email</button>}</td>
                          <td className="td"><Badge value={l.status} /></td>
                          <td className="td">{s ? <div className="flex items-center gap-2"><b className="w-7">{s.fit_score.toFixed(0)}</b><Bar value={s.fit_score} /></div> : icpId ? <Spinner className="text-slate" /> : <span className="text-xs text-slate">No ICP</span>}</td>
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
              {detail.origin === 'Discovered' && <Badge value="Discovered" />}
              {detail.domain && <a className="text-xs underline" href={`https://${detail.domain}`} target="_blank" rel="noreferrer">{detail.domain} ↗</a>}</div>
            <div role="tablist" aria-label="Lead details" className="flex gap-1 border-b border-slate/15">
              {[['overview', 'Overview'], ['contacts', 'Contacts']].map(([k, l]) => (
                <button key={k} role="tab" aria-selected={drawerTab === k} onClick={() => setDrawerTab(k)}
                  className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium ${drawerTab === k ? 'border-teal text-teal' : 'border-transparent text-slate hover:text-teal'}`}>{l}</button>))}
            </div>
            {drawerTab === 'contacts' && <LeadContacts lead={detail} facts={facts} />}
            <div className={drawerTab === 'contacts' ? 'hidden' : 'space-y-6'}>
            <dl className="grid grid-cols-3 gap-2 rounded-lg border border-slate/10 p-3 text-xs">
              {[['Region', detail.region || detail.city], ['Beds', detail.beds], ['Est. IT budget', detail.budget_usd ? `${usd(detail.budget_usd)}/yr` : null]].map(([k, v]) => (
                <div key={k}><dt className="text-slate">{k}</dt><dd className="font-semibold">{v ?? 'unknown'}</dd></div>))}
            </dl>
            {score && (
              <section>
                <div className="flex flex-wrap items-center gap-4 rounded-lg bg-mist/60 p-3">
                  <ScoreGauge score={score.fit_score} tier={score.tier} />
                  <div className="min-w-0 flex-1 space-y-1">
                    <h3 className="font-semibold">Fit score {score.fit_score.toFixed(0)} / 100 <Badge value={score.tier} className="ml-1" /></h3>
                    <div className="text-xs text-slate">Rule match <b className="text-teal">{score.rule_score.toFixed(0)}</b>
                      {score.semantic_score != null && <> · Meaning match <b className="text-teal">{score.semantic_score.toFixed(0)}</b></>}
                      {' '}· Data <b className="text-teal">{Math.round(score.completeness * 100)}%</b></div>
                    {score.needs_research && <div className="text-xs text-amber-700">Needs research: some values are unknown.</div>}
                  </div>
                </div>
                <p className="hint">{score.semantic_score != null
                  ? `Rule match ${score.rule_score.toFixed(0)} × 60% + meaning match ${score.semantic_score.toFixed(0)} × 40% (how close the lead's description is to your services and ICP needs).`
                  : `Rule match ${score.rule_score.toFixed(0)}. The meaning match is added once the lead has a description or research facts.`}</p>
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
                          {f.source_url?.startsWith('http') ? <a className="max-w-[60%] truncate text-xs underline" href={sourceLink(f.source_url, f.quote)} target="_blank" rel="noreferrer"
                            title={`Open ${f.source_url} at the quoted sentence`}>{pageLabel(f.source_url)} ↗</a>
                            : f.source_url && <span className="max-w-[60%] truncate text-xs text-slate">{f.source_url}</span>}
                        </div>
                        <div className="flex items-start justify-between gap-2">
                          <div className="font-medium">{f.value}<ConfidenceBadge level={f.confidence || (f.origin === 'user' ? 'User' : null)} reason={f.confidence_reason} />
                            {f.event_type === 'estimate' && <span className="ml-1 rounded bg-sky-100 px-1.5 text-xs text-sky-900" title="From a business data site, which estimates this number. Correct it if you know the real figure.">estimate</span>}
                            {f.event_type === 'group_level' && <span className="ml-1 rounded bg-amber-100 px-1.5 text-xs text-amber-900" title="This number is for the parent group, not only this company. Correct it if you know the company's own figure.">group-level</span>}</div>
                          <button className="text-xs text-red-700 underline" onClick={() => deleteFact(f)} aria-label={`Delete fact ${f.field.replaceAll('_', ' ')}: ${f.value}`}>Delete</button>
                        </div>
                        {f.confidence === 'Low' && <p className="mt-1 text-xs font-medium text-red-800">Third-party, verify before use{f.confidence_reason ? `: ${f.confidence_reason}` : ''}</p>}
                        {f.quote && <blockquote className="mt-1 border-l-2 border-lime pl-2 text-xs text-slate">“{f.quote.slice(0, 220)}{f.quote.length > 220 ? '…' : ''}”</blockquote>}
                      </li>
                    ))}
                  </ul>
                )}
            </section>
            <ManualFact leadId={detail.id} onSaved={refreshDetail} />
            <section>
              <h3 className="mb-2 font-semibold">Email history</h3>
              {history === null ? <p className="text-slate"><Spinner /> Loading…</p>
                : history.length === 0 ? <p className="text-slate">No emails yet. Approved drafts are sent from the Review queue.</p> : (
                  <ul className="space-y-2">
                    {history.map((m) => (
                      <li key={m.id} className="rounded-md border border-slate/10 p-3">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium">{m.direction === 'in' ? '↩ ' : '✉ '}{m.subject || '(no subject)'}</span><Badge value={m.status} />
                        </div>
                        <div className="text-xs text-slate">{m.direction === 'in' ? 'Reply' : `To ${m.to_email}`} · {new Date(m.sent_at || m.created_at).toLocaleString()}</div>
                        {m.error && <div className="mt-1 text-xs text-red-700">{m.error}</div>}
                      </li>
                    ))}
                  </ul>
                )}
            </section>
            </div>
          </div>
        </Drawer>
      )}
    </div>
  )
}
