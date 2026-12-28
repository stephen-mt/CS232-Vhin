import { Select } from './Select'
import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Network,
  Menu,
  Plus,
  MessageSquare,
  RefreshCw,
  ChevronRight,
  Bot,
  Database,
  ShieldCheck,
  ChartNoAxesCombined,
  X,
} from 'lucide-react'
import { api } from './api'
import { roles, initialRole, type Role, type Page } from './navigation'
import { ErrorMessage, Spinner, getQuerySession, type Row } from './ui'
import { Analyst } from './Analyst'
import { Knowledge, Documents } from './Knowledge'
import { Admin } from './Admin'
import '@fontsource-variable/dm-sans'
import '@fontsource/dm-mono/400.css'
import './style.css'
import './picker.css'
import './workspace.css'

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
    [sessionError, setSessionError] = useState('')
  const epoch = useRef(0)
  async function refresh() {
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
        p.some((x) => x.id === old) ? old : p[0]?.id || '',
      )
      setError('')
    } catch (e: any) {
      setError(e.message)
    } finally {
      setLoading(false)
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
    if (role !== 'analyst' || !profileId) return
    api<Row[]>('/sessions?profile_id=' + encodeURIComponent(profileId))
      .then((list) => {
        if (epoch.current === generation)
          setSessions(list.filter((s) => s.id !== getQuerySession(profileId)))
      })
      .catch((e) => {
        if (epoch.current === generation) setSessionError(e.message)
      })
  }, [role, profileId])
  async function refreshSessions() {
    const generation = epoch.current
    try {
      const list = await api<Row[]>(
        '/sessions?profile_id=' + encodeURIComponent(profileId),
      )
      if (generation === epoch.current)
        setSessions(list.filter((s) => s.id !== getQuerySession(profileId)))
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
    localStorage.setItem('vhin-role', r)
    navigate(roles[r].home)
  }
  function newChat() {
    setSessionId('')
    navigate('Workspace')
  }
  function openAgent(id: string) {
    setProfileId(id)
    changeRole('analyst')
  }
  const profile = profiles.find((p) => p.id === profileId)
  const current = roles[role].nav.find((n) => n.page === page)
  return (
    <div className="app">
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
                value: 'analyst',
                label: roles.analyst.label,
                description: 'Ask and explore data',
                icon: <ChartNoAxesCombined size={17} />,
              },
              {
                value: 'steward',
                label: roles.steward.label,
                description: 'Curate shared knowledge',
                icon: <Database size={17} />,
              },
              {
                value: 'admin',
                label: roles.admin.label,
                description: 'Manage agents and quality',
                icon: <ShieldCheck size={17} />,
              },
            ]}
          />
        </div>
        <nav className="railnav" aria-label="Workspace navigation">
          {roles[role].nav.map(({ page: p, label, icon: Icon }) => (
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
        {role === 'analyst' && (
          <>
            <div className="rail-history">
              <div className="history-title">
                <span>Conversations</span>
              </div>
              <button
                className="new-chat"
                disabled={chatBusy || !profile}
                onClick={newChat}
              >
                <Plus size={16} /> New conversation
              </button>
              <div className="session-list">
                {sessionError && <small>{sessionError}</small>}
                {sessions.map((s) => (
                  <button
                    key={s.id}
                    className={
                      sessionId === s.id && page === 'Workspace' ? 'active' : ''
                    }
                    disabled={chatBusy}
                    title={s.title}
                    onClick={() => {
                      setSessionId(s.id)
                      navigate('Workspace')
                    }}
                  >
                    <MessageSquare size={15} />
                    <span>{s.title || 'New conversation'}</span>
                  </button>
                ))}
                {!sessions.length && !sessionError && (
                  <small className="history-empty">No conversations yet</small>
                )}
              </div>
            </div>
          </>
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
          >
            <RefreshCw size={14} />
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
          {role === 'analyst' && profiles.length > 0 && (
            <label className="agent-select">
              <span>Agent</span>
              <Select
                aria-label="Agent profile"
                disabled={chatBusy}
                value={profileId}
                menuLabel="Available agents"
                className="agent-picker"
                onChange={(e) => {
                  setProfileId(e.target.value)
                  setSessionId('')
                }}
                options={profiles.map((p) => ({
                  value: p.id,
                  label: p.name,
                  description: p.description || (p.domains || []).join(', '),
                  icon: <Bot size={16} />,
                }))}
              />
            </label>
          )}
        </header>
        <ErrorMessage message={error} />
        {loading ? (
          <Spinner label="Connecting to Vhin…" />
        ) : role === 'analyst' ? (
          <Analyst
            key={profileId}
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
            onAgents={() => changeRole('admin')}
          />
        ) : role === 'steward' ? (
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
      </main>
    </div>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
