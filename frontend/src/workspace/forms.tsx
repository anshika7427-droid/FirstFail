import { useEffect, useRef, useState, type ReactNode } from 'react'
import { X, Plus, Check, TriangleAlert, ArrowRight, ListOrdered, FlaskConical } from 'lucide-react'
import {
  api,
  plan,
  record,
  byCycle,
  max,
  goalLabel,
  goals,
  loadSample,
  type Goal,
  type Detail,
} from '../services/api'

export type Action = 'project' | 'plan' | 'complete' | 'cancel' | 'sample' | 'alternate'
export type Reload = (s?: string, c?: number, g?: Goal) => Promise<void>
export function Modal({
  title,
  close,
  busy = false,
  children,
}: {
  title: string
  close: () => void
  busy?: boolean
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const modal = ref.current!
    modal.showModal()
    return () => modal.close()
  }, [])
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={(event) => {
        event.preventDefault()
        if (!busy) close()
      }}
    >
      <header className="row spread">
        <h2>{title}</h2>
        <button type="button" className="icon" aria-label="Close" disabled={busy} onClick={close}>
          <X />
        </button>
      </header>
      {children}
    </dialog>
  )
}
const title: Record<Action, string> = {
  project: 'Create a manual project',
  plan: 'Plan a test run',
  complete: 'Record results',
  cancel: 'Cancel this run?',
  sample: 'Explore an example shop',
  alternate: 'Compare test orders',
}
const submit: Record<Action, string> = {
  project: 'Create project',
  plan: 'Create test order',
  complete: 'Save results',
  cancel: 'Cancel run',
  sample: 'Open sample project',
  alternate: 'Create test order',
}

