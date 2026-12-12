import { useEffect, useState } from 'react'
import { api } from '../api'
import LlmSettings from '../components/LlmSettings'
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

  // FR-M02-02: suggest profile fields from the seller's own website; only EMPTY fields are filled, nothing is saved.
  const [prefill, setPrefill] = useState({ busy: false, filled: [], sources: [], message: '', error: '' })
  async function fillFromWebsite() {
    if (!p.website.trim()) { setPrefill({ ...prefill, error: 'Type your website address first, e.g. yourcompany.com' }); return }
    setPrefill({ busy: true, filled: [], sources: [], message: '', error: '' })
    try {
      const r = await api('/profile/prefill', { method: 'POST', body: { website: p.website.trim() } })
      const s = r.suggestion
      if (!s) { setPrefill({ busy: false, filled: [], sources: r.sources || [], message: r.message || 'Nothing useful was found on that website.', error: '' }); return }
      const next = { ...p }; const filled = []
      for (const k of ['company_name', 'industry', 'headquarters', 'value_proposition']) {
        if (!String(p[k] || '').trim() && s[k]) { next[k] = s[k]; filled.push(k) }
      }
      for (const k of ['services', 'differentiators']) {
        if (!(p[k] || []).some((x) => x.trim()) && s[k]?.length) { next[k] = s[k]; filled.push(k) }
      }
      setP(next)
      setPrefill({ busy: false, filled, sources: r.sources || [], message: filled.length
        ? `Filled ${filled.length} empty field(s) from your website. Check every field before saving.`
        : 'Your fields were already filled in, so nothing was changed.', error: '' })
    } catch (err) {
      setPrefill({ busy: false, filled: [], sources: [], message: '',
        error: err.status === 503 ? 'The AI model is not available right now. Make sure Ollama is running, then try again.' : err.message })
    }
  }
  const hl = (k) => (prefill.filled.includes(k) ? ' ring-2 ring-lime' : '')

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
        <label className="label">Company name *<input className={`input mt-1${hl('company_name')}`} value={p.company_name} onChange={set('company_name')} required /></label>
        <div className="label">
          <label htmlFor="profile-website">Website</label>
          <div className="mt-1 flex flex-wrap gap-2">
            <input id="profile-website" className="input min-w-0 flex-1" type="text" inputMode="url" placeholder="yourcompany.com" value={p.website} onChange={set('website')} />
            {isAdmin && <button type="button" className="btn-ghost whitespace-nowrap" onClick={fillFromWebsite} disabled={prefill.busy}
              title="Read your website and suggest the empty fields below">{prefill.busy && <Spinner />}{prefill.busy ? 'Reading website…' : 'Fill from my website'}</button>}
          </div>
        </div>
        {(prefill.busy || prefill.message || prefill.error) && (
          <div className="sm:col-span-2" aria-live="polite">
            {prefill.busy && <p className="rounded bg-mist p-2 text-sm text-slate"><Spinner /> Reading your website with AI. This can take 1 to 2 minutes on this computer…</p>}
            {prefill.error && <p role="alert" className="rounded bg-red-50 p-2 text-sm text-red-700">{prefill.error}</p>}
            {prefill.message && (
              <div className={`rounded p-3 text-sm ${prefill.filled.length ? 'bg-lime/20 text-teal' : 'bg-mist text-slate'}`}>
                <p className="font-medium">{prefill.message}</p>
                {prefill.filled.length > 0 && <p className="mt-1">Highlighted fields are suggestions. Nothing is saved until you press Save profile.</p>}
                {prefill.sources.length > 0 && (
                  <p className="mt-1 break-all text-xs">Sources: {prefill.sources.map((u, i) => (
                    <span key={u}>{i > 0 && ', '}<a className="underline" href={u} target="_blank" rel="noreferrer">{u.replace(/^https?:\/\//, '')}</a></span>))}</p>)}
              </div>)}
          </div>
        )}
        <label className="label">Industry<input className={`input mt-1${hl('industry')}`} value={p.industry} onChange={set('industry')} /></label>
        <label className="label">Headquarters<input className={`input mt-1${hl('headquarters')}`} value={p.headquarters} onChange={set('headquarters')} /></label>
        <label className="label sm:col-span-2">Services (one per line) *
          <textarea className={`input mt-1 h-24${hl('services')}`} value={p.services.join('\n')} onChange={lines('services')} /></label>
        <label className="label sm:col-span-2">Value proposition
          <textarea className={`input mt-1 h-20${hl('value_proposition')}`} value={p.value_proposition} onChange={set('value_proposition')} /></label>
        <label className="label sm:col-span-2">What makes you different (one per line)
          <textarea className={`input mt-1 h-20${hl('differentiators')}`} value={p.differentiators.join('\n')} onChange={lines('differentiators')} /></label>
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
    <LlmSettings isAdmin={isAdmin} />
    <ScoringSettings isAdmin={isAdmin} />
    <TeamSettings isAdmin={isAdmin} />
    </div>
    </div>
  )
}
