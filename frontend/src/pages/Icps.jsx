import { useEffect, useState } from 'react'
import { api } from '../api'
import IcpEditor, { BLANK_ICP, FIELDS } from '../components/IcpEditor'

export default function Icps() {
  const [icps, setIcps] = useState([])
  const [templates, setTemplates] = useState([])
  const [open, setOpen] = useState(null)
  const [editing, setEditing] = useState(null) // ICP object, or BLANK_ICP for a new one
  const [error, setError] = useState('')

  const load = () => api('/icps').then(setIcps).catch((e) => setError(e.message))
  useEffect(() => { load(); api('/icp-templates').then(setTemplates).catch(() => {}) }, [])

  async function useTemplate(key) {
    try { await api(`/icps/from-template/${key}`, { method: 'POST' }); load() } catch (e) { setError(e.message) }
  }

  async function save(icp) {
    const { id, version, ...body } = icp
    if (id) await api(`/icps/${id}`, { method: 'PUT', body })
    else await api('/icps', { method: 'POST', body })
    setEditing(null); load()
  }

  async function remove(icp) {
    if (!window.confirm(`Delete the ICP "${icp.name}"?`)) return
    try { await api(`/icps/${icp.id}`, { method: 'DELETE' }); load() } catch (e) { setError(e.message) }
  }

  if (editing) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">{editing.id ? `Edit ICP: ${editing.name}` : 'New ICP'}</h1>
        <IcpEditor initial={editing} onSave={save} onCancel={() => setEditing(null)} />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Ideal Customer Profiles</h1>
        <button className="btn" onClick={() => setEditing(BLANK_ICP)}>+ New ICP</button>
      </div>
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
        {icps.length === 0 && <p className="text-sm text-slate">No ICPs yet. Start from a template or create a new one.</p>}
        {icps.map((icp) => (
          <div key={icp.id} className="card">
            <div className="flex items-center justify-between gap-3">
              <button className="flex-1 text-left" onClick={() => setOpen(open === icp.id ? null : icp.id)}>
                <span className="font-semibold">{icp.name}</span>
                {icp.is_default && <span className="ml-2 rounded-full bg-mist px-2 py-0.5 text-xs">default</span>}
                <span className="ml-2 text-xs text-slate">version {icp.version}</span>
              </button>
              <button className="btn-ghost" onClick={() => setEditing(icp)}>Edit</button>
              <button className="text-sm text-red-700 underline" onClick={() => remove(icp)}>Delete</button>
            </div>
            {open === icp.id && (
              <table className="mt-3 w-full text-sm">
                <thead><tr className="text-left text-slate"><th>Attribute</th><th>Target</th><th>Weight (0-10)</th></tr></thead>
                <tbody>
                  {icp.attributes.map((a) => (
                    <tr key={a.field} className="border-t border-slate/10">
                      <td className="py-1">{FIELDS[a.field]?.label || a.label || a.field}</td>
                      <td>{a.kind === 'range' ? `${a.min ?? '…'} to ${a.max ?? '…'}` : [...a.values, ...a.countries].join(', ')}</td>
                      <td>{a.weight}</td>
                    </tr>
                  ))}
                  {icp.exclusions.map((x, i) => (
                    <tr key={`x${i}`} className="border-t border-slate/10 text-red-700">
                      <td className="py-1">Exclude</td><td colSpan="2">{x.text || `${x.field} ${x.op} ${Array.isArray(x.value) ? x.value.join(', ') : x.value}`}</td>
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
