import { useEffect, useState, type ReactNode } from 'react'
import { ArrowRight, ArrowUp, CheckCircle2, CircleX, FolderUp, ListOrdered, FileSearch, ShoppingBag, Play, RotateCcw, CodeXml, Check } from 'lucide-react'
import { Inspector } from './Inspector'
import { browserMode } from '../services/browser'

const tests=[
  {name:'Sign in',duration:4},
  {name:'Add to cart',duration:6},
  {name:'Pay for order',duration:2,failed:true},
]
function Demo(){
  const [smart,sort]=useState(true)
  const [elapsed,tick]=useState(12)
  const [ran,started]=useState(false)
  const order=smart?[2,0,1]:[0,1,2]
  const running=elapsed<12
  const first=smart?2:12
  useEffect(()=>{
    if(!running)return
    const id=setInterval(()=>tick(t=>Math.min(t+1,12)),1000)
    return ()=>clearInterval(id)
  },[running,smart])
  let clock=0
  return <section className="exampleBand" id="example" aria-labelledby="demoTitle">
    <div className="wrapFF exampleLayout">
      <div>
        <div className="eyebrow">Interactive example</div>
        <h2 id="demoTitle">What happens when checkout breaks?</h2>
        <p>Imagine an online shop. Customers can sign in and fill their cart, but payment fails. When would you find out?</p>
        <p>Switch the order and watch the same three tests run. Each run takes 12 seconds in total.</p>
        <button className="primary" onClick={()=>{tick(0);started(true)}} disabled={running}>
          {running?'Running… '+elapsed+'s':ran?<><RotateCcw/>Replay demo</>:<><Play/>Run the demo</>}
        </button>
      </div>
      <div className="shopExample">
        <h3><ShoppingBag/>Online shop <small>3 tests</small></h3>
        <div className="compareFF" role="group" aria-label="Test order">
          {[false,true].map(value=><button key={String(value)} aria-pressed={smart===value} onClick={()=>{if(smart!==value){sort(value);tick(running?0:12)}}}>{value?'With FirstFail':'Original order'}</button>)}
        </div>
        <ol>{order.map((id,n)=>{
          const {name,duration,failed}=tests[id]
          const waiting=elapsed<clock
          clock+=duration
          const done=elapsed>=clock
          return <li key={id} className={done&&failed?'caught':done?'passed':''}><b>{n+1}</b>{name}<small>{duration}s</small>
            <span>{done?(failed?<><CircleX/>Failed</>:<><CheckCircle2/>Passed</>):waiting?'Waiting':'Running…'}</span></li>
        })}</ol>
        <div className="finding" role="status">
          {elapsed>=first?<><strong>Payment failed after {first} seconds</strong>
            {smart?'Payment failed last time, so it ran first. You spotted the problem 10 seconds earlier.':'Payment ran last. Try “With FirstFail” to see how much sooner you could find the problem.'}</>:<><strong>Checking the shop…</strong>Waiting for the payment test to finish.</>}
        </div>
      </div>
    </div>
  </section>
}
const steps=[
  [FolderUp,'Add your project',browserMode?'Enter the tests you run or try the sample project.':'Upload a ZIP or connect GitHub. FirstFail finds the tests already in your project.'],
  [ListOrdered,'Run the checks',browserMode?'Use the suggested order when running your tests.':'FirstFail runs your tests. It uses past results to check likely trouble spots first.'],
  [FileSearch,'See what broke',browserMode?'Record your results and see which test failed first.':'See what passed, open a failed test to read the error, then run it all again after a fix.']
] as const
export function Landing({workspace,github,signedIn}:{workspace:()=>void;github:ReactNode;signedIn:boolean}){
  return <>
    <div className="wrapFF introFF">
      <div className="pitchFF">
        <div className="topicFF"><CodeXml/> Automated testing made simple</div>
        <h1>Catch bugs<br/><em>before users do.</em></h1>
        <p>{browserMode?'Use your past test results to choose what to check first.':'FirstFail runs your project’s tests and shows you what broke. It checks past trouble spots first so you know where to start.'}</p>
        <div className="heroActions">
          <button className="primary" onClick={workspace}>{signedIn?'Open workspace':'Get started free'}<ArrowRight/></button>
          {github}
        </div>
        <a href="#example" className="watchFF"><Play/>Try an example without signing up</a>
      </div>
      <Inspector/>
    </div>
    <section className="guideFF" id="guide">
      <div className="wrapFF">
        <h2>How it works</h2>
        <div className="stepsFF">{steps.map(([Icon,title,copy],i)=><article key={title}>
          <div className="stepIcon"><Icon/><span>{i+1}</span></div>
          <div><h3>{title}</h3><p>{copy}</p></div>
        </article>)}</div>
      </div>
    </section>
    <Demo/>
    <section className="wrapFF faqFF" id="questions">
      <div><div className="eyebrow">Getting started</div><h2>Common questions</h2></div>
      <div>
        <details><summary>What is a test?</summary><p>A test checks whether part of your app works as expected. For example, adding a $5 item to an empty cart should bring the total to $5. If it stays at $0, the test fails.</p></details>
        <details><summary>What if I don’t have tests yet?</summary><p>Choose “Try a sample” in your workspace to explore a shop with six example runs. For your own project, you’ll need to write tests first.</p></details>
        <details><summary>How does FirstFail decide what to check first?</summary><p>On the first run, tests are sorted by name. After that, FirstFail looks at up to five previous results and the time each test took. By default, quick checks that failed recently go near the front.</p></details>
        {!browserMode&&<details><summary>What can I upload?</summary><p>Upload a ZIP up to 15 MB with Python, JavaScript or TypeScript tests. Leave out passwords, private keys and personal data. FirstFail keeps the ZIP for future runs until you replace or disconnect it.</p></details>}
        {!browserMode&&<details><summary>Can I use a private GitHub repository?</summary><p>Yes. Connect GitHub on the hosted site, choose which repositories FirstFail can read, then select a project. New pushes trigger tests even when this page is closed.</p></details>}
      </div>
    </section>
    <div className="wrapFF endFF"><strong>FirstFail</strong><a href="#top">Back to top <ArrowUp/></a></div>
  </>
}

export function AccountHelp(){
  return <div className="helpFF"><Inspector/><h2>Your testing workspace</h2>
    <p><Check/>Try a sample before adding your own code.</p>
    <p><Check/>Keep projects and past results in one place.</p>
    <p><Check/>See what changed after each fix.</p>
  </div>
}
