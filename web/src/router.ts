// Hash routing shared by App and the views (kept out of App.tsx so views don't import App back).
import { useEffect, useState } from 'react'
import type { FileInfo, Kind } from './api'

export type Files = Partial<Record<Kind, FileInfo & { blob: File }>>

export function useHash() {
  const [h, setH] = useState(location.hash)
  useEffect(() => {
    const f = () => setH(location.hash)
    addEventListener('hashchange', f)
    return () => removeEventListener('hashchange', f)
  }, [])
  return h
}
export const go = (h: string) => { location.hash = h }
