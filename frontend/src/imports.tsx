import { useEffect, useState } from 'react'
import { Github, FolderUp, Play, LoaderCircle, Archive, Plus } from 'lucide-react'
import { api, url, type Project } from './api'
import { Modal, type Reload } from './forms'

type Source = {
  authenticated:boolean; repo:string; revision:string; cycle:number; auto:boolean; failures:Record<string,string>; error:string
}

async function encode(file:File) {
  if(file.size>3000000) throw Error('Choose a ZIP up to 3 MB.')
  const bytes = new Uint8Array(await file.arrayBuffer())
  let raw=''
  for(let i=0;i<bytes.length;i+=16384) raw+=String.fromCharCode(...bytes.subarray(i,i+16384))
  return btoa(raw)
}

export function ImportPanel({slug,projects,reload,pending,cycle}:{
  slug:string; projects:Project[]; reload:Reload; pending:boolean; cycle?:number
}) {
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
        if(import.meta.env.MODE==='vercel' && source?.auto){
          const r=await api<{cycle:number}|null>(path+'/sync',{})
          if(active && r)await reload(slug,r.cycle)
        }
        if(active)await check()
      }catch(e){if(active)fail((e as Error).message)}
    },300000)
    return ()=>{active=false;clearInterval(timer)}
  },[path,cycle,nonce,source?.auto])
  function start(github:boolean){
    verify('');selectGit(github);setName('');fail('');show(true)
  }
  async function run(task:()=>Promise<void>){
    fail('');wait(true)
    try{await task();show(false);update(v=>v+1)}
    catch(e){fail((e as Error).message)}
    finally{wait(false)}
  }
  const exists=projects.some(p=>p.slug===name)
  const warning=error&&<div className="importWarning" role="alert">{error}</div>
  return <>
    <section className="sourcePanel card">
      <div className="sourceBar">
        <div className="sourceTitle">
          {source?.repo?<Github/>:source?<Archive/>:<FolderUp/>}
          <div><b>{source?.repo || (source?'Uploaded project':'Bring your own project')}</b>
            <p>{source? ('Last run · Cycle '+source.cycle+(source.repo?' · '+source.revision.slice(0,7):'')):'Run Python, JavaScript and TypeScript tests automatically.'}</p>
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
      {source?.authenticated&&<small>Connected with an encrypted GitHub token</small>}
      {source&&<button className="link" disabled={busy} onClick={()=>{
        if(window.confirm('Remove the saved source and any GitHub token? Completed cycles will stay available.'))
          void run(async()=>{await api(path+'/disconnect',{});setSource(null)})
      }}>Disconnect source</button>}
      {source?.repo&&<label className="agree"><input type="checkbox" checked={source.auto} disabled={busy}
        onChange={e=>{const auto=e.target.checked;void run(async()=>{
          await api(path+'/watch',{auto});setSource({...source,auto})
        })}}/>Check for new commits every 5 minutes while this project is open</label>}
      {source&&source.cycle!==cycle&&<button className="link" onClick={()=>reload(slug,source.cycle)}>View latest imported run</button>}
      {source&&cycle===source.cycle&&Object.entries(source.failures).map(([id,message])=>
        <details key={id}><summary>{id} · Failure details</summary><pre>{message||'Test failed'}</pre></details>)}
      {source?.error&&<div className="importWarning">{source.error}</div>}
      {!open&&warning}
    </section>
    {open&&<Modal title="Import and run" busy={busy} close={()=>{show(false);fail('')}}>
      <form onInput={()=>verify('')} onSubmit={e=>{
        e.preventDefault()
        const values=new FormData(e.currentTarget)
        void run(async()=>{
          const archive=git?'':await encode(values.get('file') as File)
          const result=await api<{cycle:number}>('/imports',{slug:name,archive,repo:git?String(values.get('repo')).trim():'',
            token:git?String(values.get('token')||'').trim():'',
          auto:values.has('auto'),mode:values.get('mode')})
          await reload(name,result.cycle)
        })
      }}>
        <div className="formBody importBody">
          <div className="switch">
            <button type="button" disabled={busy} aria-pressed={!git} onClick={()=>{verify('');selectGit(false)}}><FolderUp/>ZIP file</button>
            <button type="button" disabled={busy} aria-pressed={git} onClick={()=>selectGit(true)}><Github/>GitHub</button>
          </div>
          {git?<label>GitHub repository<input name="repo" placeholder="owner/repository" required disabled={busy}
            onBlur={e=>{if(!name)setName(e.target.value.trim().replace(/\/$/,'').split('/').pop()?.toLowerCase().replace(/\.git$/,'').replace(/[^a-z0-9_-]/g,'-').slice(0,64)||'')}}/></label>:
            <label>Project ZIP · up to 3 MB<input type="file" name="file" accept=".zip" required disabled={busy} onChange={e=>{
              if(!name)setName((e.target.files?.[0]?.name||'').toLowerCase().replace(/\.zip$/,'').replace(/[^a-z0-9_-]/g,'-').slice(0,64))
            }}/></label>}
          {git&&<label>Access token for private repositories
            <input name="token" type="password" autoComplete="off" disabled={busy} placeholder="Leave blank for public repositories"/>
            <small>Use a fine-grained token with read-only Contents access to this repository. FirstFail encrypts it for future syncs.</small>
          </label>}
          {git&&<>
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
          {exists&&<label className="agree"><input type="checkbox" required key={name}/>Replace this project's source and keep its cycle history</label>}
          <label>Run order<select name="mode" disabled={busy}><option value="any">Any failure</option><option value="change">Pass to fail</option></select></label>
          {git&&<label className="agree"><input type="checkbox" name="auto" defaultChecked disabled={busy}/>Run automatically on default branch changes while this project is open</label>}
          <p>Use test_*.py, *.test.js or *.test.ts files. FirstFail installs Python wheels from requirements.txt and test or dev requirements files, plus npm packages from package.json before running tests offline. Dependency and Node projects report one result per test file.</p>
          {!git&&<p>Remove secrets before uploading. FirstFail stores your ZIP for reruns.</p>}
          {warning}
        </div>
        <footer><button type="button" disabled={busy} onClick={()=>{show(false);fail('')}}>Cancel</button>
          <button className="primary" disabled={busy}>{busy?<LoaderCircle className="spin"/>:<Play/>}{busy&&!checking?'Discovering and running...':'Import and run'}</button>
        </footer>
      </form>
    </Modal>}
  </>
}
