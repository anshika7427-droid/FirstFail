// One UI build for the local gateway and the Vercel deployment.
// OAuth callbacks and GitHub App installations belong to the hosted workspace.
export const onlineOrigin = 'https://firstfail.vercel.app'
export const cloud = location.origin === onlineOrigin || location.hostname.endsWith('.vercel.app')
export const githubLogin = cloud ? '/api/github/login' : onlineOrigin + '/api/github/login'
