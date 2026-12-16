import { useCallback, useEffect, useRef, useState } from 'react'
import { api, packed, type Config, type FileInfo, type Kind, type Result } from '../api'
import type { Files } from '../router'
import { int, money } from '../format'

const KINDS: { k: Kind; name: string; uses: string; formula?: string; optional?: boolean }[] = [
  { k: 'SS', name: 'Summary Shipment', uses: 'ใช้ยอด Revenue' },
  { k: 'IR', name: 'Invoice Report', uses: 'ใช้ยอด Total', formula: '= AmtNoVat + AmtVat 0 + AmtVat (คอลัมน์ใหม่)' },
  { k: 'RR', name: 'Receipt Report', uses: 'ใช้ยอด Total' },
  { k: 'OS', name: 'Oversea List', uses: 'ไม่บังคับ · ใช้ Tax Inv No, Voucher No, DN/CN', optional: true },
]
const REQUIRED = KINDS.filter(x => !x.optional)

function Processing({ names }: { names: string[] }) {
  const [sec, setSec] = useState(0)
  useEffect(() => { const t = setInterval(() => setSec(s => s + 1), 1000); return () => clearInterval(t) }, [])
  return <main aria-busy="true">
    <h1>กำลังประมวลผล…</h1>
    <p className="lead">อ่าน 3 ไฟล์ จับคู่ตาม Job No เขียน Excel แล้วตรวจซ้ำ เสร็จแล้วจะไปหน้าตารางเอง</p>
    <div className="card stack" style={{ gap: 14 }}>
      <div className="flow" aria-hidden="true">
        <div className="docs">{(['SS', 'IR', 'RR'] as Kind[]).map((k, i) => <span key={k} className="doc" style={{ animationDelay: i * 0.25 + 's' }}>{k}</span>)}</div>
        <div className="track">{[0, 1, 2, 3].map(i => <i key={i} style={{ animationDelay: i * 0.4 + 's' }} />)}</div>
        <span className="doc out">Job Mapping<small>.xlsx</small></span>
      </div>
      <div role="status" style={{ display: 'flex', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap', fontSize: 14 }}>
        <span>{names.join(' · ')}</span>
        <span className="num">ผ่านไป {sec} วินาที{sec >= 15 ? ' (ไฟล์ใหญ่อาจใช้ถึง 1 นาที)' : ''}</span>
      </div>
    </div>
    <div className="sheet" style={{ marginTop: 20, padding: 16 }} aria-hidden="true">
      <div style={{ display: 'flex', gap: 8, marginBottom: 16 }}>{[90, 80, 80, 110].map((w, i) => <div key={i} className="skel" style={{ height: 30, width: w }} />)}</div>
      {[...Array(8)].map((_, i) => <div key={i} className="skel rise" style={{ height: 18, marginTop: i ? 12 : 0, opacity: 1 - i * 0.09, animationDelay: `${i * 0.08}s, 0s` }} />)}
    </div>
  </main>
}

const UploadIcon = () => <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 16V4M7 9l5-5 5 5M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3" /></svg>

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
        const p = await packed(f)
        onFile(await api<FileInfo>('/api/file', { method: 'POST', headers: { ...p.headers, 'X-Filename': encodeURIComponent(f.name) }, body: p.body }), f)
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
      const list = KINDS.flatMap(({ k }) => files[k] ? [files[k]!.blob] : [])
      const p = await packed(new Blob(list))
      if (p.body.size > cfg.max_body) throw new Error(`ไฟล์รวมกันหลังบีบอัดยัง ${(p.body.size / 1e6).toFixed(1)} MB เกินที่ส่งได้ ${(cfg.max_body / 1e6).toFixed(1)} MB ให้ export ช่วงวันที่ให้แคบลง`)
      onResult(await api<Result>('/api/process', {
        method: 'POST', body: p.body,
        headers: { ...p.headers, 'X-Files': encodeURIComponent(JSON.stringify(list.map(f => ({ name: f.name, size: f.size })))) },
      }), true)
    } catch (e) { setErrs([(e as Error).message]) }
    setRunning(false)
  }

  const n = REQUIRED.filter(({ k }) => files[k]).length
  const hint = running ? 'อ่าน จับคู่ เขียน Excel และตรวจซ้ำ'
    : busy ? 'กำลังอ่านไฟล์…'
    : n < 3 ? `ปุ่มกดได้เมื่อครบ 3 ไฟล์ (ตอนนี้ ${n} ไฟล์)` : 'พร้อมประมวลผล ใช้เวลาราว 15 วินาที'

  if (running) return <Processing names={KINDS.map(({ k }) => files[k]?.name ?? k)} />
  return <main>
    <h1>อัปโหลดรายงาน 3 ไฟล์</h1>
    <p className="lead">เลือกหรือลากไฟล์ .xls ทั้ง 3 ไฟล์มาพร้อมกัน (เพิ่ม Oversea List ได้ถ้ามี) แอพรู้เองว่าไฟล์ไหนเป็นรายงานอะไร ไม่ต้องเรียงลำดับ</p>
    <div className={'upbox' + (over ? ' over' : '')}>
      <label htmlFor="picker" className="dropzone">
        <span className="cta-icon big"><UploadIcon /></span>
        <b>{n ? 'ลากไฟล์มาวางเพื่อเพิ่มหรือเปลี่ยนไฟล์' : 'ลากไฟล์ .xls ทั้ง 3 ไฟล์มาวางที่นี่'}</b>
        <span>หรือ <u>กดเพื่อเลือกไฟล์</u> (กด Ctrl ค้างเพื่อเลือกหลายไฟล์)</span>
      </label>
      <ul className="filelist" aria-label="สถานะไฟล์">
        {KINDS.map(({ k, name, uses, formula, optional }) => {
          const f = files[k]
          return <li key={k} className={f ? 'done' : ''}>
            <span className="badge" aria-hidden="true">{f ? '✓' : k}</span>
            <span className="name"><b>{name}</b><span>{k} · {uses}{formula && <> <span className="formula">{formula}</span></>}</span></span>
            <span className="fileinfo">{f
              ? <><span className="fn">{f.name}</span><span>{int(f.jobs)} Job · <span className="num">{money(f.total)}</span></span></>
              : <span className="pill">{optional ? 'ไม่บังคับ' : 'รอไฟล์'}</span>}</span>
          </li>
        })}
      </ul>
    </div>
    <input ref={picker} type="file" id="picker" accept=".xls" multiple className="sr"
      onChange={e => { upload([...(e.target.files ?? [])]); e.target.value = '' }} />
    <div id="upErr" role="alert">{errs.map(m => <div key={m} className="note err" style={{ marginTop: 8 }}>{m}</div>)}</div>
    <div className="actions">
      <button type="button" className="btn primary big" disabled={n < 3 || busy > 0 || running} onClick={run}>
        {running && <span className="spin" aria-hidden="true" />}{running ? 'กำลังประมวลผล…' : 'ประมวลผล'}</button>
      <span className="progress" aria-hidden="true">{REQUIRED.map(({ k }) => <i key={k} className={files[k] ? 'on' : ''} />)}</span>
      <span role="status">{hint}</span>
    </div>
  </main>
}
