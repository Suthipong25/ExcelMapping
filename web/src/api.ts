// Types of the Python API (app.py) + fetch helpers with Supabase login.

export type Kind = 'SS' | 'IR' | 'RR' | 'OS'
export type Color = 'green' | 'yellow' | 'red'
/** Same order as app.table_rows */
export type Row = [job: string, docs: string, inv: string, cust: string, date: string, sales: string,
  ss: number | null, ir: number | null, rr: number | null, diff: number | null, color: Color, ssHasInv: boolean,
  // added with OVERSEA LIST; runs saved before that do not have them
  tax?: string, voucher?: string, dncn?: string, dnNo?: string, profit?: number | null]

export interface Amount { count: number; amount: number }
export interface FileInfo { kind: Kind; name: string; rows: number; jobs: number; total: number; report_total: number | null }
export interface Summary {
  files: Record<Kind, { name: string; total: number; report_total: number | null }>
  jobs: number
  color: Record<Color, number>
  warnings: string[]
  follow: { ir_ne_rr: Amount; rr_no_ir: Amount; ir_no_rr: Amount; yellow: Amount; ss_no_inv: Amount & { zero: number } }
  coverage: { ss: number; ir: number; rr: number; ss_inv_not_ir: number; ss_inv_not_ir_amount: number }
  top_diff: { job: string; cust: string; sales: string; rev: (number | null)[]; diff: number }[]
  ir_ne_rr: { job: string; cust: string; ir: number; rr: number; diff: number }[]
  quality: {
    name_mismatch: { job: string; names: string[] }[]
    blank_inv_ss: number
    blank_inv_rr: number
    sales_blank: number
    sales_from_group: string[]
    ir_rec_mismatch: { row: number; job: string; inv: string }[]
  }
  by_sales: { sales: string; jobs: number; yellow: number; diff: number; ss_only: number; ss_only_amt: number }[]
  carried?: string[]
  prev_run?: number | null
}
export interface Result {
  summary: Summary
  rows: Row[]
  out_name: string
  run_id: number | null
  download: string | null
  store_error?: string | null
}
export interface RunInfo {
  id: number; created_at: string; report_date: string | null
  ss_total: number; ir_total: number; rr_total: number; green: number; yellow: number; red: number
}
export interface Config { history: boolean; login: boolean; max_body: number; supabase_url: string | null; anon_key: string | null }

let cfg: Config = { history: false, login: false, max_body: 50e6, supabase_url: null, anon_key: null }

export async function loadConfig(): Promise<Config> {
  try { cfg = await (await fetch('/api/config')).json() } catch { /* server down: keep defaults, calls will show the error */ }
  return cfg
}

// ---------- login: Supabase email + password; the API checks the token on every call ----------
export interface Session { access: string; refresh: string; email: string }
const KEY = 'jobmapping.session'
export const getSession = (): Session | null => JSON.parse(localStorage.getItem(KEY) || 'null')
export const clearSession = () => localStorage.removeItem(KEY)

export async function signIn(grant: 'password' | 'refresh_token', body: object): Promise<Session> {
  const r = await fetch(`${cfg.supabase_url}/auth/v1/token?grant_type=${grant}`, {
    method: 'POST', headers: { apikey: cfg.anon_key ?? '', 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  const j = await r.json()
  if (!r.ok) throw new Error(j.error_description || j.msg || 'เข้าสู่ระบบไม่สำเร็จ')
  const s = { access: j.access_token, refresh: j.refresh_token, email: j.user?.email ?? '' }
  localStorage.setItem(KEY, JSON.stringify(s))
  return s
}

let authLost: (msg: string) => void = () => {}
export const onAuthLost = (fn: (msg: string) => void) => { authLost = fn }

export async function api<T>(path: string, opts: RequestInit = {}, retry = true): Promise<T> {
  const s = getSession()
  const headers = new Headers(opts.headers)
  if (s) headers.set('Authorization', 'Bearer ' + s.access)
  const r = await fetch(path, { ...opts, headers })
  if (r.status === 401 && cfg.login && s && retry) {
    try { await signIn('refresh_token', { refresh_token: s.refresh }); return api<T>(path, opts, false) } catch { /* fall through */ }
  }
  const j = await r.json().catch(() => ({ error: `เซิร์ฟเวอร์ตอบ ${r.status}` }))   // e.g. Vercel's own 413 page
  if ((r.status === 401 || r.status === 403) && j.login) { clearSession(); authLost(j.error) }
  if (!r.ok) throw new Error(j.error)
  return j
}

/** gzip an upload (lossless, .xls shrinks ~4x) so it fits Vercel's 4.5 MB request limit; app.py un-gzips it.
 *  Browsers without CompressionStream send the file as is. */
export async function packed(b: Blob): Promise<{ body: Blob; headers: Record<string, string> }> {
  if (typeof CompressionStream === 'undefined') return { body: b, headers: {} }
  const body = await new Response(b.stream().pipeThrough(new CompressionStream('gzip'))).blob()
  return { body, headers: { 'X-Gzip': '1' } }
}

/** /api/runs/<id>/download -> ask for a signed link (5 minutes); anything else (local file, ready signed link) -> open it. */
export async function download(d: string) {
  location.href = d.startsWith('/api/runs/') ? (await api<{ url: string }>(d)).url : d
}
