import {cloud} from '../services/environment'
import { Inspector } from '../auth/Inspector'
import { useEffect, useState } from 'react'
import { ArrowRight, FlaskConical, ClipboardList, Github, FolderUp, Play, LoaderCircle, Archive, Plus } from 'lucide-react'
import { api, url, type Project } from '../services/api'
import { Modal, type Reload } from './forms'

type Repo = {repo:string;id:string;installation:string;page:number;private:boolean}
type GithubAccess = {linked:boolean;login:string;install:string;installations:{id:string;name:string}[]}
type Source = {
  managed?:boolean
  webhook?:{waiting:number;confirmed:boolean;state:string;revision:string;cycle:number}|null
  authenticated:boolean; repo:string; revision:string; cycle:number; auto:boolean; failures:Record<string,string>; error:string
}

async function encode(file:Blob) {

  const bytes = new Uint8Array(await file.arrayBuffer())
  let raw=''
  for(let i=0;i<bytes.length;i+=16384) raw+=String.fromCharCode(...bytes.subarray(i,i+16384))
  return btoa(raw)
}

async function upload(file:File){
  if(!file.size || file.size>15000000)throw Error('Choose a ZIP up to 15 MB.')
  if(file.size<=3000000)return {archive:await encode(file)}
  let ticket=''
  for(let i=0;i<file.size;i+=3000000){
    const data=await encode(file.slice(i,i+3000000))
    ticket=(await api<{ticket:string}>('/uploads',{data,number:i/3000000,ticket})).ticket
  }
  return {ticket}
}

