import { useState } from 'react'

// Lead fields an ICP can score, with the matching kind (FR-M03-01..03).
export const FIELDS = {
  industry: { label: 'Industry', kind: 'categorical' },
  location: { label: 'Location (cities + countries)', kind: 'location' },
  employees: { label: 'Company size (employees)', kind: 'range' },
  revenue_usd: { label: 'Revenue (USD)', kind: 'range' },
  ownership: { label: 'Ownership type', kind: 'categorical' },
  tech_signals: { label: 'Technology signals', kind: 'set' },
}

const list = (s) => s.split(',').map((x) => x.trim()).filter(Boolean)
const text = (a) => (a || []).join(', ')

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
        <p className="text-xs text-slate">Weight 0 means ignore. Separate several values with commas.</p>
        <div className="mt-2 space-y-3">
          {icp.attributes.map((a, i) => (
            <div key={a.field} className="rounded-md border border-slate/20 p-3">
              <div className="flex items-center justify-between">
                <span className="font-medium">{FIELDS[a.field]?.label || a.label || a.field}</span>
                <button type="button" className="text-xs text-red-700 underline" onClick={() => removeAttr(i)}>Remove</button>
              </div>
              <div className="mt-2 grid gap-2 sm:grid-cols-3">
                {a.kind === 'range' && <>
                  <label className="text-sm">Minimum<input type="number" className="input mt-1" value={a.min ?? ''} onChange={(e) => setAttr(i, { min: e.target.value === '' ? null : Number(e.target.value) })} /></label>
                  <label className="text-sm">Maximum<input type="number" className="input mt-1" value={a.max ?? ''} onChange={(e) => setAttr(i, { max: e.target.value === '' ? null : Number(e.target.value) })} /></label>
                </>}
                {a.kind !== 'range' && (
                  <label className="text-sm sm:col-span-2">{a.kind === 'location' ? 'Cities (full match)' : 'Target values (full match)'}
                    <input className="input mt-1" defaultValue={text(a.values)} onBlur={(e) => setAttr(i, { values: list(e.target.value) })} /></label>
                )}
                {a.kind === 'categorical' && (
                  <label className="text-sm sm:col-span-2">Related values (half match)
                    <input className="input mt-1" defaultValue={text(a.related)} onBlur={(e) => setAttr(i, { related: list(e.target.value) })} /></label>
                )}
                {a.kind === 'location' && (
                  <label className="text-sm sm:col-span-2">Countries (partial match)
                    <input className="input mt-1" defaultValue={text(a.countries)} onBlur={(e) => setAttr(i, { countries: list(e.target.value) })} /></label>
                )}
                <label className="text-sm">Weight: <b>{a.weight}</b>
                  <input type="range" min="0" max="10" step="1" className="mt-2 w-full" value={a.weight} onChange={(e) => setAttr(i, { weight: Number(e.target.value) })} /></label>
              </div>
            </div>
          ))}
        </div>
        {unused.length > 0 && (
          <select className="input mt-2 w-72" value="" onChange={(e) => e.target.value && addAttr(e.target.value)}>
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
              {['industry', 'country', 'city', 'ownership', 'employees', 'revenue_usd'].map((f) => <option key={f}>{f}</option>)}
            </select>
            <select className="input w-32" value={x.op} onChange={(e) => setEx(i, { op: e.target.value })}>
              <option value="eq">is</option><option value="in">is one of</option><option value="lt">less than</option><option value="gt">more than</option>
            </select>
            <input className="input w-64" defaultValue={Array.isArray(x.value) ? x.value.join(', ') : x.value ?? ''}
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
