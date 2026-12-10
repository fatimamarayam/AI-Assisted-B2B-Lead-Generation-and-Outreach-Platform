import { useEffect, useState } from 'react'
import { api } from '../api'
import SmtpSettings from '../components/SmtpSettings'
import { ScoringSettings, TeamSettings } from '../components/TeamSettings'
import { PageHeader, Spinner, useToast } from '../components/ui'

const EMPTY = { company_name: '', website: '', industry: '', headquarters: '', services: [], value_proposition: '',
  differentiators: [], proof_points: [], tone: 'consultative', max_words: 150, sender_name: '', signature: '' }

export default function Settings() {
  const toast = useToast()
  const [p, setP] = useState(EMPTY)
  const [saving, setSaving] = useState(false)
  const [me, setMe] = useState(null)
  useEffect(() => { api('/profile').then((d) => setP({ ...EMPTY, ...d })).catch(() => {}); api('/me').then(setMe).catch(() => {}) }, [])
  const isAdmin = me?.role === 'admin'
  const set = (k) => (e) => setP({ ...p, [k]: e.target.value })
  const lines = (k) => (e) => setP({ ...p, [k]: e.target.value.split('\n') })
  const proofText = p.proof_points.map((x) => `${x.title} | ${x.industry} | ${x.result}`).join('\n')
  const setProof = (e) => setP({ ...p, proof_points: e.target.value.split('\n').filter(Boolean).map((l) => {
    const [title = '', industry = '', result = ''] = l.split('|').map((s) => s.trim()); return { title, industry, result } }) })

  async function save(e) {
    e.preventDefault(); setSaving(true)
    const body = { ...p, services: p.services.filter((s) => s.trim()), differentiators: p.differentiators.filter((s) => s.trim()),
      max_words: Number(p.max_words) }
    try { await api('/profile', { method: 'PUT', body }); toast('Business profile saved. New emails use it.') }
    catch (err) { toast(err.message, 'error') } finally { setSaving(false) }
  }

  return (
    <div>
    <PageHeader title="Settings" subtitle="Your business profile shapes every email. Email sending, lead tiers and your team are below." />
    <div className="space-y-10">
    <form onSubmit={save} className="space-y-4" aria-label="Business profile">
      <h2 className="text-lg font-semibold">Business profile</h2>
      <p className="text-sm text-slate">Leadora uses this to match leads and to write emails in your voice. Only add proof points you can back up: the AI may quote them.</p>
      <div className="card grid gap-4 sm:grid-cols-2">
        <label className="label">Company name *<input className="input mt-1" value={p.company_name} onChange={set('company_name')} required /></label>
        <label className="label">Website<input className="input mt-1" value={p.website} onChange={set('website')} /></label>
        <label className="label">Industry<input className="input mt-1" value={p.industry} onChange={set('industry')} /></label>
        <label className="label">Headquarters<input className="input mt-1" value={p.headquarters} onChange={set('headquarters')} /></label>
        <label className="label sm:col-span-2">Services (one per line) *
          <textarea className="input mt-1 h-24" value={p.services.join('\n')} onChange={lines('services')} /></label>
        <label className="label sm:col-span-2">Value proposition
          <textarea className="input mt-1 h-20" value={p.value_proposition} onChange={set('value_proposition')} /></label>
        <label className="label sm:col-span-2">Proof points (one per line: title | industry | result)
          <textarea className="input mt-1 h-20" value={proofText} onChange={setProof} /></label>
        <label className="label">Email tone
          <select className="input mt-1" value={p.tone} onChange={set('tone')}>
            <option value="consultative">Consultative</option><option value="formal">Formal</option><option value="friendly">Friendly</option>
          </select></label>
        <label className="label">Max words<input type="number" className="input mt-1" value={p.max_words} onChange={set('max_words')} /></label>
        <label className="label">Sender name<input className="input mt-1" value={p.sender_name} onChange={set('sender_name')} /></label>
        <label className="label sm:col-span-2">Signature<textarea className="input mt-1 h-16" value={p.signature} onChange={set('signature')} /></label>
      </div>
      <div className="flex items-center gap-3"><button className="btn" disabled={saving}>{saving && <Spinner />}Save profile</button></div>
    </form>
    <SmtpSettings />
    <ScoringSettings isAdmin={isAdmin} />
    <TeamSettings isAdmin={isAdmin} />
    </div>
    </div>
  )
}
