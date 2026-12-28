import { Select } from './Select'
import { useEffect, useRef, useState } from 'react'
import {
  ArrowUp,
  ArrowUpRight,
  BookOpen,
  ChartNoAxesCombined,
  CheckCircle2,
  Database,
  Download,
  FileText,
  Network,
  Square,
  ThumbsUp,
  ThumbsDown,
  MoreHorizontal,
  Terminal,
  Table2,
  Play,
  History,
  Sigma,
  Layers,
  ShieldCheck,
  Clock3,
  ChartColumn,
  ChartLine,
  ChartPie,
  ChartScatter,
  Donut,
  Hash,
} from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { api, stream } from './api'
import { Chart, Evidence, KnowledgeCard } from './visuals'
import {
  Badge,
  Dialog,
  Empty,
  ErrorMessage,
  Heading,
  SearchBox,
  Spinner,
  Tabs,
  useAction,
  getQuerySession,
  storeQuerySession,
  type Row,
} from './ui'
import type { Page } from './navigation'

const suggestions = (id: string) =>
  id === 'commerce'
    ? [
        'Run certified net revenue by region and chart it',
        'Compare completed revenue by customer segment',
        'What is the carrier claim deadline?',
      ]
    : id === 'finance-demo'
      ? [
          'Compare monthly revenue to targets by region',
          'Explain how supplier rebates are expressed',
          'Run certified net revenue by region',
        ]
      : id === 'operations-demo'
        ? [
            'Run certified on-time delivery grouped by carrier',
            'What is the carrier claim deadline?',
            'Explain the refund event grain',
          ]
        : [
            'Net revenue by region',
            'What is the current net revenue policy?',
            'Compare completed orders by channel',
          ]
