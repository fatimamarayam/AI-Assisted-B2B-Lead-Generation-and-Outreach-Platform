import { useEffect, useState } from 'react'
import { api } from '../api'

export default function Icps() {
  const [icps, setIcps] = useState([])
  const [templates, setTemplates] = useState([])
  const [open, setOpen] = useState(null)
  const [error, setError] = useState('')

  const load = () => api('/icps').then(setIcps).catch((e) => setError(e.message))
  useEffect(() => { load(); api('/icp-templates').then(setTemplates).catch(() => {}) }, [])

  async function useTemplate(key) {
    try { await api(`/icps/from-template/${key}`, { method: 'POST' }); load() } catch (e) { setError(e.message) }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Ideal Customer Profiles</h1>
      {error && <p className="text-sm text-red-700">{error}</p>}
      <div className="card">
        <h2 className="font-semibold">Start from a template</h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {templates.map((t) => (
            <div key={t.key} className="rounded-md border border-slate/20 p-3">
              <div className="font-medium">{t.name}</div>
              <p className="text-sm text-slate">{t.description}</p>
              <button className="btn mt-2" onClick={() => useTemplate(t.key)}>Use template</button>
            </div>
          ))}
        </div>
      </div>
      <div className="space-y-3">
        {icps.length === 0 && <p className="text-sm text-slate">No ICPs yet.</p>}
        {icps.map((icp) => (
          <div key={icp.id} className="card">
            <button className="flex w-full items-center justify-between text-left" onClick={() => setOpen(open === icp.id ? null : icp.id)}>
              <span className="font-semibold">{icp.name}</span>
              <span className="text-xs text-slate">version {icp.version}</span>
            </button>
            {open === icp.id && (
              <table className="mt-3 w-full text-sm">
                <thead><tr className="text-left text-slate"><th>Attribute</th><th>Target</th><th>Weight (0-10)</th></tr></thead>
                <tbody>
                  {icp.attributes.map((a) => (
                    <tr key={a.field} className="border-t border-slate/10">
                      <td className="py-1">{a.label || a.field}</td>
                      <td>{a.kind === 'range' ? `${a.min ?? '…'} to ${a.max ?? '…'}` : [...a.values, ...a.countries].join(', ')}</td>
                      <td>{a.weight}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
