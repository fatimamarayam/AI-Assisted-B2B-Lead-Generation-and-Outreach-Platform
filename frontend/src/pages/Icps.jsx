import { useEffect, useState } from 'react'
import { api } from '../api'
import IcpEditor, { BLANK_ICP, FIELDS } from '../components/IcpEditor'
import { EmptyState, PageHeader, Spinner, useDialog, useToast } from '../components/ui'

export default function Icps() {
  const toast = useToast()
  const dialog = useDialog()
  const [icps, setIcps] = useState([])
  const [templates, setTemplates] = useState([])
  const [open, setOpen] = useState(null)
  const [editing, setEditing] = useState(null) // ICP object, or BLANK_ICP for a new one

  // Apollo-style: describe the customer in one sentence, the AI drafts the ICP, the user reviews it in the editor
  const [text, setText] = useState('')
  const [drafting, setDrafting] = useState(false)
  async function fromText(e) {
    e.preventDefault(); setDrafting(true)
    try {
      const d = await api('/icps/from-text', { method: 'POST', body: { text } })
      setEditing({ ...BLANK_ICP, ...d, attributes: (d.attributes || []).map((a) => ({ values: [], related: [], countries: [], min: null, max: null, weight: 5, ...a })), exclusions: d.exclusions || [] })
      toast('Draft ready. Check the attributes and weights, then click Save ICP.')
    } catch (err) { toast(err.message, 'error') } finally { setDrafting(false) }
  }

  const load = () => api('/icps').then(setIcps).catch((e) => toast(e.message, 'error'))
  useEffect(() => { load(); api('/icp-templates').then(setTemplates).catch(() => {}) }, [])

  async function applyTemplate(t) {
    try { await api(`/icps/from-template/${t.key}`, { method: 'POST' }); toast(`ICP "${t.name}" created from the template.`); load() }
    catch (e) { toast(e.message, 'error') }
  }

  async function save(icp) {
    const { id, version, ...body } = icp
    if (id) await api(`/icps/${id}`, { method: 'PUT', body })
    else await api('/icps', { method: 'POST', body })
    toast(id ? 'ICP saved as a new version. Scores update automatically.' : 'ICP created.')
    setEditing(null); load()
  }

  async function remove(icp) {
    const ok = await dialog.confirm({ title: `Delete the ICP "${icp.name}"?`, message: 'Leads are no longer scored against it. This cannot be undone.', okText: 'Delete', danger: true })
    if (!ok) return
    try { await api(`/icps/${icp.id}`, { method: 'DELETE' }); toast('ICP deleted.'); load() } catch (e) { toast(e.message, 'error') }
  }

  if (editing) {
    return (
      <div>
        <PageHeader title={editing.id ? `Edit ICP: ${editing.name}` : 'New ICP'} subtitle="Set the attributes of a good customer and how much each one matters (weight 0 to 10)." />
        <IcpEditor initial={editing} onSave={save} onCancel={() => setEditing(null)} />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Ideal Customer Profiles" subtitle="Describe who you sell to. Every lead gets a fit score against the ICP you choose."
        actions={<button className="btn" onClick={() => setEditing(BLANK_ICP)}>+ New ICP</button>} />
      <form onSubmit={fromText} className="card space-y-3 border-teal/30 bg-gradient-to-br from-white to-lime/10" aria-label="Build an ICP from a description">
        <div><h2 className="font-semibold">Describe your ideal customer</h2>
          <p className="hint">Write it the way you would say it. The AI turns it into attributes and weights that you can review before saving.</p></div>
        <textarea className="input h-20" required minLength={10} value={text} onChange={(e) => setText(e.target.value)}
          placeholder="Private hospitals in Dubai and Abu Dhabi with 100+ beds, expanding, not government"
          onKeyDown={(e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) e.currentTarget.form.requestSubmit() }} />
        <div className="flex flex-wrap items-center gap-3">
          <button className="btn" disabled={drafting || text.trim().length < 10}>{drafting && <Spinner />}{drafting ? 'Building…' : '✦ Build ICP with AI'}</button>
          <span className="text-xs text-slate">Ctrl + Enter also works. Nothing is saved until you click Save ICP.</span>
        </div>
      </form>
      <div className="card">
        <h2 className="font-semibold">Start from a template</h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {templates.map((t) => (
            <div key={t.key} className="rounded-md border border-slate/20 p-3">
              <div className="font-medium">{t.name}</div>
              <p className="text-sm text-slate">{t.description}</p>
              <button className="btn mt-2" onClick={() => applyTemplate(t)}>Use template</button>
            </div>
          ))}
        </div>
      </div>
      <div className="space-y-3">
        {icps.length === 0 && <EmptyState title="No ICPs yet" text="Start from a template above, or create your own." />}
        {icps.map((icp) => (
          <div key={icp.id} className="card">
            <div className="flex items-center justify-between gap-3">
              <button className="flex-1 text-left" aria-expanded={open === icp.id} onClick={() => setOpen(open === icp.id ? null : icp.id)}>
                <span aria-hidden="true" className="mr-2 inline-block w-3 text-slate">{open === icp.id ? '▾' : '▸'}</span>
                <span className="font-semibold">{icp.name}</span>
                {icp.is_default && <span className="ml-2 rounded-full bg-mist px-2 py-0.5 text-xs">default</span>}
                <span className="ml-2 text-xs text-slate">version {icp.version}</span>
              </button>
              <button className="btn-ghost" onClick={() => setEditing(icp)}>Edit</button>
              <button className="btn-ghost text-red-700" onClick={() => remove(icp)}>Delete</button>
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
