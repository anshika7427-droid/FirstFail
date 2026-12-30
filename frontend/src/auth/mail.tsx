import { useState } from 'react'
import { api } from '../services/api'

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
      {sent?<p role="status">Open the FirstFail verification link within 30 minutes and confirm your current password on FirstFail to finish setup.</p>:<>
        <p>Verify your address now so you can reset your password if you forget it. If you registered by email, use that address.</p>
        <label>Email address<input type="email" name="email" autoComplete="email" required maxLength={254}/></label>
        <button disabled={busy}>{busy?'Sending…':'Send verification email'}</button>
        {error&&<p role="alert">{error}</p>}
      </>}
    </div>
  </form>
}

export function readLink(){
  const params=new URLSearchParams(location.hash.slice(1))
  const mode=params.get('mail')
  if(!mode && !new URLSearchParams(location.search).has('oobCode'))return null
  const ticket=params.get('ticket')||''
  if((mode==='enable'||mode==='reset')&&/^[\w-]{43}$/.test(ticket)){
    return {ticket,setup:mode==='enable'}
  }
  return {ticket:'',setup:false}
}