function Markdown({ text }: { text: string }) {
  return (
    <div className="markdown">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        components={{
          img: ({ alt }) => <span>{alt || 'Image'}</span>,
          a: ({ children, href }) => (
            <a href={href} target="_blank" rel="noopener noreferrer">
              {children}
            </a>
          ),
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  )
}
function ResultTable({ result }: { result: Row }) {
  return (
    <div
      className="table-scroll result-table"
      tabIndex={0}
      aria-label="Query results"
    >
      <table>
        <thead>
          <tr>
            <th>#</th>
            {result.columns?.map((c: string) => (
              <th key={c}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {result.rows?.map((r: any[], i: number) => (
            <tr key={i}>
              <td>{i + 1}</td>
              {r.map((v, j) => (
                <td key={j}>
                  {v === null ? (
                    <span className="muted">NULL</span>
                  ) : typeof v === 'number' ? (
                    v.toLocaleString(undefined, { maximumFractionDigits: 10 })
                  ) : (
                    String(v)
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {!result.rows?.length && <Empty title="No matching rows" />}
    </div>
  )
}
function Result({
  sid,
  result,
  chart,
  editable = false,
  onLearn,
}: {
  sid: string
  result: Row
  chart?: Row
  editable?: boolean
  onLearn?: () => void
}) {
  const [tab, setTab] = useState(
      chart && chart.kind !== 'table' ? 'chart' : 'table',
    ),
    [spec, setSpec] = useState(chart),
    [kind, setKind] = useState('bar'),
    [x, setX] = useState(result.columns?.[0] || ''),
    [y, setY] = useState(result.columns?.[1] || result.columns?.[0] || '')
  const a = useAction()
  return (
    <section className="result-card">
      <div className="result-head">
        <div className="row">
          <CheckCircle2 className="ok-icon" size={15} />
          <strong>Query result</strong>
          <small>
            {result.row_count?.toLocaleString()} rows · {result.execution_ms} ms
          </small>
          {result.truncated && <Badge status="truncated" />}
        </div>
        <a
          className="iconbtn"
          title="Download CSV"
          aria-label="Download CSV"
          href={'/api/sessions/' + sid + '/results/' + result.id + '/csv'}
        >
          <Download size={16} />
        </a>
      </div>
      <Tabs
        items={[
          { id: 'table', label: 'Table' },
          ...((spec && spec.kind !== 'table') || editable
            ? [{ id: 'chart', label: 'Chart' }]
            : []),
          { id: 'sql', label: 'SQL' },
        ]}
        value={tab}
        onChange={setTab}
      />
      {result.sanity_warnings?.map((w: string) => (
        <div className="warning" key={w}>
          {w}
        </div>
      ))}
      {tab === 'table' ? (
        <ResultTable result={result} />
      ) : tab === 'sql' ? (
        <div>
          <pre className="sql-code">{result.sql}</pre>
          {result.sql_params?.length > 0 && <><small>Bound parameters (in order)</small><pre className="sql-code">{JSON.stringify(result.sql_params, null, 2)}</pre></>}
        </div>
      ) : (
        <div className="chart-panel">
          {editable && (
            <form
              className="chart-controls"
              onSubmit={(e) => {
                e.preventDefault()
                a.run(async () =>
                  setSpec(
                    await api('/sessions/' + sid + '/chart', {
                      result_id: result.id,
                      kind,
                      x,
                      y,
                    }),
                  ),
                )
              }}
            >
              <label>
                Chart
                <Select
                  aria-label="Chart"
                  value={kind}
                  menuLabel="Chart type"
                  onChange={(e) => setKind(e.target.value)}
                  options={[
                    {
                      value: 'bar',
                      label: 'Bar chart',
                      icon: <ChartColumn size={16} />,
                    },
                    {
                      value: 'line',
                      label: 'Line chart',
                      icon: <ChartLine size={16} />,
                    },
                    {
                      value: 'pie',
                      label: 'Pie chart',
                      icon: <ChartPie size={16} />,
                    },
                    {
                      value: 'donut',
                      label: 'Donut chart',
                      icon: <Donut size={16} />,
                    },
                    {
                      value: 'scatter',
                      label: 'Scatter plot',
                      icon: <ChartScatter size={16} />,
                    },
                    { value: 'kpi', label: 'KPI', icon: <Hash size={16} /> },
                  ]}
                />
              </label>
              <label>
                X field
                <Select
                  aria-label="X field"
                  value={x}
                  onChange={(e) => setX(e.target.value)}
                >
                  {result.columns.map((c: string) => (
                    <option key={c}>{c}</option>
                  ))}
                </Select>
              </label>
              <label>
                Y field
                <Select
                  aria-label="Y field"
                  value={y}
                  onChange={(e) => setY(e.target.value)}
                >
                  {result.columns.map((c: string) => (
                    <option key={c}>{c}</option>
                  ))}
                </Select>
              </label>
              <button className="primary" disabled={a.busy || !x || !y}>
                Build chart
              </button>
            </form>
          )}
          <ErrorMessage message={a.error} />
          {spec && spec.kind !== 'table' ? (
            <Chart spec={spec} />
          ) : (
            <Empty
              title="Choose chart fields"
              description="Select a dimension and a numerical measure."
            />
          )}
        </div>
      )}
      {onLearn && (
        <div className="result-footer">
          <button className="text-button" onClick={onLearn}>
            Propose knowledge from result <ArrowUpRight size={14} />
          </button>
        </div>
      )}
    </section>
  )
}
function ChatArtifact({ sid, turn }: { sid: string; turn: Row }) {
  const [result, setResult] = useState<Row | null>(null),
    [error, setError] = useState(''),
    [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let active = true
    setResult(null)
    setError('')
    api('/sessions/' + sid + '/results/' + turn.result_id)
      .then((v) => {
        if (active) setResult(v)
      })
      .catch((e) => {
        if (active) setError(e.message)
      })
    return () => {
      active = false
    }
  }, [sid, turn.result_id, attempt])
  return result ? (
    <Result key={result.id} sid={sid} result={result} chart={turn.chart} />
  ) : error ? (
    <div className="row">
      <ErrorMessage message={error} />
      <button onClick={() => setAttempt((v) => v + 1)}>Retry</button>
    </div>
  ) : (
    <Spinner label="Loading query result…" />
  )
}
type Detail = {
  kind: 'knowledge' | 'evidence' | 'activity' | 'correction' | 'learn'
  id?: string
  item?: Row
  turn?: Row
  sid: string
  result?: Row
  asExecuted?: boolean
  asCited?: boolean
}
export function Analyst({
  page,
  profile,
  manifest,
  domains,
  health,
  sessionId,
  setSessionId,
  refreshSessions,
  setChatBusy,
  onExplore,
  onWorkspace,
  onAgents,
}: {
  page: Page
  profile?: Row
  manifest: Row
  domains: Row[]
  health: Row
  sessionId: string
  setSessionId: (s: string) => void
  refreshSessions: () => Promise<void>
  setChatBusy: (v: boolean) => void
  onExplore: () => void
  onWorkspace: () => void
  onAgents: () => void
}) {
  const [session, setSession] = useState<Row | null>(null),
    [loading, setLoading] = useState(false),
    [question, setQuestion] = useState(''),
    [pending, setPending] = useState(''),
    [stage, setStage] = useState(''),
    [error, setError] = useState(''),
    [detail, setDetail] = useState<Detail | null>(null),
    [feedbacks, setFeedbacks] = useState<Record<string, string>>({}),
    [toast, setToast] = useState(''),
    [querySession, setQuerySession] = useState(() =>
      getQuerySession(profile?.id || ''),
    )
  const controller = useRef<AbortController | null>(null),
    end = useRef<HTMLDivElement>(null),
    input = useRef<HTMLTextAreaElement>(null),
    busy = useRef(false)
  useEffect(() => {
    let active = true
    setError('')
    if (!busy.current) setQuestion('')
    setSession((old) => (old?.id === sessionId ? old : null))
    if (!sessionId) {
      setSession(null)
      setLoading(false)
      return
    }
    setLoading(true)
    api('/sessions/' + sessionId)
      .then((v) => {
        if (active) setSession(v)
      })
      .catch((e) => {
        if (active) setError(e.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [sessionId])
  useEffect(() => {
    if (pending)
      end.current?.scrollIntoView({ block: 'end', behavior: 'smooth' })
  }, [pending, stage])
  useEffect(() => {
    if (toast) {
      const t = setTimeout(() => setToast(''), 3500)
      return () => clearTimeout(t)
    }
  }, [toast])
  async function submit() {
    const q = question.trim()
    if (!q || !health.providers?.chat || !profile || busy.current || loading)
      return
    busy.current = true
    setChatBusy(true)
    setQuestion('')
    setPending(q)
    setStage('Preparing analysis…')
    setError('')
    const ctrl = new AbortController()
    controller.current = ctrl
    let sid = sessionId
    try {
      if (!sid) {
        const s = await api('/sessions', { profile_id: profile.id })
        sid = s.id
        setSessionId(sid)
      }
      await stream(
        '/sessions/' + sid + '/messages',
        q,
        (type, d) => {
          if (type === 'tool') setStage('Checking data and knowledge…')
          if (type === 'result') setStage('Preparing results…')
          if (type === 'error') setError(d.error || 'Analysis failed')
        },
        ctrl.signal,
      )
    } catch (e: any) {
      if (e.name === 'AbortError') {
        setToast(
          'Stopped waiting for the answer. Reopen the conversation to check its status.',
        )
      } else setError(e.message)
      setQuestion(q)
    } finally {
      if (sid) {
        try {
          setSession(await api('/sessions/' + sid))
          await refreshSessions()
        } catch (e: any) {
          setError(e.message)
        }
      }
      setPending('')
      setStage('')
      busy.current = false
      setChatBusy(false)
      controller.current = null
      requestAnimationFrame(() => end.current?.scrollIntoView({ block: 'end' }))
    }
  }
  async function vote(t: Row, v: string) {
    try {
      await api('/sessions/' + sessionId + '/turns/' + t.id + '/feedback', {
        verdict: v,
        correction: '',
      })
      setFeedbacks((x) => ({ ...x, [t.id]: v }))
      setToast('Feedback recorded')
    } catch (e: any) {
      setError(e.message)
    }
  }
  async function ensureQuerySession() {
    if (querySession) {
      try {
        const existing = await api('/sessions/' + querySession)
        if (existing.profile_id === profile!.id) return querySession
      } catch {}
      storeQuerySession(profile!.id, '')
    }
    const s = await api('/sessions', { profile_id: profile!.id })
    storeQuerySession(profile!.id, s.id)
    setQuerySession(s.id)
    await refreshSessions()
    return s.id as string
  }
  if (!profile)
    return (
      <Empty
        title="No agent configured"
        description="Create an agent profile to start working."
      >
        <button className="primary" onClick={onAgents}>
          Open agent profiles
        </button>
      </Empty>
    )
  return (
    <>
      <div className="chat-view" hidden={page !== 'Workspace'}>
        <header className="chat-header">
          <div className="row">
            <div className="agent-icon">
              <Network size={19} />
            </div>
            <div>
              <h1>
                {session?.id === sessionId && session?.turns?.length
                  ? session.title || profile.name
                  : profile.name}
              </h1>
              <small>
                {profile.datasets.length} datasets · {profile.domains.length}{' '}
                domains
              </small>
            </div>
          </div>
          <button
            className="text-button"
            onClick={onExplore}
            disabled={!!pending}
          >
            <Database size={15} /> Explore data
          </button>
        </header>
        <div className="chat-scroll">
          <div className="chat-inner">
            {loading && !pending ? (
              <Spinner label="Loading conversation…" />
            ) : !session?.turns?.length && !pending ? (
              <div className="welcome">
                <div className="welcome-icon">
                  <Network size={27} />
                </div>
                <h2>What would you like to know?</h2>
                <p>Ask about your data or business definitions.</p>
                <div className="suggestions">
                  {(session?.title === 'Discuss query result' ? ['Explain the saved query result.', ...suggestions(profile.id)] : suggestions(profile.id)).map((q, i) => (
                    <button
                      key={q}
                      disabled={!health.providers?.chat}
                      onClick={() => {
                        setQuestion(q)
                        input.current?.focus()
                      }}
                    >
                      <span className="suggestion-icon">
                        {i === 2 ? (
                          <BookOpen size={17} />
                        ) : (
                          <ChartNoAxesCombined size={17} />
                        )}
                      </span>
                      <span className="suggestion-text">{q}</span>
                      <ArrowUpRight className="suggestion-arrow" size={16} />
                    </button>
                  ))}
                </div>
              </div>
            ) : null}
            {session?.id === sessionId &&
              session?.turns
                ?.filter(
                  (t: Row) =>
                    !(
                      pending &&
                      t.status === 'running' &&
                      t.question === pending
                    ),
                )
                .map((t: Row) => (
                  <article className="turn" key={t.id}>
                    <div className="question">{t.question}</div>
                    <div className="answer">
                      <div className="answer-brand">
                        <Network size={17} /> Vhin
                      </div>
                      {t.answer && <Markdown text={t.answer} />}
                      <ErrorMessage message={t.error || ''} />
                      {t.status === 'running' && !t.answer && !t.error && (
                        <small>Analysis is still running.</small>
                      )}
                      {t.result_id && (
                        <ChatArtifact sid={session.id} turn={t} />
                      )}
                      {(t.knowledge?.length > 0 ||
                        t.evidence_ids?.length > 0) && (
                        <div className="citation-group">
                          <span>Sources</span>
                          <div className="citations">
                            {t.knowledge?.map((i: Row) => (
                              <button
                                key={i.id}
                                onClick={() =>
                                  setDetail({
                                    kind: 'knowledge',
                                    id: i.id,
                                    item: i,
                                    asCited: true,
                                    sid: session.id,
                                  })
                                }
                              >
                                <BookOpen size={14} />
                                {i.title}
                              </button>
                            ))}
                            {t.evidence_ids?.map((id: string, i: number) => (
                              <button
                                key={id}
                                onClick={() =>
                                  setDetail({
                                    kind: 'evidence',
                                    id,
                                    sid: session.id,
                                  })
                                }
                              >
                                <FileText size={14} /> Evidence{' '}
                                {t.evidence_ids.length > 1 ? i + 1 : ''}
                              </button>
                            ))}
                          </div>
                        </div>
                      )}
                      {(t.unstructured || t.grounding_status === 'unverified' || (!t.result_id && !t.knowledge?.length && !t.evidence_ids?.length)) && (
                        <small>
                          Unverified response · no attached result or citations
                        </small>
                      )}
                      {t.answer && (
                        <div className="feedback">
                          <button
                            className={
                              'iconbtn ' +
                              (feedbacks[t.id] === 'up' ? 'chosen' : '')
                            }
                            title="Helpful"
                            aria-label="Helpful"
                            onClick={() => vote(t, 'up')}
                          >
                            <ThumbsUp size={15} />
                          </button>
                          <button
                            className={
                              'iconbtn ' +
                              (feedbacks[t.id] === 'down' ? 'chosen' : '')
                            }
                            title="Not helpful"
                            aria-label="Not helpful"
                            onClick={() => vote(t, 'down')}
                          >
                            <ThumbsDown size={15} />
                          </button>
                          <button
                            className="text-button"
                            onClick={() =>
                              setDetail({
                                kind: 'correction',
                                turn: t,
                                sid: session.id,
                              })
                            }
                          >
                            Suggest correction
                          </button>
                          {t.trace?.length > 0 && (
                            <button
                              className="iconbtn"
                              title="Tool activity"
                              aria-label="Tool activity"
                              onClick={() =>
                                setDetail({
                                  kind: 'activity',
                                  turn: t,
                                  sid: session.id,
                                })
                              }
                            >
                              <MoreHorizontal size={17} />
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  </article>
                ))}
            {pending && (
              <article className="turn">
                <div className="question">{pending}</div>
                <Spinner label={stage} />
              </article>
            )}
            <div ref={end} />
          </div>
        </div>
        <div className="composer-area">
          <div className="composer-inner">
            <ErrorMessage message={error} />
            {!health.providers?.chat && (
              <div className="notice">
                Chat model unavailable.{' '}
                <button className="text-button" onClick={onExplore}>
                  Explore data manually
                </button>
              </div>
            )}
            {toast && (
              <div className="notice" role="status">
                {toast}
              </div>
            )}
            <form
              className="composer"
              onSubmit={(e) => {
                e.preventDefault()
                submit()
              }}
            >
              <textarea
                ref={input}
                aria-label="Ask a question"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask a question…"
                disabled={!health.providers?.chat}
                onKeyDown={(e) => {
                  if (
                    e.key === 'Enter' &&
                    !e.shiftKey &&
                    !e.nativeEvent.isComposing
                  ) {
                    e.preventDefault()
                    submit()
                  }
                }}
              />
              {pending ? (
                <button
                  type="button"
                  className="primary send"
                  title="Stop waiting"
                  aria-label="Stop waiting"
                  onClick={() => controller.current?.abort()}
                >
                  <Square size={17} />
                </button>
              ) : (
                <button
                  className="primary send"
                  title="Send"
                  aria-label="Send"
                  disabled={
                    !question.trim() || loading || !health.providers?.chat
                  }
                >
                  <ArrowUp size={19} />
                </button>
              )}
            </form>
            <small>Enter to send · Shift + Enter for a new line</small>
          </div>
        </div>
      </div>
      <div className="explorer-host" hidden={page !== 'Explorer'}>
        <Explorer
          profile={profile}
          manifest={manifest}
          domains={domains}
          sid={querySession}
          ensureSession={ensureQuerySession}
          onDetail={setDetail}
          onDiscuss={async (sid, rid) => {
            const r = await api('/sessions/' + sid + '/results/' + rid + '/discuss', {})
            setSessionId(r.session_id)
            await refreshSessions()
            onWorkspace()
          }}
        />
      </div>
      {detail && (
        <DetailPanel
          key={
            detail.kind +
            ':' +
            (detail.id || detail.turn?.id || detail.result?.id)
          }
          detail={detail}
          profile={profile}
          health={health}
          domains={domains}
          onClose={() => setDetail(null)}
          onOpen={setDetail}
        />
      )}
    </>
  )
}
function DetailPanel({
  detail,
  profile,
  health,
  domains,
  onClose,
  onOpen,
}: {
  detail: Detail
  profile: Row
  health: Row
  domains: Row[]
  onClose: () => void
  onOpen: (d: Detail) => void
}) {
  const [item, setItem] = useState<Row | null>(detail.item || null),
    [correction, setCorrection] = useState(''),
    [domain, setDomain] = useState(profile.domains[0] || ''),
    [message, setMessage] = useState('')
  const a = useAction()
  useEffect(() => {
    if (detail.kind === 'knowledge' && detail.id && !detail.asExecuted && !detail.asCited)
      a.run(async () => setItem(await api('/knowledge/' + detail.id)))
  }, [detail.id, detail.asExecuted, detail.asCited, detail.kind])
  const canLearn =
    health.providers?.chat &&
    profile.tools.includes('ontology_create_page') &&
    domain
  async function learn() {
    await a.run(async () => {
      const payload =
        detail.kind === 'learn'
          ? { result_id: detail.result!.id }
          : { turn_id: detail.turn!.id, correction }
      const r = await api('/sessions/' + detail.sid + '/learn', {
        domain_id: domain,
        ...payload,
      })
      setMessage(
        r.duplicate
          ? 'This source has already been reviewed or queued.'
          : r.items?.length
            ? r.items.length + ' draft(s) added to the review queue.'
            : 'No new reusable knowledge found.',
      )
    })
  }
  return (
    <Dialog
      title={
        detail.kind === 'knowledge'
          ? detail.asExecuted
            ? 'Metric definition at execution'
            : detail.asCited ? 'Knowledge cited in this answer' : 'Knowledge source'
          : detail.kind === 'evidence'
            ? 'Source evidence'
            : detail.kind === 'activity'
              ? 'Tool activity'
              : detail.kind === 'learn'
                ? 'Propose knowledge'
                : 'Suggest correction'
      }
      drawer
      onClose={onClose}
    >
      <ErrorMessage message={a.error} />
      {detail.kind === 'knowledge' ? (
        item ? (
          <KnowledgeCard
            item={item}
            onEvidence={(id) => onOpen({ ...detail, kind: 'evidence', id })}
          />
        ) : a.busy ? (
          <Spinner />
        ) : null
      ) : detail.kind === 'evidence' ? (
        <Evidence id={detail.id!} />
      ) : detail.kind === 'activity' ? (
        <div className="activity-list">
          {detail.turn?.trace?.map((t: Row, i: number) => (
            <div key={i}>
              <span>
                {t.type === 'tool'
                  ? 'Tool call'
                  : t.type === 'tool_result'
                    ? 'Tool result'
                    : t.type}
              </span>
              <code>{t.name || 'Analysis'}</code>
            </div>
          ))}
        </div>
      ) : (
        <div className="form-stack">
          {detail.kind === 'correction' && (
            <label>
              What should be corrected?
              <textarea
                rows={5}
                value={correction}
                onChange={(e) => setCorrection(e.target.value)}
                placeholder="Describe the correct business definition or rule"
              />
            </label>
          )}
          <label>
            Knowledge domain
            <Select
              aria-label="Knowledge domain"
              value={domain}
              onChange={(e) => setDomain(e.target.value)}
            >
              {profile.domains.map((d: string) => (
                <option key={d} value={d}>
                  {domains.find((v) => v.id === d)?.name || d}
                </option>
              ))}
            </Select>
          </label>
          {message && (
            <div className="notice" role="status">
              {message}
            </div>
          )}
          <div className="row wrap">
            {detail.kind === 'correction' && (
              <button
                disabled={a.busy || !correction.trim()}
                onClick={() =>
                  a.run(async () => {
                    await api(
                      '/sessions/' +
                        detail.sid +
                        '/turns/' +
                        detail.turn!.id +
                        '/feedback',
                      { verdict: 'down', correction },
                    )
                    setMessage('Feedback recorded.')
                  })
                }
              >
                Save feedback
              </button>
            )}
            <button
              className="primary"
              disabled={
                a.busy ||
                !canLearn ||
                (detail.kind === 'correction' && !correction.trim())
              }
              onClick={learn}
            >
              {a.busy ? 'Working…' : 'Submit for review'}
            </button>
          </div>
          <small>
            Drafts require steward approval before becoming certified knowledge.
          </small>
          {!canLearn && (
            <small>
              Learning requires a configured chat model and permission in the
              agent profile.
            </small>
          )}
        </div>
      )}
    </Dialog>
  )
}
function Explorer({
  profile,
  manifest,
  domains,
  sid,
  ensureSession,
  onDetail,
  onDiscuss,
}: {
  profile: Row
  manifest: Row
  domains: Row[]
  sid: string
  ensureSession: () => Promise<string>
  onDetail: (d: Detail) => void
  onDiscuss: (sid: string, rid: string) => Promise<void>
}) {
  const [tab, setTab] = useState('catalog'),
    [search, setSearch] = useState(''),
    [chosen, setChosen] = useState(''),
    [sql, setSql] = useState(''),
    [result, setResult] = useState<Row | null>(null),
    [metrics, setMetrics] = useState<Row[]>([]),
    [metric, setMetric] = useState(''),
    [dimension, setDimension] = useState(''),
    [history, setHistory] = useState<Row[]>([]),
    [metricLoaded, setMetricLoaded] = useState(false)
  const a = useAction()
  const tables = Object.entries(manifest.tables || {}).filter(([name]) =>
    profile.datasets.includes(name),
  ) as [string, Row][]
  const selected = tables.find(([name]) => name === chosen) || tables[0],
    m = metrics.find((v) => v.id === metric)
  const resultDefinition =
    result?.metric_provenance?.definition_at_execution || result?.knowledge
  async function getMetrics(s: string) {
    const list = await api<Row[]>('/sessions/' + s + '/metrics')
    setMetrics(list)
    setMetricLoaded(true)
    setMetric((old) =>
      list.some((v) => v.id === old && v.available !== false) ? old : list.find(v => v.available !== false)?.id || '',
    )
    return list
  }
  useEffect(() => {
    if (sid) {
      api('/sessions/' + sid + '/results')
        .then(setHistory)
        .catch(() => {})
    }
  }, [sid])
  async function changeTab(v: string) {
    if (v !== tab) setResult(null)
    setTab(v)
    a.setError('')
    if (v === 'metric')
      await a.run(async () => {
        const s = await ensureSession()
        await getMetrics(s)
      })
  }
  async function execute() {
    await a.run(async () => {
      const s = await ensureSession()
      const r = await api(
        '/sessions/' + s + (tab === 'metric' ? '/metric' : '/sql'),
        tab === 'metric'
          ? { metric_id: metric, dimensions: dimension ? [dimension] : [] }
          : { sql },
      )
      setResult(r)
      setHistory(await api('/sessions/' + s + '/results'))
    })
  }
  return (
    <div className="management explore">
      <Heading
        title="Explore data"
        description={profile.name + ' · ' + tables.length + ' available tables'}
      />
      <Tabs
        items={[
          { id: 'catalog', label: 'Data catalog' },
          ...(profile.tools.includes('execute_sql')
            ? [{ id: 'sql', label: 'SQL editor' }]
            : []),
          ...(profile.tools.includes('execute_metric')
            ? [{ id: 'metric', label: 'Certified metrics' }]
            : []),
        ]}
        value={tab}
        disabled={a.busy}
        onChange={changeTab}
      />
      <ErrorMessage message={a.error} />
      {tab === 'catalog' ? (
        <div className="catalog-layout">
          <label className="mobile-picker">
            Table
            <Select
              aria-label="Select data table"
              value={selected?.[0] || ''}
              onChange={(e) => setChosen(e.target.value)}
            >
              {tables.map(([name]) => (
                <option key={name}>{name}</option>
              ))}
            </Select>
          </label>
          <section className="panel catalog-tree">
            <div className="panel-title">
              <h3>Tables</h3>
              <small>{tables.length}</small>
            </div>
            <SearchBox
              value={search}
              onChange={setSearch}
              placeholder="Find a table"
            />
            {tables
              .filter(([name]) =>
                name.toLowerCase().includes(search.toLowerCase()),
              )
              .map(([name, v]) => (
                <button
                  key={name}
                  className={
                    'catalog-table ' + (selected?.[0] === name ? 'active' : '')
                  }
                  onClick={() => setChosen(name)}
                >
                  <Table2 size={17} />
                  <span>
                    {name}
                    <small>{v.row_count.toLocaleString()} rows</small>
                  </span>
                </button>
              ))}
            {!tables.length && <Empty title="No scoped tables" />}
          </section>
          <section className="panel catalog-detail">
            {selected ? (
              <>
                <div className="panel-title">
                  <div>
                    <h2>{selected[0]}</h2>
                    <small>
                      {selected[1].row_count.toLocaleString()} rows ·{' '}
                      {selected[1].columns.length} columns
                    </small>
                  </div>
                  {profile.tools.includes('execute_sql') && (
                    <button
                      className="primary"
                      onClick={() => {
                        setResult(null)
                        setSql('SELECT * FROM "' + selected[0] + '" LIMIT 50')
                        setTab('sql')
                      }}
                    >
                      <Terminal size={15} /> Open SQL
                    </button>
                  )}
                </div>
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Column</th>
                        <th>Type</th>
                        <th>Distinct</th>
                        <th>Nulls</th>
                        <th>Sample values</th>
                      </tr>
                    </thead>
                    <tbody>
                      {selected[1].columns.map((c: Row) => (
                        <tr key={c.name}>
                          <td>
                            <code>{c.name}</code>
                          </td>
                          <td>{c.type}</td>
                          <td>{c.distinct_count}</td>
                          <td>{(c.null_rate * 100).toFixed(1)}%</td>
                          <td className="sample-values">
                            {c.values.join(', ')}
                            {!c.values_complete ? ' …' : ''}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <small className="panel-note">
                  Read-only snapshot {manifest.snapshot_id?.slice(0, 12)}
                </small>
              </>
            ) : (
              <Empty title="Select a table" />
            )}
          </section>
        </div>
      ) : (
        <div className="query-workspace">
          <section className="panel query-panel">
            <div className="query-title">
              <span className="query-symbol">
                {tab === 'sql' ? <Terminal size={19} /> : <Sigma size={20} />}
              </span>
              <div>
                <h2>{tab === 'sql' ? 'SQL query' : 'Build a metric query'}</h2>
                <p className="muted">
                  {tab === 'sql'
                    ? 'Read-only access to the scoped data snapshot.'
                    : 'Use a certified business definition.'}
                </p>
              </div>
              <span className="query-scope">
                <ShieldCheck size={15} /> Read only
              </span>
            </div>
            {tab === 'sql' ? (
              <>
                <textarea
                  aria-label="Read-only SQL"
                  className="sql"
                  disabled={a.busy}
                  value={sql}
                  onChange={(e) => {
                    setSql(e.target.value)
                    setResult(null)
                  }}
                  placeholder="SELECT …"
                  spellCheck={false}
                />
                <div className="query-actions">
                  <button
                    className="primary"
                    onClick={execute}
                    disabled={a.busy || !sql.trim()}
                  >
                    <Play size={14} /> {a.busy ? 'Running…' : 'Run query'}
                  </button>
                </div>
              </>
            ) : (
              <>
                <div className="metricform">
                  <label>
                    Metric
                    <Select
                      aria-label="Metric"
                      value={metric}
                      disabled={a.busy}
                      placeholder="Choose a certified metric"
                      menuLabel="Certified metrics"
                      onChange={(e) => {
                        setMetric(e.target.value)
                        setDimension('')
                        setResult(null)
                      }}
                      options={metrics.map((v) => ({
                        value: v.id,
                        label: v.name,
                        description: v.available === false ? v.reason : v.description,
                        disabled: v.available === false,
                        icon: <Sigma size={16} />,
                      }))}
                    />
                  </label>
                  <label>
                    Group by
                    <Select
                      aria-label="Group by"
                      value={dimension}
                      disabled={!m || a.busy}
                      menuLabel="Break down by"
                      onChange={(e) => {
                        setDimension(e.target.value)
                        setResult(null)
                      }}
                      options={[
                        {
                          value: '',
                          label: 'Total',
                          description: 'One aggregate result',
                          icon: <Sigma size={15} />,
                        },
                        ...(m?.allowed_dimensions || []).map((d: string) => ({
                          value: d,
                          label: d
                            .replaceAll('_', ' ')
                            .replace(/^./, (c) => c.toUpperCase()),
                          icon: <Layers size={15} />,
                        })),
                      ]}
                    />
                  </label>
                  <button
                    className="primary run-metric"
                    onClick={execute}
                    disabled={a.busy || !metric || m?.available === false}
                  >
                    <Play size={14} /> {a.busy ? 'Running…' : 'Run query'}
                  </button>
                </div>
                {m && (
                  <div className="metric-definition">
                    <div className="row metric-meta">
                      <Badge status="certified" />
                      <span>
                        <Table2 size={13} /> {m.base_table}
                      </span>
                      {Object.keys(m.default_filters || {}).length > 0 && (
                        <span>
                          {Object.entries(m.default_filters)
                            .map(([k, v]) => k + ' = ' + String(v))
                            .join(' · ')}
                        </span>
                      )}
                    </div>
                    <p>{m.description}</p>
                  </div>
                )}
                {metrics.filter(m => m.available === false).map(m => <p key={m.id} className="notice"><strong>{m.name} unavailable.</strong> {m.reason} Review the metric contract with the steward.</p>)}
                {metricLoaded && !metrics.some(m => m.available !== false) && (
                  <p className="notice">
                    No eligible certified metrics for this agent. Use the
                    catalog or ask a steward to review metric definitions.
                  </p>
                )}
                {!metricLoaded && a.busy && (
                  <Spinner label="Loading certified definitions…" />
                )}
              </>
            )}
          </section>
          <div className="query-result-toolbar">
            <h2>Results</h2>
            {result && sid && <button disabled={a.busy} onClick={() => a.run(() => onDiscuss(sid, result.id))}>Discuss result</button>}
            {history.length > 0 && (
              <label className="history-select">
                <span>
                  <History size={14} /> Recent results
                </span>
                <Select
                  aria-label="Previous results"
                  searchable
                  menuLabel="Query history"
                  value={result?.id || ''}
                  disabled={a.busy}
                  placeholder="Select result"
                  onChange={(e) => {
                    const id = e.target.value
                    if (id)
                      a.run(async () =>
                        setResult(
                          await api('/sessions/' + sid + '/results/' + id),
                        ),
                      )
                  }}
                  options={history.map((r) => ({
                    value: r.id,
                    label:
                      new Date(r.created_at).toLocaleString(undefined, {
                        month: 'short',
                        day: 'numeric',
                        hour: '2-digit',
                        minute: '2-digit',
                      }) +
                      ' · ' +
                      r.row_count +
                      ' rows',
                    description: r.sql,
                    icon: <Clock3 size={15} />,
                  }))}
                />
              </label>
            )}
          </div>
          {result && sid ? (
            <Result
              key={result.id}
              sid={sid}
              result={result}
              editable
              onLearn={
                profile.tools.includes('ontology_create_page') && domains.length
                  ? () => onDetail({ kind: 'learn', sid, result })
                  : undefined
              }
            />
          ) : (
            <div className="panel">
              <Empty
                title="Query results will appear here"
                description="Run a metric or SQL statement to explore the data."
              />
            </div>
          )}
          {resultDefinition && (
            <button
              className="text-button"
              onClick={() =>
                onDetail({
                  kind: 'knowledge',
                  id: resultDefinition.id,
                  item: resultDefinition,
                  asExecuted:
                    !!result?.metric_provenance?.definition_at_execution,
                  sid,
                })
              }
            >
              <BookOpen size={15} /> View metric definition
            </button>
          )}
        </div>
      )}
    </div>
  )
}
