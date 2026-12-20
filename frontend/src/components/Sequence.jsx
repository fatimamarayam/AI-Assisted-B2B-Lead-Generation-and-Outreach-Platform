// Campaign sequence (follow-ups) and sending window, Lemlist-style vertical timeline.
import { useState } from 'react'
import { api } from '../api'
import { Spinner, useToast } from './ui'

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const ZONES = ['Asia/Dubai', 'Asia/Riyadh', 'Asia/Qatar', 'Asia/Karachi', 'Europe/London', 'America/New_York', 'UTC']
const hour = (h) => `${String(h % 24).padStart(2, '0')}:00`

export default function SequenceSettings({ c, onChanged }) {
  const toast = useToast()
  const [steps, setSteps] = useState(c.followup_days ?? [3, 7])
  const [days, setDays] = useState(c.send_days ?? [0, 1, 2, 3, 4])
  const [start, setStart] = useState(c.send_start_hour ?? 9)
  const [end, setEnd] = useState(c.send_end_hour ?? 17)
  const [tz, setTz] = useState(c.timezone || 'Asia/Dubai')
  const [saving, setSaving] = useState(false)
  const dirty = JSON.stringify([steps, days, start, end, tz]) !== JSON.stringify([c.followup_days ?? [3, 7], c.send_days ?? [0, 1, 2, 3, 4], c.send_start_hour ?? 9, c.send_end_hour ?? 17, c.timezone || 'Asia/Dubai'])

  async function save() {
    if (!days.length) return toast('Pick at least one sending day.', 'error')
    if (end <= start) return toast('The end hour must be after the start hour.', 'error')
    setSaving(true)
    try {
      await api(`/campaigns/${c.id}`, { method: 'PATCH', body: { followup_days: steps, send_days: days, send_start_hour: start, send_end_hour: end, timezone: tz } })
      toast('Sequence and sending window saved.'); onChanged()
    } catch (e) { toast(e.message, 'error') } finally { setSaving(false) }
  }
  const total = steps.reduce((a, b) => a + b, 0)

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <section className="rounded-md border border-slate/10 p-4" aria-label="Sequence">
        <div className="flex items-baseline justify-between"><h3 className="font-semibold">Sequence</h3>
          <span className="text-xs text-slate">{steps.length + 1} emails over {total} days</span></div>
        <ol className="relative mt-3 space-y-3 border-l-2 border-teal/20 pl-5">
          <li className="relative"><span className="absolute -left-[29px] flex h-6 w-6 items-center justify-center rounded-full bg-teal text-xs font-bold text-white">1</span>
            <div className="font-medium">Initial email</div><div className="text-xs text-slate">Written from research, sent after you approve it</div></li>
          {steps.map((d, i) => (
            <li key={i} className="relative">
              <span className="absolute -left-[29px] flex h-6 w-6 items-center justify-center rounded-full bg-lime text-xs font-bold text-teal">{i + 2}</span>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm">Wait</span>
                <input type="number" min="1" max="30" className="input w-16 py-1" value={d} aria-label={`Days before follow-up ${i + 1}`}
                  onChange={(e) => setSteps(steps.map((x, k) => (k === i ? Math.max(1, Math.min(30, Number(e.target.value) || 1)) : x)))} />
                <span className="text-sm">days, then <b>Follow-up {i + 1}</b>{i === steps.length - 1 && steps.length > 1 ? ' (polite last note)' : ''}</span>
                <button type="button" className="ml-auto text-xs text-red-700 underline" onClick={() => setSteps(steps.filter((_, k) => k !== i))} aria-label={`Remove follow-up ${i + 1}`}>Remove</button>
              </div>
            </li>))}
        </ol>
        {steps.length < 5 && <button type="button" className="btn-ghost mt-3 px-2 py-1 text-xs" onClick={() => setSteps([...steps, steps.length ? Math.min(30, steps.at(-1) + 3) : 3])}>+ Add follow-up</button>}
        <p className="hint mt-2">Follow-ups are written as "Re:" drafts in Review when due. Nothing is sent without your approval. The sequence stops when the lead replies.</p>
      </section>

      <section className="rounded-md border border-slate/10 p-4" aria-label="Sending window">
        <div className="flex flex-wrap items-baseline justify-between gap-2"><h3 className="font-semibold">Sending window</h3>
          <button type="button" className="text-xs underline" onClick={() => { setDays([0, 1, 2, 3, 4]); setStart(9); setEnd(17); setTz('Asia/Dubai') }}>UAE business hours (Mon to Fri, 9 to 17)</button></div>
        <div className="mt-3 flex flex-wrap gap-1" role="group" aria-label="Sending days">
          {DAYS.map((d, i) => (
            <button key={d} type="button" aria-pressed={days.includes(i)} onClick={() => setDays(days.includes(i) ? days.filter((x) => x !== i) : [...days, i].sort())}
              className={`w-11 rounded-md border px-1 py-1.5 text-xs font-medium ${days.includes(i) ? 'border-teal bg-teal text-white' : 'border-slate/30 text-slate hover:border-teal'}`}>{d}</button>))}
        </div>
        <div className="mt-3 grid grid-cols-2 gap-3">
          <label className="label">From<select className="input mt-1" value={start} onChange={(e) => setStart(Number(e.target.value))}>
            {Array.from({ length: 24 }, (_, h) => <option key={h} value={h}>{hour(h)}</option>)}</select></label>
          <label className="label">To<select className="input mt-1" value={end} onChange={(e) => setEnd(Number(e.target.value))}>
            {Array.from({ length: 24 }, (_, h) => h + 1).map((h) => <option key={h} value={h}>{hour(h)}</option>)}</select></label>
          <label className="label col-span-2">Time zone<select className="input mt-1" value={tz} onChange={(e) => setTz(e.target.value)}>
            {[...new Set([tz, ...ZONES])].map((z) => <option key={z}>{z}</option>)}</select></label>
        </div>
        <p className="hint mt-2">Emails leave only {days.map((i) => DAYS[i]).join(', ') || 'on no day'}, {hour(start)} to {hour(end)} in {tz}. Outside the window they wait in the queue.</p>
      </section>

      {dirty && <div className="flex items-center gap-2 lg:col-span-2"><button type="button" className="btn" disabled={saving} onClick={save}>{saving && <Spinner />}Save sequence</button>
        <span className="text-xs text-amber-700">Unsaved changes</span></div>}
    </div>
  )
}
