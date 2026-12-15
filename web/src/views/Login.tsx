import { useState, type FormEvent } from 'react'
import { signIn, type Session } from '../api'

export default function Login({ message, onSignedIn }: { message: string; onSignedIn: (s: Session) => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const shown = err || message

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    try { onSignedIn(await signIn('password', { email, password })) }
    catch (x) { setErr((x as Error).message); setBusy(false) }
  }

  return <main>
    <form className="card login" onSubmit={submit}>
      <h1 style={{ fontSize: 24 }}>เข้าสู่ระบบ</h1>
      <label className="field">อีเมล<input type="email" autoComplete="username" required value={email} onChange={e => setEmail(e.target.value)} /></label>
      <label className="field">รหัสผ่าน<input type="password" autoComplete="current-password" required value={password} onChange={e => setPassword(e.target.value)} /></label>
      <div role="alert">{shown && <div className="note err">{shown}</div>}</div>
      <button type="submit" className="btn primary big" disabled={busy}>เข้าสู่ระบบ</button>
      <p style={{ margin: 0, fontSize: 13, color: 'var(--muted)' }}>ยังไม่มีบัญชีหรือลืมรหัสผ่าน ติดต่อผู้ดูแลแอพ</p>
    </form>
  </main>
}
