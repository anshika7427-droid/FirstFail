import { browserMode } from './browser'
import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Plus,
  ChevronsUpDown,
  Boxes,
  BookOpen,
  ArrowUpRight,
  Database,
  Layers3,
  ChevronRight,
  PanelLeft,
  RefreshCw,
  CheckCircle2,
  CircleDashed,
  Ban,
  X,
  FolderPlus,
  FlaskConical,
  TriangleAlert,
  ClipboardList,
  FolderOpen,
  Check,
  Activity,
} from 'lucide-react'
import {
  api,
  list,
  byCycle,
  url,
  goals,
  goalLabel,
  type Goal,
  type Project,
  type Summary,
  type Detail,
  type Health,
} from './api'
import { Form, type Action, type Reload } from './forms'
import { Overview } from './overview'
import './style.css'
import { ImportPanel } from './imports'
import { Welcome } from './welcome'
import { Play, LogOut } from 'lucide-react'

const statusIcon = { completed: CheckCircle2, planned: CircleDashed, cancelled: Ban }

type Trend = { cycle: number; tests: number; failed: number; runtime: number }

function App({user,logout}:{user:string;logout:()=>void}) {
  const [running, setRunning] = useState(false)
  const [runError, setRunError] = useState('')
  const [trends, showTrends] = useState<Trend[]>([])
  const [projects, setProjects] = useState<Project[]>([]),
    [slug, select] = useState('')
  const [cycles, store] = useState<Summary[]>([]),
    [detail, open] = useState<Detail>()
  const [mode, change] = useState<Goal>('any')
  const [health, setHealth] = useState<Health>(),
    [busy, loading] = useState(true),
    [error, fail] = useState('')
  const [modal, edit] = useState<Action>(),
    [menu, toggle] = useState(false),
    [picker, drop] = useState(false)
  const [docs, link] = useState('')
  const version = useRef(0)
  const refresh: Reload = async (project, cycle, goal) => {
    setRunError('')
    const tag = ++version.current
    loading(true)
    fail('')
    toggle(false)
    drop(false)
    try {
      const [db, ps] = await Promise.all([api<Health>('/health'), list<Project>('/projects')])
      const selected = project || sessionStorage.getItem('ff-project')
      const active = ps.find((p) => p.slug === selected)?.slug || ps[0]?.slug || ''
      const [history, recent] = active ? await Promise.all([
        list<Summary>(url(active) + '/cycles'),
        api<Trend[]>(url(active) + '/trends').catch(() => []),
      ]) : [[], []]
      const current = history.find((c) => c.cycle === cycle) || history[0]
      const record = current ? await api<Detail>(byCycle(active, current.cycle)) : undefined
      if (tag !== version.current) return
      setHealth(db)
      setProjects(ps)
      select(active)
      store(history)
      showTrends(recent)
      open(record)
      change(goal && record?.plans[goal] ? goal : (record?.modes[0] ?? 'any'))
      if (active) sessionStorage.setItem('ff-project', active)
    } catch (e) {
      if (tag !== version.current) return
      setHealth(undefined)
      fail((e as Error).message)
    } finally {
      if (tag === version.current) loading(false)
    }
  }
  useEffect(() => {
    if(!browserMode && import.meta.env.MODE!=='vercel') fetch('/config')
      .then((r) => r.json())
      .then((c) => link(c.docs))
      .catch(() => {})
    void refresh()
    function esc(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        toggle(false)
        drop(false)
      }
    }
    document.addEventListener('keydown', esc)
    return () => document.removeEventListener('keydown', esc)
  }, [])
  const Icon = detail ? statusIcon[detail.status] : CircleDashed
  const pending = cycles[0]?.status === 'planned'
  const MainButton = () =>
    !slug ? (
      <button className="primary" onClick={() => edit('project')}>
        <Plus />
        New project
      </button>
    ) : pending ? (
      <button
        className="primary"
        onClick={() =>
          detail?.status === 'planned' ? edit('complete') : refresh(slug, cycles[0].cycle)
        }
      >
        <ClipboardList />
        {detail?.status === 'planned' ? 'Record results' : 'View open cycle'}
      </button>
    ) : (
      <button className="primary" onClick={() => edit('plan')}>
        <Plus />
        New cycle
      </button>
    )
  function action(k: Action) {
    drop(false)
    toggle(false)
    edit(k)
  }
  return (
    <>
      {menu && (
        <div
          className="backdrop"
          onClick={() => {
            toggle(false)
            drop(false)
          }}
        />
      )}
      {picker && <div className="catch" onClick={() => drop(false)} />}
      <aside className={menu ? 'visible' : ''}>
        <div className="brand">
          <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden="true">
            <g stroke="#7ee2c3" strokeWidth="4.4" strokeLinecap="round">
              <path d="M3 7h23M3 16h10M3 25h18" />
            </g>
            <circle cx="23" cy="16" r="3.4" fill="#ff8f78" />
          </svg>
          FirstFail
          <button
            className="mobile icon"
            aria-label="Close menu"
            onClick={() => {
              toggle(false)
              drop(false)
            }}
          >
            <X />
          </button>
        </div>
        <div className="projectSelect">
          <div className="upper">Project</div>
          <button
            className="picker"
            disabled={!health || busy}
            aria-expanded={picker}
            onClick={() => drop(!picker)}
          >
            <Boxes />
            <span>{slug || 'Select project'}</span>
            <ChevronsUpDown />
          </button>
          {picker && (
            <div className="dropdown">
              <div>
                {projects.map((p) => (
                  <button key={p.slug} onClick={() => refresh(p.slug)}>
                    {p.slug}
                    {p.slug === slug && <Check />}
                  </button>
                ))}
              </div>
              <button onClick={() => action('project')}>
                <Plus />
                New project
              </button>
              <button onClick={() => action('sample')}>
                <FlaskConical />
                Load sample
              </button>
            </div>
          )}
        </div>
        <div className="railHead upper">
          Cycle history<span>{cycles.length}</span>
        </div>
        <nav aria-label="Cycle history">
          {cycles.map((c) => {
            const Symbol = statusIcon[c.status]
            return (
              <button
                key={c.cycle}
                aria-current={c.cycle === detail?.cycle ? 'page' : undefined}
                title={'Cycle ' + c.cycle + ' · ' + c.status}
                onClick={() => refresh(slug, c.cycle, mode)}
              >
                <Symbol className={c.status} />
                Cycle {c.cycle}
                {c.cycle === detail?.cycle && <ChevronRight />}
              </button>
            )
          })}
          {!cycles.length && <small>{busy ? 'Loading…' : 'No cycles yet'}</small>}
        </nav>
        <div className="railEnd">
          <button className="signout" onClick={logout}><LogOut size={16}/> {browserMode?'Back to home':'Log out ('+user+')'}</button>
          {docs && <a target="_blank" rel="noreferrer" href={docs}>
            <BookOpen />
            API docs
            <ArrowUpRight />
          </a>}
          <div className="db">
            <Database />
            <div>
              <b>
                {health
                  ? health.database === 'postgresql'
                    ? 'PostgreSQL'
                    : browserMode?'Browser storage':'SQLite'
                  : 'API connection'}
              </b>
              <small>
                <i className={health ? 'online' : ''} />
                {health ? browserMode?'This device only':'Connected' : busy ? 'Connecting' : 'Unavailable'}
              </small>
            </div>
          </div>
        </div>
      </aside>
      <main>
        <header className="top row spread">
          <div className="row crumbs">
            <button className="mobile icon" aria-label="Open menu" onClick={() => toggle(true)}>
              <PanelLeft />
            </button>
            <Layers3 />
            <span>Workspace</span>
            <ChevronRight />
            <b>{slug || 'Projects'}</b>
          </div>
          <div className="row actions">
            <button
              title="Refresh"
              aria-label="Refresh"
              disabled={busy}
              className="icon refresh"
              onClick={() => refresh(slug, detail?.cycle, mode)}
            >
              <RefreshCw className={busy ? 'spin' : ''} />
            </button>
            {health && <MainButton />}
          </div>
        </header>
        <div className="page">
          {browserMode && <div className="card runbox"><p>Browser workspace ? Data stays in this browser. Run tests externally and enter or import results. Export important cycles before leaving this site.</p></div>}
          {health && !browserMode && <ImportPanel key={slug} slug={slug} projects={projects} reload={refresh} pending={pending} cycle={detail?.cycle}/> }
          {error ? (
            <div className="empty card">
              <TriangleAlert />
              <h2>Connection interrupted</h2>
              <p>{error}</p>
              <button onClick={() => refresh(slug, detail?.cycle, mode)}>
                <RefreshCw />
                Retry
              </button>
            </div>
          ) : busy && !health ? (
            <div className="empty">
              <RefreshCw className="spin" />
              Connecting to FirstFail…
            </div>
          ) : !detail ? (
            <div className="empty card">
              <div className="emptyArt">
                <Activity />
              </div>
              <h1>{slug ? 'Plan your first cycle' : 'Your test workspace'}</h1>
              <p>
                {slug
                  ? 'Add the names of your tests. The planner will use results from completed cycles to order future runs.'
                  : 'Create a project for your test suite, or try both scheduling modes with a separate sample project.'}
              </p>
              <div className="row">
                <MainButton />
                <button onClick={() => edit('sample')}>
                  <FlaskConical />
                  Load sample
                </button>
              </div>
            </div>
          ) : (
            <>
              <div className="row spread title">
                <div>
                  <div className="row headline">
                    <h1>Cycle {detail.cycle}</h1>
                    <span className={'badge ' + detail.status}>
                      <Icon />
                      {detail.status}
                    </span>
                  </div>
                  <p>
                    {detail.status === 'planned'
                      ? 'Test order based on earlier cycles'
                      : detail.status === 'cancelled'
                        ? 'Saved queue without execution results'
                        : detail.modes.length
                          ? 'Replay of the saved test order'
                          : 'Historical test results'}
                  </p>
                </div>
                <div className="row compact">
                  {detail.modes.length > 0 && (
                    <div className="switch" role="group" aria-label="Scheduling goal">
                      {goals
                        .filter((g) => detail.plans[g])
                        .map((g) => (
                          <button key={g} aria-pressed={g === mode} onClick={() => change(g)}>
                            {goalLabel(g)}
                          </button>
                        ))}
                    </div>
                  )}
                  {detail.status === 'planned' && detail.modes.length < 2 && (
                    <button onClick={() => edit('alternate')}>
                      <Plus />
                      Add queue
                    </button>
                  )}
                </div>
              </div>
              {docs && detail.status === 'planned' && (
                <div className="card runbox">
                  <p>Run the selected FirstFail queue locally and save its results permanently. For external tests, use Record results.</p>
                  <button className="primary" disabled={running || busy} onClick={async()=>{
                    setRunning(true); setRunError('')
                    try {
                      await api(byCycle(slug,detail.cycle)+'/run?mode='+mode,{})
                      await refresh(slug,detail.cycle,mode)
                    } catch(e){setRunError((e as Error).message)}
                    finally{setRunning(false)}
                  }}>{running?<RefreshCw className="spin"/>:<Play/>}{running?'Running tests...':'Run tests'}</button>
                  {runError && <div className="runnerError" role="alert">{runError}</div>}
                </div>
              )}
              {trends.length > 0 && (
                <section className="trends" aria-label="Recent completed cycles">
                  <div>
                    <h3>Failure rate</h3>
                    <small>Last {trends.length} completed {trends.length === 1 ? 'cycle' : 'cycles'}</small>
                  </div>
                  <div className="bars">
                    {trends.map(t => {
                      const rate = Math.round(100 * t.failed / t.tests)
                      const label = 'Cycle ' + t.cycle + ', ' + t.failed + ' of ' + t.tests + ' failed, ' + t.runtime + ' ms'
                      return <button key={t.cycle} title={label} aria-label={label}
                        aria-current={detail.cycle === t.cycle}
                        onClick={() => refresh(slug, t.cycle, mode)}>
                        {rate}%
                        <span><i style={{height: (100 * t.failed / t.tests) + '%'}} /></span>
                        <b>#{t.cycle}</b>
                      </button>
                    })}
                  </div>
                </section>
              )}
              <Overview
                key={slug + '-' + detail.cycle + '-' + detail.status + mode}
                data={detail}
                mode={mode}
              />
              <div className="row spread foot">
                <span>
                  <FolderOpen />
                  {slug} · {detail.modes.length ? 'Five-run planner' : 'History import'}
                </span>
                {detail.status === 'planned' && (
                  <button className="link cancel" onClick={() => edit('cancel')}>
                    <Ban />
                    Cancel cycle
                  </button>
                )}
                {detail.status !== 'planned' && (
                  <button className="link" onClick={() => edit('project')}>
                    <FolderPlus />
                    New project
                  </button>
                )}
              </div>
            </>
          )}
        </div>
      </main>
      {modal && (
        <Form
          builtin={!!docs}
          kind={modal}
          slug={slug}
          detail={detail}
          latest={cycles[0]?.cycle || 0}
          mode={mode}
          close={() => edit(undefined)}
          reload={refresh}
        />
      )}
    </>
  )
}
createRoot(document.getElementById('root')!).render(<Welcome>{(user,logout)=><App user={user} logout={logout}/>}</Welcome>)
