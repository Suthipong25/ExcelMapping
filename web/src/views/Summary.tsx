import { useRef } from 'react'
import { download, type Amount, type Kind, type Result } from '../api'
import { int, money, pct } from '../format'

const tableLink = (f: string) => '#/table?' + encodeURIComponent(f)

function FollowCard({ cls, title, x, sub, href, onClick }: { cls: string; title: string; x: Amount; sub: string; href: string; onClick?: () => void }) {
  return <a className={'fcard ' + (x.count ? cls : 'zero')} href={href} onClick={onClick && (e => { e.preventDefault(); onClick() })}>
    <span className="t">{title}</span>
    <span className="amt num" style={{ textAlign: 'left' }}>{money(x.amount)}</span>
    <span className="sub">{int(x.count)} Job{sub ? ' · ' + sub : ''}</span>
  </a>
}

function Bar({ label, n, tot }: { label: string; n: number; tot: number }) {
  return <div className="barrow"><span>{label}</span>
    <div className="track" role="img" aria-label={pct(n, tot)}><i style={{ width: `${tot ? (n / tot) * 100 : 0}%` }} /></div>
    <span className="num">{int(n)} ({pct(n, tot)})</span></div>
}

export function Download({ result }: { result: Result }) {
  return <button type="button" className="btn primary" onClick={() => download(result.download!).catch(e => alert(e.message))}>ดาวน์โหลด .xlsx</button>
}

