import { useState } from 'react'
import ChipInput from './ChipInput'

// Suggestions so users pick values instead of typing them (supervisor feedback, 18 Dec)
const SUGGEST = {
  industry: ['Hospital', 'Healthcare', 'Clinic', 'Pharmaceuticals', 'Software', 'SaaS', 'Fintech', 'Banking', 'Insurance',
    'Retail', 'E-commerce', 'Logistics', 'Manufacturing', 'Real Estate', 'Education', 'Hospitality', 'Telecommunications'],
  ownership: ['Private', 'Public', 'Government', 'Family-owned', 'Private equity backed', 'Non-profit'],
  tech_signals: ['Cloud migration', 'ERP', 'EHR / EMR', 'CRM', 'Salesforce', 'SAP', 'Hiring developers', 'Digital transformation', 'AI adoption'],
  cities: ['Dubai', 'Abu Dhabi', 'Sharjah', 'Ras Al Khaimah', 'Riyadh', 'Jeddah', 'Doha', 'Karachi', 'Lahore', 'Islamabad', 'London', 'New York'],
  region: ['Dubai', 'Abu Dhabi', 'Sharjah', 'Ajman', 'Umm Al Quwain', 'Ras Al Khaimah', 'Fujairah'],
  countries: ['United Arab Emirates', 'UAE', 'Saudi Arabia', 'Qatar', 'Pakistan', 'United Kingdom', 'United States'],
}
const SIZE_PRESETS = [['Small (10 to 50)', 10, 50], ['Medium (50 to 500)', 50, 500], ['Large (500 to 5,000)', 500, 5000], ['Enterprise (5,000+)', 5000, null]]
const REVENUE_PRESETS = [['Under $1M', null, 1000000], ['$1M to $10M', 1000000, 10000000], ['$10M to $100M', 10000000, 100000000], ['$100M+', 100000000, null]]
const BEDS_PRESETS = [['Small (under 100 beds)', null, 100], ['Medium (100 to 300)', 100, 300], ['Large (300 to 800)', 300, 800], ['Very large (800+)', 800, null]]
const BUDGET_PRESETS = [['Under $250k/yr', null, 250000], ['$250k to $1M', 250000, 1000000], ['$1M to $5M', 1000000, 5000000], ['$5M+', 5000000, null]]
const PRESETS = { revenue_usd: REVENUE_PRESETS, beds: BEDS_PRESETS, budget_usd: BUDGET_PRESETS }
const weightLabel = (w) => (w === 0 ? 'Ignore' : w <= 3 ? 'Nice to have' : w <= 6 ? 'Important' : w <= 9 ? 'Very important' : 'Must have')

// Lead fields an ICP can score, with the matching kind (FR-M03-01..03).
export const FIELDS = {
  industry: { label: 'Industry', kind: 'categorical' },
  location: { label: 'Location (cities + countries)', kind: 'location' },
  employees: { label: 'Company size (employees)', kind: 'range' },
  revenue_usd: { label: 'Revenue (USD)', kind: 'range' },
  region: { label: 'Region (e.g. emirate)', kind: 'categorical' },
  beds: { label: 'Hospital size (beds)', kind: 'range' },
  budget_usd: { label: 'Estimated IT budget (USD/yr)', kind: 'range' },
  ownership: { label: 'Ownership type', kind: 'categorical' },
  tech_signals: { label: 'Technology signals', kind: 'set' },
}

const list = (s) => s.split(',').map((x) => x.trim()).filter(Boolean)

export const BLANK_ICP = {
  name: '', description: '', is_default: false, needs_text: '', exclusions: [],
  attributes: [{ field: 'industry', kind: 'categorical', label: 'Industry', weight: 5, values: [], related: [], countries: [], min: null, max: null }],
}

