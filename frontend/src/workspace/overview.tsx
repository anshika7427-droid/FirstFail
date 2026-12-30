import { useState } from 'react'
import {
  Timer,
  CheckCircle2,
  XCircle,
  Clock3,
  ListOrdered,
  Search,
  Download,
  ChevronRight,
  Flag,
  Info,
  ChartNoAxesColumn,
} from 'lucide-react'
import { type Detail, type Goal, type Test, type Outcome } from '../services/api'
import { Modal } from './forms'

const fmt = (n: number) => n.toLocaleString('en-US', { maximumFractionDigits: 2 })
const ms = (n?: number | null) => n == null ? '—' : n>=1000 ? fmt(n/1000)+' s' : fmt(n)+' ms'
const share = (n: number) => fmt(n) + '%'
const pc = (s: string) => (s === 'pass' ? 'passed' : s === 'fail' ? 'failed' : 'unknown')
function Verdict({ value }: { value: string }) {
  return (
    <span className={'verdict ' + pc(value)}>
      {value === 'pass' ? <CheckCircle2 /> : value === 'fail' ? <XCircle /> : <Clock3 />}
      {value === 'pass' ? 'Pass' : value === 'fail' ? 'Fail' : 'New'}
    </span>
  )
}
type Row = { name: string; item?: Test; outcome?: Outcome }

function Summary({ data, mode, rows }: { data: Detail; mode: Goal; rows: Row[] }) {
  const wait = data.replay[mode],
    total = data.results.reduce((s, r) => s + r.duration_ms, 0)
  const failed = data.results.filter((r) => r.verdict).length,
    passed = data.results.length - failed
  const [hover, show] = useState<Row>()
  const complete = data.status === 'completed'
  const at = wait?.runtime_pct
  if (!complete)
    return (
      <section className="preflight card">
        <span className="badgeIcon">
          <ListOrdered />
        </span>
        <div>
          <h3>{data.status === 'cancelled' ? 'Run cancelled' : 'Your suggested test order is ready'}</h3>
          <p>
            {data.status === 'cancelled'
              ? 'The saved order is read-only. This run added no results to your history.'
              : 'Run the tests in the order below, then choose Record results to save what passed or failed.'}
          </p>
        </div>
        <div className="queueCount">
          {rows.length}
          <small>tests</small>
        </div>
      </section>
    )
  return (
    <div className="metrics">
      <section className="card time">
        <div className="row spread">
          <h3>
            <Timer />
            {!wait
              ? 'Total test time'
              : mode === 'any'
                ? 'First failure'
                : 'First new failure'}
          </h3>
          {wait && <span className="replay">Time to detection</span>}
        </div>
        <div className="statLine">
          {wait && at == null ? (
            <strong className="noMatch">
              {mode === 'any' ? 'All tests passed' : 'No new failures'}
            </strong>
          ) : (
            <>
              <strong>
                {ms(wait?.elapsed_ms ?? total)}
              </strong>
              {wait && <small>of {ms(total)}</small>}
            </>
          )}
          {at != null && <b>{share(at)} of runtime</b>}
        </div>
        {wait ? (
          <>
            <div className="track" aria-label="Tests in queue order, sized by duration">
              {rows.map((r) => (
                <div
                  key={r.name}
                  onMouseEnter={() => show(r)}
                  onMouseLeave={() => show(undefined)}
                  className={r.outcome?.verdict ? 'failBar' : 'passBar'}
                  style={{ flexGrow: r.outcome?.duration_ms }}
                  title={r.name + ' · ' + ms(r.outcome?.duration_ms)}
                />
              ))}
              {at != null && <i className="needle" style={{ left: at + '%' }} />}
            </div>
            <div className="ticklabels">
              <span>0 ms</span>
              <span>{ms(total)}</span>
            </div>
            <div className="caption">
              {hover ? (
                <>
                  <Info />
                  {hover.name} · {hover.outcome?.verdict ? 'Failed' : 'Passed'} in{' '}
                  {ms(hover.outcome?.duration_ms)}
                </>
              ) : at != null ? (
                <>
                  <Flag />
                  <code>{wait.first_test}</code>
                  <span>Test {wait.position} of {rows.length}</span>
                </>
              ) : (
                <>{mode==='any'?'No test failed in this run.':'No previously passing test failed in this run.'}</>
              )}
            </div>
          </>
        ) : (
          <p className="historyNote">
            These results help FirstFail choose the order next time. No order was saved for this run.
          </p>
        )}
      </section>
      <section className="card outcomes">
        <h3>
          <ChartNoAxesColumn />
          Results
        </h3>
        <div className="outcomeBody">
          <div
            className="donut"
            style={{
              background:
                'conic-gradient(var(--pass) 0 ' +
                (100 * passed) / rows.length +
                '%, var(--fail) 0)',
            }}
          >
            <div>
              <strong>{rows.length}</strong>
              <small>{rows.length === 1 ? 'test' : 'tests'}</small>
            </div>
          </div>
          <div className="numbers">
            <div>
              <i className="passBar" />
              Passed <b>{passed}</b>
            </div>
            <div>
              <i className="failBar" />
              Failed <b>{failed}</b>
            </div>
            <div>
              Pass rate <b>{share((100 * passed) / rows.length)}</b>
            </div>
          </div>
        </div>
      </section>
    </div>
  )
}