export function ImportPanel({slug,projects,reload,pending,cycle,sample,manualProject}:{
  sample:()=>void; manualProject:()=>void
  slug:string; projects:Project[]; reload:Reload; pending:boolean; cycle?:number
}) {
  const [access,setAccess]=useState<GithubAccess|null>(null)
  const [manual,setManual]=useState(!cloud)
  const [repos,setRepos]=useState<Repo[]>([])
  const [selected,choose]=useState<Repo>()
  const [loading,load]=useState(false)
  const [secret,setSecret]=useState('')
  const [verified,verify] = useState('')
  const [checking,check] = useState(false)
  const [source,setSource]=useState<Source|null>(null)
  const [open,show]=useState(false)
  const [git,selectGit]=useState(false)
  const [name,setName]=useState('')
  const [busy,wait]=useState(false)
  const [error,fail]=useState('')
  const [nonce,update]=useState(0)
  const path=url(slug)+'/source'
  useEffect(()=>{
    if(!slug)return
    let active=true
    async function check(){
      try {
        const info=await api<Source|null>(path)
        if(active)setSource(info)
      }catch(e){if(active)fail((e as Error).message)}
    }
    void check()
    const timer=setInterval(async()=>{
      if(document.hidden)return
      try{
        if(cloud && source?.auto && !source.webhook){
          const r=await api<{cycle:number}|null>(path+'/sync',{})
          if(active && r)await reload(slug,r.cycle)
        }
        if(active)await check()
      }catch(e){if(active)fail((e as Error).message)}
    },source?.webhook?60000:300000)
    return ()=>{active=false;clearInterval(timer)}
  },[path,cycle,nonce,source?.auto,!!source?.webhook])
  useEffect(()=>{
    if(!open||!git||manual)return
    let active=true
    async function fetchRepos(){
      load(true);setRepos([]);choose(undefined);fail('')
      try{
        const a=await api<GithubAccess>('/github/repos')
        if(active)setAccess(a)
        for(const install of a.installations||[]){
          for(let page=1;active;page++){
            const result=await api<{repos:Repo[]}>('/github/repos?installation='+install.id+'&page='+page)
            if(active)setRepos(rows=>[...rows,...result.repos])
            if(result.repos.length<100)break
          }
        }
      }catch(e){if(active)fail((e as Error).message)}
      finally{if(active)load(false)}
    }
    void fetchRepos()
    return ()=>{active=false}
  },[open,git,manual])
  useEffect(()=>{
    const state=new URLSearchParams(location.search).get('github')
    if(cloud && (state==='installed'||state==='connected')){
      window.history.replaceState(null,'',location.pathname)
      start(true)
    }
  },[])
  function start(github:boolean){
    setManual(!cloud);choose(undefined);setAccess(null)
    verify('');selectGit(github);setName('');fail('');show(true)
  }
  async function run(task:()=>Promise<void>){
    fail('');wait(true)
    try{await task();show(false);update(v=>v+1)}
    catch(e){fail((e as Error).message)}
    finally{wait(false)}
  }
  const exists=projects.some(p=>p.slug===name)
  const warning=error&&<div className="importWarning" role="alert">{error}
    {error.includes('No test files')&&<p>Include a test file such as test_login.py or cart.test.js and try again.</p>}
    {error.includes('GitHub')&&git&&!manual&&<button type="button" onClick={()=>location.assign('/api/github/link')}>Reconnect GitHub</button>}
  </div>
  return <>
    {!slug?<section className="startHere">
      <div className="welcomeProject">
        <div><div className="eyebrow">Your workspace</div>
          <h1>Start your first test run</h1>
          <p>FirstFail runs tests already in your project. If you’re just exploring, open the sample to see how to read the results.</p>
        </div>
        <Inspector/>
      </div>
      <div className="startPaths">
        <button onClick={sample}><FlaskConical/><strong>Try a sample</strong>
          <span>Explore six test runs from an online shop. No files needed.</span>
          <b>View sample <ArrowRight/></b></button>
        <button onClick={()=>start(false)}><FolderUp/><strong>Upload a ZIP</strong>
          <span>Choose a project with Python, JavaScript or TypeScript tests. We’ll run them right away.</span>
          <b>Choose a ZIP <ArrowRight/></b></button>
        <button onClick={()=>start(true)}><Github/><strong>Connect GitHub</strong>
          <span>{cloud?'Choose a repository to test automatically whenever you push new code.':'Enter the address of a GitHub project to run its tests on this computer.'}</span>
          <b>{cloud?'Choose repository':'Add repository'} <ArrowRight/></b></button>
      </div>
      <div className="manualStart"><ClipboardList/><div><strong>Already running tests yourself?</strong>
        <p>Type in test names and results to work out which checks to run first next time.</p></div>
        <button onClick={manualProject}>Create a manual project</button></div>
    </section>:<section className="sourcePanel card">
      <div className="sourceBar">
        <div className="sourceTitle">
          {source?.repo?<Github/>:source?<Archive/>:<FolderUp/>}
          <div><b>{source?.repo || (source?'Uploaded project':'Add code for automatic tests')}</b>
            <p>{source? ('Last run · #'+source.cycle+(source.repo?' · '+source.revision.slice(0,7)+(source.managed?(source.auto?' · Automatic tests on':' · Automatic tests paused'):''):'')):'Upload your project or select a repository.'}</p>
          </div>
        </div>
        {source && <button className="primary" disabled={busy||pending} onClick={()=>run(async()=>{
          const r=await api<{cycle:number}>(path+'/run',{})
          await reload(slug,r.cycle)
        })}>{busy?<LoaderCircle className="spin"/>:<Play/>}{busy?'Running...':'Run again'}</button>}
        {source?<button disabled={busy} onClick={()=>start(false)}><Plus/>Import project</button>:<>
          <button onClick={()=>start(false)}><FolderUp/>Upload ZIP</button>
          <button onClick={()=>start(true)}><Github/>Connect GitHub</button>
        </>}
      </div>
      {pending&&source&&<p>Finish or cancel the open run before starting another one.</p>}
      {!!source?.webhook?.waiting&&<p role="status">{source.webhook.waiting} push {source.webhook.waiting===1?'is':'events are'} waiting or running. Saved pushes stay in the queue if a worker stops.</p>}
      {source&&<details className="connectionSettings">
        <summary>{source.repo?'GitHub settings':'Upload settings'}</summary>
        <div>
      {source?.authenticated&&<small>Connected with an encrypted GitHub token</small>}
      {source?.managed&&<div className="pushSetup">
        <strong>{source.auto?'GitHub push tests enabled':'GitHub push tests paused'}</strong>
        <p>{source.webhook?.state?'Latest push '+source.webhook.revision.slice(0,8)+' / '+source.webhook.state:'GitHub App connected. No manual webhook required.'}</p>
      </div>}
      {cloud&&source?.repo&&!source.managed&&<details className="pushSetup"><summary>Set up automatic tests when this page is closed</summary>
        <strong>Run on every branch push</strong>
        <p>{source.webhook?.confirmed?'Webhook connected. Tests run even when FirstFail is closed.':
          'Configure a GitHub webhook once to run tests even when FirstFail is closed.'}</p>
        {source.webhook?.state&&<p>Latest push {source.webhook.revision.slice(0,8)} / {source.webhook.state}</p>}
        <button disabled={busy} onClick={()=>void run(async()=>{
          if(source.webhook&&!window.confirm('Replace your webhook secret? Update GitHub with the new secret to resume runs.'))return
          setSecret((await api<{secret:string}>(path+'/webhook',{})).secret)
        })}>{source.webhook?'Rotate webhook secret':'Set up push tests'}</button>
        {secret&&<div>
          <p>In <a href={'https://github.com/'+source.repo+'/settings/hooks'} target="_blank" rel="noreferrer">GitHub webhook settings</a>, add or edit a webhook. Choose application/json, keep SSL verification on and select only push events.</p>
          <label>Payload URL<input readOnly onFocus={e=>e.target.select()} value={location.origin+'/api/hooks/github/'+slug}/></label>
          <label>Secret (shown once)<input readOnly type="password" onFocus={e=>e.target.select()} value={secret}/></label>
          <button onClick={()=>void navigator.clipboard.writeText(secret).catch(()=>fail('Select and copy the secret manually.'))}>Copy secret</button>
          <button onClick={()=>{setSecret('');update(v=>v+1)}}>Done</button>
        </div>}
        {source.webhook?.state==='failed'&&<p>Open GitHub webhook settings and redeliver the failed push to retry.</p>}
        {source.webhook&&<small>Disabling runs or replacing the source invalidates this webhook. Remove it in GitHub too.</small>}
      </details>}
      {source&&<button className="link disconnect" disabled={busy} onClick={()=>{
        if(window.confirm('Remove the saved source and any GitHub token? Past results will stay available.'))
          void run(async()=>{await api(path+'/disconnect',{});setSecret('');setSource(null)})
      }}>Disconnect source</button>}
      {source?.repo&&<label className="agree"><input type="checkbox" checked={source.auto} disabled={busy}
        onChange={e=>{const auto=e.target.checked;void run(async()=>{
          await api(path+'/watch',{auto});setSecret('');setSource({...source,auto})
        })}}/>{source.webhook?'Run on GitHub pushes':'Check for new commits every 5 minutes while open'}</label>}
        </div>
      </details>}
      {source&&source.cycle!==cycle&&<button className="link" onClick={()=>reload(slug,source.cycle)}>View latest imported run</button>}
      {source&&cycle===source.cycle&&Object.keys(source.failures).length>0&&<p>Open a failed test below to read the error from your code or test setup.</p>}
      {source&&cycle===source.cycle&&Object.entries(source.failures).map(([id,message])=>
        <details key={id}><summary>{id} · Failure details</summary><pre>{message||'Test failed'}</pre></details>)}
      {source?.error&&<div className="importWarning">{source.error}</div>}
      {!open&&busy&&<p role="status">Updating your project. Keep this page open while FirstFail works.</p>}
      {!open&&warning}
    </section>}
    {open&&<Modal title="Add a project and run its tests"  busy={busy} close={()=>{show(false);fail('')}}>
      <form onInput={()=>verify('')} onSubmit={e=>{
        e.preventDefault()
        const values=new FormData(e.currentTarget)
        void run(async()=>{
          const uploaded=git?{}:await upload(values.get('file') as File)
          const managed=git&&!manual
          if(managed&&!selected)throw Error('Select a repository.')
          const result=await api<{cycle:number}>('/imports',{slug:name,...uploaded,
            ...(managed&&selected?{installation:selected.installation,repo_id:selected.id,page:selected.page}:{}),
            repo:managed?selected?.repo:git?String(values.get('repo')).trim():'',
            token:git?String(values.get('token')||'').trim():'',
          auto:values.has('auto'),mode:values.get('mode')})
          await reload(name,result.cycle)
        })
      }}>
        <div className="formBody importBody">
          <p>{git?'A repository is a project stored on GitHub. Choose the one you want to test.':'Choose a ZIP containing your code and tests. FirstFail will look for test files, install supported packages and run the checks in isolation.'}</p>
          <div className="switch" role="group" aria-label="Project source">
            <button type="button" disabled={busy} aria-pressed={!git} onClick={()=>{verify('');selectGit(false)}}><FolderUp/>ZIP file</button>
            <button type="button" disabled={busy} aria-pressed={git} onClick={()=>selectGit(true)}><Github/>GitHub</button>
          </div>
          {git&&cloud&&<button type="button" className="link" disabled={busy} onClick={()=>{setManual(!manual);setName('');fail('')}}>
            {manual?'Choose from GitHub':'Use a repository URL instead'}</button>}
          {git&&!manual?<div className="pushSetup">
            {loading&&<p>Loading repositories...</p>}
            {access?.linked?<><strong>Signed in as @{access.login}</strong>
              <p>Give FirstFail read access only to the projects you want to test. Saving changes to GitHub will start another run automatically.</p>
              <button type="button" disabled={busy} onClick={()=>location.assign(access.install)}>
                {repos.length?'Manage repository access':'Grant repository access'}</button>
              {!!repos.length&&<label>Repository<select required disabled={busy} value={selected?.id||''}
                onChange={e=>{
                  const row=repos.find(r=>r.id===e.target.value)
                  choose(row)
                  setName(row?(row.repo.split('/')[1].toLowerCase().replace(/[^a-z0-9_-]/g,'-').slice(0,54).replace(/^[-_]+/,'')+'-'+crypto.randomUUID().slice(0,6)):'')
                }}>
                <option value="">Choose a repository</option>
                {repos.map(r=><option key={r.id} value={r.id}>{r.repo} ({r.private?'private':'public'})</option>)}
              </select></label>}
            </>:!loading&&<button type="button" onClick={()=>location.assign('/api/github/link')}>Connect GitHub account</button>}
          </div>:git?<label>GitHub repository<input name="repo" placeholder="owner/repository" required disabled={busy}
            onBlur={e=>{if(!name)setName(e.target.value.trim().replace(/\/$/,'').split('/').pop()?.toLowerCase().replace(/\.git$/,'').replace(/[^a-z0-9_-]/g,'-').slice(0,64)||'')}}/></label>:
            <label className="zipChoice">Project ZIP · up to 15 MB<input type="file" name="file" accept=".zip" required disabled={busy} onChange={e=>{
              if(!name)setName((e.target.files?.[0]?.name||'').toLowerCase().replace(/\.zip$/,'').replace(/[^a-z0-9_-]/g,'-').slice(0,64))
            }}/></label>}
          {git&&manual&&<label>Access token for private repositories
            <input name="token" type="password" autoComplete="off" disabled={busy} placeholder="Leave blank for public repositories"/>
            <small>Use a fine-grained token with read-only Contents access to this repository. FirstFail encrypts it for future syncs.</small>
          </label>}
          {git&&manual&&<>
            <button type="button" disabled={busy} onClick={async e=>{
              const values=new FormData(e.currentTarget.form!)
              verify('');wait(true);check(true);fail('')
              try{
                const result=await api<{revision:string}>('/github/verify',{
                  repo:String(values.get('repo')).trim(),token:String(values.get('token')).trim()
                })
                verify('Private archive verified at commit '+result.revision.slice(0,12))
              }catch(e){fail((e as Error).message)}
              finally{check(false);wait(false)}
            }}>{checking?'Checking access...':'Verify private access'}</button>
            <small role="status">{verified||'This check downloads the archive without saving your token or running code.'}</small>
          </>}
          <label>Project name<input value={name} required disabled={busy} placeholder="my-project" pattern="[a-z0-9][a-z0-9_\-]{0,63}" onChange={e=>setName(e.target.value)}/></label>
          {exists&&<label className="agree"><input type="checkbox" required key={name}/>Replace this project’s files and keep its previous runs</label>}
          <small>Choose a short name with lowercase letters, numbers, hyphens or underscores. Start with a letter or number.</small>
          <label>What should we check first?<select name="mode" disabled={busy}><option value="any">Any failure</option><option value="change">New failures</option></select></label>
          {git&&manual&&<label className="agree"><input type="checkbox" name="auto" defaultChecked disabled={busy}/>Check the default branch while open. Set up push tests after import for background runs.</label>}
          <small>Choose “Any failure” to recheck recent problems, or “New failures” to check what used to work. The first run goes in name order.</small>
          <details className="fileAdvice"><summary>Which files can FirstFail run?</summary><p>Include Python tests such as test_login.py or JavaScript and TypeScript tests such as cart.test.js and cart.test.ts. A project with no tests cannot run.</p><p>FirstFail installs supported packages from requirements.txt and package.json. Online results group checks by file. Tests run without internet access.</p></details>
          {!git&&<p>Remove secrets before uploading. FirstFail stores your ZIP for reruns.</p>}
          {busy&&!checking&&<div className="runNotice" role="status"><LoaderCircle className="spin"/>Checking your project and running tests. Keep this window open until the results appear.</div>}
          {warning}
        </div>
        <footer><button type="button" disabled={busy} onClick={()=>{show(false);fail('')}}>Cancel</button>
          <button className="primary" disabled={busy||(git&&!manual&&!selected)}>{busy?<LoaderCircle className="spin"/>:<Play/>}{busy&&!checking?'Discovering and running...':'Import and run'}</button>
        </footer>
      </form>
    </Modal>}
  </>
}
