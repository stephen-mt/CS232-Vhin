import { useEffect, useState } from 'react'
import {
  Activity,
  BookOpen,
  Database,
  FileText,
  GitBranch,
  RefreshCw,
  Search,
  Layers,
} from 'lucide-react'
import { api } from './api'
type Row = Record<string, any>

function Stat({
  label,
  value,
  hint,
}: {
  label: string
  value: number | string
  hint?: string
}) {
  return (
    <div className="manager-stat">
      <small>{label}</small>
      <strong>{value}</strong>
      {hint && <small>{hint}</small>}
    </div>
  )
}
function Status({ status }: { status: string }) {
  return <span className={'badge ' + status}>{status}</span>
}

export function OntologyOverview({
  domains,
  items,
  onOpen,
}: {
  domains: Row[]
  items: Row[]
  onOpen: (page: 'Ontology' | 'Snippets' | 'Review', domain?: string) => void
}) {
  const [health, setHealth] = useState<Row | null>(null),
    [loading, setLoading] = useState(true),
    [error, setError] = useState('')
  async function refresh() {
    setLoading(true)
    try {
      setHealth(await api('/ontology-overview'))
      setError('')
    } catch (e: any) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => {
    refresh()
  }, [])
  const pages = items.filter(
      (i) => i.kind === 'page' && i.status === 'certified',
    ).length,
    learned = items.filter((i) => i.status === 'learned').length,
    drafts = items.filter((i) => i.status === 'draft').length
  function branch(parent: string | null, depth = 0): React.ReactNode {
    return domains
      .filter((d) => (d.parent_id || null) === parent)
      .map((d) => {
        const scoped = items.filter((i) => i.domain_id === d.id)
        return (
          <div key={d.id}>
            <div
              className="domain-row"
              style={{ paddingLeft: 12 + 18 * depth }}
            >
              <GitBranch size={16} />
              <div className="domain-title">
                <strong>{d.name}</strong>
                <small>{d.description || d.id}</small>
              </div>
              <div className="row wrap">
                <button onClick={() => onOpen('Ontology', d.id)}>
                  {scoped.filter((i) => i.kind === 'page').length} pages
                </button>
                <button onClick={() => onOpen('Snippets', d.id)}>
                  {scoped.filter((i) => i.kind === 'snippet').length} snippets
                </button>
                <button onClick={() => onOpen('Review', d.id)}>
                  {scoped.filter((i) => i.status === 'draft').length} drafts
                </button>
              </div>
            </div>
            {branch(d.id, depth + 1)}
          </div>
        )
      })
  }
  return (
    <div className="management manager">
      <div className="section-title">
        <div>
          <h2>Ontology health</h2>
          <p>Monitor shared business context and its usage.</p>
        </div>
        <button disabled={loading} onClick={refresh}>
          <RefreshCw size={15} /> Refresh
        </button>
      </div>
      {error && <div className="error">{error}</div>}
      <div className="manager-stats">
        <Stat label="Domains" value={domains.length} />
        <Stat
          label="Certified pages"
          value={loading && !items.length ? '—' : pages}
        />
        <Stat
          label="Active learned snippets"
          value={loading && !items.length ? '—' : learned}
        />
        <Stat
          label="Pending drafts"
          value={loading && !items.length ? '—' : drafts}
        />
      </div>
      {health && health.conflicts?.length > 0 && (
        <section className="panel">
          <div className="panel-title">
            <h3>Conflicting certified definitions</h3>
            <span className="badge draft">
              {health.conflicts.length}{' '}
              {health.conflicts.length === 1 ? 'concept' : 'concepts'}
            </span>
          </div>
          {health.conflicts.map((c: Row) => (
            <div className="domain-row" key={c.domain_id + ':' + c.concept_key}>
              <div className="grow">
                <strong>{c.concept_key}</strong>
                <small>
                  {c.domain_id} · {c.item_ids.length} active Pages
                </small>
              </div>
              <button onClick={() => onOpen('Ontology', c.domain_id)}>
                Inspect domain
              </button>
            </div>
          ))}
        </section>
      )}
      <div className="manager-columns">
        <section className="panel">
          <div className="panel-title">
            <h3>
              <Layers size={17} /> Domains
            </h3>
            <small>Knowledge by business domain</small>
          </div>
          {domains.length ? (
            branch(null)
          ) : (
            <div className="empty">Create a domain in Pages.</div>
          )}
        </section>
        <section className="panel">
          <div className="panel-title">
            <h3>
              <Activity size={17} /> Context usage
            </h3>
            <small>Live telemetry · latest 10,000 events</small>
          </div>
          {health ? (
            <>
              <div className="manager-stats mini">
                <Stat label="Searches" value={health.searches} />
                <Stat label="Cited turns" value={health.cited_turns} />
                <Stat label="Reported turns" value={health.reported_turns} />
                <Stat label="Empty searches" value={health.empty_searches} />
              </div>
              {health.empty_searches > 0 && (
                <p className="manager-note">
                  Some searches returned no knowledge. Review source coverage
                  and missing definitions.
                </p>
              )}
              <h3>Most cited knowledge</h3>
              {health.top_knowledge?.length ? (
                <div className="manager-list">
                  {health.top_knowledge.slice(0, 8).map((v: Row) => (
                    <div className="row" key={v.id}>
                      <BookOpen size={15} />
                      <span className="grow">
                        {v.title}
                        <small>{v.domain_id}</small>
                      </span>
                      <Status status={v.status} />
                      <strong>{v.cited_turns}</strong>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="muted">
                  No recorded citations yet. Ask an agent a data or policy
                  question.
                </p>
              )}
            </>
          ) : (
            <p className="muted">
              {loading ? 'Loading usage…' : 'Usage unavailable'}
            </p>
          )}
        </section>
      </div>
      <section className="panel">
        <h3>
          <Search size={17} /> Domain usage
        </h3>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Domain</th>
                <th>Scoped searches</th>
                <th>Searches returning domain</th>
                <th>Cited turns</th>
              </tr>
            </thead>
            <tbody>
              {health?.domains?.map((d: Row) => (
                <tr key={d.id}>
                  <td>{d.name}</td>
                  <td>{d.searches}</td>
                  <td>{d.retrieved_searches}</td>
                  <td>{d.cited_turns}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <small>
          Usage is not evidence of semantic correctness. Search and citation
          counts have different denominators.
        </small>
      </section>
    </div>
  )
}

export function SourceConsole() {
  const [events, setEvents] = useState<Row | null>(null),
    [docs, setDocs] = useState<Row[]>([]),
    [error, setError] = useState('')
  async function refresh() {
    try {
      const [e, d] = await Promise.all([
        api('/learning-events'),
        api('/documents'),
      ])
      setEvents(e)
      setDocs(d)
      setError('')
    } catch (e: any) {
      setError(e.message)
    }
  }
  useEffect(() => {
    refresh()
    const t = setInterval(refresh, 5000)
    return () => clearInterval(t)
  }, [])
  return (
    <div className="management manager">
      <div className="section-title">
        <div>
          <h1>Knowledge sources</h1>
          <p>
            Observe ingestion, SQL learning and provenance without modifying
            sources.
          </p>
        </div>
        <button onClick={refresh}>
          <RefreshCw size={15} /> Refresh
        </button>
      </div>
      {error && <div className="error">{error}</div>}
      <section className="panel">
        <div className="panel-title">
          <h3>
            <Database size={17} /> Automatic SQL learning
          </h3>
          <Status status={events?.enabled ? 'enabled' : 'disabled'} />
        </div>
        <p className="muted">
          {events?.enabled
            ? `Daily model request limit: ${events.daily_limit}. Learns from successful raw SQL in single-domain profiles.`
            : 'Set VHIN_AUTO_LEARN=on to enable source observations. This may use model quota.'}
        </p>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Source</th>
                <th>Domain / datasets</th>
                <th>Status</th>
                <th>Snippets</th>
                <th>Updated</th>
              </tr>
            </thead>
            <tbody>
              {events?.events.map((e: Row) => (
                <tr key={e.fingerprint}>
                  <td className="source-cell">
                    {e.source_ref}
                    <small>{e.error}</small>
                  </td>
                  <td>
                    {e.domain_id} · {e.assets.join(', ')}
                  </td>
                  <td>
                    <Status status={e.state} />
                  </td>
                  <td>{e.proposal_count}</td>
                  <td>{new Date(e.updated_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!events?.events.length && (
          <div className="empty small">No SQL observations in the queue.</div>
        )}
      </section>
      <section className="panel">
        <h3>
          <FileText size={17} /> Document pipeline
        </h3>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Document</th>
                <th>Domain</th>
                <th>Source version</th>
                <th>Status</th>
                <th>Pages</th>
                <th>Stage</th>
              </tr>
            </thead>
            <tbody>
              {docs.map((d) => (
                <tr key={d.id}>
                  <td>{d.filename}</td>
                  <td>{d.domain_id}</td>
                  <td>
                    <code>{d.sha256.slice(0, 12)}</code>
                  </td>
                  <td>
                    <Status status={d.status} />
                  </td>
                  <td>{d.pages}</td>
                  <td>{d.stage}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!docs.length && (
          <div className="empty small">No document sources registered.</div>
        )}
      </section>
    </div>
  )
}