function RowInfo({ row, mode, close }: { row: Row; mode: Goal; close: () => void }) {
  const t = row.item
  return (
    <Modal title="Test details" close={close}>
      <div className="formBody">
        <code className="testName">{row.name}</code>
        {t && (
          <>
            <p>
              This test is <b>number {t.position}</b> in the list.{' '}
              {mode === 'any' ? 'Previous failures' : 'Previous passes'} come first. Within each
              group, higher scores go first.
            </p>
            {t.runs > 0 ? (
              <>
                <p>This test failed {t.failures} out of the last {t.runs} times. It took {ms(t.estimated_ms)} last time.</p>
                <details><summary>Why did this test run here?</summary>
                <div className="formula">
                  ({t.failures} + 1) ÷ ({t.runs} + 2) ÷ {t.estimated_ms} ms
                </div>
                <p>
                  Priority score <b>{t.priority?.toPrecision(5)}</b>. Shorter tests that fail more often get a higher score. This is based on the last five runs of this test.
                </p></details>
              </>
            ) : (
              <p>No history yet. New tests follow known tests in name order.</p>
            )}
          </>
        )}
        {row.outcome && (
          <p>
            Recorded result · <Verdict value={row.outcome.verdict ? 'fail' : 'pass'} /> in{' '}
            {ms(row.outcome.duration_ms)}
          </p>
        )}
      </div>
    </Modal>
  )
}

