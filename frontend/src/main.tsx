import {cloud} from './services/environment'
import { browserMode } from './services/browser'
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
} from './services/api'
import { Modal, Form, type Action, type Reload } from './workspace/forms'
import { Overview } from './workspace/overview'
import './style.css'
import { ImportPanel } from './workspace/imports'
import { EnableMail } from './auth/mail'
import { Welcome, Backup } from './auth/welcome'
import { Play, LogOut, CircleHelp, House, KeyRound } from 'lucide-react'

const statusIcon = { completed: CheckCircle2, planned: CircleDashed, cancelled: Ban }

type Trend = { cycle: number; tests: number; failed: number; runtime: number }

function App({user,logout,home,mail}:{mail:boolean;user:string;logout:()=>void;home:()=>void}) {
  const [recover,setRecover]=useState(false)
  const [code,save]=useState('')
  const [problem,warn]=useState('')
  const [saving,setSaving]=useState(false)
  function dismiss(){setRecover(false);save('');warn('')}
  const [help, setHelp] = useState(false)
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
  const menuButton=useRef<HTMLButtonElement>(null)
  const closeMenu=useRef<HTMLButtonElement>(null)
  useEffect(()=>{
    if(!menu)return
    const narrow=matchMedia('(max-width: 960px)')
    const dismissWide=()=>{if(!narrow.matches)toggle(false)}
    narrow.addEventListener('change',dismissWide)
    closeMenu.current?.focus()
    return ()=>{
      narrow.removeEventListener('change',dismissWide)
      menuButton.current?.focus()
    }
  },[menu])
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
    if(!browserMode && !cloud) fetch('/config')
      .then((r) => r.json())
      .then((c) => link(c.docs))
      .catch(() => {})
    void refresh()
    function esc(e: KeyboardEvent) {
      if (e.key === 'Escape' && !document.querySelector('dialog[open]')) {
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
        New manual project
      </button>
    ) : pending ? (
      <button
        className="primary"
        onClick={() =>
          detail?.status === 'planned' ? edit('complete') : refresh(slug, cycles[0].cycle)
        }
      >
        <ClipboardList />
        {detail?.status === 'planned' ? 'Record results' : 'View open run'}
      </button>
    ) : (
      <button className="primary" onClick={() => edit('plan')}>
        <Plus />
        Plan a run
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
      <aside aria-label="Workspace navigation" id="workspaceMenu" className={menu ? 'visible' : ''}>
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
            ref={closeMenu} aria-label="Close menu"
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
                  <button key={p.slug} aria-current={p.slug===slug?"true":undefined} onClick={() => refresh(p.slug)}>
                    {p.slug}
                    {p.slug === slug && <Check />}
                  </button>
                ))}
              </div>
              <button onClick={() => action('project')}>
                <Plus />
                New manual project
              </button>
              <button onClick={() => action('sample')}>
                <FlaskConical />
                Try a sample
              </button>
            </div>
          )}
        </div>
        <div className="railHead upper">
          Test runs<span>{cycles.length}</span>
        </div>
        <nav aria-label="Test runs">
          {cycles.map((c) => {
            const Symbol = statusIcon[c.status]
            return (
              <button
                key={c.cycle}
                aria-current={c.cycle === detail?.cycle ? 'page' : undefined}
                title={'Run ' + c.cycle + ' · ' + c.status}
                onClick={() => refresh(slug, c.cycle, mode)}
              >
                <Symbol className={c.status} />
                Run {c.cycle}
                {c.cycle === detail?.cycle && <ChevronRight />}
              </button>
            )
          })}
          {!cycles.length && <small>{busy ? 'Loading…' : 'Your test runs will appear here.'}</small>}
        </nav>
        <div className="railEnd">
          {!browserMode&&<>
            <button onClick={home}><House/>Home</button>
            {!user.startsWith('g.')&&<button onClick={()=>{toggle(false);setRecover(true)}}><KeyRound/>{mail?'Account recovery':'Recovery code'}</button>}
          </>}
          <button className="signout" onClick={logout}><LogOut size={16}/> {browserMode?'Back to home':<span>Log out<small>{user.startsWith('e.')?'Email account':user.startsWith('g.')?'Google account':user}</small></span>}</button>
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
                    ? 'Online storage'
                    : browserMode?'Browser storage':'Local storage'
                  : 'Workspace'}
              </b>
              <small>
                <i className={health ? 'online' : ''} />
                {health ? browserMode?'This device only':'Connected' : busy ? 'Connecting' : 'Unavailable'}
              </small>
            </div>
          </div>
        </div>
      </aside>
      <main inert={menu}>
        <header className="top row spread">
          <div className="row crumbs">
            <button className="mobile icon" ref={menuButton} aria-controls="workspaceMenu" aria-expanded={menu} aria-label="Open menu" onClick={() => toggle(true)}>
              <PanelLeft />
            </button>
            <Layers3 />
            <span>Workspace</span>
            <ChevronRight />
            <b title={slug || undefined}>{slug || 'Projects'}</b>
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
            <button className="helpBtn" aria-label="How to use FirstFail" onClick={()=>setHelp(true)}><CircleHelp/><span>Help</span></button>
            {health && (slug||browserMode) && <MainButton />}
          </div>
        </header>
        <div className="page" aria-busy={busy}>
          {browserMode && <div className="card runbox"><p>Your data stays in this browser. Run tests on your computer, then enter the results here. Download a copy before clearing browser data.</p></div>}
          {health && !browserMode && <ImportPanel sample={()=>edit('sample')} manualProject={()=>edit('project')} key={slug} slug={slug} projects={projects} reload={refresh} pending={pending} cycle={detail?.cycle}/> }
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
          ) : !detail && !slug && !browserMode ? null : !detail ? (
            <div className="empty card">
              <div className="emptyArt">
                <Activity />
              </div>
              <h1>{slug ? 'Plan your first run' : 'Your test workspace'}</h1>
              <p>
                {slug
                  ? 'Enter your test names to get a suggested order. After you run them, record which passed or failed.'
                  : 'Try a sample shop with ready-made results or create a project to plan tests yourself.'}
              </p>
              <div className="row">
                <MainButton />
                <button onClick={() => edit('sample')}>
                  <FlaskConical />
                  Try a sample
                </button>
              </div>
            </div>
          ) : (
            <>
              <div className="row spread title">
                <div>
                  <div className="row headline">
                    <h1>Run {detail.cycle}</h1>
                    <span className={'badge ' + detail.status}>
                      <Icon />
                      {detail.status==='planned'?'Awaiting results':detail.status}
                    </span>
                  </div>
                  <p>
                    {detail.status === 'planned'
                      ? 'Your tests are ready to run.'
                      : detail.status === 'cancelled'
                        ? 'This run was cancelled before results were recorded.'
                        : detail.modes.length
                          ? detail.modes.length>1?'Compare how quickly each order reveals a problem.':detail.modes[0]==='change'?'Looking for tests that used to pass.':'Checking for any failure.'
                          : 'Historical test results'}
                  </p>
                </div>
                <div className="row compact">
                  {detail.modes.length > 1 && (
                    <div className="switch" role="group" aria-label="Which failure to find first">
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
                      Compare another order
                    </button>
                  )}
                </div>
              </div>
              {docs && detail.status === 'planned' && (
                <div className="card runbox">
                  <p>Use Run tests for built-in checks. If you ran these tests elsewhere, choose Record results to add the outcomes.</p>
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
              <Overview
                key={slug + '-' + detail.cycle + '-' + detail.status + mode}
                data={detail}
                mode={mode}
              />
              {trends.length > 1 && (
                <section className="trends" aria-label="Recent test runs">
                  <div>
                    <h3>Failure rate by run</h3>
                    <small>Select a bar to open that run.</small><br/><small>Last {trends.length} completed {trends.length === 1 ? 'run' : 'runs'}</small>
                  </div>
                  <div className="bars">
                    {trends.map(t => {
                      const rate = Math.round(100 * t.failed / t.tests)
                      const label = 'Run ' + t.cycle + ', ' + t.failed + ' of ' + t.tests + ' failed, ' + t.runtime + ' ms'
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
              <div className="row spread foot">
                <span>
                  <FolderOpen />
                  {slug} · {detail.modes.length ? 'Based on up to 5 past runs' : 'Recorded results'}
                </span>
                {detail.status === 'planned' && (
                  <button className="link cancel" onClick={() => edit('cancel')}>
                    <Ban />
                    Cancel run
                  </button>
                )}
                {detail.status !== 'planned' && (
                  <button className="link" onClick={() => edit('project')}>
                    <FolderPlus />
                    New manual project
                  </button>
                )}
              </div>
            </>
          )}
        </div>
      </main>
      {recover&&<Modal title="Account recovery" close={dismiss} busy={saving}>
        {mail&&!code&&<EnableMail/>}
        {code?<div className="formBody"><Backup code={code} done={dismiss}/></div>:<form onSubmit={async e=>{
          e.preventDefault()
          const data=Object.fromEntries(new FormData(e.currentTarget))
          setSaving(true);warn('')
          try{save((await api<{recovery:string}>('/auth/recovery',data)).recovery)}
          catch(e){warn((e as Error).message)}
          finally{setSaving(false)}
        }}>
          <div className="formBody helpText">
            <p>Create a single-use code for Forgot password. This replaces your previous code. If you only use GitHub, recover your account through GitHub.</p>
            <label>Current password<input name="password" type="password" autoComplete="current-password" required minLength={12} maxLength={256}/></label>
            {problem&&<p role="alert">{problem}</p>}
          </div>
          <footer><button className="primary" disabled={saving}>Create recovery code</button></footer>
        </form>}
      </Modal>}
      {help&&<Modal title="How to use FirstFail" close={()=>setHelp(false)}>
        <div className="formBody helpText">
          <h3>1. Choose a project</h3>
          <p>{browserMode?'Try a sample or start a manual project.':'Upload a ZIP or connect GitHub to run tests that are already in your code. Choose Try a sample in the project menu to practice without your own files.'}</p>
          <h3>2. Start a run</h3>
          <p>One run is one round of tests. {browserMode?'':'An import starts a run automatically. '}If you test elsewhere, choose Plan a run, list your tests, then use Record results to save what happened.</p>
          <h3>3. Understand the order</h3>
          <p>Choose Any failure to look at previous failures first. Choose New failures to start with tests that passed last time. FirstFail favors quick tests that often fail within each group.</p>
          <h3>4. Investigate and repeat</h3>
          <p>A failure means a check did not finish as expected. Select a test to review its history. Fix the problem in your code and test again. Use the list of runs to compare results.</p>
        </div>
        <footer><button className="primary" onClick={()=>setHelp(false)}>Got it</button></footer>
      </Modal>}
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
createRoot(document.getElementById('root')!).render(<Welcome>{(user,logout,home,mail)=><App mail={mail} user={user} logout={logout} home={home}/>}</Welcome>)
