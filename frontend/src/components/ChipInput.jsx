// Tag input: type a value and press Enter or comma, or click a suggestion. Backspace removes the last tag.
import { useId, useState } from 'react'

export default function ChipInput({ value = [], onChange, suggestions = [], placeholder, label }) {
  const [draft, setDraft] = useState('')
  const listId = useId()
  const add = (v) => {
    const parts = v.split(',').map((x) => x.trim()).filter(Boolean)
    const next = [...value]
    for (const p of parts) if (!next.some((x) => x.toLowerCase() === p.toLowerCase())) next.push(p)
    onChange(next); setDraft('')
  }
  const remove = (v) => onChange(value.filter((x) => x !== v))
  const left = suggestions.filter((s) => !value.some((x) => x.toLowerCase() === s.toLowerCase()))
  return (
    <div>
      <div className="input mt-1 flex min-h-10 flex-wrap items-center gap-1.5 py-1.5 focus-within:border-teal focus-within:ring-2 focus-within:ring-teal/20">
        {value.map((v) => (
          <span key={v} className="inline-flex items-center gap-1 rounded-full bg-teal/10 px-2 py-0.5 text-xs font-medium">
            {v}<button type="button" className="text-slate hover:text-red-700" onClick={() => remove(v)} aria-label={`Remove ${v}`}>✕</button>
          </span>
        ))}
        <input className="min-w-28 flex-1 bg-transparent text-sm outline-none" value={draft} list={listId} aria-label={label}
          placeholder={value.length ? '' : placeholder}
          onChange={(e) => (e.target.value.endsWith(',') ? add(e.target.value) : setDraft(e.target.value))}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && draft.trim()) { e.preventDefault(); add(draft) }
            if (e.key === 'Backspace' && !draft && value.length) remove(value[value.length - 1])
          }}
          onBlur={() => draft.trim() && add(draft)} />
        <datalist id={listId}>{left.map((s) => <option key={s} value={s} />)}</datalist>
      </div>
      {left.length > 0 && (
        <div className="mt-1.5 flex flex-wrap gap-1" aria-label="Suggestions">
          {left.slice(0, 8).map((s) => (
            <button key={s} type="button" className="rounded-full border border-dashed border-slate/40 px-2 py-0.5 text-xs text-slate hover:border-teal hover:text-teal"
              onClick={() => add(s)}>+ {s}</button>
          ))}
        </div>
      )}
    </div>
  )
}
