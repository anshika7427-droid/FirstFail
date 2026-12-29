import { browserMode } from './browser'
import {useEffect, useState, type ReactNode} from 'react'
import {Github, ArrowRight, CheckCircle2, CircleX, Layers, Play, ChartNoAxesCombined, ArrowLeft, Eye, EyeOff} from 'lucide-react'
import {api} from './api'
import './welcome.css'

function Preview() {
  const [change, toggle] = useState(false)
  const rows = change ? ['search','profile','checkout','login','new_feature'] :
    ['checkout','login','search','profile','new_feature']
  const times: Record<string, number> = {search:3, profile:5, checkout:4, login:2, new_feature:6}
  return <div className="preview">
    <div className="spread row"><strong>Cycle 06</strong><small>EXAMPLE REPLAY</small></div>
    <div className="goals">{['Any failure','Pass → fail'].map((g,i)=>
      <button key={g} aria-pressed={change===!!i} onClick={()=>toggle(!!i)}>{g}</button>)}</div>
    <small>TIME TO FIRST MATCH</small>
    <div className="readout">{change?3:4} ms <span>of 20 ms</span></div>
    <div className="meter">{rows.map(n=><i key={n} style={{flex:times[n],background:['checkout','search'].includes(n)?'#ff947f':'#6ee1bd'}}/>)}</div>
    {rows.map((n,i)=>{
      const failed = ['checkout','search'].includes(n)
      return <div key={n} className="testLine"><span>0{i+1}</span>
        {failed?<CircleX color="#ff947f"/>:<CheckCircle2 color="#6ee1bd"/>}
        {n}<span>{times[n]} ms</span></div>
    })}
  </div>
}

type User = {username:string}
export function Welcome({children}:{children:(user:string,logout:()=>void)=>ReactNode}) {
  const [github,setGithub]=useState(false)
  const [user,setUser] = useState('')
  const [page,setPage] = useState<'home'|'login'|'signup'>('home')
  const [busy,setBusy] = useState(true)
  const [error,setError] = useState('')
  const [show,reveal] = useState(false)
  const signup = page==='signup'
  function navigate(next:typeof page){
    setError(''); reveal(false); setPage(next)
  }
  useEffect(()=>{
    if(browserMode){setBusy(false);return}
    api<{ready:boolean}>('/github/status').then(r=>setGithub(r.ready)).catch(()=>{})
    api<User>('/auth/me').then(u=>setUser(u.username)).catch(()=>{}).finally(()=>setBusy(false))
    function expire(){setUser(''); navigate('login'); setError('Session expired. Please log in again.')}
    function sync(){location.reload()}
    window.addEventListener('expired',expire)
    window.addEventListener('storage',sync)
    return ()=>{window.removeEventListener('expired',expire);window.removeEventListener('storage',sync)}
  },[])
  function session(name:string){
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
  return <div className="welcome">
    <div className="siteNav">
      <button className="wordmark" onClick={()=>navigate('home')}>
        <svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true">
          <rect width="34" height="34" rx="9" fill="#102c39"/>
          <path d="M8 10h18M8 17h8M8 24h14" stroke="#7ee2c3" strokeWidth="3.5" strokeLinecap="round"/>
          <circle cx="24" cy="17" r="3" fill="#ff947f"/>
        </svg>FirstFail
      </button>
      {browserMode?<button className="dark" onClick={()=>setUser('browser')}>Open workspace</button>:page==='home'?<><button className="plain" onClick={()=>navigate('login')}>Log in</button>
        <button className="dark" onClick={()=>navigate('signup')}>Sign up</button></>:
        <button className="plain" onClick={()=>navigate('home')}><ArrowLeft/> Home</button>}
    </div>
    <div className="hero">
      {page==='home'?<div className="pitch">
        <div className="kicker"><i/> TEST PRIORITIZATION</div>
        <h1>Find failures<br/><em>sooner.</em></h1>
        <p>Run the tests most likely to fail first. FirstFail uses your recent results to order each queue and shows exactly when the first failure appears.</p>
        {browserMode?<><button className="primary" onClick={()=>setUser('browser')}>Launch planner <ArrowRight/></button><p style={{fontSize:14,marginTop:14}}>No login required. Projects are saved in this browser only.</p></>:<div className="row" style={{flexWrap:'wrap'}}>{githubButton}<button className="primary" onClick={()=>navigate('signup')}>Create account <ArrowRight/></button>
        <button className="plain" onClick={()=>navigate('login')}>Log in</button></div>}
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
        <label>Username<input name="username" required autoComplete="username" pattern="[A-Za-z0-9_\-]{3,40}" title="3 to 40 letters, digits, underscores or hyphens"/></label>
        <label>Password<div className="passField"><input name="password" required type={show?'text':'password'} minLength={12} maxLength={256} autoComplete={signup?'new-password':'current-password'}/>
          <button type="button" aria-label={show?'Hide password':'Show password'} onClick={()=>reveal(!show)}>{show?<EyeOff/>:<Eye/>}</button></div></label>
        {signup&&<small>Use at least 12 characters.</small>}
        {error&&<p role="alert">{error}</p>}
        <button className="primary" disabled={busy}>{busy?'Connecting…':signup?'Create account':'Log in'} <ArrowRight/></button>
        <button type="button" className="plain" onClick={()=>navigate(signup?'login':'signup')}>{signup?'Already registered? Log in':'New here? Create an account'}</button>
      </form>}
      <Preview/>
    </div>
    {page==='home'&&<div className="features">
      <div><Layers/><h2>Plan the queue</h2><p>Prioritize any failure or focus on tests that went from passing to failing.</p></div>
      {browserMode?<div><Play/><h2>Bring your results</h2><p>Record a run manually or fill your queue from JSON. Try a sample to see both scheduling goals.</p></div>:<div><Play/><h2>Run from the browser</h2><p>Upload a ZIP or connect GitHub. Run Python, JavaScript and TypeScript tests automatically on every push.</p></div>}
      <div><ChartNoAxesCombined/><h2>Compare cycles</h2><p>Explore failure rates, individual test times and the order of each run.</p></div>
    </div>}
  </div>
}