export default function IcpEditor({ initial, onSave, onCancel }) {
  const [icp, setIcp] = useState(() => JSON.parse(JSON.stringify(initial)))
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const setAttr = (i, patch) => setIcp({ ...icp, attributes: icp.attributes.map((a, k) => (k === i ? { ...a, ...patch } : a)) })
  const removeAttr = (i) => setIcp({ ...icp, attributes: icp.attributes.filter((_, k) => k !== i) })
  const unused = Object.keys(FIELDS).filter((f) => !icp.attributes.some((a) => a.field === f))
  const addAttr = (field) => setIcp({
    ...icp,
    attributes: [...icp.attributes, { field, kind: FIELDS[field].kind, label: FIELDS[field].label, weight: 5, values: [], related: [], countries: [], min: null, max: null }],
  })
  const setEx = (i, patch) => setIcp({ ...icp, exclusions: icp.exclusions.map((e, k) => (k === i ? { ...e, ...patch } : e)) })

  async function save(e) {
    e.preventDefault(); setError('')
    if (!icp.name.trim()) return setError('Give the ICP a name.')
    if (!icp.attributes.length) return setError('Add at least one attribute.')
    const total = icp.attributes.reduce((s, a) => s + Number(a.weight || 0), 0)
    if (total === 0) return setError('At least one attribute needs a weight above 0.')
    setBusy(true)
    try { await onSave(icp) } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <form onSubmit={save} className="card space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-sm">ICP name *<input className="input mt-1" value={icp.name} onChange={(e) => setIcp({ ...icp, name: e.target.value })} /></label>
        <label className="flex items-end gap-2 text-sm"><input type="checkbox" checked={icp.is_default} onChange={(e) => setIcp({ ...icp, is_default: e.target.checked })} />Use as default ICP for research and scoring</label>
        <label className="text-sm sm:col-span-2">Description<input className="input mt-1" value={icp.description} onChange={(e) => setIcp({ ...icp, description: e.target.value })} /></label>
        <label className="text-sm sm:col-span-2">Typical needs of these customers (helps the email writer)
          <textarea className="input mt-1 h-16" value={icp.needs_text} onChange={(e) => setIcp({ ...icp, needs_text: e.target.value })} /></label>
      </div>

      <div>
        <h3 className="font-semibold">Attributes and weights</h3>
        <p className="text-xs text-slate">Pick what your best customers look like and how much each thing matters. Type a value and press Enter, or click a suggestion.</p>
        <div className="mt-2 space-y-3">
          {icp.attributes.map((a, i) => (
            <div key={a.field} className="rounded-md border border-slate/20 p-3">
              <div className="flex items-center justify-between">
                <span className="font-medium">{FIELDS[a.field]?.label || a.label || a.field}</span>
                <button type="button" className="text-xs text-red-700 underline" onClick={() => removeAttr(i)}>Remove</button>
              </div>
              <div className="mt-2 grid gap-2 sm:grid-cols-3">
                {a.kind === 'range' && (
                  <div className="flex flex-wrap gap-1 sm:col-span-3">
                    {(PRESETS[a.field] || SIZE_PRESETS).map(([l, min, max]) => (
                      <button key={l} type="button" onClick={() => setAttr(i, { min, max })}
                        className={`rounded-full border px-2.5 py-0.5 text-xs ${a.min === min && a.max === max ? 'border-teal bg-teal text-white' : 'border-slate/30 hover:border-teal'}`}>{l}</button>
                    ))}
                  </div>)}
                {a.kind === 'range' && <>
                  <label className="text-sm">Minimum<input type="number" className="input mt-1" value={a.min ?? ''} onChange={(e) => setAttr(i, { min: e.target.value === '' ? null : Number(e.target.value) })} /></label>
                  <label className="text-sm">Maximum<input type="number" className="input mt-1" value={a.max ?? ''} onChange={(e) => setAttr(i, { max: e.target.value === '' ? null : Number(e.target.value) })} /></label>
                </>}
                {a.kind !== 'range' && (
                  <div className="text-sm sm:col-span-2"><span className="label">{a.kind === 'location' ? 'Cities (full match)' : 'Best match (full points)'}</span>
                    <ChipInput label={a.kind === 'location' ? 'Cities' : 'Best match values'} value={a.values} onChange={(v) => setAttr(i, { values: v })}
                      suggestions={a.kind === 'location' ? SUGGEST.cities : SUGGEST[a.field] || []} placeholder="Type and press Enter, or click a suggestion" /></div>
                )}
                {a.kind === 'categorical' && (
                  <div className="text-sm sm:col-span-2"><span className="label">Close match (half points)</span>
                    <ChipInput label="Close match values" value={a.related} onChange={(v) => setAttr(i, { related: v })}
                      suggestions={(SUGGEST[a.field] || []).filter((x) => !(a.values || []).includes(x))} placeholder="Optional" /></div>
                )}
                {a.kind === 'location' && (
                  <div className="text-sm sm:col-span-2"><span className="label">Countries (partial points if the city is different)</span>
                    <ChipInput label="Countries" value={a.countries} onChange={(v) => setAttr(i, { countries: v })} suggestions={SUGGEST.countries} placeholder="e.g. United Arab Emirates" /></div>
                )}
                <label className="text-sm">How much it matters: <b>{weightLabel(a.weight)}</b> <span className="text-slate">({a.weight}/10)</span>
                  <input type="range" min="0" max="10" step="1" className="mt-2 w-full accent-teal" value={a.weight} onChange={(e) => setAttr(i, { weight: Number(e.target.value) })}
                    aria-valuetext={`${a.weight} of 10, ${weightLabel(a.weight)}`} />
                  <span className="flex justify-between text-[10px] text-slate" aria-hidden="true"><span>Ignore</span><span>Important</span><span>Must have</span></span></label>
              </div>
            </div>
          ))}
        </div>
        {unused.length > 0 && (
          <select className="input mt-2 w-full sm:w-72" value="" onChange={(e) => e.target.value && addAttr(e.target.value)}>
            <option value="">+ Add attribute…</option>
            {unused.map((f) => <option key={f} value={f}>{FIELDS[f].label}</option>)}
          </select>
        )}
      </div>

      <div>
        <h3 className="font-semibold">Exclusions (a lead that matches is never contacted)</h3>
        {icp.exclusions.map((x, i) => (
          <div key={i} className="mt-2 flex flex-wrap items-center gap-2 text-sm">
            <select className="input w-40" value={x.field} onChange={(e) => setEx(i, { field: e.target.value })}>
              {['industry', 'country', 'city', 'region', 'ownership', 'employees', 'revenue_usd', 'beds', 'budget_usd'].map((f) => <option key={f}>{f}</option>)}
            </select>
            <select className="input w-32" value={x.op} onChange={(e) => setEx(i, { op: e.target.value })}>
              <option value="eq">is</option><option value="in">is one of</option><option value="lt">less than</option><option value="gt">more than</option>
            </select>
            <input className="input w-full sm:w-64" defaultValue={Array.isArray(x.value) ? x.value.join(', ') : x.value ?? ''}
              onBlur={(e) => setEx(i, { value: x.op === 'in' ? list(e.target.value) : ['lt', 'gt'].includes(x.op) ? Number(e.target.value) : e.target.value })} />
            <button type="button" className="text-xs text-red-700 underline" onClick={() => setIcp({ ...icp, exclusions: icp.exclusions.filter((_, k) => k !== i) })}>Remove</button>
          </div>
        ))}
        <button type="button" className="btn-ghost mt-2" onClick={() => setIcp({ ...icp, exclusions: [...icp.exclusions, { field: 'ownership', op: 'eq', value: '', text: '' }] })}>+ Add exclusion</button>
      </div>

      {error && <p className="text-sm text-red-700">{error}</p>}
      <div className="flex gap-3">
        <button className="btn" disabled={busy}>{busy ? 'Saving…' : 'Save ICP'}</button>
        <button type="button" className="btn-ghost" onClick={onCancel}>Cancel</button>
        <span className="self-center text-xs text-slate">Saving an existing ICP creates a new version; old scores keep their version.</span>
      </div>
    </form>
  )
}