export default function Summary({ result, fromHistory }: { result: Result; fromHistory: boolean }) {
  const s = result.summary, F = s.files, f = s.follow, c = s.coverage, q = s.quality
  const irrr = useRef<HTMLElement>(null)
  const carriedSet = new Set(s.carried ?? [])
  const carriedRows = result.rows.filter(r => carriedSet.has(r[0]))
  const carried = { count: carriedRows.length, amount: carriedRows.reduce((a, r) => a + (r[9] ?? 0), 0) }
  const dq: [string, string, string[]?][] = [
    ['ชื่อลูกค้าไม่ตรงกันระหว่างเอกสาร', q.name_mismatch.length + ' Job', q.name_mismatch.map(x => `${x.job}: ${x.names.join(' / ')}`)],
    ['มีวันที่แต่ไม่มีเลข Invoice', `SS ${q.blank_inv_ss} · RR ${q.blank_inv_rr} บรรทัด`],
    ['Sales ว่าง', q.sales_blank + ' Job'],
    ['Sales ใช้ชื่อจากหัวกลุ่ม', q.sales_from_group.length + ' Job', q.sales_from_group],
    ['IR: Total + Vat − W.H Tax ≠ Rec. Amt.', q.ir_rec_mismatch.length ? q.ir_rec_mismatch.length + ' แถว' : '0 ✓', q.ir_rec_mismatch.map(x => `แถว ${x.row} ${x.job} ${x.inv}`)],
  ]
  const tick = (k: Kind) => <span key={k}>{k} <b className="num">{money(F[k].total)}</b> {F[k].total === F[k].report_total ? '✓ ตรงท้ายรายงาน' : '✗'}</span>

  return <main><div className="stack">
    <div><h1>สรุปผล</h1>
      <div className="checks">{(['SS', 'IR', 'RR'] as Kind[]).map(tick)}<span>{int(s.jobs)} Job</span></div></div>
    {result.store_error && <div className="note warn">ได้ไฟล์ผลลัพธ์แล้ว แต่บันทึกประวัติลง Supabase ไม่สำเร็จ: {result.store_error}</div>}
    {result.run_id && <p style={{ margin: 0, fontSize: 13, color: 'var(--muted)' }}>บันทึกในประวัติเป็นรอบที่ {result.run_id}{fromHistory ? ' (เปิดจากประวัติ)' : ''}</p>}
    {s.warnings.length > 0 && <div className="note warn">{s.warnings.map(w => <div key={w}>{w}</div>)}</div>}

    <section aria-labelledby="h-todo" className="stack" style={{ gap: 12 }}><h2 id="h-todo">เรื่องที่ต้องตามต่อ</h2>
      <div className="follow">
        {s.prev_run && <FollowCard cls="hot" title="ยังไม่ตรงต่อจากรอบก่อน" x={carried} sub={'ผลต่างรวม จากรอบที่ ' + s.prev_run} href={tableLink('carried')} />}
        <FollowCard cls="hot" title="ใบแจ้งหนี้ ≠ ใบเสร็จ" x={f.ir_ne_rr} sub="ผลต่างรวม" href="#" onClick={() => irrr.current?.scrollIntoView()} />
        <FollowCard cls="hot" title="มีใบเสร็จ แต่ไม่พบใบแจ้งหนี้" x={f.rr_no_ir} sub="ยอดใบเสร็จ" href={tableLink('rr_no_ir')} />
        <FollowCard cls="mid" title="แจ้งหนี้แล้ว ยังไม่พบใบเสร็จ" x={f.ir_no_rr} sub="ยอดแจ้งหนี้" href={tableLink('ir_no_rr')} />
        <FollowCard cls="mid" title="ยอดงาน SS ไม่เท่ายอดแจ้งหนี้" x={f.yellow} sub="ผลต่างรวม (สีเหลือง)" href={tableLink('yellow')} />
        <FollowCard cls="" title="SS ยังไม่มีเลข Invoice" x={f.ss_no_inv} sub={`${int(f.ss_no_inv.zero)} Job ยอด 0`} href={tableLink('ss_no_inv')} />
      </div></section>

    <section className="card stack" style={{ gap: 14 }} aria-labelledby="h-cov"><h2 id="h-cov">Job ใน SS ไปถึงไหน</h2>
      <div className="bars"><Bar label="อยู่ใน SS" n={c.ss} tot={c.ss} /><Bar label="พบใน IR (แจ้งหนี้)" n={c.ir} tot={c.ss} /><Bar label="พบใน RR (ใบเสร็จ)" n={c.rr} tot={c.ss} /></div>
      {c.ss_inv_not_ir > 0 && <div className="note warn">{int(c.ss_inv_not_ir)} Job มีเลข Invoice ใน SS แล้ว แต่ไม่พบใน IR (ยอด {money(c.ss_inv_not_ir_amount)}) ตรวจว่ารายงาน IR ดึงมาครบทุกช่วงวันที่และทุกสถานะหรือไม่</div>}
    </section>

    <div className="row2">
      <section className="card" aria-labelledby="h-top"><h2 id="h-top">ผลต่างสูงสุด 5 อันดับ</h2>
        <div className="scroll"><table className="t" style={{ marginTop: 10 }}>
          <thead><tr><th>Job No</th><th>ลูกค้า</th><th>Sales</th><th className="num">SS</th><th className="num">IR</th><th className="num">Diff</th></tr></thead>
          <tbody>{s.top_diff.length ? s.top_diff.map(x => <tr key={x.job}><td className="mono">{x.job}</td><td>{x.cust}</td><td>{x.sales}</td>
            <td className="num">{money(x.rev[0])}</td><td className="num">{money(x.rev[1])}</td><td className="num"><b>{money(x.diff)}</b></td></tr>)
            : <tr><td colSpan={6}>ไม่มี</td></tr>}</tbody></table></div>
        <p style={{ margin: '10px 0 0', fontSize: 14 }}><a href={tableLink('yellow')}>ดูทั้ง {int(f.yellow.count)} Job ที่ไม่ตรง</a></p>
      </section>
      <section className="card" ref={irrr} aria-labelledby="h-irrr"><h2 id="h-irrr">ใบแจ้งหนี้ ≠ ใบเสร็จ</h2>
        <div className="scroll"><table className="t" style={{ marginTop: 10 }}>
          <thead><tr><th>Job No</th><th>ลูกค้า</th><th className="num">IR</th><th className="num">RR</th><th className="num">IR − RR</th></tr></thead>
          <tbody>{s.ir_ne_rr.length ? s.ir_ne_rr.map(x => <tr key={x.job}><td className="mono">{x.job}</td><td>{x.cust}</td>
            <td className="num">{money(x.ir)}</td><td className="num">{money(x.rr)}</td><td className="num"><b>{money(x.diff)}</b></td></tr>)
            : <tr><td colSpan={5}>ไม่มี ✓</td></tr>}</tbody></table></div>
      </section>
    </div>

    <div className="row2">
      <section className="card" aria-labelledby="h-dq"><h2 id="h-dq">ข้อมูลที่ควรตรวจ</h2>
        <ul className="dq">{dq.map(([t, v, list]) => <li key={t}><div>{t}
          {list && list.length > 0 && <details><summary>ดูรายการ</summary><div style={{ fontSize: 13, color: 'var(--ink2)', whiteSpace: 'pre-line' }}>{list.join('\n')}</div></details>}
        </div><b className="num">{v}</b></li>)}</ul>
      </section>
      <section className="card" aria-labelledby="h-dl"><h2 id="h-dl">ไฟล์ผลลัพธ์</h2>
        <p style={{ margin: '8px 0 4px' }} className="mono">{result.out_name}</p>
        <div className="legend">
          <span><i className="sw" style={{ background: '#92D050' }} />ตรงกัน {int(s.color.green)}</span>
          <span><i className="sw" style={{ background: '#FFFF00' }} />ไม่ตรง {int(s.color.yellow)}</span>
          <span><i className="sw" style={{ background: '#FF5050' }} />มีเอกสารเดียว {int(s.color.red)}</span>
        </div>
        <p style={{ margin: '0 0 14px', fontSize: 13, color: 'var(--muted)' }}>4 sheet: ต้นฉบับ 3 ไฟล์ (IR เพิ่มคอลัมน์ Total) + Job Mapping · ตรวจซ้ำผ่านแล้ว</p>
        {result.download ? <Download result={result} />
          : <p className="note warn" style={{ margin: '0 0 12px' }}>รอบนี้ไม่มีไฟล์ .xlsx เก็บไว้ ถ้าต้องการไฟล์ ให้อัปโหลดไฟล์ต้นฉบับ 3 ไฟล์ของรอบนั้นแล้วประมวลผลใหม่</p>}
        {' '}<a className="btn" href="#/table">ดูตาราง</a>
      </section>
    </div>

    <section className="card" aria-labelledby="h-sales"><h2 id="h-sales">แยกตาม Sales</h2>
      <div className="scroll"><table className="t" style={{ marginTop: 10, minWidth: 720 }}>
        <thead><tr><th>Sales</th><th className="num">Job</th><th className="num">ไม่ตรง</th><th className="num">ผลต่างรวม</th><th className="num">อยู่ใน SS อย่างเดียว</th><th className="num">ยอด SS อย่างเดียว</th></tr></thead>
        <tbody>{s.by_sales.map(g => <tr key={g.sales}><td><a href={tableLink('sales:' + g.sales)}>{g.sales}</a></td>
          <td className="num">{int(g.jobs)}</td><td className="num">{int(g.yellow)}</td><td className="num">{money(g.diff)}</td>
          <td className="num">{int(g.ss_only)}</td><td className="num">{money(g.ss_only_amt)}</td></tr>)}</tbody></table></div>
    </section>
  </div></main>
}
