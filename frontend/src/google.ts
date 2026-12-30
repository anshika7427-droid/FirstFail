import { initializeApp, getApps, type FirebaseOptions } from 'firebase/app'
import { initializeAuth, inMemoryPersistence, browserPopupRedirectResolver, GoogleAuthProvider, signInWithPopup, signOut } from 'firebase/auth'

export async function signIn(settings:FirebaseOptions){
  const app = getApps()[0] ?? initializeApp(settings)
  const auth = initializeAuth(app,{persistence:inMemoryPersistence,popupRedirectResolver:browserPopupRedirectResolver})
  const provider = new GoogleAuthProvider()
  provider.setCustomParameters({prompt:'select_account'})
  try{
    const result=await signInWithPopup(auth,provider)
    return await result.user.getIdToken()
  }catch{
    throw Error('Google sign-in didn’t finish. Allow pop-ups for FirstFail and try again.')
  }finally{
    await signOut(auth)
  }
}
