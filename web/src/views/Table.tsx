import { useDeferredValue, useMemo, useRef, useState } from 'react'
import { download, type Result } from '../api'
import { go } from '../router'
import { int, money } from '../format'

const PAGE = 100
const COLOR_TH: Record<string, string> = { all: 'ทั้งหมด', green: 'ตรงกัน', yellow: 'ไม่ตรง', red: 'มีเอกสารเดียว' }
const DOC_SHORT: [string, string][] = [['SUMMARY', 'SS'], ['INVOICE', 'IR'], ['RECEIPT', 'RR']]

function Download({ result }: { result: Result }) {
  return <button type="button" className="btn primary" onClick={() => download(result.download!).catch(e => alert(e.message))}>ดาวน์โหลด .xlsx</button>
}

export default function Table({ result, filter, fromHistory, onNew }: { result: Result; filter: string; fromHistory: boolean; onNew: () => void }) {
  const [q, setQ] = useState('')
  const dq = useDeferredValue(q)
  const vp = useRef<HTMLDivElement>(null)
  const color = filter in COLOR_TH ? filter : 'all'

  const counts = useMemo(() => {
    const c: Record<string, number> = { all: result.rows.length, green: 0, yellow: 0, red: 0 }
    result.rows.forEach(r => { c[r[10]]++ })
    return c
  }, [result])
  const rows = useMemo(() => {
    const s = dq.trim().toLowerCase()
    return result.rows.filter(r => (color === 'all' || r[10] === color) && (!s || [r[0], r[2], r[3], r[5], r[13] ?? '', r[15] ?? ''].some(x => x.toLowerCase().includes(s))))
  }, [result, color, dq])
  const totals = useMemo(() => [6, 7, 8, 9, 17, 16].map(i => rows.reduce((a, r) => a + ((r[i] as number | null | undefined) ?? 0), 0)), [rows])
  const key = color + '\n' + dq
  const [pg, setPg] = useState({ key, n: 0 })   // page belongs to one filter: a new filter starts at page 1 in the same render
  const page = pg.key === key ? pg.n : 0

  const pages = Math.max(1, Math.ceil(rows.length / PAGE))
  const p = Math.min(page, pages - 1)
  const part = rows.slice(p * PAGE, (p + 1) * PAGE)
  const turn = (d: number) => { setPg({ key, n: p + d }); vp.current?.scrollTo(0, 0) }
  const setFilter = (f: string) => go('#/table?' + encodeURIComponent(f))

  return <main className="wide"><div className="stack" style={{ gap: 12 }}>
    <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
      <h1 style={{ margin: 0, fontSize: 24 }}>Job Mapping</h1>
      <div style={{ display: 'flex', gap: 8 }}>
        <button type="button" className="btn" onClick={onNew}>อัปโหลดใหม่</button>
        {result.download && <Download result={result} />}
      </div>
    </div>
    {result.store_error && <div className="note warn">ได้ไฟล์ผลลัพธ์แล้ว แต่บันทึกประวัติลง Supabase ไม่สำเร็จ: {result.store_error}</div>}
    {result.summary.warnings.length > 0 && <div className="note warn">{result.summary.warnings.map(w => <div key={w}>{w}</div>)}</div>}
    {result.run_id && <p style={{ margin: 0, fontSize: 13, color: 'var(--muted)' }}>{result.out_name} · บันทึกในประวัติเป็นรอบที่ {result.run_id}{fromHistory ? ' (เปิดจากประวัติ)' : ''}</p>}
    <div className="tools">
      <div className="chips" role="group" aria-label="กรองตามสี Diff">
        {Object.keys(COLOR_TH).map(k => <button key={k} type="button" className="chip" aria-pressed={color === k} onClick={() => setFilter(k)}>
          {k !== 'all' && <i className={'dot ' + k} />}{COLOR_TH[k]} <span className="n">{int(counts[k])}</span></button>)}
      </div>
      <label className="search">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#5E6168" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="M20 20l-4-4" /></svg>
        <input type="search" value={q} onChange={e => setQ(e.target.value)} aria-label="ค้นหา Job No, INV. NO, ลูกค้า, Sales, Voucher No หรือเลข DN/CN" placeholder="Job No, INV. NO, ลูกค้า, Sales, Voucher, DN/CN" />
      </label>
    </div>
    <div className="sheet"><div className="vp" ref={vp} tabIndex={0} aria-label="ตาราง Job Mapping">
      <table className="xl">
        <colgroup>{[8, 6, 7, 16, 6, 7, 6, 7, 4, 7, 6.5, 6.5, 6.5, 6.5, 6.5, 6.5].map((w, i) => <col key={i} style={{ width: w + '%' }} />)}</colgroup>
        <thead><tr><th className="c1" scope="col">Job No</th><th scope="col">Ref.Doc</th><th scope="col">INV. NO</th><th scope="col">Customer Name</th><th scope="col">INV. Date</th><th scope="col">Sales</th><th scope="col">Tax Inv No</th><th scope="col">Voucher No</th><th scope="col" title="DN = เดบิต, CN = เครดิต">DN/CN</th><th scope="col">DN No. / CN No.</th><th scope="col">SS : Revenue</th><th scope="col">IR : Revenue</th><th scope="col">RR : Revenue</th><th scope="col" className="cz">Diff</th><th scope="col">Cost</th><th scope="col">Net Profit</th></tr></thead>
        <tbody>{part.length ? part.map(r => {
          return <tr key={r[0]}><th className="c1" scope="row">{r[0]}</th><td className="docs" title={r[1]}>{DOC_SHORT.filter(([d]) => r[1].includes(d)).map(([, a]) => a).join(' · ')}</td><td>{r[2]}</td><td>{r[3]}</td><td>{r[4]}</td><td>{r[5]}</td>
            <td>{r[12]}</td><td>{r[13]}</td><td>{r[14]}</td><td>{r[15]}</td>
            <td className="n">{money(r[6])}</td><td className="n">{money(r[7])}</td><td className="n">{money(r[8])}</td>
            <td className="n cz"><span className={'diff ' + r[10]}><i className={'dot ' + r[10]} />{money(r[9]) || '—'}</span></td><td className="n">{money(r[17])}</td><td className="n">{money(r[16])}</td></tr>
        }) : <tr><td colSpan={16} className="empty-msg">ไม่พบ Job ที่ตรงกับตัวกรอง ลองล้างช่องค้นหาหรือเลือก "ทั้งหมด"</td></tr>}</tbody>
        <tfoot><tr><th className="c1" scope="row">Total</th><td colSpan={9}>{color === 'all' && !dq ? '' : 'เฉพาะแถวที่กรอง'}</td>
          {totals.map((t, i) => i === 3 ? <td key={i} className="cz" /> : <td key={i} className="n">{money(t)}</td>)}</tr></tfoot>
      </table>
    </div></div>
    <div className="pager">
      <span aria-live="polite">{rows.length ? `แถว ${int(p * PAGE + 1)}–${int(p * PAGE + part.length)} จาก ${int(rows.length)} · หน้า ${p + 1}/${pages}` : '0 แถว'}</span>
      <div><button type="button" className="btn" disabled={p === 0} onClick={() => turn(-1)}>ก่อนหน้า</button>
        <button type="button" className="btn" disabled={p >= pages - 1} onClick={() => turn(1)}>ถัดไป</button></div>
    </div>
  </div></main>
}
