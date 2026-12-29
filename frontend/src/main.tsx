import { Select } from './Select'
import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Network,
  Menu,
  Plus,
  MessageSquare,
  RefreshCw,
  ChevronRight,
  Bot,
  BriefcaseBusiness,
  Search,
  SlidersHorizontal,
  ChartNoAxesCombined,
  X,
} from 'lucide-react'
import { api } from './api'
import { roles, initialRole, type Role, type Page } from './navigation'
import { ErrorMessage, Spinner, getQuerySession, type Row } from './ui'
import { Analyst } from './Analyst'
import '@fontsource-variable/dm-sans'
import '@fontsource/dm-mono/400.css'
import './style.css'
import './picker.css'
import './workspace.css'
import './product.css'

const Knowledge = lazy(() =>
  import('./Knowledge').then((m) => ({ default: m.Knowledge })),
)
const Documents = lazy(() =>
  import('./Knowledge').then((m) => ({ default: m.Documents })),
)
const Admin = lazy(() => import('./Admin').then((m) => ({ default: m.Admin })))

function App() {
  const [role, setRole] = useState<Role>(initialRole),
    [page, setPage] = useState<Page>(roles[initialRole()].home),
    [health, setHealth] = useState<Row>({}),
    [profiles, setProfiles] = useState<Row[]>([]),
    [manifest, setManifest] = useState<Row>({ tables: {} }),
    [domains, setDomains] = useState<Row[]>([]),
    [profileId, setProfileId] = useState(''),
    [error, setError] = useState(''),
    [loading, setLoading] = useState(true),
    [mobile, setMobile] = useState(false),
    [sessions, setSessions] = useState<Row[]>([]),
    [sessionId, setSessionId] = useState(''),
    [chatBusy, setChatBusy] = useState(false),
    [sessionError, setSessionError] = useState(''),
    [historySearch, setHistorySearch] = useState(''),
    [chatReset, setChatReset] = useState(0)
  const [refreshing, setRefreshing] = useState(false)
  const [historyLoading, setHistoryLoading] = useState(false)
  const consumer = role !== 'studio'
  const epoch = useRef(0)
  async function refresh() {
    setRefreshing(true)
    try {
      const [h, p, m, d] = await Promise.all([
        api('/health'),
        api<Row[]>('/profiles'),
        api('/manifest'),
        api<Row[]>('/domains'),
      ])
      setHealth(h)
      setProfiles(p)
      setManifest(m)
      setDomains(d)
      setProfileId((old) =>
        p.some((x) => x.id === old)
          ? old
          : p.find((x) => x.id === 'commerce')?.id || p[0]?.id || '',
      )
      setError('')
    } catch (e: any) {
      setError(e.message)
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }
  useEffect(() => {
    refresh()
    const timer = setInterval(
      () =>
        api('/health')
          .then(setHealth)
          .catch(() => setHealth({})),
      12000,
    )
    return () => clearInterval(timer)
  }, [])
  useEffect(() => {
    const generation = ++epoch.current
    setSessions([])
    setSessionId('')
    setSessionError('')
    setHistorySearch('')
    if (!consumer || !profileId) {
      setHistoryLoading(false)
      return
    }
    setHistoryLoading(true)
    api<Row[]>('/sessions?profile_id=' + encodeURIComponent(profileId))
      .then((list) => {
        if (epoch.current === generation)
          setSessions(list.filter((s) => s.id !== getQuerySession(profileId)))
      })
      .catch((e) => {
        if (epoch.current === generation) setSessionError(e.message)
      })
      .finally(() => {
        if (epoch.current === generation) setHistoryLoading(false)
      })
  }, [consumer, profileId])
  async function refreshSessions() {
    const generation = epoch.current
    try {
      const list = await api<Row[]>(
        '/sessions?profile_id=' + encodeURIComponent(profileId),
      )
      if (generation === epoch.current) {
        setSessions(list.filter((s) => s.id !== getQuerySession(profileId)))
        setSessionError('')
      }
    } catch (e: any) {
      if (epoch.current === generation) setSessionError(e.message)
    }
  }
  function navigate(p: Page) {
    setPage(p)
    setMobile(false)
  }
  function changeRole(r: Role) {
    if (chatBusy) return
    setRole(r)
    try {
      localStorage.setItem('vhin-workspace-view', r)
    } catch {}
    navigate(roles[r].home)
  }
  function newChat() {
    if (!sessionId) setChatReset((v) => v + 1)
    setSessionId('')
    navigate('Workspace')
  }
  function openAgent(id: string) {
    setProfileId(id)
    changeRole('business')
  }
  const profile = profiles.find((p) => p.id === profileId)
  const nav = roles[role].nav.filter(
    (n) =>
      !(
        role === 'business' &&
        n.page === 'Explorer' &&
        !profile?.tools?.includes('execute_metric')
      ),
  )
  const current = nav.find((n) => n.page === page)
  const visibleSessions = sessions.filter((s) =>
    (s.title || 'New conversation')
      .toLocaleLowerCase()
      .includes(historySearch.trim().toLocaleLowerCase()),
  )
  return (
    <div className={'app workspace-' + role}>
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      {mobile && (
        <div className="mobile-scrim" onClick={() => setMobile(false)} />
      )}
      <aside className={'rail ' + (mobile ? 'rail-open' : '')}>
        <div className="brand">
          <div className="logo">
            <Network size={21} />
          </div>
          <strong>Vhin</strong>
          <button
            className="iconbtn mobile-close"
            aria-label="Close navigation"
            onClick={() => setMobile(false)}
          >
            <X size={18} />
          </button>
        </div>
        <div className="role-field">
          <label htmlFor="role">Workspace</label>
          <Select
            id="role"
            aria-label="Workspace role"
            value={role}
            disabled={chatBusy}
            rich
            menuLabel="Switch workspace"
            onChange={(e) => changeRole(e.target.value as Role)}
            options={[
              {
                value: 'business',
                label: 'Business',
                description: 'Questions and metrics',
                icon: <BriefcaseBusiness size={17} />,
              },
              {
                value: 'analyst',
                label: 'Analysis',
                description: 'Data, SQL and charts',
                icon: <ChartNoAxesCombined size={17} />,
              },
              {
                value: 'studio',
                label: 'Studio',
                description: 'Knowledge and settings',
                icon: <SlidersHorizontal size={17} />,
              },
            ]}
          />
        </div>
        {consumer && (
          <button
            className="primary new-chat"
            disabled={chatBusy || !profile}
            onClick={newChat}
          >
            <Plus size={18} /> New question
          </button>
        )}
        <nav className="railnav" aria-label="Workspace navigation">
          {nav.map(({ page: p, label, icon: Icon }) => (
            <button
              key={p}
              aria-current={page === p ? 'page' : undefined}
              className={page === p ? 'selected' : ''}
              disabled={chatBusy && page !== p}
              onClick={() => navigate(p)}
            >
              <Icon size={17} />
              {label}
            </button>
          ))}
        </nav>
        {consumer && (
          <div className="rail-history">
            <div className="history-title">Conversations</div>
            {sessions.length > 4 && (
              <div className="history-search">
                <Search size={14} />
                <input
                  aria-label="Search conversations"
                  placeholder="Search conversations"
                  value={historySearch}
                  onChange={(e) => setHistorySearch(e.target.value)}
                />
                {historySearch && (
                  <button
                    type="button"
                    className="iconbtn"
                    aria-label="Clear conversation search"
                    onClick={() => setHistorySearch('')}
                  >
                    <X size={13} />
                  </button>
                )}
              </div>
            )}
            <div className="session-list">
              {sessionError && (
                <div className="history-error">
                  <small>Could not load conversations.</small>
                  <button className="text-button" onClick={refreshSessions}>
                    Retry
                  </button>
                </div>
              )}
              {visibleSessions.map((s) => (
                <button
                  key={s.id}
                  className={
                    sessionId === s.id && page === 'Workspace' ? 'active' : ''
                  }
                  disabled={chatBusy}
                  title={s.title || 'New conversation'}
                  aria-current={
                    sessionId === s.id && page === 'Workspace'
                      ? 'page'
                      : undefined
                  }
                  onClick={() => {
                    setSessionId(s.id)
                    navigate('Workspace')
                  }}
                >
                  <MessageSquare size={15} />
                  <span>{s.title || 'New conversation'}</span>
                </button>
              ))}
              {!visibleSessions.length && !sessionError && (
                <small className="history-empty">
                  {historyLoading
                    ? 'Loading conversations…'
                    : historySearch
                      ? 'No matching conversations'
                      : 'Your questions will appear here.'}
                </small>
              )}
            </div>
          </div>
        )}
        <div className="railbottom">
          <span
            className={'status-dot ' + (health.ready ? 'online' : 'offline')}
          />
          <span>
            {health.ready
              ? 'Services ready'
              : loading
                ? 'Connecting…'
                : 'Services unavailable'}
          </span>
          <button
            className="iconbtn"
            aria-label="Refresh services"
            title="Refresh services"
            onClick={refresh}
            disabled={refreshing}
          >
            <RefreshCw size={14} className={refreshing ? 'spin' : ''} />
          </button>
        </div>
      </aside>
      <main className="main" id="main-content">
        <header className="top">
          <div className="row">
            <button
              className="iconbtn mobile-menu"
              aria-label="Open navigation"
              onClick={() => setMobile(true)}
            >
              <Menu size={21} />
            </button>
            <span className="top-parent">{roles[role].label}</span>
            <ChevronRight className="crumb" size={14} />
            <strong>{current?.label}</strong>
          </div>
          {consumer && profiles.length > 0 && (
            <label className="agent-select">
              <span>Data space</span>
              <Select
                aria-label="Data space"
                searchPlaceholder="Search data spaces"
                searchable={profiles.length > 6}
                disabled={chatBusy}
                value={profileId}
                menuLabel="Choose data space"
                className="agent-picker"
                onChange={(e) => {
                  setProfileId(e.target.value)
                  setSessionId('')
                  if (
                    role === 'business' &&
                    !profiles
                      .find((p) => p.id === e.target.value)
                      ?.tools?.includes('execute_metric')
                  )
                    navigate('Workspace')
                }}
                options={profiles.map((p) => ({
                  value: p.id,
                  label: p.name.replace(/ analyst$/i, ''),
                  description: (p.datasets || [])
                    .map((d: string) => d.replaceAll('_', ' '))
                    .join(', '),
                  icon: <Bot size={16} />,
                }))}
              />
            </label>
          )}
        </header>
        <ErrorMessage message={error} />
        <Suspense fallback={<Spinner label="Loading workspace…" />}>
          {loading ? (
            <Spinner label="Connecting to Vhin…" />
          ) : consumer ? (
            <Analyst
              key={profileId + ':' + chatReset}
              business={role === 'business'}
              page={page}
              profile={profile}
              manifest={manifest}
              domains={domains}
              health={health}
              sessionId={sessionId}
              setSessionId={setSessionId}
              refreshSessions={refreshSessions}
              setChatBusy={setChatBusy}
              onExplore={() => navigate('Explorer')}
              onWorkspace={() => navigate('Workspace')}
              onAgents={() => {
                changeRole('studio')
                navigate('Agents')
              }}
              onAnalysis={() => {
                changeRole('analyst')
                navigate(page)
              }}
            />
          ) : page === 'Ontology' || page === 'Documents' ? (
            page === 'Documents' ? (
              <Documents domains={domains} />
            ) : (
              <Knowledge
                domains={domains}
                health={health}
                profiles={profiles}
                refreshBasics={refresh}
              />
            )
          ) : (
            <Admin
              page={page}
              profiles={profiles}
              domains={domains}
              manifest={manifest}
              health={health}
              refresh={refresh}
              openAgent={openAgent}
            />
          )}
        </Suspense>
      </main>
    </div>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
