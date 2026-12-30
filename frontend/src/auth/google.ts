import { useEffect, useRef, useState, createElement } from 'react'

type GoogleID = {
  initialize(options: {client_id:string,nonce:string,callback:(data:{credential:string})=>void}):void
  renderButton(el:HTMLElement,options:Record<string,string|number>):void
}

declare global { interface Window { google?: {accounts:{id:GoogleID}} } }

let loading:Promise<GoogleID>|undefined
function load(){
  return loading ??= new Promise<GoogleID>((resolve,reject)=>{
    const script=document.createElement('script')
    script.src='https://accounts.google.com/gsi/client'
    script.async=true
    script.onload=()=>window.google?.accounts.id ? resolve(window.google.accounts.id) : reject()
    script.onerror=()=>{loading=undefined;reject()}
    document.head.append(script)
  })
}

export function GoogleButton({clientId,nonce,onToken}:{clientId:string,nonce:string,onToken:(token:string)=>void}){
  const container=useRef<HTMLDivElement>(null)
  const callback=useRef(onToken)
  const [failed,setFailed]=useState(false)
  useEffect(()=>{callback.current=onToken},[onToken])
  useEffect(()=>{
    let active=true
    const el=container.current!
    load().then(id=>{
      if(!active)return
      id.initialize({client_id:clientId,nonce,callback:data=>{if(active)callback.current(data.credential)}})
      id.renderButton(el,{theme:'outline',size:'large',text:'continue_with',width:Math.min(320,el.clientWidth)})
    }).catch(()=>{if(active)setFailed(true)})
    return ()=>{active=false;el.replaceChildren()}
  },[clientId,nonce])
  return createElement('div',{ref:container,style:{display:'grid',justifyContent:'center'}},
    failed?'Google could not load. Refresh to try again.':null)
}
