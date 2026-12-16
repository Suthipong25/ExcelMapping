import { useEffect, useState } from 'react'
import { api, type Result, type RunInfo } from '../api'
import { int, money } from '../format'

const opened = new Map<number, Result>()   // a saved run never changes: fetch each one once per page load
const when = (x: string) => (x ? new Date(x).toLocaleString('th-TH', { dateStyle: 'medium', timeStyle: 'short' }) : '')

export default function History({ onOpen }: { onOpen: (r: Result) => void }) {
  const [runs, setRuns] = useState<RunInfo[] | null>(null)
  const [err, setErr] = useState('')
  const [opening, setOpening] = useState<number | null>(null)

  useEffect(() => {
    api<{ runs: RunInfo[] }>('/api/runs').then(j => setRuns(j.runs), e => setErr(e.message))
  }, [])

  async function open(id: number) {
    setOpening(id)
    try {
      if (!opened.has(id)) opened.set(id, await api<Result>('/api/runs/' + id))
      onOpen(opened.get(id)!)
    }
    catch (e) { setOpening(null); alert((e as Error).message) }
  }

  return <main>
    <h1>ประวัติการประมวลผล</h1>
    {err ? <div className="note err">{err}</div>
      : !runs ? <div className="card" aria-busy="true"><span className="sr" role="status">กำลังโหลด…</span>
        {[0, 1, 2, 3, 4].map(i => <div key={i} className="skel" style={{ height: 22, marginTop: i ? 14 : 0 }} />)}</div>
      : <>
        <p className="lead">เก็บไว้ใน Supabase {int(runs.length)} รอบล่าสุด</p>
        {runs.length ? <div className="card scroll"><table className="t" style={{ minWidth: 860 }}>
          <thead><tr><th>รอบ</th><th>วันที่รายงาน</th><th>บันทึกเมื่อ</th><th className="num">SS</th><th className="num">IR</th><th className="num">RR</th><th className="num">ตรงกัน</th><th className="num">ไม่ตรง</th><th className="num">เอกสารเดียว</th><th /></tr></thead>
          <tbody>{runs.map(x => <tr key={x.id}><td className="mono">{x.id}</td><td>{x.report_date ?? ''}</td><td>{when(x.created_at)}</td>
            <td className="num">{money(x.ss_total)}</td><td className="num">{money(x.ir_total)}</td><td className="num">{money(x.rr_total)}</td>
            <td className="num">{int(x.green)}</td><td className="num">{int(x.yellow)}</td><td className="num">{int(x.red)}</td>
            <td><button type="button" className="btn" disabled={opening !== null} onClick={() => open(x.id)}>{opening === x.id ? 'กำลังเปิด…' : 'เปิด'}</button></td></tr>)}</tbody>
        </table></div>
          : <div className="card">ยังไม่มีรอบที่บันทึกไว้ ประมวลผลไฟล์ครั้งแรกแล้วรอบนั้นจะขึ้นที่นี่</div>}
      </>}
  </main>
}
