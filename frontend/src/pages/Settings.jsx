import { useEffect, useState } from 'react'
import { api } from '../api'
import SmtpSettings from '../components/SmtpSettings'

const EMPTY = { company_name: '', website: '', industry: '', headquarters: '', services: [], value_proposition: '',
  differentiators: [], proof_points: [], tone: 'consultative', max_words: 150, sender_name: '', signature: '' }

export default function Settings() {
  const [p, setP] = useState(EMPTY)
  const [msg, setMsg] = useState('')
  useEffect(() => { api('/profile').then((d) => setP({ ...EMPTY, ...d })).catch(() => {}) }, [])
  const set = (k) => (e) => setP({ ...p, [k]: e.target.value })
  const lines = (k) => (e) => setP({ ...p, [k]: e.target.value.split('\n') })
  const proofText = p.proof_points.map((x) => `${x.title} | ${x.industry} | ${x.result}`).join('\n')
  const setProof = (e) => setP({ ...p, proof_points: e.target.value.split('\n').filter(Boolean).map((l) => {
    const [title = '', industry = '', result = ''] = l.split('|').map((s) => s.trim()); return { title, industry, result } }) })

  async function save(e) {
    e.preventDefault(); setMsg('')
    const body = { ...p, services: p.services.filter((s) => s.trim()), differentiators: p.differentiators.filter((s) => s.trim()),
      max_words: Number(p.max_words) }
    try { await api('/profile', { method: 'PUT', body }); setMsg('Saved.') } catch (err) { setMsg(err.message) }
  }

  return (
    <div className="space-y-10">
    <form onSubmit={save} className="max-w-3xl space-y-4">
      <h1 className="text-2xl font-bold">Settings: Business Profile</h1>
      <p className="text-sm text-slate">Leadora uses this to match leads and to write emails in your voice.</p>
      <div className="card grid gap-3 sm:grid-cols-2">
        <label className="text-sm">Company name *<input className="input mt-1" value={p.company_name} onChange={set('company_name')} required /></label>
        <label className="text-sm">Website<input className="input mt-1" value={p.website} onChange={set('website')} /></label>
        <label className="text-sm">Industry<input className="input mt-1" value={p.industry} onChange={set('industry')} /></label>
        <label className="text-sm">Headquarters<input className="input mt-1" value={p.headquarters} onChange={set('headquarters')} /></label>
        <label className="text-sm sm:col-span-2">Services (one per line) *
          <textarea className="input mt-1 h-24" value={p.services.join('\n')} onChange={lines('services')} /></label>
        <label className="text-sm sm:col-span-2">Value proposition
          <textarea className="input mt-1 h-20" value={p.value_proposition} onChange={set('value_proposition')} /></label>
        <label className="text-sm sm:col-span-2">Proof points (one per line: title | industry | result)
          <textarea className="input mt-1 h-20" value={proofText} onChange={setProof} /></label>
        <label className="text-sm">Email tone
          <select className="input mt-1" value={p.tone} onChange={set('tone')}>
            <option value="consultative">Consultative</option><option value="formal">Formal</option><option value="friendly">Friendly</option>
          </select></label>
        <label className="text-sm">Max words<input type="number" className="input mt-1" value={p.max_words} onChange={set('max_words')} /></label>
        <label className="text-sm">Sender name<input className="input mt-1" value={p.sender_name} onChange={set('sender_name')} /></label>
        <label className="text-sm sm:col-span-2">Signature<textarea className="input mt-1 h-16" value={p.signature} onChange={set('signature')} /></label>
      </div>
      <div className="flex items-center gap-3"><button className="btn">Save profile</button><span className="text-sm text-slate">{msg}</span></div>
    </form>
    <SmtpSettings />
    </div>
  )
}
