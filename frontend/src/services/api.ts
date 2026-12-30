import { browserMode, browserRequest } from './browser'
export type Goal = 'any' | 'change'
export const goals: Goal[] = ['any', 'change']
export const goalLabel = (mode: Goal) => (mode === 'any' ? 'Any failure' : 'New failures')
export type Health = { database: string; strategy: string; status: string }
export type Summary = {
  cycle: number
  project: string
  status: 'planned' | 'completed' | 'cancelled'
  modes: Goal[]
}
export type Test = {
  name: string
  previous: 'pass' | 'fail' | 'unknown'
  runs: number
  failures: number
  estimated_ms: number | null
  priority: number | null
  position: number
}
export type Outcome = { name: string; duration_ms: number; verdict: number }
export type Wait = {
  total_ms: number
  first_test: string | null
  position: number | null
  elapsed_ms: number | null
  runtime_pct: number | null
}
export type Detail = Summary & {
  plans: Partial<Record<Goal, Test[]>>
  replay: Partial<Record<Goal, Wait>>
  results: Outcome[]
}
export type Project = { slug: string }
export const url = (slug: string) => '/projects/' + encodeURIComponent(slug)
export const byCycle = (slug: string, c: number) => url(slug) + '/cycles/' + c
export const max = 2147483647

export async function api<T>(path: string, body?: unknown, method = 'POST'): Promise<T> {
  if(browserMode) return browserRequest(path,body) as T
  let response: Response
  try {
    response = await fetch(
      '/api' + path,
      body === undefined
        ? {}
        : { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) },
    )
  } catch {
    throw Error('Connection lost. Check your internet connection and refresh.')
  }
  const value = await response
    .json()
    .catch(() => ({ detail: 'Unexpected response. Refresh the dashboard.' }))
  if (response.status === 401 && !path.startsWith('/auth/')) window.dispatchEvent(new Event('expired'))
  if (!response.ok) {
    const msg = Array.isArray(value.detail)
      ? value.detail.map((x: { msg: string }) => x.msg).join(' ')
      : value.detail
    throw Error(msg || 'Request failed. Refresh the workspace before retrying.')
  }
  return value
}

export async function list<T>(path: string) {
  const seen = new Map<string, T>()
  for (let offset = 0; ; offset += 100) {
    const chunk = await api<T[]>(path + '?limit=100&offset=' + offset)
    chunk.forEach((x) => seen.set(String((x as Summary).cycle ?? (x as Project).slug), x))
    if (chunk.length < 100) return [...seen.values()]
  }
}
export function record(slug: string, cycle: number, results: Outcome[]) {
  return api<Detail>(byCycle(slug, cycle) + '/results', { results }, 'PUT')
}
export function plan(slug: string, cycle: number, tests: string[], mode: Goal) {
  return api(url(slug) + '/plans', { cycle, mode, tests })
}

// Separate, opt-in sample project. The real API computes and persists both queues.
export async function loadSample() {
  const slug = 'sample-' + crypto.randomUUID().slice(0, 8)
  await api('/projects', { slug })
  const tests = ['checkout', 'login', 'search', 'profile', 'new_feature']
  const times = [4, 2, 3, 5, 6]
  const values = ['1000', '1010', '1000', '1010', '1100', '10100']
  for (let i = 0; i < 6; i++) {
    if (i === 5) for (const g of goals) await plan(slug, 6, tests, g)
    await record(
      slug,
      i + 1,
      [...values[i]].map((v, j) => ({ name: tests[j], duration_ms: times[j], verdict: Number(v) })),
    )
  }
  return slug
}
