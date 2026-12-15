import { useCallback, useEffect, useState } from 'react'
import { clearSession, getSession, loadConfig, onAuthLost, type Config, type FileInfo, type Kind, type Result } from './api'
import Upload from './views/Upload'
import Summary from './views/Summary'
import Table from './views/Table'
import History from './views/History'
import Login from './views/Login'

export type Files = Partial<Record<Kind, FileInfo & { blob: File }>>

function useHash() {
  const [h, setH] = useState(location.hash)
  useEffect(() => {
    const f = () => setH(location.hash)
    addEventListener('hashchange', f)
    return () => removeEventListener('hashchange', f)
  }, [])
  return h
}
export const go = (h: string) => { location.hash = h }

const STEPS: [string, string][] = [['upload', '1 อัปโหลด'], ['summary', '2 สรุปผล'], ['table', '3 ตาราง']]

export default function App() {
  const [cfg, setCfg] = useState<Config | null>(null)
  const [session, setSession] = useState(getSession)
  const [loginMsg, setLoginMsg] = useState('')
  const [files, setFiles] = useState<Files>({})
  const [result, setResult] = useState<Result | null>(null)
  const [current, setCurrent] = useState<Result | null>(null)   // last run made from the files on the upload page
  const [running, setRunning] = useState(false)
  const hash = useHash()

  useEffect(() => { loadConfig().then(setCfg) }, [])
  useEffect(() => onAuthLost(msg => { setSession(null); setLoginMsg(msg) }), [])

  const [path, arg = ''] = hash.replace(/^#\/?/, '').split('?')
  const authed = !!cfg && (!cfg.login || !!session)
  let view = path || 'upload'
  if (cfg && !authed) view = 'login'
  else if (view === 'login' || (view === 'history' ? !cfg?.history : view !== 'upload' && !result)) view = 'upload'
  useEffect(() => { scrollTo(0, 0) }, [view])

  const onFile = useCallback((info: FileInfo, blob: File) => {
    setFiles(f => ({ ...f, [info.kind]: { ...info, blob } }))
    setResult(null)
    setCurrent(null)
  }, [])
  const showResult = useCallback((r: Result, fresh: boolean) => {
    setResult(r)
    if (fresh) setCurrent(r)
    go('#/summary')
  }, [])
  const logout = () => {
    clearSession(); setSession(null); setLoginMsg(''); setFiles({}); setResult(null); setCurrent(null)
  }

  if (!cfg) return null
  const steps = cfg.history ? [...STEPS, ['history', 'ประวัติ'] as [string, string]] : STEPS
  return <>
    <header className="top"><div className="bar">
      <div className="brand">
        <svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true"><rect x="1" y="1" width="26" height="26" rx="6" fill="#1D4E89" /><path d="M8 10h12M8 14h12M8 18h7" stroke="#fff" strokeWidth="2" strokeLinecap="round" /></svg>
        <b>Job Mapping</b><span>SS · IR · RR</span>
      </div>
      {view !== 'login' && <div className="who">
        <nav className="steps" aria-label="ขั้นตอน">
          {steps.map(([id, t]) => id === 'upload' || id === 'history' || result
            ? <a key={id} href={'#/' + id} aria-current={id === view ? 'page' : undefined}>{t}</a>
            : <span key={id}>{t}</span>)}
        </nav>
        {cfg.login && session && <><span>{session.email}</span><button type="button" className="btn" style={{ minHeight: 36 }} onClick={logout}>ออกจากระบบ</button></>}
      </div>}
    </div></header>

    {view === 'login' && <Login message={loginMsg} onSignedIn={s => { setSession(s); setLoginMsg(''); go('#/upload') }} />}
    {view === 'upload' && <Upload cfg={cfg} files={files} onFile={onFile} running={running} setRunning={setRunning} current={current} onResult={showResult} />}
    {view === 'summary' && result && <Summary result={result} fromHistory={result !== current} />}
    {view === 'table' && result && <Table result={result} filter={decodeURIComponent(arg) || 'all'} />}
    {view === 'history' && <History onOpen={r => showResult(r, false)} />}
  </>
}
