import { browserMode } from './browser'
import {useEffect, useState, type ReactNode} from 'react'
import {Store, UserRound, ShoppingCart, CreditCard, Timer, ListOrdered, FolderUp, Github, ArrowRight, CheckCircle2, CircleX, ChartNoAxesCombined, ArrowLeft, Eye, EyeOff} from 'lucide-react'
import {api} from './api'
import './welcome.css'

const examples = [
  {title:'Sign in to the shop',seconds:4,icon:UserRound},
  {title:'Add an item to the cart',seconds:6,icon:ShoppingCart},
  {title:'Pay for the order',seconds:2,icon:CreditCard,failed:true},
]

function Preview({smart,sort}:{smart:boolean;sort:(next:boolean)=>void}){
  const order=smart?[2,0,1]:[0,1,2]
  return <section className="demoStage" id="example" aria-label="Interactive test order example">
    <div className="shopDemo">
      <div className="demoHeader">
        <span className="storeMark"><Store/></span>
        <div><strong>Online shop</strong><small>3 checkout tests</small></div>
        <span className="demoTag">Example</span>
      </div>
      <div className="demoSwitch" role="group" aria-label="Compare test orders">
        <button aria-pressed={!smart} onClick={()=>sort(false)}>Original order</button>
        <button aria-pressed={smart} onClick={()=>sort(true)}>With FirstFail</button>
      </div>
      <div aria-live="polite" aria-atomic="true">
        <ol className="demoRows" key={String(smart)}>
          {order.map((i,n)=>{
            const {title,seconds,icon:Symbol,failed}=examples[i]
            return <li key={i} className={failed?'problem':''}>
              <span className="seq">{n+1}</span><Symbol/><b>{title}</b>
              <span className="demoTime">{seconds}s</span>
              <span className="demoResult">{failed?<CircleX/>:<CheckCircle2/>}{failed?'Failed':'Passed'}</span>
            </li>
          })}
        </ol>
        <div className="demoInsight">
          <div className="row spread"><span><Timer/>First problem found</span><strong>{smart?'2':'12'} seconds</strong></div>
          <div className="demoMeter" aria-hidden="true"><i style={{width:smart?'16.667%':'100%'}}/></div>
          <p>{smart?'Payment failed last time, so it runs first. You see the problem 10 seconds earlier.':'Payment runs last. You wait for two passing tests before you see the problem.'}</p>
        </div>
      </div>
    </div>
  </section>
}

function Learn(){
  const steps=[
    [FolderUp,'Bring your project',browserMode?'Start with the sample or type in your test names.':'Upload a ZIP of your code or choose a GitHub repository. Your project needs to include tests.'],
    [ListOrdered,'See what runs first','FirstFail uses up to five past results per test. Quick tests that often fail move up the list. New tests start in name order.'],
    [ChartNoAxesCombined,'Know what to fix',browserMode?'Enter the results you collected. See which test failed first and use that history to plan your next run.':'See which tests passed, open the details of a failure, then run your tests again after making a fix.']
  ] as const
  return <>
    <section className="learnBlock" id="guide">
      <div className="eyebrow">How it works</div>
      <h2>From code to a clear result</h2>
      <div className="guideGrid">{steps.map(([Icon,title,copy],i)=>
        <article key={title}><div><Icon/><span>0{i+1}</span></div><h3>{title}</h3><p>{copy}</p></article>)}</div>
    </section>
    <section className="learnFaq" id="questions">
      <div><div className="eyebrow">Getting started</div><h2>Common questions</h2></div>
      <div>
        <details><summary>What is a software test?</summary><p>A test is a small check that compares what your code does with what you expected. For example, adding a $5 item to an empty cart should make the total $5. If the total stays at $0, the test fails.</p></details>
        <details><summary>Can I try this without a project?</summary><p>Yes. Switch between the two orders in the shop example above. In your workspace, choose “Try a sample” to explore six example runs without uploading any code.</p></details>
        <details><summary>Does changing the order make all tests faster?</summary><p>Changing the order can reveal a problem earlier. In the shop example, all three checks still take 12 seconds in total. You can start investigating payment after just two seconds.</p></details>
        {!browserMode&&<details><summary>What should I upload?</summary><p>A ZIP up to 15 MB with Python, JavaScript or TypeScript tests. Remove passwords, keys and private data first. FirstFail stores your ZIP for reruns until you disconnect it. You can also choose a repository through GitHub.</p></details>}
      </div>
    </section>
    <div className="siteEnd"><strong>FirstFail</strong><a href="#top">Back to top ↑</a></div>
  </>
}