export function Form({
  builtin,
  kind,
  slug,
  latest,
  detail,
  mode,
  close,
  reload,
}: {
  builtin: boolean
  kind: Action
  slug: string
  latest: number
  detail?: Detail
  mode: Goal
  close: () => void
  reload: Reload
}) {
  const [err, error] = useState(''),
    [busy, working] = useState(false),
    [name, setName] = useState('')
  const [number, changeNumber] = useState(String(latest + 1))
  const [goal, choose] = useState<Goal>(mode)
  const [discovering, discover] = useState(false)
  const [suite, setSuite] = useState('1')
  const [names, setNames] = useState('')
  const queue = detail?.plans[mode] || []
  const testList = names
    .split(/\r?\n/)
    .map((t) => t.trim())
    .filter(Boolean)
  const priorNames = queue.length
    ? queue.map((t) => t.name)
    : detail?.results.map((t) => t.name) || []
  const alternate = mode === 'any' ? 'change' : 'any'
  const [values, update] = useState(() => queue.map(() => ({ verdict: '', ms: '' })))
  const [confirmed, confirm] = useState(false)
  const changed = (i: number, edit: Partial<(typeof values)[number]>) =>
    {
      confirm(false)
      update((v) => v.map((x, j) => (j === i ? { ...x, ...edit } : x)))
    }
  async function importResults(file: File) {
    confirm(false)
    error('')
    working(true)
    try {
      if (file.size > 1000000) throw Error('Choose a JSON file under 1 MB.')
      const data = JSON.parse(await file.text())
      const rows = Array.isArray(data) ? data : data.results
      if (!Array.isArray(rows) || rows.length !== queue.length)
        throw Error('Include exactly one result per queued test.')
      const indexed = new Map(rows.map(r => [r.name, r]))
      update(queue.map(({name}) => {
        const r = indexed.get(name)
        if (!r || ![0, 1].includes(r.verdict) || !Number.isInteger(r.duration_ms)
          || r.duration_ms < 1 || r.duration_ms > max)
          throw Error('Missing or invalid result for ' + name)
        return { verdict: String(r.verdict), ms: String(r.duration_ms) }
      }))
    } catch (e) {
      error(e instanceof Error ? e.message : 'Invalid results file.')
    } finally {
      working(false)
    }
  }
  const cycle = Number(number)
  const validProject = /^[a-z0-9][a-z0-9_-]{0,63}$/.test(name)
  const validPlan =
    Number.isInteger(cycle) &&
    cycle > latest &&
    cycle <= max &&
    testList.length >= 1 &&
    testList.length <= 500 &&
    new Set(testList).size === testList.length &&
    testList.every((t) => t.length <= 240 && !/[\x00-\x1f\x7f]/.test(t))
  const validResults =
    values.length > 0 &&
    values.every((v) => v.verdict !== '' && Number.isInteger(+v.ms) && +v.ms > 0 && +v.ms <= max)
  async function save() {
    working(true)
    error('')
    try {
      if (kind === 'project') {
        await api('/projects', { slug: name })
        await reload(name)
      }
      if (kind === 'sample') {
        const project = await loadSample()
        await reload(project)
      }
      if (kind === 'plan') {
        await plan(slug, cycle, testList, goal)
        await reload(slug, cycle, goal)
      }
      if (kind === 'alternate') {
        await plan(slug, detail!.cycle, priorNames, alternate)
        await reload(slug, detail!.cycle, alternate)
      }
      if (kind === 'complete') {
        await record(
          slug,
          detail!.cycle,
          queue.map((t, i) => ({
            name: t.name,
            duration_ms: +values[i].ms,
            verdict: Number(values[i].verdict),
          })),
        )
        await reload(slug, detail!.cycle, mode)
      }
      if (kind === 'cancel') {
        await api(byCycle(slug, detail!.cycle) + '/cancel', {})
        await reload(slug, detail!.cycle)
      }
      close()
    } catch (e) {
      error((e as Error).message)
      working(false)
    }
  }
  return (
    <Modal title={title[kind]} close={close} busy={busy}>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          if (!busy) void save()
        }}
      >
        <div className="formBody">
          {kind === 'project' && (
            <>
              <p>Use this option to plan tests you run yourself. To have FirstFail run your code, use Upload ZIP or Connect GitHub in the online workspace.</p>
              <label>
                Project name
                <input
                  placeholder="checkout-service"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  maxLength={64}
                  required
                />
              </label>
              <p>
                Start with a lowercase letter or digit. You can also use hyphens and underscores.
                Each project has its own history.
              </p>
            </>
          )}
          {kind === 'sample' && (
            <>
              <div className="sample">
                <FlaskConical size={25} />
                <b>Online shop example</b>
              </div>
              <p>
                Explore six fictional runs in a separate project. Open run 6 and switch between the two test orders to see how quickly each reveals a problem. No code is uploaded.
              </p>
            </>
          )}
          {kind === 'plan' && (
            <>
              <p>List one test per line. FirstFail will suggest an order. This step does not run your code.</p>
              <label>
                Run number
                <input
                  type="number"
                  min={latest + 1}
                  max={max}
                  required
                  value={number}
                  onChange={(e) => changeNumber(e.target.value)}
                />
              </label>
              <fieldset>
                <legend>What do you want to catch first?</legend>
                {goals.map((g) => (
                  <label className={'radio ' + (g === goal ? 'chosen' : '')} key={g}>
                    <input
                      type="radio"
                      name="goal"
                      checked={g === goal}
                      onChange={() => choose(g)}
                    />
                    <span>
                      <b>{goalLabel(g)}</b>
                      <small>
                        {g === 'any'
                          ? 'Check previous failures first. A good starting point if you’re unsure.'
                          : 'Start with tests that passed last time to spot something that just broke.'}
                      </small>
                    </span>
                  </label>
                ))}
              </fieldset>
              <div className="row spread">
                <label htmlFor="names">Test names</label>
                {priorNames.length > 0 && (
                  <button
                    type="button"
                    className="link"
                    onClick={() => setNames(priorNames.join('\n'))}
                  >
                    <ListOrdered size={15} />
                    Reuse run {detail?.cycle} tests
                  </button>
                )}
              </div>
              {builtin && <><div className="suiteTools">
                <select disabled={busy} aria-label="Built-in test suite" value={suite} onChange={e=>setSuite(e.target.value)}>
                  <option value="all">All FirstFail tests</option>
                  {['Replay','Features','Models','Comparison','Planner','Evaluation','API','Dashboard'].map((title,i)=>
                    <option key={title} value={String(i+1)}>{i+1}. {title}</option>)}
                </select>
                <button type="button" disabled={busy} onClick={async()=>{
                  discover(true); working(true); error('')
                  try{
                    const ids=await api<string[]>('/runner/tests')
                    setNames(ids.filter(id=>suite==='all'||id.startsWith('test_phase'+suite+'.')).join('\n'))
                  }catch(e){error((e as Error).message)}
                  finally{discover(false); working(false)}
                }}>{discovering?'Finding tests...':'Load built-in tests'}</button>
              </div>
              <small>Load a suite to run it here, or enter external test names to record manually.</small></>}
              <textarea
                id="names" disabled={busy}
                rows={6}
                placeholder={'checkout\nlogin\nsearch'}
                value={names}
                onChange={(e) => setNames(e.target.value)}
                required
              />
              <small>
                {testList.length} / 500 · One unique name per line, up to 240 characters.
              </small>
              {new Set(testList).size !== testList.length && (
                <p className="error">Remove duplicate test names.</p>
              )}
              {testList.some((s) => s.length > 240 || /[\x00-\x1f\x7f]/.test(s)) && (
                <p className="error">Check for long names or control characters.</p>
              )}
            </>
          )}
          {kind === 'alternate' && (
            <p>
              Add a <b>{goalLabel(alternate)}</b> order to run {detail?.cycle} for the same{' '}
              {queue.length} tests. Both orders will use the same results for comparison.
            </p>
          )}
          {kind === 'cancel' && (
            <p>
              Run {detail?.cycle} will close without results. Its saved test orders remain visible. You
              cannot reopen this run or reuse its number.
            </p>
          )}
          {kind === 'complete' && (
            <>
              <p>
                For each test in run {detail?.cycle}, choose Pass or Fail and enter how long it took. Use whole milliseconds (1 second = 1,000 ms).
              </p>
              <label className="importFile">Alternatively, import a results file (.json)
                <input type="file" accept=".json,application/json" disabled={busy}
                  onChange={e => {
                    const file = e.target.files?.[0]
                    if (file) void importResults(file)
                    e.target.value = ''
                  }} />
                <small>Use name, duration_ms and verdict (0 pass, 1 fail). Review before saving.</small>
              </label>
              <div className="entry">
                <b>Test</b>
                <b>Result</b>
                <b>Time (ms)</b>
              </div>
              {queue.map((t, i) => (
                <div key={t.name} className="entry">
                  <code>{t.name}</code>
                  <span className="entryLabel" aria-hidden="true">Result</span>
                  <span className="entryLabel" aria-hidden="true">Time (ms)</span>
                  <select
                    required
                    aria-label={'Result for ' + t.name}
                    value={values[i].verdict}
                    onChange={(e) => changed(i, { verdict: e.target.value })}
                  >
                    <option value="">Select</option>
                    <option value="0">Pass</option>
                    <option value="1">Fail</option>
                  </select>
                  <input
                    required
                    aria-label={'Duration for ' + t.name}
                    value={values[i].ms}
                    type="number"
                    min={1}
                    max={max}
                    step={1}
                    placeholder="ms"
                    onChange={(e) => changed(i, { ms: e.target.value })}
                  />
                </div>
              ))}
              <label className="agree">
                <input
                  type="checkbox"
                  checked={confirmed}
                  onChange={(e) => confirm(e.target.checked)}
                />
                I’ve checked the results. I won’t be able to edit this run after saving.
              </label>
            </>
          )}
        </div>
        {err && (
          <div className="formError" role="alert">
            <TriangleAlert size={16} />
            {err}
          </div>
        )}
        <footer className="row">
          <button type="button" onClick={close} disabled={busy}>
            {kind === 'cancel' ? 'Keep run' : 'Back'}
          </button>
          <button
            className={kind === 'cancel' ? 'danger' : 'primary'}
            disabled={
              busy ||
              (kind === 'project' && !validProject) ||
              (kind === 'plan' && !validPlan) ||
              (kind === 'complete' && (!confirmed || !validResults))
            }
          >
            {kind === 'project' ? <Plus /> : kind === 'complete' ? <Check /> : <ArrowRight />}
            {discovering ? 'Loading...' : busy ? (kind==='sample'?'Preparing six runs…':'Saving…') : submit[kind]}
          </button>
        </footer>
      </form>
    </Modal>
  )
}
