import { useState } from 'react'
import { api } from './api'

export function EnableMail(){
  const [sent,done]=useState(false)
  const [busy,working]=useState(false)
  const [error,warn]=useState('')
  return <form onSubmit={async e=>{
    e.preventDefault()
    const email=new FormData(e.currentTarget).get('email')
    working(true);warn('')
    try{await api('/auth/enable-mail',{email});done(true)}
    catch(e){warn((e as Error).message)}
    finally{working(false)}
  }}>
    <div className="formBody helpText">
      <h3>Recover by email</h3>
      {sent?<p role="status">Open the email within 30 minutes and confirm your current password on FirstFail to finish setup.</p>:<>
        <p>Verify your address now so you can reset your password if you forget it. If you registered by email, use that address.</p>
        <label>Email address<input type="email" name="email" autoComplete="email" required maxLength={254}/></label>
        <button disabled={busy}>{busy?'Sending…':'Send verification email'}</button>
        {error&&<p role="alert">{error}</p>}
      </>}
    </div>
  </form>
}

export function readLink(){
  const q=new URLSearchParams(location.search)
  if(q.get('mode')!=='resetPassword')return null
  const code=q.get('oobCode')
  try{
    const next=new URL(q.get('continueUrl')||'')
    if(next.origin===location.origin&&next.pathname==='/'&&code&&next.searchParams.get('ticket')){
      return {code,ticket:next.searchParams.get('ticket'),setup:next.searchParams.get('mail')==='enable'}
    }
  }catch{/* Ignore malformed continuation URLs. */}
  return {code:'',ticket:'',setup:false}
}