type User = {username:string}
export function Welcome({children}:{children:(user:string,logout:()=>void)=>ReactNode}) {
  const [smart,sort]=useState(true)
  const [github,setGithub]=useState(false)
  const [user,setUser] = useState('')
  const [page,setPage] = useState<'home'|'login'|'signup'>('home')
  const [busy,setBusy] = useState(true)
  const [error,setError] = useState('')
  const [show,reveal] = useState(false)
  const signup = page==='signup'
  function navigate(next:typeof page){
    setError(''); reveal(false); setPage(next); window.scrollTo(0,0)
  }
  useEffect(()=>{
    if(browserMode){setBusy(false);return}
    if(import.meta.env.MODE==='vercel')api<{ready:boolean}>('/github/status').then(r=>setGithub(r.ready)).catch(()=>{})
    api<User>('/auth/me').then(u=>setUser(u.username)).catch(()=>{}).finally(()=>setBusy(false))
    if(new URLSearchParams(location.search).get('github')==='cancelled'){
      navigate('login');setError('GitHub sign-in was cancelled. Try again or sign in with your username.')
      window.history.replaceState(null,'',location.pathname)
    }
    function expire(){setUser(''); navigate('login'); setError('Session expired. Please log in again.')}
    function sync(event:StorageEvent){if(event.key==='ff-session-change')location.reload()}
    window.addEventListener('expired',expire)
    window.addEventListener('storage',sync)
    return ()=>{window.removeEventListener('expired',expire);window.removeEventListener('storage',sync)}
  },[])
  function session(name:string){
    window.scrollTo(0,0)
    sessionStorage.removeItem('ff-project')
    setUser(name); navigate('home')
    localStorage.setItem('ff-session-change',crypto.randomUUID())
  }
  if(user) return children(user,async()=>{
    if(browserMode){setUser('');return}
    try{await api('/auth/logout',{});session('')}
    catch{alert('Logout failed. Check the connection and retry.')}
  })
  const githubButton=github&&<button type="button" className="dark" disabled={busy}
    onClick={()=>location.assign('/api/github/login')}><Github size={18}/>Continue with GitHub</button>
  return <div className="welcome" id="top">
    <div className="siteNav">
      <button className="wordmark" onClick={()=>navigate('home')}>
        <svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true">
          <rect width="34" height="34" rx="9" fill="#102c39"/>
          <path d="M8 10h18M8 17h8M8 24h14" stroke="#7ee2c3" strokeWidth="3.5" strokeLinecap="round"/>
          <circle cx="24" cy="17" r="3" fill="#ff947f"/>
        </svg>FirstFail
      </button>
      {page==='home'&&<div className="navLearn"><a href="#guide">How it works</a><a href="#questions">FAQ</a></div>}
      {browserMode?<button className="dark" onClick={()=>setUser('browser')}>Open workspace</button>:page==='home'?<><button className="plain" onClick={()=>navigate('login')}>Log in</button>
        <button className="dark" onClick={()=>navigate('signup')}>Get started</button></>:
        <button className="plain" onClick={()=>navigate('home')}><ArrowLeft/> Home</button>}
    </div>
    <div className={page==='home'?'hero':'hero authHero'}>
      {page==='home'?<div className="pitch">
        <div className="eyebrow"><span/> Software testing made simple</div>
        <h1>Find out what<br/> broke <em>sooner.<svg viewBox="0 0 250 16" aria-hidden="true"><path d="M4 12Q117 -2 245 8" stroke="currentColor" strokeWidth="6" strokeLinecap="round" fill="none"/></svg></em></h1>
        <p>{browserMode?'Give FirstFail your past test results. It suggests which tests to run first so you can spot a problem sooner.':'Tests check whether your code works as expected. FirstFail runs them for you and uses past results to check likely trouble spots first.'}</p>
        <div className="heroActions">
          <button className="primary" onClick={()=>browserMode?setUser('browser'):navigate('signup')}>{browserMode?'Open workspace':'Get started free'} <ArrowRight/></button>
          {githubButton}
        </div>
        <button className="tryGuide" onClick={()=>{sort(!smart);document.getElementById('example')?.scrollIntoView({block:'nearest'})}}>{smart?'See the original order':'See the FirstFail order'} <ArrowRight/></button>
        <small>Compare the two test orders. No account needed.</small>
      </div>:<form key={page} className="account" onSubmit={async e=>{
        e.preventDefault()
        const data = Object.fromEntries(new FormData(e.currentTarget))
        setBusy(true);setError('')
        try{session((await api<User>('/auth/'+page,data)).username)}
        catch(e){setError((e as Error).message)}
        finally{setBusy(false)}
      }}>
        <h1>{signup?'Create your account':'Welcome back'}</h1>
        <p>{signup?'Keep your projects and test history in a private workspace.':'Log in to your test workspace.'}</p>
        {githubButton}
        {github&&<small>Or use a username and password</small>}
        <label>Username<input name="username" required autoComplete="username" pattern="[A-Za-z0-9_\-]{3,40}" title="3 to 40 letters, digits, underscores or hyphens"/></label>
        {signup&&<small>Choose 3–40 letters, numbers, hyphens or underscores.</small>}
        <label>Password<div className="passField"><input name="password" required type={show?'text':'password'} minLength={12} maxLength={256} autoComplete={signup?'new-password':'current-password'}/>
          <button type="button" aria-label={show?'Hide password':'Show password'} onClick={()=>reveal(!show)}>{show?<EyeOff/>:<Eye/>}</button></div></label>
        {signup&&<small>Use at least 12 characters.</small>}
        {error&&<p role="alert">{error}</p>}
        <button className="primary" disabled={busy}>{busy?'Connecting…':signup?'Create account':'Log in'} <ArrowRight/></button>
        <button type="button" className="plain" onClick={()=>navigate(signup?'login':'signup')}>{signup?'Already registered? Log in':'New here? Create an account'}</button>
      </form>}
      <Preview smart={smart} sort={sort}/>
    </div>
    {page==='home'&&<Learn/>}
  </div>
}
