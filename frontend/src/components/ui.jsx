// Shared UI building blocks so every screen looks and behaves the same (HCI: consistency and standards).
import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'

/* ---------- Page header: title, one-line purpose, actions ---------- */
export function PageHeader({ title, subtitle, actions }) {
  useEffect(() => { document.title = `${title} · Leadora` }, [title])
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-3 border-b border-slate/10 pb-4">
      <div>
        <h1 className="text-2xl font-bold">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  )
}

/* ---------- Empty state: say what is missing and what to do next ---------- */
export function EmptyState({ title, text, action }) {
  return (
    <div className="flex flex-col items-center rounded-lg border border-dashed border-slate/30 px-6 py-10 text-center">
      <div className="font-semibold">{title}</div>
      {text && <p className="mt-1 max-w-md text-sm text-slate">{text}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

/* ---------- Badges (same colours everywhere) ---------- */
const BADGE = {
  Hot: 'bg-lime text-teal', Warm: 'bg-amber-200 text-amber-900', Cold: 'bg-slate/15 text-slate',
  Disqualified: 'bg-red-100 text-red-800',
  New: 'bg-slate/10 text-slate', Researching: 'bg-sky-100 text-sky-900', Researched: 'bg-teal/10 text-teal',
  Contacted: 'bg-teal text-white', Replied: 'bg-lime text-teal',
  NeedsFix: 'bg-amber-200 text-amber-900', ReadyForReview: 'bg-lime text-teal', Approved: 'bg-teal text-white',
  Rejected: 'bg-red-100 text-red-800', Failed: 'bg-red-100 text-red-800', Generating: 'bg-slate/15 text-slate',
  Sent: 'bg-teal/10 text-teal', Queued: 'bg-slate/15 text-slate', Running: 'bg-sky-100 text-sky-900', Done: 'bg-teal/10 text-teal',
  Active: 'bg-teal/10 text-teal', Archived: 'bg-slate/15 text-slate',
  Interested: 'bg-lime text-teal', Closed: 'bg-slate/15 text-slate', Bounced: 'bg-red-100 text-red-800',
  Discovered: 'bg-violet-100 text-violet-900',
}
const LABEL = { NeedsFix: 'Needs fix', ReadyForReview: 'Ready for review' }
export function Badge({ value, className = '' }) {
  if (!value) return null
  return <span className={`inline-block whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-semibold ${BADGE[value] || 'bg-slate/15 text-slate'} ${className}`}>{LABEL[value] || value}</span>
}

export function Spinner({ className = '' }) {
  return <span aria-hidden="true" className={`inline-block h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent align-[-2px] ${className}`} />
}

/* ---------- Progress bar ---------- */
export function Bar({ value, className = 'bg-teal' }) {
  return (
    <div className="h-1.5 w-full rounded-full bg-slate/15" role="presentation">
      <div className={`h-1.5 rounded-full ${className}`} style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
    </div>
  )
}

/* ---------- Toasts (feedback for every action, announced to screen readers) ---------- */
const ToastCtx = createContext(() => {})
export const useToast = () => useContext(ToastCtx)

export function ToastProvider({ children }) {
  const [items, setItems] = useState([])
  const push = useCallback((text, kind = 'success') => {
    const id = Math.random().toString(36).slice(2)
    setItems((l) => [...l, { id, text, kind }])
    setTimeout(() => setItems((l) => l.filter((t) => t.id !== id)), kind === 'error' ? 7000 : 4000)
  }, [])
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed right-4 top-4 z-50 flex w-80 flex-col gap-2">
        {items.map((t) => (
          <div key={t.id} role={t.kind === 'error' ? 'alert' : 'status'}
            className={`pointer-events-auto rounded-md border px-4 py-3 text-sm shadow-lg ${t.kind === 'error' ? 'border-red-200 bg-red-50 text-red-800' : 'border-teal/20 bg-white text-teal'}`}>
            <span className="mr-1 font-semibold">{t.kind === 'error' ? 'Error:' : '✓'}</span>{t.text}
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}

/* ---------- Dialogs: in-app confirm and prompt, keyboard friendly ---------- */
const DialogCtx = createContext(null)
export const useDialog = () => useContext(DialogCtx)

export function DialogProvider({ children }) {
  const [d, setD] = useState(null)
  const [value, setValue] = useState('')
  const okRef = useRef(null)
  const inputRef = useRef(null)

  const open = (opts) => new Promise((resolve) => { setValue(''); setD({ ...opts, resolve }) })
  const api = { confirm: (o) => open({ ...o, kind: 'confirm' }), prompt: (o) => open({ ...o, kind: 'prompt' }) }
  const close = (result) => { d?.resolve(result); setD(null) }

  useEffect(() => {
    if (!d) return
    ;(d.kind === 'prompt' ? inputRef : okRef).current?.focus()
    const onKey = (e) => { if (e.key === 'Escape') close(d.kind === 'prompt' ? null : false) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  return (
    <DialogCtx.Provider value={api}>
      {children}
      {d && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-teal/40 p-4" onMouseDown={() => close(d.kind === 'prompt' ? null : false)}>
          <form role="dialog" aria-modal="true" aria-labelledby="dlg-title" className="card w-full max-w-md space-y-4"
            onMouseDown={(e) => e.stopPropagation()}
            onSubmit={(e) => { e.preventDefault(); close(d.kind === 'prompt' ? value : true) }}>
            <h2 id="dlg-title" className="text-lg font-semibold">{d.title}</h2>
            {d.message && <p className="text-sm text-slate">{d.message}</p>}
            {d.kind === 'prompt' && (
              <label className="label">{d.label}
                <textarea ref={inputRef} className="input mt-1 h-24" placeholder={d.placeholder} value={value} onChange={(e) => setValue(e.target.value)} />
              </label>
            )}
            <div className="flex justify-end gap-2">
              <button type="button" className="btn-ghost" onClick={() => close(d.kind === 'prompt' ? null : false)}>{d.cancelText || 'Cancel'}</button>
              <button ref={okRef} className={d.danger ? 'btn-danger' : 'btn'}>{d.okText || 'OK'}</button>
            </div>
          </form>
        </div>
      )}
    </DialogCtx.Provider>
  )
}

/* ---------- Side drawer (details without losing your place) ---------- */
export function Drawer({ title, onClose, children }) {
  const ref = useRef(null)
  useEffect(() => {
    ref.current?.focus()
    const onKey = (e) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-teal/30" onMouseDown={onClose}>
      <aside ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title}
        className="h-full w-full max-w-lg overflow-y-auto bg-white p-6 shadow-xl outline-none" onMouseDown={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-start justify-between gap-3">
          <h2 className="text-lg font-semibold">{title}</h2>
          <button className="btn-ghost px-2 py-1" onClick={onClose} aria-label="Close panel">✕</button>
        </div>
        {children}
      </aside>
    </div>
  )
}
