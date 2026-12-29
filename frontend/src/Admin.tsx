import { Select } from './Select'
import { useState } from 'react'
import {
  ArrowUpRight,
  ChevronRight,
  Copy,
  Network,
  Plus,
  RefreshCw,
} from 'lucide-react'
import { api } from './api'
import {
  Badge,
  Dialog,
  Empty,
  ErrorMessage,
  Heading,
  SearchBox,
  Tabs,
  allTools,
  modes,
  pretty,
  useAction,
  type Row,
} from './ui'
import { SourceConsole, OntologyOverview } from './OntologyOverview'
import Evaluation from './Evaluation'
import ContextLab from './ContextLab'
import { KnowledgeCard, Evidence } from './visuals'
import type { Page } from './navigation'

export function Admin({
  page,
  profiles,
  domains,
  manifest,
  health,
  refresh,
  openAgent,
}: {
  page: Page
  profiles: Row[]
  domains: Row[]
  manifest: Row
  health: Row
  refresh: () => Promise<void>
  openAgent: (id: string) => void
}) {
  const [search, setSearch] = useState(''),
    [selected, setSelected] = useState<Row | null>(null),
    [draft, setDraft] = useState<Row | null>(null),
    [tab, setTab] = useState('multimedia'),
    [sourceTab, setSourceTab] = useState('services'),
    [item, setItem] = useState<Row | null>(null),
    [evidence, setEvidence] = useState(''),
    [items, setItems] = useState<Row[]>([]),
    [domainDetail, setDomainDetail] = useState<{
      id: string
      kind: string
    } | null>(null),
    [notice, setNotice] = useState('')
  const a = useAction()
  const empty = () => ({
    id: '',
    name: '',
    instructions: '',
    domains: [],
    datasets: [],
    tools: [
      'ontology_search',
      'ontology_get_asset_info',
      'ontology_list_domains',
      'execute_metric',
      'execute_sql',
      'inspect_result',
    ],
    mode: 'multimodal_ontorank',
  })
  function duplicate(p: Row) {
    setSelected(null)
    setDraft({ ...p, id: p.id + '-new', name: p.name + ' copy' })
  }
  async function openItem(id: string) {
    await a.run(async () => {
      setItem(await api('/knowledge/' + id))
      setEvidence('')
    })
  }
  return (
    <div className="management">
      {page === 'Agents' ? (
        <>
          <Heading
            title="Data spaces"
            description="Choose the data, documents and instructions available in each space."
          >
            <button className="primary" onClick={() => setDraft(empty())}>
              <Plus size={16} /> Create data space
            </button>
          </Heading>
          {notice && (
            <div className="notice" role="status">
              {notice}
            </div>
          )}
          <section className="panel list-panel">
            <div className="list-toolbar">
              <h3>
                Data spaces <small>{profiles.length}</small>
              </h3>
              <SearchBox
                value={search}
                onChange={setSearch}
                placeholder="Search data spaces"
              />
            </div>
            {profiles.filter((p) =>
              p.name.toLowerCase().includes(search.toLowerCase()),
            ).length ? (
              <div className="knowledge-list agent-list">
                {profiles
                  .filter((p) =>
                    p.name.toLowerCase().includes(search.toLowerCase()),
                  )
                  .map((p) => (
                    <button key={p.id} onClick={() => setSelected(p)}>
                      <div className="agent-icon">
                        <Network size={20} />
                      </div>
                      <div className="list-primary">
                        <strong>{p.name}</strong>
                        <small>
                          {p.domains.length}{' '}
                          {p.domains.length === 1 ? 'domain' : 'domains'} ·{' '}
                          {p.datasets.length}{' '}
                          {p.datasets.length === 1 ? 'dataset' : 'datasets'} ·{' '}
                          {p.tools.length} tools
                        </small>
                      </div>
                      <ChevronRight size={17} />
                    </button>
                  ))}
              </div>
            ) : (
              <Empty
                title={
                  profiles.length
                    ? 'No matching data spaces'
                    : 'No data spaces yet'
                }
                description={
                  profiles.length
                    ? 'Try another name.'
                    : 'Create a data space to connect data with business knowledge.'
                }
              />
            )}
          </section>
          {selected && (
            <Dialog
              drawer
              title={selected.name}
              onClose={() => setSelected(null)}
              footer={
                <>
                  <button onClick={() => duplicate(selected)}>
                    <Copy size={15} /> Duplicate
                  </button>
                  <button
                    className="primary"
                    onClick={() => openAgent(selected.id)}
                  >
                    Open workspace <ArrowUpRight size={15} />
                  </button>
                </>
              }
            >
              <div className="form-stack">
                <div>
                  <h3>Instructions</h3>
                  <p className="body-copy">{selected.instructions}</p>
                </div>
                <div>
                  <h3>Domains</h3>
                  <div className="chips">
                    {selected.domains.map((d: string) => (
                      <span key={d}>
                        {domains.find((v) => v.id === d)?.name || d}
                      </span>
                    ))}
                  </div>
                </div>
                <div>
                  <h3>Datasets</h3>
                  <div className="chips">
                    {selected.datasets.map((d: string) => (
                      <span key={d}>{d}</span>
                    ))}
                  </div>
                </div>
                <div>
                  <h3>Retrieval mode</h3>
                  <p>{pretty(selected.mode)}</p>
                </div>
                <details>
                  <summary>Enabled tools ({selected.tools.length})</summary>
                  <ul>
                    {selected.tools.map((t: string) => (
                      <li key={t}>
                        <code>{t}</code>
                      </li>
                    ))}
                  </ul>
                </details>
                <small>
                  Duplicate a data space to make changes without changing
                  existing conversations.
                </small>
              </div>
            </Dialog>
          )}
          {draft && (
            <AgentDialog
              key={draft.id}
              existingIds={profiles.map((p) => p.id)}
              draft={draft}
              domains={domains}
              manifest={manifest}
              onClose={() => setDraft(null)}
              onSaved={async () => {
                await refresh()
                setDraft(null)
                setNotice('Data space created.')
              }}
            />
          )}
        </>
      ) : page === 'Evaluation' ? (
        <>
          <Heading
            title="Evaluation"
            description="Compare media representations, independent retrieval, and live-agent runs."
          />
          <Tabs
            items={[
              { id: 'multimedia', label: 'Multimedia' },
              { id: 'retrieval', label: 'TAT-QA retrieval' },
              { id: 'agent', label: 'Live agent pilot' },
              { id: 'synthetic', label: 'Synthetic retrieval' },
              { id: 'commerce', label: 'Commerce validation' },
              { id: 'context', label: 'Context lab' },
            ]}
            value={tab}
            onChange={setTab}
          />
          <ErrorMessage message={a.error} />
          {tab !== 'context' ? (
            <Evaluation view={tab} />
          ) : (
            <ContextLab
              profiles={profiles}
              initialProfile={profiles[0]?.id || ''}
              isDemo={manifest.demo_version === 'commerce-2026-v1'}
              onOpen={openItem}
            />
          )}
        </>
      ) : (
        <>
          <Heading
            title="Sources & services"
            description="Inspect service readiness, ingestion and ontology usage."
          >
            <button onClick={refresh}>
              <RefreshCw size={15} /> Refresh services
            </button>
          </Heading>
          <Tabs
            items={[
              { id: 'services', label: 'Services' },
              { id: 'sources', label: 'Ingestion' },
              { id: 'ontology', label: 'Ontology health' },
            ]}
            value={sourceTab}
            onChange={(v) => {
              setSourceTab(v)
              if (v === 'ontology')
                a.run(async () => setItems(await api('/knowledge')))
            }}
          />
          {sourceTab === 'services' ? (
            <section className="panel">
              <div className="panel-title">
                <h3>Service readiness</h3>
                <Badge status={health.ready ? 'ready' : 'unavailable'} />
              </div>
              <div className="service-list">
                {[
                  ['Chat model', health.providers?.chat],
                  ['Embeddings', health.providers?.embedding],
                  ['Vision model', health.providers?.vision],
                ].map(([label, value]) => (
                  <div key={String(label)}>
                    <strong>{label}</strong>
                    <Badge status={value ? 'configured' : 'not configured'} />
                  </div>
                ))}
              </div>
              {health.native_visual?.enabled && (
                <div className="service-list">
                  <div>
                    <strong>Native visual index</strong>
                    <span>
                      {health.native_visual.indexed_pages ?? 0}/
                      {health.native_visual.candidate_pages ?? 0} pages ·{' '}
                      {health.native_visual.status}
                    </span>
                  </div>
                </div>
              )}
              <p className="panel-note">
                Provider configuration is managed through the deployment
                environment (.env). Changing a workspace view does not grant
                access.
              </p>
            </section>
          ) : sourceTab === 'sources' ? (
            <SourceConsole />
          ) : (
            <OntologyOverview
              domains={domains}
              items={items}
              onOpen={(p, d) => setDomainDetail({ id: d || 'all', kind: p })}
            />
          )}
        </>
      )}
      {domainDetail && !item && (
        <Dialog
          drawer
          title={
            domains.find((d) => d.id === domainDetail.id)?.name || 'Knowledge'
          }
          onClose={() => setDomainDetail(null)}
        >
          <div className="knowledge-list">
            {items
              .filter(
                (i) =>
                  (domainDetail.id === 'all' ||
                    i.domain_id === domainDetail.id) &&
                  (domainDetail.kind === 'Review'
                    ? i.status === 'draft'
                    : domainDetail.kind === 'Snippets'
                      ? i.kind === 'snippet'
                      : i.kind === 'page'),
              )
              .map((i) => (
                <button key={i.id} onClick={() => openItem(i.id)}>
                  <span className="list-primary">
                    <strong>{i.title}</strong>
                  </span>
                  <Badge status={i.status} />
                  <ChevronRight size={15} />
                </button>
              ))}
          </div>
        </Dialog>
      )}
      {item && (
        <Dialog
          title={evidence ? 'Source evidence' : item.title}
          drawer
          onClose={() => {
            setItem(null)
            setEvidence('')
          }}
        >
          {evidence ? (
            <>
              <button className="text-button" onClick={() => setEvidence('')}>
                ← Knowledge source
              </button>
              <Evidence id={evidence} />
            </>
          ) : (
            <KnowledgeCard
              item={item}
              onEvidence={setEvidence}
              showTitle={false}
            />
          )}
        </Dialog>
      )}
    </div>
  )
}
function AgentDialog({
  draft,
  existingIds,
  domains,
  manifest,
  onClose,
  onSaved,
}: {
  existingIds: string[]
  draft: Row
  domains: Row[]
  manifest: Row
  onClose: () => void
  onSaved: () => Promise<void>
}) {
  const [d, setD] = useState(draft)
  const a = useAction()
  function update(k: string, v: any) {
    setD((x) => ({ ...x, [k]: v }))
  }
  function toggle(k: string, v: string, checked: boolean) {
    update(k, checked ? [...d[k], v] : d[k].filter((x: string) => x !== v))
  }
  return (
    <Dialog
      title="Create data space"
      wide
      onClose={onClose}
      footer={
        <>
          <button disabled={a.busy} onClick={onClose}>
            Cancel
          </button>
          <button
            className="primary"
            type="submit"
            form="agent-form"
            disabled={
              a.busy ||
              !d.id.trim() ||
              existingIds.includes(d.id) ||
              !d.name.trim() ||
              !d.domains.length ||
              !d.datasets.length
            }
          >
            {a.busy ? 'Creating…' : 'Create data space'}
          </button>
        </>
      }
    >
      <form
        id="agent-form"
        className="form-stack"
        onSubmit={(e) => {
          e.preventDefault()
          a.run(async () => {
            await api('/profiles', d)
            await onSaved()
          })
        }}
      >
        <ErrorMessage message={a.error} />
        <div className="form-grid">
          <label>
            Name
            <input
              required
              value={d.name}
              placeholder="e.g. Sales analytics"
              onChange={(e) => update('name', e.target.value)}
            />
          </label>
          <label>
            Space ID
            <input
              required
              value={d.id}
              onChange={(e) => update('id', e.target.value)}
              placeholder="e.g. sales-analytics"
            />
            {existingIds.includes(d.id) && (
              <small>This ID already exists. Choose a different ID.</small>
            )}
          </label>
        </div>
        <label>
          Instructions
          <textarea
            rows={4}
            value={d.instructions}
            onChange={(e) => update('instructions', e.target.value)}
            placeholder="e.g. Answer questions about sales, using net revenue as the default revenue metric."
          />
        </label>
        <fieldset>
          <legend>Domains</legend>
          <div className="choice-grid">
            {domains.map((v) => (
              <label className="inline-check" key={v.id}>
                <input
                  type="checkbox"
                  checked={d.domains.includes(v.id)}
                  onChange={(e) => toggle('domains', v.id, e.target.checked)}
                />
                {v.name}
              </label>
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend>Datasets</legend>
          <div className="choice-grid">
            {Object.keys(manifest.tables || {}).map((v) => (
              <label className="inline-check" key={v}>
                <input
                  type="checkbox"
                  checked={d.datasets.includes(v)}
                  onChange={(e) => toggle('datasets', v, e.target.checked)}
                />
                {v}
              </label>
            ))}
          </div>
        </fieldset>
        <details>
          <summary>Advanced settings · {d.tools.length} tools</summary>
          <div className="form-stack advanced-settings">
            <label>
              Retrieval mode
              <Select
                aria-label="Retrieval mode"
                value={d.mode}
                onChange={(e) => update('mode', e.target.value)}
              >
                {modes.map((v) => (
                  <option key={v} value={v}>
                    {pretty(v)}
                  </option>
                ))}
              </Select>
            </label>
            <fieldset>
              <legend>Allowed tools</legend>
              {allTools.map((v) => (
                <label className="inline-check" key={v}>
                  <input
                    type="checkbox"
                    checked={d.tools.includes(v)}
                    onChange={(e) => toggle('tools', v, e.target.checked)}
                  />
                  {pretty(v)}
                </label>
              ))}
            </fieldset>
          </div>
        </details>
      </form>
    </Dialog>
  )
}
