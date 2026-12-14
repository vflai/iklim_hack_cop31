let REGION = ''
export const setRegion = (r: string) => { REGION = r }
export const withRegion = (u: string) => REGION && !u.startsWith('/api/regions') && !u.startsWith('/api/istanbul') ? u + (u.includes('?') ? '&' : '?') + 'r=' + REGION : u
export const j = async (u: string, init?: RequestInit) => {
  const r = await fetch(withRegion(u), init)
  if (!r.ok) throw new Error(`İstek başarısız (${r.status})`)
  return r.json()
}
export const fmt = (v: number | null | undefined, d = 1) =>
  v == null || Number.isNaN(v) ? '—' : v.toLocaleString('tr-TR', { minimumFractionDigits: d, maximumFractionDigits: d })
export const HEAT = ['#5eead4', '#a3e635', '#facc15', '#fb923c', '#f87171']
export const HEAT_NAMES = ['Serin', 'Ilık', 'Orta', 'Sıcak', 'Çok sıcak']
export const CENTER: [number, number] = [28.85, 41.03]
