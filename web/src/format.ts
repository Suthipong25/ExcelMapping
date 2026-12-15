export const money = (v: number | null | undefined) =>
  v == null ? '' : Number(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
export const int = (v: number) => Number(v).toLocaleString('en-US')
export const pct = (a: number, b: number) => (b ? ((a / b) * 100).toFixed(1) + '%' : '0%')
