import {cloud as hosted, githubLogin} from '../services/environment'
import {GoogleButton} from './google'
import { browserMode } from '../services/browser'
import {useEffect, useState, type ReactNode} from 'react'
import {Github, ArrowRight, ArrowLeft, Eye, EyeOff} from 'lucide-react'
import {Landing, AccountHelp} from './Landing'
import {api} from '../services/api'
import {readLink} from './mail'
import './welcome.css'

type User = {username:string; recovery?:string}

export function Backup({code,done}:{code:string;done:()=>void}){
  return <div className="backup">
    <h2>Save your recovery code</h2>
    <p>If you forget your password, use this code to set a new one. Save it in a password manager. You’ll only see it once.</p>
    <code>{code}</code>
    <button type="button" className="primary" onClick={done}>I’ve saved it <ArrowRight/></button>
  </div>
}
export function Welcome({children}:{children:(user:string,logout:()=>void,home:()=>void,mail:boolean)=>ReactNode}) {
  const [provider,configure]=useState<{clientId:string;nonce:string;mail:boolean}>()
  const [link,setLink]=useState(readLink)
  const [notice,inform]=useState('')
  const [user,setUser] = useState('')
  const [landing,showHome]=useState(false)
  const [code,save]=useState('')
  const [email,byEmail]=useState(true)
  const [page,setPage] = useState<'home'|'login'|'signup'|'reset'|'forgot'|'confirm'>(link?'confirm':'home')
  const [busy,setBusy] = useState(true)
  const [error,setError] = useState('')
  const [show,reveal] = useState(false)
  const reset=page==='reset'
  const forgot=page==='forgot'
  const confirm=page==='confirm'
  const setup=confirm&&link?.setup
  function refreshProviders(){
    api<NonNullable<typeof provider>>('/auth/providers').then(configure).catch(()=>{})
  }
  async function google(token:string){
    if(!provider)return
    setBusy(true);setError('')
    try{
      session((await api<User>('/auth/google',{token})).username)
    }catch(e){setError((e as Error).message)}
    finally{setBusy(false)}
  }
  const signup = page==='signup'
  function navigate(next:typeof page){
    if(location.hash)history.replaceState(null,'',location.pathname+location.search)
    setError('');inform('');setLink(null); reveal(false); setPage(next); window.scrollTo(0,0)
  }
  useEffect(()=>{
    if(browserMode){setBusy(false);return}
    if(link)window.history.replaceState(null,'',location.pathname)
    refreshProviders()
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
    showHome(false);setUser(name); navigate('home')
    localStorage.setItem('ff-session-change',crypto.randomUUID())
  }
  function workspace(){
    window.scrollTo(0,0)
    showHome(false)
    if(browserMode)setUser('browser')
    else if(!user)navigate('signup')
  }
  if(code&&user)return <div className="welcome saveScreen"><section className="account"><Backup code={code} done={()=>save('')}/></section></div>
  if(user&&!landing&&!confirm) return children(user,async()=>{
    if(browserMode){setUser('');return}
    try{await api('/auth/logout',{});session('');refreshProviders()}
    catch{alert('Logout failed. Check the connection and retry.')}
  },()=>{navigate("home");showHome(true)},!!provider?.mail)
  const githubButton=!browserMode&&!user&&!confirm&&<a className="githubFF"
    href={githubLogin}
    title={hosted?undefined:'Opens your workspace on firstfail.vercel.app'}><Github/>Continue with GitHub</a>
  return <div className="welcome" id="top">
    <div className="navBand"><div className="wrapFF siteNav" role="navigation" aria-label="Main">
      <button className="wordmark" onClick={()=>navigate('home')}>
        <svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true">
          <rect width="34" height="34" rx="9" fill="#102c39"/>
          <path d="M8 10h18M8 17h8M8 24h14" stroke="#7ee2c3" strokeWidth="3.5" strokeLinecap="round"/>
          <circle cx="24" cy="17" r="3" fill="#ff947f"/>
        </svg>FirstFail
      </button>
      {page==='home'&&<div className="navLearn"><a href="#guide">How it works</a><a href="#example">Try the demo</a><a href="#questions">FAQ</a></div>}
      {browserMode||user?<button className="primary" onClick={workspace}>Open workspace</button>:page==='home'?<><button className="plain" onClick={()=>navigate('login')}>Log in</button>
        <button className="primary" onClick={()=>navigate('signup')}>Get started</button></>:
        <button className="plain" onClick={()=>navigate('home')}><ArrowLeft/> Home</button>}
    </div></div>
    {page==='home'?<Landing workspace={workspace} github={githubButton} signedIn={browserMode||!!user}/>:
    <div className="wrapFF authHero">
      <form key={page} className="account" onSubmit={async e=>{
        e.preventDefault()
        const data = Object.fromEntries(new FormData(e.currentTarget))
        setBusy(true);setError('')
        try{
          if(forgot){
            await api('/auth/forgot',{email:data.username})
            inform('If you verified that address for recovery, look for a FirstFail reset link. Open it to reset your password. Check spam too. The link expires in 30 minutes.')
            return
          }
          if(confirm&&!link?.ticket)throw Error('This link is incomplete. Request another email.')
          const result=confirm?await api<User&{enabled?:boolean}>('/auth/mail-confirm',{...data,ticket:link?.ticket}):await api<User>('/auth/'+page,data)
          if('enabled' in result&&result.enabled){
            setLink(null);inform('Email recovery is ready. You can now reset your password by email.');return
          }
          save(result.recovery||'')
          session(result.username)
        }
        catch(e){setError((e as Error).message)}
        finally{setBusy(false)}
      }}>
        <h1>{confirm?setup||notice?'Verify recovery email':'Choose a new password':forgot?'Forgot password?':reset?'Use a recovery code':signup?'Create your account':'Welcome back'}</h1>
        {notice&&<p role="status">{notice}</p>}
        {!notice&&<>
        <p>{confirm?setup?'Enter your current FirstFail password to enable email recovery.':'This will sign you out on other devices.':forgot?'Enter the address you verified under Account recovery.':reset?'Enter your saved recovery code and choose a new password.':signup?'Keep your projects and test history in a private workspace.':'Log in to your test workspace.'}</p>
        {!confirm&&!forgot&&!reset&&<>
          {provider?.clientId&&<GoogleButton clientId={provider.clientId} nonce={provider.nonce} onToken={google}/>}
          {githubButton}
          {!hosted&&<small>GitHub opens the online workspace. Email and username sign-ins here use this computer’s local accounts.</small>}
          {provider?.clientId&&<small>Returning Google users keep their Google workspace. Use your original sign-in method for existing projects.</small>}
        </>}
        {signup&&<div className="loginChoices">
          <button type="button" aria-pressed={email} onClick={()=>byEmail(true)}>Email</button>
          <button type="button" aria-pressed={!email} onClick={()=>byEmail(false)}>Username</button>
        </div>}
        {confirm&&<label>Confirm your recovery email<input type="email" name="email" maxLength={254} required autoComplete="email"/></label>}
        {!confirm&&<label>{forgot?'Recovery email':signup?email?'Email address':'Username':'Email or username'}
          <input key={String(email)} type={forgot||signup&&email?'email':'text'} name="username" required maxLength={signup&&!email?40:254} autoCapitalize="none" autoComplete="username"/>
        </label>}
        {signup&&<small>{email?'Save your recovery code on the next screen. Keep it somewhere safe.':'Choose 3–40 letters, numbers, hyphens or underscores.'}</small>}
        {reset&&<><label>Recovery code<input name="code" required autoComplete="off" maxLength={128}/></label>
          <small>No code? Use GitHub if you linked it. If you’re still signed in and know your password, open Recovery code in the sidebar.</small></>}
        {!forgot&&<label>{setup?'Current password':reset||confirm?'New password':'Password'}<div className="passField"><input name="password" required type={show?'text':'password'} minLength={12} maxLength={256} autoComplete={signup||reset||confirm&&!setup?'new-password':'current-password'}/>
          <button type="button" aria-label={show?'Hide password':'Show password'} onClick={()=>reveal(!show)}>{show?<EyeOff/>:<Eye/>}</button></div></label>}
        {signup||reset||confirm&&!setup?<small>Use at least 12 characters.</small>:page==='login'&&<button type="button" className="forgot" onClick={()=>navigate(provider?.mail?'forgot':'reset')}>Forgot password?</button>}
        {error&&<p role="alert">{error}</p>}
        <button className="primary" disabled={busy}>{busy?'Connecting…':forgot?'Send reset link':setup?'Verify email':confirm||reset?'Reset password':signup?'Create account':'Log in'} <ArrowRight/></button>
        </>}
        {forgot&&<button type="button" className="plain" onClick={()=>navigate('reset')}>Use a recovery code instead</button>}
        {reset&&provider?.mail&&<button type="button" className="plain" onClick={()=>navigate('forgot')}>Reset by email</button>}
        {confirm&&user?<button type="button" className="plain" onClick={()=>navigate('home')}>Open workspace</button>:
        <button type="button" className="plain" onClick={()=>navigate(signup||reset||forgot||confirm?'login':'signup')}>{reset||forgot||confirm?'Back to log in':signup?'Already registered? Log in':'New here? Create an account'}</button>}
      </form>
      <AccountHelp/>
    </div>}
  </div>
}
