// FR-M02-05: choose the AI model. Local Ollama by default; optionally your own cloud API key (stored encrypted, never shown).
import { useEffect, useState } from 'react'
import { api } from '../api'
import { Spinner, useToast } from './ui'

const NAMES = { openai: 'OpenAI', groq: 'Groq', openrouter: 'OpenRouter', gemini: 'Google Gemini' }

export default function LlmSettings({ isAdmin }) {
  const toast = useToast()
  const [cfg, setCfg] = useState(null)
  const [f, setF] = useState({ provider: '', model: '', api_key: '' })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!isAdmin) return
    api('/settings/llm').then((d) => { setCfg(d); setF({ provider: d.provider || '', model: d.model || '', api_key: '' }) }).catch(() => {})
  }, [isAdmin])

  if (!isAdmin) return null
  const providers = cfg?.providers || {}
  const cloud = !!f.provider
  const keyNeeded = cloud && !(cfg?.key_set && cfg?.provider === f.provider)

  async function save(e) {
    e.preventDefault(); setError(''); setSaving(true)
    try {
      const body = { provider: f.provider || null, model: f.provider ? f.model.trim() : '' }
      if (f.api_key) body.api_key = f.api_key
      const d = await api('/settings/llm', { method: 'PUT', body })
      setCfg(d); setF({ provider: d.provider || '', model: d.model || '', api_key: '' })
      toast(d.provider ? `Saved. AI work now uses ${NAMES[d.provider] || d.provider}.` : 'Saved. AI work runs on this computer (Ollama).')
    } catch (err) { setError(err.message) } finally { setSaving(false) }
  }

  return (
    <form onSubmit={save} className="space-y-4" aria-label="AI model">
      <h2 className="text-lg font-semibold">AI model</h2>
      <p className="text-sm text-slate">Leadora uses an AI model for research, scoring explanations, emails and reply labels.</p>
      <div className="card space-y-4">
        <fieldset className="space-y-2">
          <legend className="label mb-1">Where the AI runs</legend>
          <label className="flex min-h-11 cursor-pointer items-start gap-3 rounded-md border border-slate/15 p-3 has-[:checked]:border-teal has-[:checked]:bg-teal/5">
            <input type="radio" name="llm" className="mt-1" checked={!cloud} onChange={() => setF({ ...f, provider: '' })} />
            <span><b>On this computer (Ollama)</b><span className="block text-sm text-slate">Free and private: lead data never leaves your computer. Slower without a strong graphics card.</span></span>
          </label>
          <label className="flex min-h-11 cursor-pointer items-start gap-3 rounded-md border border-slate/15 p-3 has-[:checked]:border-teal has-[:checked]:bg-teal/5">
            <input type="radio" name="llm" className="mt-1" checked={cloud} onChange={() => setF({ ...f, provider: f.provider || Object.keys(providers)[0] || 'openai' })} />
            <span><b>A cloud provider, with your own API key</b><span className="block text-sm text-slate">Faster. Lead data (company facts, replies) is sent to that provider, and they may charge you.</span></span>
          </label>
        </fieldset>

        {cloud && (
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="label">Provider
              <select className="input mt-1" value={f.provider} onChange={(e) => setF({ ...f, provider: e.target.value, model: '', api_key: '' })}>
                {Object.keys(providers).map((p) => <option key={p} value={p}>{NAMES[p] || p}</option>)}
              </select></label>
            <label className="label">Model
              <input className="input mt-1" value={f.model} placeholder={providers[f.provider] || ''} onChange={(e) => setF({ ...f, model: e.target.value })} />
              <span className="hint">Leave empty to use {providers[f.provider] || 'the default'}.</span></label>
            <label className="label sm:col-span-2">API key{keyNeeded && <span className="text-red-700"> *</span>}
              <input className="input mt-1" type="password" autoComplete="new-password" spellCheck="false" name="llm-api-key"
                value={f.api_key} required={keyNeeded} onChange={(e) => setF({ ...f, api_key: e.target.value })}
                placeholder={cfg?.key_set && cfg?.provider === f.provider ? `Saved key ${cfg.key_hint}. Leave empty to keep it.` : 'Paste your API key'} />
              <span className="hint">Stored encrypted. It is never shown again, only its last 4 characters.</span></label>
          </div>
        )}

        {error && <p role="alert" className="rounded bg-red-50 p-2 text-sm text-red-700">{error}</p>}
        <div className="flex flex-wrap items-center gap-3">
          <button className="btn" disabled={saving}>{saving && <Spinner />}Save AI model</button>
          <span className="text-sm text-slate" aria-live="polite">
            Now using: <b>{cfg?.provider ? `${NAMES[cfg.provider] || cfg.provider} (${cfg.model || providers[cfg.provider] || 'default'})` : 'Ollama on this computer'}</b>
          </span>
        </div>
      </div>
    </form>
  )
}
