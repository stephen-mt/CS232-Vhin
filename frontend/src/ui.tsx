import { useEffect, useRef, useState, type ReactNode } from 'react'
import { X, Search, LoaderCircle, Inbox, AlertCircle } from 'lucide-react'
export type Row = Record<string, any>
export const modes = [
  'keyword_strict',
  'hybrid_text',
  'multimodal_hybrid',
  'hybrid_authority',
  'multimodal_ontorank',
]
export const allTools = [
  'ontology_search',
  'ontology_get_asset_info',
  'ontology_list_domains',
  'execute_metric',
  'execute_sql',
  'inspect_result',
  'ontology_create_page',
]
export const pretty = (s: string) => s.replaceAll('_', ' ')
export function Badge({ status }: { status: string }) {
  return <span className={'badge ' + status}>{pretty(status)}</span>
}
export function Heading({
  title,
  description,
  children,
}: {
  title: string
  description?: string
  children?: ReactNode
}) {
  return (
    <div className="section-title">
      <div>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {children && <div className="row wrap heading-actions">{children}</div>}
    </div>
  )
}
export function Empty({
  title,
  description,
  children,
}: {
  title: string
  description?: string
  children?: ReactNode
}) {
  return (
    <div className="empty">
      <Inbox size={26} />
      <strong>{title}</strong>
      {description && <p>{description}</p>}
      {children}
    </div>
  )
}
export function ErrorMessage({ message }: { message: string }) {
  return message ? (
    <div className="error" role="alert">
      <AlertCircle size={16} />
      <span>{message}</span>
    </div>
  ) : null
}
export function SearchBox({
  value,
  onChange,
  placeholder = 'Search',
}: {
  value: string
  onChange: (v: string) => void
  placeholder?: string
}) {
  return (
    <div className="search-box">
      <Search size={16} />
      <input
        type="search"
        aria-label={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
      />
      {value && (
        <button
          type="button"
          className="iconbtn"
          aria-label="Clear search"
          onClick={() => onChange('')}
        >
          <X size={14} />
        </button>
      )}
    </div>
  )
}
export function Tabs({
  items,
  value,
  onChange,
  disabled = false,
}: {
  items: { id: string; label: string }[]
  value: string
  onChange: (s: string) => void
  disabled?: boolean
}) {
  return (
    <div className="tabs" aria-label="Views">
      {items.map((i) => (
        <button
          type="button"
          disabled={disabled}
          key={i.id}
          aria-current={value === i.id ? 'page' : undefined}
          onClick={() => onChange(i.id)}
          className={value === i.id ? 'active' : ''}
        >
          {i.label}
        </button>
      ))}
    </div>
  )
}
export function Spinner({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="loading" role="status">
      <LoaderCircle size={16} className="spin" />
      {label}
    </div>
  )
}
export function Dialog({
  title,
  children,
  onClose,
  drawer = false,
  footer,
  wide = false,
}: {
  title: string
  children: ReactNode
  onClose: () => void
  drawer?: boolean
  footer?: ReactNode
  wide?: boolean
}) {
  const ref = useRef<HTMLDivElement>(null),
    close = useRef(onClose)
  close.current = onClose
  useEffect(() => {
    const last = document.activeElement as HTMLElement | null
    const el = ref.current
    el?.focus()
    function key(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.stopPropagation()
        close.current()
      }
      if (e.key === 'Tab' && el) {
        const focusable = Array.from(
          el.querySelectorAll<HTMLElement>(
            'button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), a[href], summary',
          ),
        ).filter((x) => x.getClientRects().length > 0)
        const first = focusable[0],
          last = focusable.at(-1)
        if (
          e.shiftKey &&
          (document.activeElement === first || document.activeElement === el)
        ) {
          e.preventDefault()
          last?.focus()
        } else if (
          !e.shiftKey &&
          (document.activeElement === last || document.activeElement === el)
        ) {
          e.preventDefault()
          first?.focus()
        }
      }
    }
    el?.addEventListener('keydown', key)
    return () => {
      el?.removeEventListener('keydown', key)
      last?.focus()
    }
  }, [])
  return (
    <div
      className={'overlay ' + (drawer ? 'drawer-overlay' : '')}
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <section
        ref={ref}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={'dialog ' + (drawer ? 'drawer' : '') + (wide ? ' wide' : '')}
      >
        <header>
          <h2>{title}</h2>
          <button
            aria-label="Close dialog"
            className="iconbtn"
            onClick={onClose}
          >
            <X size={20} />
          </button>
        </header>
        <div className="dialog-body">{children}</div>
        {footer && <footer>{footer}</footer>}
      </section>
    </div>
  )
}
export function useAction() {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState('')
  async function run(fn: () => Promise<unknown>) {
    setBusy(true)
    setError('')
    try {
      await fn()
      return true
    } catch (e: any) {
      setError(e.message || String(e))
      return false
    } finally {
      setBusy(false)
    }
  }
  return { busy, error, run, setError }
}
export function csv(s: string) {
  return s
    .split(',')
    .map((x) => x.trim())
    .filter(Boolean)
}

// A manual-query workspace uses an ordinary API session, but should not
// appear as an empty conversation in the local chat history.
export function querySessionKey(profileId: string) {
  return 'vhin-query-session:' + profileId
}
export function getQuerySession(profileId: string) {
  try {
    return localStorage.getItem(querySessionKey(profileId)) || ''
  } catch {
    return ''
  }
}
export function storeQuerySession(profileId: string, id: string) {
  try {
    if (id) localStorage.setItem(querySessionKey(profileId), id)
    else localStorage.removeItem(querySessionKey(profileId))
  } catch {}
}
