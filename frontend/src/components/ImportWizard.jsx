import { useState } from 'react'
import { api, upload } from '../api'

const FIELDS = [
  ['', '(ignore)'], ['name', 'Company name *'], ['website', 'Website'], ['industry', 'Industry'],
  ['country', 'Country'], ['city', 'City'], ['employees', 'Employees'], ['revenue_usd', 'Revenue (USD)'],
  ['ownership', 'Ownership'], ['region', 'Region'], ['beds', 'Beds'], ['budget_usd', 'Est. IT budget (USD)'],
  ['description', 'Description'],
]

export default function ImportWizard({ onDone }) {
  const [preview, setPreview] = useState(null)
  const [mapping, setMapping] = useState({})
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')

  async function pick(e) {
    const file = e.target.files[0]
    if (!file) return
    setError(''); setResult(null)
    try {
      const p = await upload('/leads/import', file)
      setPreview(p); setMapping(p.suggested_mapping)
    } catch (err) { setError(err.message) }
  }

  async function commit() {
    setError('')
    const clean = Object.fromEntries(Object.entries(mapping).map(([k, v]) => [k, v || null]))
    try {
      const r = await api(`/leads/import/${preview.import_id}/commit`, { method: 'POST', body: { mapping: clean } })
      setResult(r); setPreview(null); onDone()
    } catch (err) { setError(err.message) }
  }

  return (
    <div className="card space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-semibold">Import leads from CSV or Excel</h2>
          <p className="hint">Up to 1,000 rows. You check the column mapping before anything is saved; existing companies are merged by domain.</p>
        </div>
        <label className="btn-ghost cursor-pointer">Choose file…
          <input type="file" accept=".csv,.xlsx" onChange={(e) => { pick(e); e.target.value = '' }} className="sr-only" /></label>
      </div>
      {error && <p role="alert" className="rounded bg-red-50 p-2 text-sm text-red-700">{error}</p>}
      {result && (
        <p className="rounded bg-mist p-2 text-sm">
          Imported: {result.created} new, {result.merged} merged with existing, {result.skipped} skipped (no name).
          {result.possible_duplicates.length > 0 && <> Possible duplicates to check: {result.possible_duplicates.map((d) => `${d.row_name} ≈ ${d.existing_name}`).join('; ')}.</>}
        </p>
      )}
      {preview && (
        <>
          <p className="text-sm text-slate">{preview.filename}: {preview.total_rows} rows. Match each column to a Leadora field.</p>
          <div className="overflow-x-auto">
            <table className="text-sm">
              <thead>
                <tr>{preview.columns.map((c) => (
                  <th key={c} className="p-1 text-left">
                    <div className="text-xs text-slate">{c}</div>
                    <select className="input mt-1" value={mapping[c] || ''} onChange={(e) => setMapping({ ...mapping, [c]: e.target.value })}>
                      {FIELDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                    </select>
                  </th>))}
                </tr>
              </thead>
              <tbody>
                {preview.preview.map((row, i) => (
                  <tr key={i} className="border-t border-slate/10">{preview.columns.map((c) => <td key={c} className="p-1">{row[c]}</td>)}</tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex gap-2">
            <button className="btn" onClick={commit}>Import {preview.total_rows} rows</button>
            <button className="btn-ghost" onClick={() => setPreview(null)}>Cancel</button>
          </div>
        </>
      )}
    </div>
  )
}