export function Overview({ data, mode }: { data: Detail; mode: Goal }) {
  const [query, search] = useState(''),
    [picked, pick] = useState<Row>()
  const results = new Map(data.results.map((r) => [r.name, r]))
  const queue = data.plans[mode]
  const rows: Row[] = queue
    ? queue.map((t) => ({ name: t.name, item: t, outcome: results.get(t.name) }))
    : data.results.map((r) => ({ name: r.name, outcome: r }))
  const [onlyFailed,filterFailed] = useState(false)
  const failures=rows.filter(r=>r.outcome?.verdict===1)
  const filtered = (onlyFailed?failures:rows).filter((r) => r.name.toLowerCase().includes(query.trim().toLowerCase()))
  const match = data.replay[mode]?.first_test
  function download() {
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = data.project + '-cycle-' + data.cycle + '.json'
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 5000)
  }
  const focus=rows.find(r=>r.name===match)??failures[0]
  return (
    <>
      {data.status==='completed'&&<section className={'plainSummary '+(failures.length?'attention':'clearRun')} aria-live="polite">
        {failures.length?<XCircle/>:<CheckCircle2/>}
        <div>
          <h2>{failures.length?rows.length===1?'The test failed':failures.length+' of '+rows.length+' tests failed':rows.length===1?'The test passed':'All '+rows.length+' tests passed'}</h2>
          <p>{focus?<>Start with <b>{focus.name}</b>. {focus.item?.previous==='pass'?'It passed last time.':focus.item?.previous==='fail'?'It also failed last time.':'It failed in this run.'}</>:'Every check passed. Run your tests again after the next change.'}</p>
        </div>
        {focus&&<button className="reviewTest" onClick={()=>pick(focus)}>View test <ChevronRight/></button>}
      </section>}
      <Summary {...{ data, mode, rows }} />
      <section className="card order">
        <div className="row spread tableHead">
          <div>
            <h2>{queue ? 'Test order' : 'Recorded results'} <span>{rows.length}</span></h2>
            {queue&&<p className="orderHint">{mode==='change'?'Tests that passed last time go first to catch new problems.':'Tests that failed last time go first.'} Tests with no history are sorted by name.</p>}
          </div>
          <div className="row tools">
            {!!failures.length&&<button aria-pressed={onlyFailed} onClick={()=>{filterFailed(!onlyFailed);search('')}}>{onlyFailed?'Show all tests':'Show failures only'}</button>}
            <label className="search">
              <Search />
              <input
                aria-label="Search tests"
                type="search"
                placeholder="Search tests"
                value={query}
                onChange={(e) => search(e.target.value)}
              />
            </label>
            <button onClick={download} title="Download run as JSON">
              <Download />
              Export
            </button>
          </div>
        </div>
        <div className={'tableWrap '+(data.status==='completed'?'resultsTable':'plannedTable')}>
          <table>
            <thead>
              <tr>
                {queue && <th className="pos" aria-label="Order">#</th>}
                <th>Test name</th>
                {queue && (
                  <>
                    <th className="previousCell">Last run</th>
                    <th className="frequencyCell" title="Number of failures among the last five appearances">Past failures</th>
                    <th className="estimateCell">Estimate</th>
                  </>
                )}
                {data.status === 'completed' && (
                  <>
                    <th>Duration</th>
                    <th>Outcome</th>
                  </>
                )}
                <th aria-label="Details" />
              </tr>
            </thead>
            <tbody>
              {filtered.map((r) => {
                const t = r.item
                return (
                  <tr key={r.name} onClick={() => pick(r)}>
                    {t && <td className="pos">{String(t.position).padStart(2, '0')}</td>}
                    <td className="testCell">
                      <button className="detailLink" title={r.name}>
                        <code>{r.name}</code>
                        {r.name === match && (
                          <Flag className="firstFlag" aria-label="First match" />
                        )}
                      </button>
                    </td>
                    {t && (
                      <>
                        <td className="previousCell">
                          <Verdict value={t.previous} />
                        </td>
                        <td className="frequencyCell">
                          <div className="row freq" title="Failure count, not chronological order">
                            {t.runs ? (
                              <>
                                <div className="meter">
                                  {Array.from({ length: 5 }, (_, i) => (
                                    <i
                                      className={i < t.failures ? 'bad' : i < t.runs ? 'seen' : ''}
                                      key={i}
                                    />
                                  ))}
                                </div>
                                {t.failures}/{t.runs}
                              </>
                            ) : (
                              '—'
                            )}
                          </div>
                        </td>
                        <td className="estimateCell">{ms(t.estimated_ms)}</td>
                      </>
                    )}
                    {r.outcome && (
                      <>
                        <td className="durationCell">{ms(r.outcome.duration_ms)}</td>
                        <td className="statusCell">
                          <Verdict value={r.outcome.verdict ? 'fail' : 'pass'} />
                        </td>
                      </>
                    )}
                    <td className="arrow">
                      <ChevronRight />
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
        {!filtered.length && <p className="none">No tests match your search.</p>}
        <div className="tableEnd">
          <span>
            {filtered.length} of {rows.length} tests
          </span>
          <span>
            {queue ? 'Select a test for its history and details.' : 'Select a test for its result.'}
          </span>
        </div>
      </section>
      {picked && <RowInfo row={picked} mode={mode} close={() => pick(undefined)} />}
    </>
  )
}
