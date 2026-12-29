import { Select } from './Select'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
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
  ArrowLeft,
  ChevronRight,
  Copy,
  ChartBar,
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
import { starterQuestionsFor } from './workspaceModel'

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
const QUESTION_LIMIT = 9000
function displayName(value: string) {
  return value.replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase())
}
function ResultTable({
  result,
  business = false,
}: {
  result: Row
  business?: boolean
}) {
  const numeric = (result.columns || []).map((_: string, i: number) => {
    const values = (result.rows || [])
      .map((row: any[]) => row[i])
      .filter((v: any) => v != null)
    return values.length > 0 && values.every((v: any) => typeof v === 'number')
  })
  return (
    <div
      className="table-scroll result-table"
      tabIndex={0}
      aria-label="Query results"
    >
      <table>
        <thead>
          <tr>
            <th scope="col" className="row-number" aria-label="Row number">
              #
            </th>
            {result.columns?.map((c: string, i: number) => (
              <th
                key={c}
                scope="col"
                className={numeric[i] ? 'numeric' : ''}
                title={c}
              >
                {business ? displayName(c) : c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {result.rows?.map((r: any[], i: number) => (
            <tr key={i}>
              <td className="row-number">{i + 1}</td>
              {r.map((v, j) => (
                <td key={j} className={numeric[j] ? 'numeric' : ''}>
                  {v === null ? (
                    <span className="muted" title="Missing value">
                      {business ? '—' : 'NULL'}
                    </span>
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
      {!result.rows?.length && (
        <Empty
          title="No matching rows"
          description="Try a different filter or date range."
        />
      )}
    </div>
  )
}
function Result({
  sid,
  result,
  chart,
  editable = false,
  business = false,
  onLearn,
}: {
  sid: string
  result: Row
  chart?: Row
  editable?: boolean
  business?: boolean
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
  useEffect(() => {
    setSpec(chart)
    if (chart && chart.kind !== 'table') setTab('chart')
  }, [chart])
  const currentTab = business && tab === 'sql' ? 'table' : tab
  const contract = result.metric_provenance?.metric_contract
  const total =
    business &&
    contract &&
    result.row_count === 1 &&
    result.columns?.length === 1 &&
    typeof result.rows?.[0]?.[0] === 'number'
  const metricQuery = result.metric_provenance?.query

  return (
    <section className="result-card">
      <div className="result-head">
        <div className="row">
          <CheckCircle2 className="ok-icon" size={15} />
          <strong>{business ? 'Results' : 'Query result'}</strong>
          <small>
            {result.row_count?.toLocaleString()}{' '}
            {result.row_count === 1 ? 'row' : 'rows'}
            {!business &&
              typeof result.execution_ms === 'number' &&
              ' · ' +
                (result.execution_ms >= 1000
                  ? (result.execution_ms / 1000).toFixed(1) + ' s'
                  : result.execution_ms + ' ms')}
          </small>
        </div>
        <a
          className="result-download"
          title="Download CSV"
          aria-label="Download CSV"
          href={'/api/sessions/' + sid + '/results/' + result.id + '/csv'}
        >
          <Download size={15} /> <span>CSV</span>
        </a>
      </div>
      {result.truncated && (
        <div className="result-limit" role="status">
          Results are limited to the returned rows. Narrow your query to see
          more.
        </div>
      )}
      {!total && (
        <Tabs
          items={[
            { id: 'table', label: 'Table' },
            ...((spec && spec.kind !== 'table') || editable
              ? [{ id: 'chart', label: 'Chart' }]
              : []),
            ...(!business ? [{ id: 'sql', label: 'SQL' }] : []),
          ]}
          value={currentTab}
          onChange={setTab}
        />
      )}
      {result.sanity_warnings?.map((w: string) => (
        <div className="warning" key={w}>
          {w}
        </div>
      ))}
      {total ? (
        <div className="metric-total">
          <span>{contract.name}</span>
          <strong>
            {result.rows[0][0].toLocaleString(undefined, {
              maximumFractionDigits: 10,
            })}
          </strong>
          <small>{contract.description}</small>
          {metricQuery && (
            <small>
              {metricQuery.start || metricQuery.end
                ? [
                    metricQuery.start && 'From ' + metricQuery.start,
                    metricQuery.end && 'Before ' + metricQuery.end,
                  ]
                    .filter(Boolean)
                    .join(' · ')
                : 'All dates in the available data'}
            </small>
          )}
          <details>
            <summary>View data</summary>
            <ResultTable result={result} business={business} />
          </details>
        </div>
      ) : currentTab === 'table' ? (
        <ResultTable result={result} business={business} />
      ) : currentTab === 'sql' ? (
        <div>
          <pre className="sql-code">{result.sql}</pre>
          {result.sql_params?.length > 0 && (
            <>
              <small>Bound parameters (in order)</small>
              <pre className="sql-code">
                {JSON.stringify(result.sql_params, null, 2)}
              </pre>
            </>
          )}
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
                {a.busy ? 'Updating…' : 'Apply'}
              </button>
            </form>
          )}
          <ErrorMessage message={a.error} />
          {spec && spec.kind !== 'table' ? (
            <Chart spec={spec} />
          ) : (
            <Empty
              title="Create a chart"
              description="Choose the chart type and fields, then select Apply."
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
function ChatArtifact({
  sid,
  turn,
  business,
}: {
  sid: string
  turn: Row
  business: boolean
}) {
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
    <Result
      key={result.id}
      sid={sid}
      result={result}
      chart={turn.chart}
      business={business}
    />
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
  kind:
    'sources' | 'knowledge' | 'evidence' | 'activity' | 'correction' | 'learn'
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
  business,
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
  onAnalysis,
}: {
  page: Page
  business: boolean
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
  onAnalysis: () => void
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
    [composerFocus, setComposerFocus] = useState(false),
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
    setDetail(null)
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
  useLayoutEffect(() => {
    const el = input.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = Math.min(el.scrollHeight, 160) + 'px'
  }, [question, pending, page, loading, session?.id])
  async function submit(text = question) {
    const q = text.trim()
    if (
      !q ||
      q.length > QUESTION_LIMIT ||
      !health.providers?.chat ||
      !profile ||
      busy.current ||
      loading
    )
      return
    busy.current = true
    setChatBusy(true)
    setQuestion('')
    setPending(q)
    setStage('Reading your question…')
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
          if (type === 'tool') setStage('Looking up data and sources…')
          if (type === 'result') setStage('Preparing results…')
          if (type === 'error') {
            setError(d.error || 'Could not answer this question.')
            setQuestion(q)
          }
        },
        ctrl.signal,
      )
    } catch (e: any) {
      if (e.name === 'AbortError') {
        setToast(
          'Stopped waiting for the answer. Reopen the conversation to check its status.',
        )
      } else setError(e.message)
      if (e.name !== 'AbortError') setQuestion(q)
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
        title="No data spaces yet"
        description="Create a data space in Studio to ask questions about your data."
      >
        <button className="primary" onClick={onAgents}>
          Open Studio
        </button>
      </Empty>
    )
  const isWelcome = !loading && !pending && !session?.turns?.length
  const starterQuestions = [
    ...(session?.title === 'Discuss query result'
      ? ['Explain the saved query result.']
      : []),
    ...starterQuestionsFor(profile, manifest),
  ].slice(0, 3)
  const composer = (
    <div className={'composer-area ' + (isWelcome ? 'composer-welcome' : '')}>
      <div className="composer-inner">
        <ErrorMessage message={error} />
        {!health.providers?.chat && (
          <div className="notice">
            {business
              ? 'Answers are unavailable right now.'
              : 'Answers are unavailable. Check the chat model configuration.'}{' '}
            {(!business || profile.tools.includes('execute_metric')) && (
              <button className="text-button" onClick={onExplore}>
                {business ? 'Browse metrics' : 'Open data explorer'}
              </button>
            )}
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
            placeholder={
              isWelcome
                ? 'Ask a question about ' +
                  profile.name.replace(/ analyst$/i, '') +
                  '…'
                : 'Ask a follow-up question…'
            }
            maxLength={QUESTION_LIMIT}
            rows={isWelcome ? 2 : 1}
            aria-describedby="composer-hint"
            disabled={!health.providers?.chat || !!pending || loading}
            onFocus={() => setComposerFocus(true)}
            onBlur={() => setComposerFocus(false)}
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
          <div className="composer-toolbar">
            <small id="composer-hint" className="composer-hint">
              {pending
                ? 'Working on your question'
                : question.length >= 8500
                  ? question.length.toLocaleString() + ' / 9,000 characters'
                  : composerFocus
                    ? 'Enter to send · Shift + Enter for a new line'
                    : 'Answers may be inaccurate. Review important results.'}
            </small>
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
                title="Send question (Enter)"
                aria-label="Send question"
                disabled={
                  !question.trim() || loading || !health.providers?.chat
                }
              >
                <ArrowUp size={19} />
              </button>
            )}
          </div>
        </form>
      </div>
    </div>
  )
  return (
    <>
      <div
        className={'chat-view ' + (isWelcome ? 'chat-welcome' : '')}
        hidden={page !== 'Workspace'}
      >
        {!isWelcome && (
          <header className="chat-header">
            <div className="conversation-heading">
              <Network size={18} />
              <h1 title={session?.title || 'New question'}>
                {session?.title && session?.title !== 'New conversation'
                  ? session.title
                  : 'New question'}
              </h1>
            </div>
            {business && !pending && (
              <button
                className="text-button analysis-link"
                onClick={onAnalysis}
              >
                <ChartNoAxesCombined size={16} /> Open in Analysis
              </button>
            )}
            {!business && (
              <button
                className="text-button"
                onClick={onExplore}
                disabled={!!pending || loading}
              >
                <Database size={15} /> Data explorer
              </button>
            )}
          </header>
        )}
        <div className="chat-scroll">
          <div className="chat-inner">
            {loading && !pending ? (
              <Spinner label="Loading conversation…" />
            ) : !session?.turns?.length && !pending ? (
              <div className="welcome">
                <div className="welcome-icon">
                  <Network size={24} />
                </div>
                <h1>
                  {business
                    ? 'What would you like to know?'
                    : 'What would you like to analyze?'}
                </h1>
                <p>
                  {profile.name.replace(/ analyst$/i, '')}
                  {business
                    ? ' data'
                    : ' · ' + profile.datasets.length + ' available tables'}
                </p>
                {composer}
                {starterQuestions.length > 0 && (
                  <div className="starter-section">
                    <h2>Suggested questions</h2>
                    <div className="suggestions">
                      {starterQuestions.map((q) => (
                        <button
                          key={q}
                          disabled={!health.providers?.chat}
                          onClick={() => submit(q)}
                        >
                          <span className="suggestion-icon">
                            {q.includes('policies') ? (
                              <BookOpen size={17} />
                            ) : (
                              <ChartNoAxesCombined size={17} />
                            )}
                          </span>
                          <span className="suggestion-text">{q}</span>
                          <ArrowUpRight
                            className="suggestion-arrow"
                            size={16}
                          />
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                {(!business || profile.tools.includes('execute_metric')) && (
                  <button
                    className="text-button welcome-browse"
                    onClick={onExplore}
                  >
                    <ChartBar size={16} />{' '}
                    {business
                      ? 'Browse business metrics'
                      : 'Browse data and metrics'}{' '}
                    <ChevronRight size={15} />
                  </button>
                )}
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
                        <ChatArtifact
                          sid={session.id}
                          turn={t}
                          business={business}
                        />
                      )}
                      {(t.knowledge?.length > 0 ||
                        t.evidence_ids?.length > 0) && (
                        <button
                          className="sources-button"
                          onClick={() =>
                            setDetail({
                              kind: 'sources',
                              turn: t,
                              sid: session.id,
                            })
                          }
                        >
                          <BookOpen size={16} /> View sources
                          <span className="source-count">
                            {(t.knowledge?.length || 0) +
                              (t.evidence_ids?.length || 0)}
                          </span>
                          <ChevronRight size={15} />
                        </button>
                      )}
                      {(t.unstructured ||
                        t.grounding_status === 'unverified' ||
                        (!t.result_id &&
                          !t.knowledge?.length &&
                          !t.evidence_ids?.length)) && (
                        <small>
                          No verified sources or data results. Review this
                          answer before relying on it.
                        </small>
                      )}
                      {t.answer && (
                        <div className="feedback">
                          <button
                            className="iconbtn"
                            aria-label="Copy answer"
                            title="Copy answer"
                            onClick={async () => {
                              try {
                                await navigator.clipboard.writeText(t.answer)
                                setToast('Answer copied')
                              } catch {
                                setToast('Could not copy the answer')
                              }
                            }}
                          >
                            <Copy size={15} />
                          </button>
                          <button
                            className={
                              'iconbtn ' +
                              (feedbacks[t.id] === 'up' ? 'chosen' : '')
                            }
                            title="Helpful"
                            aria-label="Helpful"
                            aria-pressed={feedbacks[t.id] === 'up'}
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
                            aria-pressed={feedbacks[t.id] === 'down'}
                            onClick={() => vote(t, 'down')}
                          >
                            <ThumbsDown size={15} />
                          </button>
                          {!business && (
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
                          )}
                          {!business && t.trace?.length > 0 && (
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
        {!isWelcome && composer}
      </div>
      <div className="explorer-host" hidden={page !== 'Explorer'}>
        <Explorer
          key={business ? 'business' : 'analysis'}
          business={business}
          active={page === 'Explorer'}
          onBusy={setChatBusy}
          profile={profile}
          manifest={manifest}
          domains={domains}
          sid={querySession}
          ensureSession={ensureQuerySession}
          onDetail={setDetail}
          onDiscuss={async (sid, rid) => {
            const r = await api(
              '/sessions/' + sid + '/results/' + rid + '/discuss',
              {},
            )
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
          business={business}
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
function EvidenceSource({ id, onOpen }: { id: string; onOpen: () => void }) {
  const [info, setInfo] = useState<Row | null>(null)
  useEffect(() => {
    let active = true
    api('/evidence/' + id)
      .then((v) => {
        if (active) setInfo(v)
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [id])
  return (
    <button className="source-row" onClick={onOpen}>
      <FileText size={18} />
      <span>
        <strong>{info?.filename || 'Document evidence'}</strong>
        <small>
          {info
            ? 'Page ' +
              info.page_num +
              (info.element_type ? ' · ' + displayName(info.element_type) : '')
            : 'Open source'}
        </small>
      </span>
      <ChevronRight size={16} />
    </button>
  )
}

function DetailPanel({
  detail,
  business,
  profile,
  health,
  domains,
  onClose,
  onOpen,
}: {
  detail: Detail
  business: boolean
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
    if (
      detail.kind === 'knowledge' &&
      detail.id &&
      !detail.asExecuted &&
      !detail.asCited
    )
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
        detail.kind === 'sources'
          ? 'Sources'
          : detail.kind === 'knowledge'
            ? detail.asExecuted
              ? 'Metric definition at execution'
              : detail.asCited
                ? 'Knowledge cited in this answer'
                : 'Knowledge source'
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
      {detail.turn &&
        (detail.kind === 'knowledge' || detail.kind === 'evidence') && (
          <button
            className="text-button"
            onClick={() =>
              onOpen({ kind: 'sources', turn: detail.turn, sid: detail.sid })
            }
          >
            <ArrowLeft size={15} /> All sources
          </button>
        )}
      {detail.kind === 'sources' ? (
        <div className="source-list">
          <p className="muted source-intro">
            Definitions and document evidence used in this answer.
          </p>
          {detail.turn?.knowledge?.map((i: Row) => (
            <button
              className="source-row"
              key={i.id}
              onClick={() =>
                onOpen({
                  ...detail,
                  kind: 'knowledge',
                  item: i,
                  id: i.id,
                  asCited: true,
                })
              }
            >
              <BookOpen size={18} />
              <span>
                <strong>{i.title}</strong>
                <small>Business definition</small>
              </span>
              <ChevronRight size={16} />
            </button>
          ))}
          {detail.turn?.evidence_ids?.map((id: string) => (
            <EvidenceSource
              key={id}
              id={id}
              onOpen={() => onOpen({ ...detail, kind: 'evidence', id })}
            />
          ))}
        </div>
      ) : detail.kind === 'knowledge' ? (
        item ? (
          <KnowledgeCard
            item={item}
            simple={business}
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
                placeholder="What should the answer say instead?"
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
  business,
  active,
  onBusy,
  profile,
  manifest,
  domains,
  sid,
  ensureSession,
  onDetail,
  onDiscuss,
}: {
  business: boolean
  active: boolean
  onBusy: (busy: boolean) => void
  profile: Row
  manifest: Row
  domains: Row[]
  sid: string
  ensureSession: () => Promise<string>
  onDetail: (d: Detail) => void
  onDiscuss: (sid: string, rid: string) => Promise<void>
}) {
  const [tab, setTab] = useState(business ? 'metric' : 'catalog'),
    [search, setSearch] = useState(''),
    [chosen, setChosen] = useState(''),
    [sql, setSql] = useState(''),
    [result, setResult] = useState<Row | null>(null),
    [metrics, setMetrics] = useState<Row[]>([]),
    [metric, setMetric] = useState(''),
    [dimension, setDimension] = useState(''),
    [history, setHistory] = useState<Row[]>([]),
    [metricLoaded, setMetricLoaded] = useState(false),
    [metricChart, setMetricChart] = useState<Row | undefined>(),
    [metricAttempt, setMetricAttempt] = useState(0)
  const a = useAction()
  useEffect(() => {
    if (active) {
      onBusy(a.busy)
      return () => onBusy(false)
    }
  }, [a.busy, active, onBusy])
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
      list.some((v) => v.id === old && v.available !== false)
        ? old
        : list.find((v) => v.available !== false)?.id || '',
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
  useEffect(() => {
    if (
      business &&
      active &&
      !metricLoaded &&
      !a.busy &&
      profile.tools.includes('execute_metric')
    ) {
      a.run(async () => {
        await getMetrics(await ensureSession())
      })
    }
  }, [business, active, metricAttempt])
  async function changeTab(v: string) {
    if (v !== tab) {
      setResult(null)
      setMetricChart(undefined)
    }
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
      setMetricChart(undefined)
      if (business && dimension && r.row_count > 1 && r.columns?.length >= 2) {
        try {
          setMetricChart(
            await api('/sessions/' + s + '/chart', {
              result_id: r.id,
              kind: 'bar',
              x: r.columns[0],
              y: r.columns[1],
            }),
          )
        } catch {
          /* The table remains available even if charting fails. */
        }
      }
      setHistory(await api('/sessions/' + s + '/results'))
    })
  }
  return (
    <div className={'management explore ' + (business ? 'metric-browser' : '')}>
      <Heading
        title={business ? 'Business metrics' : 'Data explorer'}
        description={
          business
            ? 'View a business metric as a total or compare groups.'
            : profile.name.replace(/ analyst$/i, '') +
              ' · ' +
              tables.length +
              ' available tables'
        }
      />
      {!business && (
        <Tabs
          items={[
            { id: 'catalog', label: 'Data catalog' },
            ...(profile.tools.includes('execute_sql')
              ? [{ id: 'sql', label: 'SQL editor' }]
              : []),
            ...(profile.tools.includes('execute_metric')
              ? [{ id: 'metric', label: 'Metrics' }]
              : []),
          ]}
          value={tab}
          disabled={a.busy}
          onChange={changeTab}
        />
      )}
      <ErrorMessage message={a.error} />
      {business && a.error && !metricLoaded && (
        <button
          className="metric-retry"
          disabled={a.busy}
          onClick={() => setMetricAttempt((x) => x + 1)}
        >
          Retry loading metrics
        </button>
      )}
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
              placeholder="Search tables"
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
            {!tables.length ? (
              <Empty title="No tables in this data space" />
            ) : (
              !tables.some(([name]) =>
                name.toLowerCase().includes(search.toLowerCase()),
              ) && (
                <Empty
                  title="No matching tables"
                  description="Try another table name."
                />
              )
            )}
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
                <h2>
                  {tab === 'sql'
                    ? 'SQL query'
                    : business
                      ? 'Choose a metric'
                      : 'Build a metric query'}
                </h2>
                <p className="muted">
                  {tab === 'sql'
                    ? 'Run a read-only query on the available tables.'
                    : business
                      ? 'View a total or compare a breakdown.'
                      : 'Use a certified business definition.'}
                </p>
              </div>
              {!business && (
                <span className="query-scope">
                  <ShieldCheck size={15} /> Read only
                </span>
              )}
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
                  placeholder={
                    selected
                      ? 'SELECT * FROM "' +
                        selected[0].replaceAll('"', '""') +
                        '" LIMIT 100;'
                      : 'Enter a SELECT statement'
                  }
                  onKeyDown={(e) => {
                    if (
                      e.key === 'Enter' &&
                      (e.ctrlKey || e.metaKey) &&
                      !e.nativeEvent.isComposing &&
                      !a.busy &&
                      sql.trim()
                    ) {
                      e.preventDefault()
                      execute()
                    }
                  }}
                  spellCheck={false}
                />
                <div className="query-actions">
                  <small className="sql-shortcut">
                    Ctrl / ⌘ + Enter to run
                  </small>
                  <button
                    className="primary"
                    onClick={execute}
                    disabled={a.busy || !sql.trim()}
                  >
                    <Play size={14} />{' '}
                    {a.busy
                      ? 'Running…'
                      : business
                        ? 'Show results'
                        : 'Run query'}
                  </button>
                </div>
              </>
            ) : (
              <>
                {business ? (
                  <div className="business-metric-picker">
                    {metrics.length > 9 && (
                      <SearchBox
                        value={search}
                        onChange={setSearch}
                        placeholder="Search metrics"
                      />
                    )}
                    <div
                      className="metric-tiles"
                      role="group"
                      aria-label="Available metrics"
                    >
                      {metrics
                        .filter(
                          (v) =>
                            !search ||
                            (v.name + ' ' + v.description)
                              .toLowerCase()
                              .includes(search.toLowerCase()),
                        )
                        .map((v) => (
                          <button
                            key={v.id}
                            className={
                              'metric-tile ' +
                              (metric === v.id ? 'selected' : '')
                            }
                            aria-pressed={metric === v.id}
                            disabled={a.busy || v.available === false}
                            onClick={() => {
                              setMetric(v.id)
                              setDimension('')
                              setResult(null)
                              setMetricChart(undefined)
                            }}
                          >
                            <span className="tile-icon">
                              <ChartNoAxesCombined size={17} />
                            </span>
                            <span className="tile-content">
                              <strong>{v.name}</strong>
                              <small>
                                {v.available === false
                                  ? v.reason || 'Unavailable in this data space'
                                  : v.description}
                              </small>
                            </span>
                            {metric === v.id && (
                              <CheckCircle2 size={16} className="tile-check" />
                            )}
                          </button>
                        ))}
                    </div>
                    {search &&
                      !metrics.some((v) =>
                        (v.name + ' ' + v.description)
                          .toLowerCase()
                          .includes(search.toLowerCase()),
                      ) && (
                        <Empty
                          title="No matching metrics"
                          description="Try a different metric name."
                        />
                      )}
                    {m && (
                      <div className="metric-breakdown">
                        <div>
                          <label>Break down by</label>
                          <div
                            role="group"
                            aria-label="Metric breakdown"
                            className="breakdown-options"
                          >
                            {['', ...(m.allowed_dimensions || [])].map((d) => (
                              <button
                                key={d}
                                aria-pressed={dimension === d}
                                disabled={a.busy}
                                className={dimension === d ? 'selected' : ''}
                                onClick={() => {
                                  setDimension(d)
                                  setResult(null)
                                  setMetricChart(undefined)
                                }}
                              >
                                {d
                                  ? d
                                      .replaceAll('_', ' ')
                                      .replace(/^./, (c: string) =>
                                        c.toUpperCase(),
                                      )
                                  : 'Total'}
                              </button>
                            ))}
                          </div>
                        </div>
                        <button
                          className="primary run-metric"
                          onClick={execute}
                          disabled={a.busy || !metric || m.available === false}
                        >
                          <Play size={14} />{' '}
                          {a.busy ? 'Loading…' : 'Show results'}
                        </button>
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="metricform">
                    <label>
                      Metric
                      <Select
                        aria-label="Metric"
                        value={metric}
                        disabled={a.busy}
                        placeholder="Choose a metric"
                        menuLabel="Available metrics"
                        searchPlaceholder="Search metrics"
                        searchable
                        onChange={(e) => {
                          setMetric(e.target.value)
                          setDimension('')
                          setResult(null)
                          setMetricChart(undefined)
                        }}
                        options={metrics.map((v) => ({
                          value: v.id,
                          label: v.name,
                          description:
                            v.available === false
                              ? business
                                ? 'Currently unavailable'
                                : v.reason
                              : v.description,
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
                          setMetricChart(undefined)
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
                      <Play size={14} />{' '}
                      {a.busy
                        ? 'Running…'
                        : business
                          ? 'Show results'
                          : 'Run query'}
                    </button>
                  </div>
                )}
                {!business && m && (
                  <div className="metric-definition">
                    {!business && (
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
                    )}
                    <p>{m.description}</p>
                  </div>
                )}
                {!business &&
                  metrics
                    .filter((m) => m.available === false)
                    .map((m) => (
                      <p key={m.id} className="notice">
                        <strong>{m.name} unavailable.</strong> {m.reason} Review
                        the metric contract with the steward.
                      </p>
                    ))}
                {metricLoaded &&
                  !metrics.some((m) => m.available !== false) && (
                    <p className="notice">
                      {business
                        ? 'No metrics are available in this data space.'
                        : 'No eligible certified metrics for this data space.'}
                    </p>
                  )}
                {!metricLoaded && a.busy && (
                  <Spinner label="Loading metrics…" />
                )}
              </>
            )}
          </section>
          <div className="query-result-toolbar">
            <h2>Results</h2>
            {result && sid && (
              <button
                disabled={a.busy}
                onClick={() => a.run(() => onDiscuss(sid, result.id))}
              >
                Discuss result
              </button>
            )}
            {!business && history.length > 0 && (
              <label className="history-select">
                <span>
                  <History size={14} /> Recent results
                </span>
                <Select
                  aria-label="Previous results"
                  searchable
                  menuLabel="Query history"
                  searchPlaceholder="Search previous results"
                  value={result?.id || ''}
                  disabled={a.busy}
                  placeholder="Choose a previous result"
                  onChange={(e) => {
                    const id = e.target.value
                    if (id) {
                      a.run(async () => {
                        const previous = await api(
                          '/sessions/' + sid + '/results/' + id,
                        )
                        setMetricChart(undefined)
                        setResult(previous)
                      })
                    }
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
              chart={metricChart}
              business={business}
              editable={!business}
              onLearn={
                !business &&
                profile.tools.includes('ontology_create_page') &&
                domains.length
                  ? () => onDetail({ kind: 'learn', sid, result })
                  : undefined
              }
            />
          ) : (
            <div className="panel">
              <Empty
                title={
                  business ? 'No results yet' : 'Query results will appear here'
                }
                description={
                  business
                    ? 'Select a metric and choose Show results.'
                    : 'Run a query to see the results here.'
                }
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
