// Per-lead fit score chart for the dashboard (supervisor feedback, 18 Dec): one bar per lead, best first,
// coloured by tier, with the Warm (50) and Hot (75) thresholds drawn as lines. Click a bar to open the lead.
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

const FILL = { Hot: 'bg-lime', Warm: 'bg-amber-300', Cold: 'bg-slate/35', Disqualified: 'bg-red-300' }
const SHOW = 12

export default function FitScoreChart({ leads }) {
  const nav = useNavigate()
  const [all, setAll] = useState(false)
  const rows = all ? leads : leads.slice(0, SHOW)
  return (
    <div>
      <div className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate" aria-hidden="true">
        {Object.entries(FILL).map(([t, c]) => <span key={t} className="flex items-center gap-1"><span className={`h-2.5 w-2.5 rounded-sm ${c}`} />{t}</span>)}
        <span className="flex items-center gap-1"><span className="h-3 border-l-2 border-dashed border-amber-500" />Warm 50</span>
        <span className="flex items-center gap-1"><span className="h-3 border-l-2 border-dashed border-teal" />Hot 75</span>
      </div>
      <ul className="space-y-1.5" aria-label="Fit score per lead, best first">
        {rows.map((l) => (
          <li key={l.id}>
            <button className="group grid w-full grid-cols-[minmax(0,8rem)_1fr_2.25rem] items-center gap-2 text-left text-sm sm:grid-cols-[minmax(0,14rem)_1fr_2.5rem]"
              onClick={() => nav(`/leads?lead=${l.id}`)} title={`${l.name}: ${l.fit_score.toFixed(0)} (${l.tier}). Click to open.`}
              aria-label={`${l.name}, fit score ${l.fit_score.toFixed(0)}, ${l.tier}. Open lead.`}>
              <span className="truncate group-hover:underline">{l.name}</span>
              <span className="relative h-5 rounded bg-mist">
                <span className={`absolute inset-y-0 left-0 rounded ${FILL[l.tier] || 'bg-slate/35'}`} style={{ width: `${Math.max(1, l.fit_score)}%` }} />
                <span className="absolute inset-y-[-3px] left-1/2 border-l-2 border-dashed border-amber-500" />
                <span className="absolute inset-y-[-3px] left-3/4 border-l-2 border-dashed border-teal" />
              </span>
              <b className="text-right">{l.fit_score.toFixed(0)}</b>
            </button>
          </li>
        ))}
      </ul>
      <div className="mt-1 grid grid-cols-[minmax(0,8rem)_1fr_2.25rem] gap-2 text-[10px] text-slate sm:grid-cols-[minmax(0,14rem)_1fr_2.5rem]" aria-hidden="true">
        <span /><span className="flex justify-between"><span>0</span><span>25</span><span>50</span><span>75</span><span>100</span></span><span />
      </div>
      {leads.length > SHOW && (
        <button className="mt-2 text-sm underline" onClick={() => setAll(!all)}>{all ? 'Show top 12' : `Show all ${leads.length} leads`}</button>)}
    </div>
  )
}
