import { Select } from './Select'
import { useEffect, useState, type ReactNode } from 'react'
import {
  BookOpen,
  ChevronRight,
  FileText,
  Folder,
  GitBranch,
  Plus,
  RefreshCw,
  Upload,
} from 'lucide-react'
import { api } from './api'
import {
  Badge,
  Dialog,
  Empty,
  ErrorMessage,
  Heading,
  SearchBox,
  Spinner,
  Tabs,
  csv,
  useAction,
  type Row,
} from './ui'
import { Evidence, Graph, KnowledgeCard } from './visuals'
import { OntologyOverview } from './OntologyOverview'
import ContextLab from './ContextLab'

const blank = (domain: string) => ({
  domain_id: domain,
  title: '',
  concept_key: '',
  body: '',
  assets: '',
  synonyms: '',
  supersedes_id: '',
})
const filters = [
  { id: 'pages', label: 'Pages' },
  { id: 'snippets', label: 'Learned snippets' },
  { id: 'review', label: 'Review queue' },
  { id: 'overview', label: 'Overview' },
  { id: 'relationships', label: 'Relationships' },
  { id: 'context', label: 'Context lab' },
]
export function Knowledge({
  domains,
  health,
  profiles,
  refreshBasics,
}: {
  domains: Row[]
  health: Row
  profiles: Row[]
  refreshBasics: () => Promise<void>
}) {
  const [items, setItems] = useState<Row[]>([]),
    [graph, setGraph] = useState<Row>({ nodes: [], edges: [] }),
    [tab, setTab] = useState('pages'),
    [domain, setDomain] = useState('all'),
    [status, setStatus] = useState('all'),
    [search, setSearch] = useState(''),
    [selected, setSelected] = useState<string | null>(null),
    [draft, setDraft] = useState<Row | null>(null),
    [showDomain, setShowDomain] = useState(false),
    [showRelation, setShowRelation] = useState(false),
    [message, setMessage] = useState(''),
    [loading, setLoading] = useState(true)
  const a = useAction()
  async function refresh() {
    setLoading(true)
    try {
      const [i, g] = await Promise.all([
        api<Row[]>('/knowledge'),
        api<Row>('/graph'),
      ])
      setItems(i)
      setGraph(g)
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => {
    a.run(refresh)
  }, [])
  function switchTab(v: string) {
    setTab(v)
    setStatus('all')
    setSearch('')
    setSelected(null)
    setMessage('')
  }
  function showItem(id: string) {
    setSelected(id)
  }
  const scoped = items.filter((i) => domain === 'all' || i.domain_id === domain)
  const inTab = (i: Row) =>
    tab === 'review'
      ? i.status === 'draft'
      : tab === 'snippets'
        ? i.kind === 'snippet' && i.status !== 'draft'
        : i.kind === 'page' && i.status !== 'draft'
  const rows = scoped.filter(
    (i) =>
      inTab(i) &&
      (status === 'all' || i.status === status) &&
      (!search ||
        [i.title, i.concept_key, i.body].some((v) =>
          String(v || '')
            .toLowerCase()
            .includes(search.toLowerCase()),
        )),
  )
  const statuses = [
    ...new Set(scoped.filter(inTab).map((i) => i.status)),
  ].sort()
  function branch(parent: string | null, depth = 0): ReactNode {
    return domains
      .filter((d) => (d.parent_id || null) === parent)
      .map((d) => (
        <div key={d.id}>
          <button
            style={{ paddingLeft: 10 + depth * 15 }}
            className={'domain-button ' + (domain === d.id ? 'active' : '')}
            onClick={() => {
              setDomain(d.id)
              setStatus('all')
              setSelected(null)
            }}
          >
            <Folder size={15} />
            <span>{d.name}</span>
            <small>
              {items.filter((i) => i.domain_id === d.id && inTab(i)).length}
            </small>
          </button>
          {branch(d.id, depth + 1)}
        </div>
      ))
  }
  function newDraft(previous?: Row) {
    setDraft(
      previous
        ? {
            domain_id: previous.domain_id,
            title: previous.title,
            concept_key: previous.concept_key,
            body: previous.body,
            assets: previous.assets?.join(', ') || '',
            synonyms: previous.synonyms?.join(', ') || '',
            supersedes_id: previous.id,
          }
        : blank(
            domain === 'all'
              ? (domains.find((d) => !d.parent_id) || domains[0])?.id || ''
              : domain,
          ),
    )
    setSelected(null)
  }
  async function saved(item: Row) {
    await refresh()
    switchTab('review')
    setDomain(item.domain_id || 'all')
    setSelected(item.id)
    setDraft(null)
    setMessage('Draft saved.')
  }
  return (
    <div className="management">
      <Heading
        title="Knowledge"
        description="Manage business definitions and their supporting evidence."
      >
        <button
          className="iconbtn"
          aria-label="Refresh knowledge"
          title="Refresh knowledge"
          disabled={a.busy}
          onClick={() => a.run(refresh)}
        >
          <RefreshCw size={17} />
        </button>
        <button onClick={() => setShowDomain(true)}>
          <Plus size={15} /> Create domain
        </button>
        <button
          className="primary"
          disabled={!domains.length}
          onClick={() => newDraft()}
        >
          <Plus size={16} /> Create page
        </button>
      </Heading>
      <Tabs
        items={filters.map((t) =>
          t.id === 'review'
            ? {
                ...t,
                label:
                  t.label +
                  ' (' +
                  items.filter((i) => i.status === 'draft').length +
                  ')',
              }
            : t,
        )}
        value={tab}
        onChange={switchTab}
      />
      <ErrorMessage message={a.error} />
      {message && (
        <div className="notice" role="status">
          {message}
        </div>
      )}
      {tab === 'overview' ? (
        <OntologyOverview
          domains={domains}
          items={items}
          onOpen={(p, d) => {
            switchTab(
              p === 'Ontology'
                ? 'pages'
                : p === 'Snippets'
                  ? 'snippets'
                  : 'review',
            )
            setDomain(d || 'all')
          }}
        />
      ) : tab === 'context' ? (
        <ContextLab
          profiles={profiles}
          initialProfile={profiles[0]?.id || ''}
          isDemo={profiles.some((p) => p.id === 'commerce')}
          onOpen={showItem}
        />
      ) : tab === 'relationships' ? (
        <section className="panel">
          <div className="panel-title">
            <h3>Knowledge relationships</h3>
            <button onClick={() => setShowRelation(true)}>
              <Plus size={15} /> Relationship
            </button>
          </div>
          <Graph graph={graph} select={showItem} />
        </section>
      ) : (
        <div className="catalog-layout knowledge-layout">
          <label className="mobile-picker">
            Domain
            <Select
              aria-label="Select knowledge domain"
              value={domain}
              onChange={(e) => {
                setDomain(e.target.value)
                setStatus('all')
                setSelected(null)
              }}
            >
              <option value="all">All domains</option>
              {domains.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </Select>
          </label>
          <section className="panel catalog-tree">
            <div className="panel-title">
              <h3>Domains</h3>
              <small>{domains.length}</small>
            </div>
            <button
              className={'domain-button ' + (domain === 'all' ? 'active' : '')}
              onClick={() => {
                setDomain('all')
                setStatus('all')
                setSelected(null)
              }}
            >
              <BookOpen size={16} />
              <span>All domains</span>
            </button>
            {branch(null)}
          </section>
          <section className="panel list-panel">
            <div className="list-toolbar">
              <div>
                <h2>
                  {domain === 'all'
                    ? 'All domains'
                    : domains.find((d) => d.id === domain)?.name || domain}
                </h2>
                <small>
                  {loading ? '…' : rows.length}{' '}
                  {tab === 'review'
                    ? 'pending drafts'
                    : tab === 'pages'
                      ? 'pages'
                      : 'snippets'}
                </small>
              </div>
              <div className="row wrap">
                <SearchBox
                  value={search}
                  onChange={setSearch}
                  placeholder="Search knowledge"
                />
                {tab !== 'review' && (
                  <Select
                    aria-label="Knowledge status"
                    value={status}
                    onChange={(e) => setStatus(e.target.value)}
                  >
                    <option value="all">All statuses</option>
                    {statuses.map((s) => (
                      <option key={s}>{s}</option>
                    ))}
                  </Select>
                )}
              </div>
            </div>
            {loading && !items.length ? (
              <Spinner />
            ) : rows.length ? (
              <div className="knowledge-list">
                {rows.map((i) => (
                  <button key={i.id} onClick={() => showItem(i.id)}>
                    <div className="list-icon">
                      <BookOpen size={18} />
                    </div>
                    <div className="list-primary">
                      <strong>{i.title}</strong>
                      <small>
                        {domains.find((d) => d.id === i.domain_id)?.name ||
                          i.domain_id}{' '}
                        · Version {i.version}
                      </small>
                    </div>
                    <Badge status={i.status} />
                    <ChevronRight size={16} />
                  </button>
                ))}
              </div>
            ) : (
              <Empty
                title={
                  tab === 'review'
                    ? 'No pending drafts'
                    : 'No matching knowledge'
                }
                description={
                  tab === 'snippets'
                    ? 'Upload a document to extract reusable knowledge.'
                    : tab === 'review'
                      ? 'Proposed changes will appear here.'
                      : 'Try another domain or search.'
                }
              />
            )}
          </section>
        </div>
      )}
      {tab === 'overview' && (
        <div className="row wrap">
          <button
            disabled={a.busy || !health.providers?.embedding}
            onClick={() =>
              a.run(async () => {
                const r = await api('/reindex', {})
                setMessage(
                  r.available === false
                    ? 'Configure the embedding provider first.'
                    : r.busy
                      ? 'Indexing is already running.'
                      : r.indexed + ' embeddings indexed.',
                )
              })
            }
          >
            <RefreshCw size={15} /> Reindex embeddings
          </button>
        </div>
      )}
      {selected && (
        <KnowledgeDetail
          key={selected}
          id={selected}
          items={items}
          onClose={() => setSelected(null)}
          onVersion={newDraft}
          onSaved={async (v) => {
            await refresh()
            setMessage('Knowledge updated.')
            if (v.id !== selected) {
              switchTab('review')
              setDomain(v.domain_id)
              setSelected(v.id)
            }
          }}
        />
      )}
      {draft && (
        <DraftDialog
          draft={draft}
          domains={domains}
          onClose={() => setDraft(null)}
          onSaved={saved}
        />
      )}
      {showDomain && (
        <DomainDialog
          domains={domains}
          selected={domain}
          onClose={() => setShowDomain(false)}
          onSaved={async () => {
            await refreshBasics()
            await refresh()
            setShowDomain(false)
            setMessage('Domain created.')
          }}
        />
      )}
      {showRelation && (
        <RelationDialog
          items={items}
          onClose={() => setShowRelation(false)}
          onSaved={async () => {
            await refresh()
            setShowRelation(false)
            setMessage('Relationship certified.')
          }}
        />
      )}
    </div>
  )
}
function DraftDialog({
  draft,
  domains,
  onClose,
  onSaved,
}: {
  draft: Row
  domains: Row[]
  onClose: () => void
  onSaved: (v: Row) => Promise<void>
}) {
  const [d, setD] = useState(draft)
  const a = useAction()
  const edit = (k: string, v: string) => setD((x) => ({ ...x, [k]: v }))
  return (
    <Dialog
      title={d.supersedes_id ? 'Create new version' : 'Create knowledge page'}
      onClose={onClose}
      footer={
        <>
          <button disabled={a.busy} onClick={onClose}>
            Cancel
          </button>
          <button
            className="primary"
            type="submit"
            form="draft-form"
            disabled={
              a.busy ||
              !d.title.trim() ||
              !d.body.trim() ||
              !d.concept_key.trim() ||
              !d.domain_id
            }
          >
            {a.busy ? 'Saving…' : 'Save draft'}
          </button>
        </>
      }
    >
      <form
        id="draft-form"
        className="form-stack"
        onSubmit={(e) => {
          e.preventDefault()
          a.run(async () =>
            onSaved(
              await api('/knowledge', {
                ...d,
                assets: csv(d.assets),
                synonyms: csv(d.synonyms),
                supersedes_id: d.supersedes_id || null,
              }),
            ),
          )
        }}
      >
        <ErrorMessage message={a.error} />
        <label>
          Title
          <input
            required
            value={d.title}
            placeholder="e.g. Net revenue"
            onChange={(e) => edit('title', e.target.value)}
          />
        </label>
        <label>
          Domain
          <Select
            aria-label="Domain"
            value={d.domain_id}
            disabled={!!d.supersedes_id}
            onChange={(e) => edit('domain_id', e.target.value)}
          >
            {domains.map((v) => (
              <option key={v.id} value={v.id}>
                {v.name}
              </option>
            ))}
          </Select>
        </label>
        <label>
          Concept key
          <input
            required
            value={d.concept_key}
            disabled={!!d.supersedes_id}
            onChange={(e) => edit('concept_key', e.target.value)}
            placeholder="e.g. net_revenue"
          />
        </label>
        <label>
          Definition
          <textarea
            required
            rows={6}
            value={d.body}
            placeholder="Describe the business meaning, calculation and any exceptions."
            onChange={(e) => edit('body', e.target.value)}
          />
        </label>
        <label>
          Linked datasets (comma separated)
          <input
            value={d.assets}
            placeholder="e.g. orders, customers"
            onChange={(e) => edit('assets', e.target.value)}
          />
        </label>
        <label>
          Synonyms (optional)
          <input
            value={d.synonyms}
            placeholder="e.g. net sales, revenue after refunds"
            onChange={(e) => edit('synonyms', e.target.value)}
          />
        </label>
        <small>Drafts become active only after certification.</small>
      </form>
    </Dialog>
  )
}
function DomainDialog({
  domains,
  selected,
  onClose,
  onSaved,
}: {
  domains: Row[]
  selected: string
  onClose: () => void
  onSaved: () => Promise<void>
}) {
  const [name, setName] = useState(''),
    [id, setId] = useState(''),
    [parent, setParent] = useState(selected === 'all' ? '' : selected),
    [description, setDescription] = useState('')
  const a = useAction()
  return (
    <Dialog
      title="Create domain"
      onClose={onClose}
      footer={
        <>
          <button onClick={onClose}>Cancel</button>
          <button
            className="primary"
            form="domain-form"
            type="submit"
            disabled={a.busy || !id.trim() || !name.trim()}
          >
            Create domain
          </button>
        </>
      }
    >
      <form
        id="domain-form"
        className="form-stack"
        onSubmit={(e) => {
          e.preventDefault()
          a.run(async () => {
            await api('/domains', {
              id,
              name,
              parent_id: parent || null,
              description,
            })
            await onSaved()
          })
        }}
      >
        <ErrorMessage message={a.error} />
        <label>
          Name
          <input
            required
            value={name}
            onChange={(e) => {
              setName(e.target.value)
              setId(
                e.target.value
                  .toLowerCase()
                  .replace(/[^a-z0-9]+/g, '-')
                  .replace(/^-|-$/g, ''),
              )
            }}
          />
        </label>
        <label>
          Domain ID
          <input required value={id} onChange={(e) => setId(e.target.value)} />
        </label>
        <label>
          Parent domain
          <Select
            aria-label="Parent domain"
            value={parent}
            onChange={(e) => setParent(e.target.value)}
          >
            <option value="">Root domain</option>
            {domains.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </Select>
        </label>
        <label>
          Description (optional)
          <textarea
            rows={3}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </label>
        <small>Hierarchy organizes knowledge; it does not grant access.</small>
      </form>
    </Dialog>
  )
}
function RelationDialog({
  items,
  onClose,
  onSaved,
}: {
  items: Row[]
  onClose: () => void
  onSaved: () => Promise<void>
}) {
  const [source, setSource] = useState(''),
    [target, setTarget] = useState(''),
    [kind, setKind] = useState('related_to')
  const a = useAction()
  const certified = items.filter((i) => i.status === 'certified')
  return (
    <Dialog
      title="Certify relationship"
      onClose={onClose}
      footer={
        <>
          <button onClick={onClose}>Cancel</button>
          <button
            className="primary"
            disabled={a.busy || !source || !target || source === target}
            onClick={() =>
              a.run(async () => {
                await api('/graph', { source, target, kind, certify: true })
                await onSaved()
              })
            }
          >
            Certify relationship
          </button>
        </>
      }
    >
      <div className="form-stack">
        <ErrorMessage message={a.error} />
        <label>
          Source
          <Select
            searchable
            aria-label="Source"
            value={source}
            onChange={(e) => setSource(e.target.value)}
          >
            <option value="">Select source</option>
            {certified.map((i) => (
              <option key={i.id} value={i.id}>
                {i.title}
              </option>
            ))}
          </Select>
        </label>
        <label>
          Relationship
          <Select
            aria-label="Relationship"
            value={kind}
            onChange={(e) => setKind(e.target.value)}
          >
            {[
              'related_to',
              'defined_by',
              'computed_from',
              'joins_to',
              'supported_by',
            ].map((k) => (
              <option key={k}>{k}</option>
            ))}
          </Select>
        </label>
        <label>
          Target
          <Select
            searchable
            aria-label="Target"
            value={target}
            onChange={(e) => setTarget(e.target.value)}
          >
            <option value="">Select target</option>
            {certified
              .filter((i) => i.id !== source)
              .map((i) => (
                <option key={i.id} value={i.id}>
                  {i.title}
                </option>
              ))}
          </Select>
        </label>
      </div>
    </Dialog>
  )
}
function KnowledgeDetail({
  id,
  items,
  onClose,
  onVersion,
  onSaved,
}: {
  id: string
  items: Row[]
  onClose: () => void
  onVersion: (v: Row) => void
  onSaved: (v: Row) => Promise<void>
}) {
  const [item, setItem] = useState<Row | null>(null),
    [evidence, setEvidence] = useState(''),
    [action, setAction] = useState(''),
    [target, setTarget] = useState(''),
    [replace, setReplace] = useState(false),
    [edit, setEdit] = useState<Row>({})
  const a = useAction()
  useEffect(() => {
    a.run(async () => {
      const r = await api('/knowledge/' + id)
      setItem(r)
      setEdit({
        title: r.title,
        body: r.body,
        assets: r.assets?.join(', ') || '',
      })
    })
  }, [id])
  async function submit() {
    if (!item) return
    await a.run(async () => {
      let saved: Row
      if (action === 'promote') {
        const t = items.find((i) => i.id === target)
        saved = await api(
          '/knowledge/' + id + '/promote',
          t
            ? {
                concept_key: t.concept_key,
                supersedes_id: replace ? t.id : null,
              }
            : {},
        )
      } else
        saved = await api('/knowledge/' + id + '/review', {
          action,
          ...(item.status === 'draft'
            ? { title: edit.title, body: edit.body, assets: csv(edit.assets) }
            : {}),
        })
      setItem(saved)
      setAction('')
      await onSaved(saved)
    })
  }
  return (
    <Dialog
      title={evidence ? 'Source evidence' : item?.title || 'Knowledge details'}
      drawer
      onClose={onClose}
      footer={
        item && !evidence && !action ? (
          <>
            {item.status === 'draft' ? (
              <>
                <button onClick={() => setAction('reject')}>Reject</button>
                <button
                  className="primary"
                  onClick={() => setAction('certify')}
                >
                  Review & certify
                </button>
              </>
            ) : item.status === 'learned' ? (
              <button className="primary" onClick={() => setAction('promote')}>
                Promote to page
              </button>
            ) : item.status === 'certified' ? (
              <>
                <button onClick={() => setAction('deprecate')}>
                  Deprecate
                </button>
                {item.kind === 'page' && (
                  <button className="primary" onClick={() => onVersion(item)}>
                    New version
                  </button>
                )}
              </>
            ) : null}
          </>
        ) : action ? (
          <>
            <button onClick={() => setAction('')} disabled={a.busy}>
              Back
            </button>
            <button
              className={
                ['reject', 'deprecate'].includes(action) ? 'danger' : 'primary'
              }
              disabled={
                a.busy ||
                (action === 'certify' &&
                  (!edit.title?.trim() || !edit.body?.trim()))
              }
              onClick={submit}
            >
              {a.busy
                ? 'Saving…'
                : action === 'promote'
                  ? 'Create draft'
                  : action === 'certify'
                    ? 'Certify page'
                    : action === 'reject'
                      ? 'Reject draft'
                      : 'Deprecate'}
            </button>
          </>
        ) : undefined
      }
    >
      <ErrorMessage message={a.error} />
      {evidence ? (
        <>
          <button className="text-button" onClick={() => setEvidence('')}>
            ← Back to knowledge
          </button>
          <Evidence id={evidence} />
        </>
      ) : !item ? (
        <Spinner />
      ) : action === 'certify' ? (
        <div className="form-stack">
          <label>
            Review title
            <input
              value={edit.title}
              onChange={(e) =>
                setEdit((x) => ({ ...x, title: e.target.value }))
              }
            />
          </label>
          <label>
            Definition
            <textarea
              rows={8}
              value={edit.body}
              onChange={(e) => setEdit((x) => ({ ...x, body: e.target.value }))}
            />
          </label>
          <label>
            Linked datasets
            <input
              value={edit.assets}
              onChange={(e) =>
                setEdit((x) => ({ ...x, assets: e.target.value }))
              }
            />
          </label>
          <div className="notice">
            Certification makes this definition eligible for governed retrieval.
          </div>
        </div>
      ) : action === 'promote' ? (
        <div className="form-stack">
          <p>
            Turn this source-managed observation into a reviewable business
            definition.
          </p>
          <label>
            Map to a certified concept
            <Select
              searchable
              aria-label="Map to a certified concept"
              value={target}
              onChange={(e) => {
                setTarget(e.target.value)
                setReplace(false)
              }}
            >
              <option value="">Keep snippet concept</option>
              {items
                .filter(
                  (i) =>
                    i.kind === 'page' &&
                    i.status === 'certified' &&
                    i.domain_id === item.domain_id,
                )
                .map((i) => (
                  <option key={i.id} value={i.id}>
                    {i.title}
                  </option>
                ))}
            </Select>
          </label>
          {target && (
            <label className="inline-check">
              <input
                type="checkbox"
                checked={replace}
                onChange={(e) => setReplace(e.target.checked)}
              />{' '}
              Supersede this page after certification
            </label>
          )}
        </div>
      ) : action ? (
        <div className="notice">
          {action === 'reject'
            ? 'Reject this draft? It will not be published.'
            : 'Deprecate this certified definition? It will no longer be active.'}
        </div>
      ) : (
        <KnowledgeCard item={item} onEvidence={setEvidence} showTitle={false} />
      )}
    </Dialog>
  )
}
export function Documents({ domains }: { domains: Row[] }) {
  const [docs, setDocs] = useState<Row[]>([]),
    [loading, setLoading] = useState(true),
    [search, setSearch] = useState(''),
    [domain, setDomain] = useState('all'),
    [upload, setUpload] = useState(false),
    [selected, setSelected] = useState<Row | null>(null),
    [notice, setNotice] = useState('')
  const a = useAction()
  async function refresh() {
    try {
      setDocs(await api('/documents'))
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => {
    a.run(refresh)
    const t = setInterval(() => refresh().catch(() => {}), 3000)
    return () => clearInterval(t)
  }, [])
  const visible = docs.filter(
    (d) =>
      (domain === 'all' || d.domain_id === domain) &&
      d.filename.toLowerCase().includes(search.toLowerCase()),
  )
  return (
    <div className="management">
      <Heading
        title="Documents"
        description="Upload source materials and inspect extracted evidence."
      >
        <button
          className="iconbtn"
          title="Refresh documents"
          aria-label="Refresh documents"
          onClick={() => a.run(refresh)}
        >
          <RefreshCw size={16} />
        </button>
        <button
          className="primary"
          disabled={!domains.length}
          onClick={() => setUpload(true)}
        >
          <Upload size={16} /> Upload document
        </button>
      </Heading>
      <ErrorMessage message={a.error} />
      {notice && (
        <div className="notice" role="status">
          {notice}
        </div>
      )}
      <section className="panel list-panel">
        <div className="list-toolbar">
          <h3>
            Document library <small>{visible.length}</small>
          </h3>
          <div className="row wrap">
            <SearchBox
              value={search}
              onChange={setSearch}
              placeholder="Search documents"
            />
            <Select
              aria-label="Document domain"
              value={domain}
              onChange={(e) => setDomain(e.target.value)}
            >
              <option value="all">All domains</option>
              {domains.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </Select>
          </div>
        </div>
        {loading ? (
          <Spinner />
        ) : !visible.length ? (
          <Empty
            title={docs.length ? 'No matching documents' : 'No documents yet'}
            description={
              docs.length
                ? 'Try a different search or domain.'
                : 'Upload a PDF or image to extract text, tables and visual evidence.'
            }
          >
            {!docs.length && (
              <button
                onClick={() => setUpload(true)}
                disabled={!domains.length}
              >
                Upload document
              </button>
            )}
          </Empty>
        ) : (
          <div className="knowledge-list">
            {visible.map((d) => (
              <button key={d.id} onClick={() => setSelected(d)}>
                <div className="list-icon">
                  <FileText size={18} />
                </div>
                <div className="list-primary">
                  <strong>{d.filename}</strong>
                  <small>
                    {domains.find((x) => x.id === d.domain_id)?.name ||
                      d.domain_id}{' '}
                    · {d.pages || 0} pages{' '}
                    {d.status !== 'ready' ? ' · ' + d.stage : ''}
                  </small>
                  {!['ready', 'failed'].includes(d.status) && (
                    <progress max={100} value={d.progress} />
                  )}
                </div>
                <Badge
                  status={
                    d.processing?.quality === 'partial' ? 'partial' : d.status
                  }
                />
                <ChevronRight size={16} />
              </button>
            ))}
          </div>
        )}
      </section>
      {upload && (
        <UploadDialog
          domains={domains}
          defaultDomain={domain}
          onClose={() => setUpload(false)}
          onSaved={async (r) => {
            setUpload(false)
            setNotice(
              r.duplicate
                ? 'Document already registered.'
                : 'Document queued for extraction.',
            )
            await refresh()
          }}
        />
      )}
      {selected && (
        <DocumentDetail
          key={selected.id}
          doc={docs.find((d) => d.id === selected.id) || selected}
          refresh={refresh}
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  )
}
function UploadDialog({
  domains,
  defaultDomain,
  onClose,
  onSaved,
}: {
  domains: Row[]
  defaultDomain: string
  onClose: () => void
  onSaved: (r: Row) => Promise<void>
}) {
  const [file, setFile] = useState<File | null>(null),
    [domain, setDomain] = useState(
      defaultDomain === 'all' ? domains[0]?.id || '' : defaultDomain,
    )
  const a = useAction()
  return (
    <Dialog
      title="Upload document"
      onClose={onClose}
      footer={
        <>
          <button disabled={a.busy} onClick={onClose}>
            Cancel
          </button>
          <button
            className="primary"
            disabled={a.busy || !file || !domain}
            onClick={() =>
              a.run(async () => {
                const f = new FormData()
                f.append('file', file!)
                f.append('domain_id', domain)
                await onSaved(await api('/documents', f))
              })
            }
          >
            {a.busy ? 'Uploading…' : 'Upload'}
          </button>
        </>
      }
    >
      <div className="form-stack">
        <ErrorMessage message={a.error} />
        <label>
          Domain
          <Select
            aria-label="Domain"
            value={domain}
            onChange={(e) => setDomain(e.target.value)}
          >
            {domains.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </Select>
        </label>
        <label className="file-drop">
          <Upload size={25} />
          <strong>{file?.name || 'Choose a PDF or image'}</strong>
          <small>PDF, PNG, JPG, JPEG</small>
          {file && (
            <small>
              {file.size < 1024 * 1024
                ? Math.max(1, Math.round(file.size / 1024)) + ' KB'
                : (file.size / (1024 * 1024)).toFixed(1) + ' MB'}{' '}
              · Choose another file to replace it
            </small>
          )}
          <input
            type="file"
            accept=".pdf,.png,.jpg,.jpeg"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
          />
        </label>
      </div>
    </Dialog>
  )
}
function DocumentDetail({
  doc,
  refresh,
  onClose,
}: {
  doc: Row
  refresh: () => Promise<void>
  onClose: () => void
}) {
  const [elements, setElements] = useState<Row[]>([]),
    [evidence, setEvidence] = useState('')
  const a = useAction()
  useEffect(() => {
    a.run(async () =>
      setElements(await api('/documents/' + doc.id + '/evidence')),
    )
  }, [doc.id, doc.status])
  return (
    <Dialog title={doc.filename} drawer onClose={onClose}>
      <ErrorMessage message={a.error} />
      {evidence ? (
        <>
          <button className="text-button" onClick={() => setEvidence('')}>
            ← Extracted elements
          </button>
          <Evidence id={evidence} />
        </>
      ) : (
        <>
          <div className="row wrap">
            <Badge
              status={
                doc.processing?.quality === 'partial' ? 'partial' : doc.status
              }
            />
            <small>
              {doc.pages || 0} pages · {doc.stage}
            </small>
          </div>
          {!['ready', 'failed'].includes(doc.status) && (
            <progress max={100} value={doc.progress} />
          )}
          <ErrorMessage message={doc.error || ''} />
          {doc.processing && (
            <p className="notice">
              {doc.processing.quality === 'partial'
                ? 'Partial extraction. '
                : ''}
              {doc.processing.elements} elements ·{' '}
              {doc.processing.pages_with_evidence ?? '?'} pages with evidence.
              {doc.processing.vision_enabled &&
                ' Vision: ' +
                  doc.processing.vision_enriched +
                  '/' +
                  doc.processing.visual_elements +
                  ' enriched.'}
              {doc.processing.held_previous_version &&
                ' Previous complete version remains active.'}
              {Object.entries(doc.processing.skipped || {})
                .map(
                  ([reason, n]) => ' ' + reason.replaceAll('_', ' ') + ': ' + n,
                )
                .join('')}
            </p>
          )}
          {doc.status === 'ready' && !doc.processing && (
            <small>
              Extraction quality was not recorded for this earlier upload.
            </small>
          )}
          {doc.status === 'failed' && (
            <button
              onClick={() =>
                a.run(async () => {
                  await api('/documents/' + doc.id + '/retry', {})
                  await refresh()
                })
              }
              disabled={a.busy}
            >
              Retry extraction
            </button>
          )}
          <h3>Extracted elements</h3>
          {a.busy ? (
            <Spinner />
          ) : elements.length ? (
            <div className="knowledge-list">
              {elements.map((e) => (
                <button key={e.id} onClick={() => setEvidence(e.id)}>
                  <FileText size={16} />
                  <div className="list-primary">
                    <strong>
                      Page {e.page_num} · {e.element_type}
                    </strong>
                    <small>
                      {(
                        e.raw_text ||
                        e.table_markdown ||
                        'Visual element'
                      ).slice(0, 90)}
                    </small>
                  </div>
                  <ChevronRight size={15} />
                </button>
              ))}
            </div>
          ) : (
            <Empty
              title="No extracted elements yet"
              description="Evidence becomes available after processing."
            />
          )}
        </>
      )}
    </Dialog>
  )
}
