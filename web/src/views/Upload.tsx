import { useCallback, useEffect, useRef, useState } from 'react'
import { api, type Config, type FileInfo, type Kind, type Result } from '../api'
import type { Files } from '../App'
import { int, money } from '../format'

const KINDS: { k: Kind; title: string; meta: [string, string][] }[] = [
  { k: 'SS', title: 'SS · SUMMARY SHIPMENT', meta: [['จับคู่ด้วย', 'Job No'], ['ยอดที่ใช้', 'Revenue']] },
  { k: 'IR', title: 'IR · INVOICE REPORT', meta: [['จับคู่ด้วย', 'Job No'], ['ยอดที่ใช้', 'Total (คอลัมน์ใหม่)'], ['สูตร', 'AmtNoVat + AmtVat 0 + AmtVat']] },
  { k: 'RR', title: 'RR · RECEIPT REPORT', meta: [['จับคู่ด้วย', 'Job No'], ['ยอดที่ใช้', 'Total']] },
]

interface Props {
  cfg: Config
  files: Files
  onFile: (info: FileInfo, blob: File) => void
  running: boolean
  setRunning: (b: boolean) => void
  current: Result | null
  onResult: (r: Result, fresh: boolean) => void
}

export default function Upload({ cfg, files, onFile, running, setRunning, current, onResult }: Props) {
  const [busy, setBusy] = useState(0)
  const [errs, setErrs] = useState<string[]>([])
  const [over, setOver] = useState(false)
  const picker = useRef<HTMLInputElement>(null)

  const upload = useCallback(async (list: File[]) => {
    if (running) { setErrs(['รอให้ประมวลผลเสร็จก่อน แล้วค่อยเปลี่ยนไฟล์']); return }
    setErrs([])
    await Promise.all(list.map(async f => {
      setBusy(b => b + 1)
      try {
        onFile(await api<FileInfo>('/api/file', { method: 'POST', headers: { 'X-Filename': encodeURIComponent(f.name) }, body: f }), f)
      } catch (e) { setErrs(x => [...x, `${f.name}: ${(e as Error).message}`]) }
      setBusy(b => b - 1)
    }))
  }, [running, onFile])

  useEffect(() => {   // drop files anywhere on the page
    const enter = (e: DragEvent) => { e.preventDefault(); setOver(true) }
    const leave = (e: DragEvent) => { e.preventDefault(); if (!e.relatedTarget) setOver(false) }
    const drop = (e: DragEvent) => { e.preventDefault(); setOver(false); upload([...(e.dataTransfer?.files ?? [])]) }
    const on: [string, (e: DragEvent) => void][] = [['dragover', enter], ['dragenter', enter], ['dragleave', leave], ['drop', drop]]
    on.forEach(([n, f]) => document.addEventListener(n, f as EventListener))
    return () => on.forEach(([n, f]) => document.removeEventListener(n, f as EventListener))
  }, [upload])

  async function run() {
    if (current) { onResult(current, false); return }   // files unchanged: reuse last run
    setRunning(true)
    setErrs([])
    try {
      const list = KINDS.map(({ k }) => files[k]!.blob)
      const size = list.reduce((a, f) => a + f.size, 0)
      if (size > cfg.max_body) throw new Error(`3 ไฟล์รวมกัน ${(size / 1e6).toFixed(1)} MB เกินที่ส่งได้ ${(cfg.max_body / 1e6).toFixed(1)} MB`)
      onResult(await api<Result>('/api/process', {
        method: 'POST', body: new Blob(list),
        headers: { 'X-Files': encodeURIComponent(JSON.stringify(list.map(f => ({ name: f.name, size: f.size })))) },
      }), true)
    } catch (e) { setErrs([(e as Error).message]) }
    setRunning(false)
  }

  const n = Object.keys(files).length
  const hint = running ? 'อ่าน จับคู่ เขียน Excel และตรวจซ้ำ'
    : busy ? 'กำลังอ่านไฟล์…'
    : n < 3 ? `ปุ่มกดได้เมื่อครบ 3 ไฟล์ (ตอนนี้ ${n} ไฟล์)` : 'พร้อมประมวลผล ใช้เวลาราว 15 วินาที'

  return <main>
    <h1>อัปโหลดรายงาน 3 ไฟล์</h1>
    <p className="lead">ลากไฟล์ .xls มาวางได้ทีละไฟล์หรือพร้อมกัน แอพตรวจชนิดไฟล์จากหัวตารางเอง ไม่ต้องเรียงลำดับ</p>
    <div className={'slots' + (over ? ' over' : '')}>
      {KINDS.map(({ k, title, meta }) => {
        const f = files[k]
        return <section key={k} className={'slot' + (f ? '' : ' empty')} aria-label={title}>
          <div className="head"><span className="kind">{title}</span>
            {f ? <span className="pill ok">✓ พร้อม</span> : <span className="pill">รอไฟล์</span>}</div>
          {f
            ? <div className="file"><div className="mono">{f.name}</div><div>{int(f.rows)} แถว · {int(f.jobs)} Job · ยอดรวม {money(f.total)}</div></div>
            : <div className="drop">
                <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="#1D4E89" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 16V4M7 9l5-5 5 5M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3" /></svg>
                <span style={{ fontSize: 14 }}>ลากไฟล์ .xls มาวาง</span><label htmlFor="picker">หรือเลือกไฟล์</label>
              </div>}
          <dl className="meta">{meta.map(([a, b]) => <div key={a} style={{ display: 'contents' }}><dt>{a}</dt>
            <dd className={a === 'สูตร' ? 'mono' : undefined} style={a === 'สูตร' ? { fontWeight: 400, fontSize: 12 } : undefined}>{b}</dd></div>)}</dl>
          {f && <button type="button" className="btn" style={{ alignSelf: 'flex-start' }} onClick={() => picker.current?.click()}>เปลี่ยนไฟล์</button>}
        </section>
      })}
    </div>
    <input ref={picker} type="file" id="picker" accept=".xls" multiple className="sr" tabIndex={-1} aria-hidden="true"
      onChange={e => { upload([...(e.target.files ?? [])]); e.target.value = '' }} />
    <div id="upErr" role="alert">{errs.map(m => <div key={m} className="note err" style={{ marginTop: 8 }}>{m}</div>)}</div>
    <div className="actions">
      <button type="button" className="btn primary big" disabled={n < 3 || busy > 0 || running} onClick={run}>
        {running ? 'กำลังประมวลผล…' : 'ประมวลผล'}</button>
      <span role="status">{hint}</span>
    </div>
  </main>
}
