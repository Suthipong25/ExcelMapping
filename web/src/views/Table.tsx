import { useDeferredValue, useEffect, useMemo, useRef, useState } from 'react'
import type { Result, Row } from '../api'
import { go } from '../App'
import { int, money } from '../format'
import { Download } from './Summary'

const PAGE = 100
const COLOR_TH: Record<string, string> = { all: 'ทั้งหมด', green: 'ตรงกัน', yellow: 'ไม่ตรง', red: 'มีเอกสารเดียว' }
const SW: Record<string, string> = { green: '#92D050', yellow: '#FFFF00', red: '#FF5050' }
const inDoc = (r: Row, d: string) => r[1].includes(d)

/** Filters opened from the summary page; each matches the count shown there. -> [label, keep] */
function filterOf(f: string, result: Result): [string, (r: Row) => boolean] {
  if (f === 'carried') { const set = new Set(result.summary.carried ?? []); return ['ยังไม่ตรงต่อจากรอบก่อน', r => set.has(r[0])] }
  if (f === 'rr_no_ir') return ['มีใบเสร็จ แต่ไม่พบใบแจ้งหนี้', r => inDoc(r, 'RECEIPT') && !inDoc(r, 'INVOICE')]
  if (f === 'ir_no_rr') return ['แจ้งหนี้แล้ว ยังไม่พบใบเสร็จ', r => inDoc(r, 'INVOICE') && !inDoc(r, 'RECEIPT')]
  if (f === 'ss_no_inv') return ['SS ยังไม่มีเลข Invoice', r => inDoc(r, 'SUMMARY') && !r[11]]
  if (f.startsWith('sales:')) {
    const name = f.slice(6), want = name === '(ไม่มีชื่อ)' ? '' : name
    return ['Sales: ' + name, r => inDoc(r, 'SUMMARY') && r[5] === want]
  }
  return [COLOR_TH[f] ?? COLOR_TH.all, r => f === 'all' || !(f in COLOR_TH) || r[10] === f]
}

export default function Table({ result, filter }: { result: Result; filter: string }) {
  const [q, setQ] = useState('')
  const dq = useDeferredValue(q)
  const [page, setPage] = useState(0)
  const vp = useRef<HTMLDivElement>(null)
  const [label, keep] = useMemo(() => filterOf(filter, result), [filter, result])

  const counts = useMemo(() => {
    const c: Record<string, number> = { all: result.rows.length, green: 0, yellow: 0, red: 0 }
    result.rows.forEach(r => { c[r[10]]++ })
    return c
  }, [result])
  const rows = useMemo(() => {
    const s = dq.trim().toLowerCase()
    return result.rows.filter(r => keep(r) && (!s || [r[0], r[2], r[3], r[5]].some(x => x.toLowerCase().includes(s))))
  }, [result, keep, dq])
  const totals = useMemo(() => [6, 7, 8].map(i => rows.reduce((a, r) => a + ((r[i] as number | null) ?? 0), 0)), [rows])
  useEffect(() => setPage(0), [filter, dq])

  const pages = Math.max(1, Math.ceil(rows.length / PAGE))
  const p = Math.min(page, pages - 1)
  const part = rows.slice(p * PAGE, (p + 1) * PAGE)
  const special = !(filter in COLOR_TH)
  const turn = (d: number) => { setPage(p + d); vp.current?.scrollTo(0, 0) }
  const setFilter = (f: string) => go('#/table?' + encodeURIComponent(f))

  return <main className="wide"><div className="stack" style={{ gap: 12 }}>
    <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
      <h1 style={{ margin: 0, fontSize: 24 }}>Job Mapping</h1>
      {result.download && <Download result={result} />}
    </div>
    <div className="tools">
      <div className="chips" role="group" aria-label="กรองตามสี Diff">
        {Object.keys(COLOR_TH).map(k => <button key={k} type="button" className="chip" aria-pressed={filter === k} onClick={() => setFilter(k)}>
          {SW[k] && <i className="sw" style={{ background: SW[k], margin: 0 }} />}{COLOR_TH[k]} <span className="mono">{int(counts[k])}</span></button>)}
        {special && <button type="button" className="chip" aria-pressed="true" aria-label={'ล้างตัวกรอง ' + label} onClick={() => setFilter('all')}>
          {label} <span className="mono">{int(rows.length)}</span> ✕</button>}
      </div>
      <label className="search">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#5E6168" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="M20 20l-4-4" /></svg>
        <input type="search" value={q} onChange={e => setQ(e.target.value)} aria-label="ค้นหา Job No, INV. NO, ลูกค้า หรือ Sales" placeholder="Job No, INV. NO, ลูกค้า, Sales" />
      </label>
    </div>
    <div className="sheet"><div className="vp" ref={vp} tabIndex={0} aria-label="ตาราง Job Mapping">
      <table className="xl">
        <colgroup>{[7.7, 25.5, 7, 18.5, 5.7, 10.5, 6.3, 6.3, 6.3, 6.2].map((w, i) => <col key={i} style={{ width: w + '%' }} />)}</colgroup>
        <thead><tr><th className="c1" scope="col">Job No</th><th scope="col">Ref.Doc</th><th scope="col">INV. NO</th><th scope="col">Customer Name</th><th scope="col">INV. Date</th><th scope="col">Sales</th><th scope="col">SS : Revenue</th><th scope="col">IR : Revenue</th><th scope="col">RR : Revenue</th><th scope="col">Diff</th></tr></thead>
        <tbody>{part.length ? part.map(r => {
          const one = r[10] === 'red'
          const cell = (v: number | null) => <td className={'n' + (one && v != null ? ' red' : '')}>{money(v)}</td>
          return <tr key={r[0]}><th className="c1" scope="row">{r[0]}</th><td>{r[1]}</td><td>{r[2]}</td><td>{r[3]}</td><td>{r[4]}</td><td>{r[5]}</td>
            {cell(r[6])}{cell(r[7])}{cell(r[8])}<td className={'n ' + r[10]}>{money(r[9])}</td></tr>
        }) : <tr><td colSpan={10} className="empty-msg">ไม่พบ Job ที่ตรงกับตัวกรอง ลองล้างช่องค้นหาหรือเลือก "ทั้งหมด"</td></tr>}</tbody>
        <tfoot><tr><th className="c1" scope="row">Total</th><td colSpan={5}>{filter === 'all' && !dq ? '' : 'เฉพาะแถวที่กรอง'}</td>
          {totals.map((t, i) => <td key={i} className="n">{money(t)}</td>)}<td /></tr></tfoot>
      </table>
    </div></div>
    <div className="pager">
      <span aria-live="polite">{rows.length ? `แถว ${int(p * PAGE + 1)}–${int(p * PAGE + part.length)} จาก ${int(rows.length)} · หน้า ${p + 1}/${pages}` : '0 แถว'}</span>
      <div><button type="button" className="btn" disabled={p === 0} onClick={() => turn(-1)}>ก่อนหน้า</button>
        <button type="button" className="btn" disabled={p >= pages - 1} onClick={() => turn(1)}>ถัดไป</button></div>
    </div>
  </div></main>
}
