/// <reference types="vite/client" />
import type {Detail, Goal, Outcome, Test} from './api'

export const browserMode = import.meta.env.MODE === 'browser'
const key = 'firstfail.browser.v1'
type Workspace = {slug:string; cycles:Detail[]}

function rank(history:Detail[], names:string[], mode:Goal): Test[] {
  const preferred = mode==='any'?'fail':'pass'
  const group = (t:Test)=> t.previous==='unknown'?2:t.previous===preferred?0:1
  const items = names.map((name):Test=>{
    const recent=history.flatMap(c=>c.results.filter(r=>r.name===name)).slice(0,5)
    const failures=recent.reduce((sum,r)=>sum+r.verdict,0)
    const estimated_ms=recent[0]?.duration_ms??null
    return {name,position:0,failures,runs:recent.length,estimated_ms,
      previous:!recent.length?'unknown':recent[0].verdict?'fail':'pass',
      priority:estimated_ms?(failures+1)/(recent.length+2)/estimated_ms:null}
  })
  return items.sort((a,b)=>group(a)-group(b)||(b.priority??0)-(a.priority??0)||
    (a.estimated_ms??0)-(b.estimated_ms??0)||(a.name<b.name?-1:a.name>b.name?1:0))
    .map((t,i)=>({...t,position:i+1}))
}

function score(c:Detail, mode:Goal){
  const results=new Map(c.results.map(r=>[r.name,r]))
  const total_ms=c.results.reduce((t,r)=>t+r.duration_ms,0)
  let elapsed=0
  const match=c.plans[mode]!.find(t=>{
    const r=results.get(t.name)!
    elapsed+=r.duration_ms
    return r.verdict===1 && (mode==='any'||t.previous==='pass')
  })
  c.replay[mode]={total_ms,first_test:match?.name??null,position:match?.position??null,
    elapsed_ms:match?elapsed:null,runtime_pct:match?100*elapsed/total_ms:null}
}

export function browserRequest(path:string, data?:unknown):unknown{
  if(path==='/health')return {database:'browser',status:'ok',strategy:'recent5'}
  const projects:Workspace[]=JSON.parse(localStorage.getItem(key)||'[]')
  function save(value:unknown){
    try{localStorage.setItem(key,JSON.stringify(projects))}
    catch{throw Error('Browser storage is unavailable or full. Export your results before clearing site data.')}
    return value
  }
  const body=data as {slug:string;mode:Goal;cycle:number;tests:string[];results:Outcome[]}
  const request=new URL(path,location.origin)
  const [,resource,slug,route,id,action]=request.pathname.split('/')
  const offset=Number(request.searchParams.get('offset')||0)
  if(resource!=='projects')throw Error('This feature requires a connected server.')
  if(!slug){
    if(!body)return projects.slice(offset,offset+100).map(p=>({slug:p.slug}))
    if(projects.some(p=>p.slug===body.slug))throw Error('Project already exists.')
    projects.push({slug:body.slug,cycles:[]})
    return save({slug:body.slug})
  }
  const project=projects.find(p=>p.slug===slug)
  if(!project)throw Error('Project not found.')
  const cycles=project.cycles
  if(route==='trends')return cycles.filter(c=>c.status==='completed').slice(0,10).reverse().map(c=>({
    cycle:c.cycle,tests:c.results.length,failed:c.results.filter(r=>r.verdict).length,
    runtime:c.results.reduce((sum,r)=>sum+r.duration_ms,0)
  }))
  if(route==='cycles'&&!id)return cycles.slice(offset,offset+100)
  const cycle=Number(id||body?.cycle)
  let c=cycles.find(x=>x.cycle===cycle)
  if(!body&&c)return c
  if(!c){
    if(!body||action==='cancel'||cycles[0]?.status==='planned'||cycle<=(cycles[0]?.cycle||0))throw Error('Refresh and select an available cycle.')
    c={project:slug,cycle,status:'planned',plans:{},results:[],replay:{},modes:[]}
    cycles.unshift(c)
  }
  if(c.status!=='planned')throw Error('Cycle already closed. Refresh the workspace.')
  const expected=c.plans[c.modes[0]]
  const names=body.tests||body.results?.map(r=>r.name)
  if(action!=='cancel'&&expected&&(names.length!==expected.length||expected.some(t=>!names.includes(t.name))))throw Error('Test names must match the saved queue.')
  if(route==='plans'){
    if(!c.plans[body.mode]){
      c.plans[body.mode]=rank(cycles.slice(1),body.tests,body.mode)
      c.modes.push(body.mode)
    }
  }else if(action==='cancel')c.status='cancelled'
  else if(action==='results'){
    c.status='completed'
    c.results=body.results
    for(const mode of c.modes)score(c,mode)
  }else throw Error('Unknown cycle action.')
  return save(c)
}
