import { useEffect, useMemo, useRef, useState } from 'react'
import MapExport from './MapExport'
import maplibregl from 'maplibre-gl'
import { Area, Bar, BarChart, Cell, CartesianGrid, ComposedChart, Line, Pie, PieChart, ResponsiveContainer, Tooltip as RTip, XAxis, YAxis } from 'recharts'
import { HEAT, HEAT_NAMES, fmt, j, setRegion, withRegion } from './api'

type Any = any
const SESSION = Date.now()
const NAV: [string, string][] = [['Genel', '🗺'], ['Bölgeler', '◎'], ['Değişim', '◔'], ['Senaryo', '🌳'], ['Mahalleler', '☰'], ['Rapor', '⇩']]
const VIEWS = ['Isı sınıfı', 'Kırılganlık', '3-30-300', 'Değişim', 'Kapalı']
const VECS: [string, string, string][] = [['trees', 'Ağaç', '#22c55e'], ['green', 'Yeşil alan', '#a3e635'], ['moist', 'Nemli alan', '#38bdf8']]
const pad = () => { const w = window.innerWidth; return { left: Math.min(470, w * 0.45), top: 60, right: 80, bottom: 150 } }

const bounds = (g: Any): [[number, number], [number, number]] => {
  let a = 1e9, b = 1e9, c = -1e9, d = -1e9
  const w = (x: Any) => { if (typeof x[0] === 'number') { a = Math.min(a, x[0]); c = Math.max(c, x[0]); b = Math.min(b, x[1]); d = Math.max(d, x[1]) } else x.forEach(w) }
  w(g.coordinates); return [[a, b], [c, d]]
}
const FEAT: Record<string, string> = { tree: 'Ağaç', shrub: 'Çalılık', grass: 'Çim', crop: 'Tarım', built: 'Yapılaşma', bare: 'Çıplak zemin', water: 'Su', ndvi: 'Bitki örtüsü', ndbi: 'Yapı yoğunluğu', ndwi: 'Nem / su', albedo: 'Yüzey yansıtması', dem: 'Yükseklik', slope: 'Eğim', water_dist: 'Suya uzaklık', tree90: 'Ağaç (90 m çevre)', built90: 'Yapı (90 m çevre)', tree270: 'Ağaç (270 m çevre)', built270: 'Yapı (270 m çevre)', t2m: 'Hava sıcaklığı' }
const heatCol = (v: number, lo: number, hi: number) => HEAT[Math.max(0, Math.min(4, Math.floor((v - lo) / (hi - lo + 1e-9) * 5)))]

function Kpi({ cls, label, val, unit, delta, sub }: Any) {
  return <div className={'kpi-card ' + cls}><div className="kt"><span>{label}</span><i>↗</i></div><div className="v">{val}<small> {unit}</small></div>
    <div className="ks">{delta != null && <em className={delta > 0 ? 'up' : 'dn'}>{delta > 0 ? '+' : ''}{fmt(delta)}°</em>} <span>{sub}</span></div></div>
}

const MONTHS = ['Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık']
const fmtDay = (d: string) => { const x = new Date(d + 'T12:00:00'); return `${x.getDate()} ${MONTHS[x.getMonth()]} ${x.getFullYear()}` }

function DatePicker({ value, dates, max, onPick }: Any) {
  const v = new Date(value + 'T12:00:00')
  const [ym, setYm] = useState({ y: v.getFullYear(), m: v.getMonth() })
  const s2 = new Set((dates?.s2 ?? []).map((a: Any) => a.date)), l8 = new Set((dates?.l8 ?? []).map((a: Any) => a.date))
  const first = new Date(ym.y, ym.m, 1), off = (first.getDay() + 6) % 7, n = new Date(ym.y, ym.m + 1, 0).getDate()
  const go = (d: number) => { const x = new Date(ym.y, ym.m + d, 1); setYm({ y: x.getFullYear(), m: x.getMonth() }) }
  const iso = (d: number) => `${ym.y}-${String(ym.m + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}`
  return <div className="cal glass">
    <div className="calh"><button onClick={() => go(-1)}>‹</button><b>{MONTHS[ym.m]} {ym.y}</b><button onClick={() => go(1)}>›</button></div>
    <div className="calg">{['Pt', 'Sa', 'Ça', 'Pe', 'Cu', 'Ct', 'Pz'].map(d => <small key={d}>{d}</small>)}
      {Array.from({ length: off }, (_, i) => <span key={'e' + i} />)}
      {Array.from({ length: n }, (_, i) => { const d = i + 1, k = iso(d); const dis = k > max; return <button key={k} disabled={dis} className={(k === value ? 'sel ' : '') + (k === max ? 'today' : '')} onClick={() => onPick(k)}>{d}<em>{s2.has(k) && <u className="g" />}{l8.has(k) && <u className="b" />}</em></button> })}</div>
    <div className="calf"><u className="g" /> Sentinel-2 <u className="b" /> Landsat termal</div>
  </div>
}

export default function App() {
  const [st, setSt] = useState<Any>(null)
  const [cat, setCat] = useState<Any[]>([])
  const [layer, setLayer] = useState('lst')
  const [year, setYear] = useState(2025)
  const [yearB, setYearB] = useState(2017)
  const [view, setView] = useState('Kapalı')
  const [tab, setTab] = useState('Genel')
  const [district, setDistrict] = useState('')
  const [nbSel, setNbSel] = useState(0)
  const [areas, setAreas] = useState<Any[]>([])
  const [bnd, setBnd] = useState<Any>(null)
  const [sum, setSum] = useState<Any>(null)
  const [nb, setNb] = useState<Any>(null)
  const [opacity, setOpacity] = useState(0.85)
  const [satellite, setSatellite] = useState(false)
  const [cmp, setCmp] = useState(false)
  const [cmpYear, setCmpYear] = useState(2017)
  const [split, setSplit] = useState(50)
  const [pt, setPt] = useState<Any>(null)
  const [err, setErr] = useState('')
  const [tour, setTour] = useState(() => !localStorage.getItem('sk_tour'))
  const [tourStep, setTourStep] = useState(0)
  const [scen, setScen] = useState<Any>(null)
  const [exporting, setExporting] = useState(false)
  const [acts, setActs] = useState<Any[] | null>(null)
  const [now, setNow] = useState<Any>(null)
  const picked = useRef(false)
  const [scenBusy, setScenBusy] = useState(false)
  const [budget, setBudget] = useState(10)
  const [mode, setMode] = useState('tree')
  const [ass, setAss] = useState<Any>({})
  const [te, setTe] = useState<Any>(null)
  const [play, setPlay] = useState(false)
  const [tip, setTip] = useState<Any>(null)
  const [vec, setVec] = useState<string[]>(['trees'])
  const [mapReady, setMapReady] = useState(false)
  const [tick, setTick] = useState(0)
  const [tmode, setTmode] = useState<'year' | 'day'>('day')
  const [dayLayer, setDayLayer] = useState('d_thermal')
  const [day, setDay] = useState(new Date().toISOString().slice(0, 10))
  const [dates, setDates] = useState<Any>(null)
  const [dinfo, setDinfo] = useState<Any>(null)
  const [calOpen, setCalOpen] = useState(false)
  const [region, setReg] = useState('')
  const [regions, setRegions] = useState<Any[]>([])
  const [ist, setIst] = useState<Any[]>([])
  const [rq, setRq] = useState('')
  const [rdemo, setRdemo] = useState(false)
  const [confirmD, setConfirmD] = useState<Any>(null)
  const [ibnd, setIbnd] = useState<Any>(null)
  const [jobSlug, setJob] = useState('')
  const [pending, setPending] = useState('')
  const [pilotNames, setPilotNames] = useState<string[]>([])
  const istRef = useRef<Any>(null)
  const mapEl = useRef<HTMLDivElement>(null)
  const map2El = useRef<HTMLDivElement>(null)
  const map = useRef<maplibregl.Map | null>(null)
  const map2 = useRef<maplibregl.Map | null>(null)
  const markers = useRef<maplibregl.Marker[]>([])
  const ref = useRef<Any>({})
  const area = nbSel ? `n:${nbSel}` : district ? `d:${district}` : ''
  const rArea = district ? `d:${district}` : ''
  ref.current = { district, nbSel, year, areas }
  const flash = (m: string) => { setErr(m); setTimeout(() => setErr(''), 4000) }

  useEffect(() => {
    if (!region) j('/api/status').then(setSt).catch(() => flash('Sunucuya ulaşılamadı'))
    j('/api/layers').then((c: Any[]) => setCat(c.map(g => ({ ...g, items: g.items.filter((i: Any) => !/^fc_|^growth/.test(i.id)) })).filter(g => g.items.length))).catch(() => {})
    j('/api/areas').then(d => setAreas(d.districts)).catch(() => {})
    j('/api/boundaries').then(setBnd).catch(() => {})
    if (!region) fetch('/api/areas').then(r => r.json()).then(d => setPilotNames(d.districts.map((x: Any) => x.name))).catch(() => {})
    j('/api/tree_effect').then(setTe).catch(() => {})
  }, [region])
  useEffect(() => { j('/api/istanbul/boundaries').then(setIbnd).catch(() => {}) }, [])
  useEffect(() => { setSum(null); j(`/api/summary?district=${encodeURIComponent(district)}&nb=${nbSel}`).then(setSum).catch(() => flash('Özet yüklenemedi')) }, [district, nbSel, region])
  useEffect(() => { j('/api/neighborhoods?year=' + year).then(setNb).catch(() => flash('Mahalleler yüklenemedi')) }, [year, scen, region])

  const baseStyle = useMemo(() => {
    const k = st?.maptiler
    const dark = k ? `https://api.maptiler.com/maps/dataviz-light/256/{z}/{x}/{y}.png?key=${k}` : 'https://basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png'
    const sat = k ? `https://api.maptiler.com/maps/hybrid/256/{z}/{x}/{y}.jpg?key=${k}` : 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'
    return { version: 8 as const, sources: { dark: { type: 'raster', tiles: [dark], tileSize: 256, attribution: '© MapTiler © OpenStreetMap © CARTO' }, sat: { type: 'raster', tiles: [sat], tileSize: 256, maxzoom: 19 } },
      layers: [{ id: 'dark', type: 'raster', source: 'dark' }, { id: 'sat', type: 'raster', source: 'sat', layout: { visibility: 'none' } }] }
  }, [st?.maptiler])

  const onMapClick = async (e: maplibregl.MapMouseEvent) => {
    const m = map.current!; const r = ref.current
    if (!r.district) {
      const f = m.queryRenderedFeatures(e.point, { layers: ['dist-fill'] })[0]
      if (f) { setDistrict(f.properties!.name); setNbSel(0); m.fitBounds(bounds(f.geometry), { padding: pad(), duration: 800 }); return }
      const g = m.getLayer('ist-fill') ? m.queryRenderedFeatures(e.point, { layers: ['ist-fill'] })[0] : null
      if (g) istRef.current?.({ ...g.properties, bbox: JSON.parse(g.properties!.bbox as string) })
      return
    }
    const f = m.queryRenderedFeatures(e.point, { layers: ['nb-fill'] })[0]
    if (!f) return
    setNbSel(+f.properties!.id)
    setPt({ loading: true })
    try { const p = await j(`/api/point?lon=${e.lngLat.lng}&lat=${e.lngLat.lat}&year=${Math.min(r.year, 2025)}`); setPt({ ...p, nb: f.properties }) }
    catch { setPt(null); flash('Bu nokta analiz alanının dışında') }
  }

  useEffect(() => {
    if (!st || !mapEl.current || map.current) return
    const m = new maplibregl.Map({ container: mapEl.current, style: baseStyle as Any, center: [28.85, 41.03], zoom: 11.6, minZoom: 8, maxZoom: 19.5, attributionControl: false })
    map.current = m
    m.on('style.load', () => setMapReady(true))
    m.on('click', onMapClick)
    m.on('mousemove', (e) => {
      const lays = (ref.current.district ? ['nb-fill'] : ['dist-fill', 'ist-fill']).filter(l => m.getLayer(l))
      if (!lays.length) return
      const f = m.queryRenderedFeatures(e.point, { layers: lays })[0]
      m.getCanvas().style.cursor = f ? 'pointer' : ''
      setTip(f ? { x: e.point.x, y: e.point.y, p: f.properties, dist: !ref.current.district } : null)
    })
    return () => { m.remove(); map.current = null; setMapReady(false) }
  }, [st])

  // sınır katmanları
  useEffect(() => {
    const m = map.current
    if (!m || !mapReady || !bnd || !nb) return
    if (!m.getStyle()) { m.once('style.load', () => setTick(t => t + 1)); return }
    const dl = bnd.districts.features.map((f: Any) => f.properties.lst); const lo = Math.min(...dl), hi = Math.max(...dl)
    const dist = { ...bnd.districts, features: bnd.districts.features.map((f: Any) => ({ ...f, properties: { ...f.properties, col: heatCol(f.properties.lst, lo, hi) } })) }
    const vals = nb.features.map((f: Any) => f.properties.lst); const nlo = Math.min(...vals), nhi = Math.max(...vals)
    const col = (p: Any) => view === 'Kırılganlık' ? heatCol(p.vulnerability, 0, 0.45) : view === '3-30-300' ? ['#f87171', '#fb923c', '#a3e635', '#5eead4'][p.score_3_30_300 ?? 0] : view === 'Değişim' ? heatCol(p.lst_change, -2, 3) : heatCol(p.lst, nlo, nhi)
    const nbd = { ...nb, features: nb.features.map((f: Any) => ({ ...f, properties: { ...f.properties, col: col(f.properties), series: undefined, forecast: undefined, attribution: undefined, sp: JSON.stringify(f.properties.series ?? {}), fc: JSON.stringify(f.properties.forecast ?? {}) } })) }
    const set = (id: string, data: Any) => { const s = m.getSource(id) as maplibregl.GeoJSONSource | undefined; if (s) s.setData(data); else m.addSource(id, { type: 'geojson', data }) }
    set('dist', dist); set('city', bnd.city); set('nb', nbd)
    if (ibnd) { const names = new Set(bnd.districts.features.map((f: Any) => f.properties.name)); set('ist', { ...ibnd, features: ibnd.features.map((f: Any) => ({ ...f, properties: { ...f.properties, bbox: JSON.stringify(f.properties.bbox), cov: names.has(f.properties.name) ? 1 : 0 } })) })
      if (!m.getLayer('ist-fill')) {
        m.addLayer({ id: 'ist-fill', type: 'fill', source: 'ist', paint: { 'fill-color': '#7b8780', 'fill-opacity': ['case', ['==', ['get', 'cov'], 1], 0, 0.14] } }, m.getLayer('dist-fill') ? 'dist-fill' : undefined)
        m.addLayer({ id: 'ist-line', type: 'line', source: 'ist', paint: { 'line-color': '#1f2937', 'line-width': 1.4, 'line-opacity': 0.55 } }, m.getLayer('dist-fill') ? 'dist-fill' : undefined)
      } }
    if (!m.getLayer('dist-fill')) {
      m.addLayer({ id: 'dist-fill', type: 'fill', source: 'dist', paint: { 'fill-color': ['get', 'col'], 'fill-opacity': 0.5 } })
      m.addLayer({ id: 'nb-fill', type: 'fill', source: 'nb', paint: { 'fill-color': ['get', 'col'], 'fill-opacity': 0.4 } })
      m.addLayer({ id: 'nb-line', type: 'line', source: 'nb', paint: { 'line-color': '#1f2937', 'line-opacity': 0.35, 'line-width': 1 } })
      m.addLayer({ id: 'dist-line', type: 'line', source: 'dist', paint: { 'line-color': '#111827', 'line-width': 2.6 } })
      m.addLayer({ id: 'city-line', type: 'line', source: 'city', paint: { 'line-color': '#111827', 'line-width': 4.5 } })
    }
  }, [mapReady, bnd, nb, view, tick, ibnd])

  // seçime göre görünürlük ve vurgu
  useEffect(() => {
    const m = map.current; if (!m || !m.getLayer('nb-fill')) return
    const none: Any = ['==', ['get', 'name'], '__yok__']
    m.setFilter('dist-fill', district ? none : null)
    const f: Any = district ? ['==', ['get', 'district'], district] : ['==', ['get', 'district'], '__yok__']
    m.setFilter('nb-fill', f); m.setFilter('nb-line', f)
    m.setPaintProperty('nb-fill', 'fill-opacity', view === 'Kapalı' ? ['case', ['==', ['get', 'id'], nbSel], 0.1, 0] : (district ? 0.22 : 0.45))
    m.setPaintProperty('nb-line', 'line-color', ['case', ['==', ['get', 'id'], nbSel], '#16a34a', '#1f2937'])
    m.setPaintProperty('nb-line', 'line-width', ['case', ['==', ['get', 'id'], nbSel], 4, 1])
    m.setPaintProperty('nb-line', 'line-opacity', ['case', ['==', ['get', 'id'], nbSel], 1, 0.35])
    m.setPaintProperty('dist-line', 'line-width', ['case', ['==', ['get', 'name'], district], 4, 2.6])
  }, [district, nbSel, view, mapReady, bnd, nb, layer, tick])
  useEffect(() => { const m = map.current; if (m?.getLayer('sat')) { m.setLayoutProperty('sat', 'visibility', satellite ? 'visible' : 'none'); m.setLayoutProperty('dark', 'visibility', satellite ? 'none' : 'visible') } }, [satellite])

  // uydu verisi yalnızca seçili alan için
  const setRaster = (m: maplibregl.Map | null, lyr: string, y: number | string, b: number, a: string) => {
    if (!m) return
    const go = () => {
      if (m.getLayer('lyr')) m.removeLayer('lyr')
      if (m.getSource('lyr')) m.removeSource('lyr')
      if (!a) return
      const url = lyr.startsWith('d_') ? `${location.origin}/tiles/daily/${lyr}/${y}/{z}/{x}/{y}.png?opacity=1&area=${encodeURIComponent(a)}${region ? '&r=' + region : ''}` : `${location.origin}/tiles/${lyr}/${y}/{z}/{x}/{y}.png?b=${b}&opacity=1&v=${SESSION}&area=${encodeURIComponent(a)}${region ? '&r=' + region : ''}`
      m.addSource('lyr', { type: 'raster', tiles: [url], tileSize: 256 })
      m.addLayer({ id: 'lyr', type: 'raster', source: 'lyr', paint: { 'raster-opacity': opacity, 'raster-fade-duration': 150 } }, m.getLayer('nb-fill') ? 'nb-fill' : undefined)
    }
    if (m.getStyle()) go(); else m.once('style.load', go)
  }
  useEffect(() => { if (mapReady) setRaster(map.current, tmode === 'day' ? dayLayer : layer, tmode === 'day' ? day : year, yearB, tmode === 'day' && dayLayer === 'hires' ? '' : rArea) }, [layer, year, yearB, rArea, mapReady, scen, tmode, dayLayer, day, region])
  useEffect(() => { if (tmode === 'day' && !dates) j('/api/daily/dates').then(setDates).catch(() => flash('Günlük veri listesi alınamadı')) }, [tmode])
  useEffect(() => { if (dates?.latest && !picked.current) { const d = dates.latest[dayLayer === 'd_thermal' ? 'l8' : 's2']; if (d) setDay(d) } }, [dates, dayLayer])
  useEffect(() => { setNow(null); if (!rArea || !dates?.latest?.l8) return; j(`/api/daily/stats?layer=d_thermal&date=${dates.latest.l8}&area=${encodeURIComponent(rArea)}`).then(setNow).catch(() => {}) }, [rArea, dates, region])
  useEffect(() => { if (tmode !== 'day' || !rArea) return; setDinfo({ loading: true }); j(`/api/daily/info?layer=${dayLayer}&date=${day}`).then(setDinfo).catch(() => { setDinfo(null); flash('Bu tarih için görüntü alınamadı') }) }, [tmode, dayLayer, day, rArea])
  useEffect(() => { if (map.current?.getLayer('lyr')) map.current.setPaintProperty('lyr', 'raster-opacity', opacity) }, [opacity])

  // vektör segmentler
  useEffect(() => {
    const m = map.current; if (!m || !mapReady) return
    VECS.forEach(([k, , col]) => {
      const id = 'v-' + k
      if (m.getLayer(id)) m.removeLayer(id)
      if (m.getSource(id)) m.removeSource(id)
      if (!rArea || !vec.includes(k)) return
      j(`/api/vectors?kind=${k}&area=${encodeURIComponent(rArea)}`).then(d => {
        if (m.getSource(id)) return
        m.addSource(id, { type: 'geojson', data: d })
        m.addLayer({ id, type: 'fill', source: id, paint: { 'fill-color': col, 'fill-opacity': 0.72, 'fill-outline-color': col } }, m.getLayer('nb-line') ? 'nb-line' : undefined)
      }).catch(() => {})
    })
  }, [rArea, vec, mapReady, region])

  // karşılaştırma
  useEffect(() => {
    if (!cmp || !map2El.current || !st) { map2.current?.remove(); map2.current = null; return }
    const m = new maplibregl.Map({ container: map2El.current, style: baseStyle as Any, center: map.current!.getCenter(), zoom: map.current!.getZoom(), interactive: false, attributionControl: false })
    map2.current = m
    const sync = () => m.jumpTo({ center: map.current!.getCenter(), zoom: map.current!.getZoom() })
    map.current!.on('move', sync)
    m.on('style.load', () => setRaster(m, layer, cmpYear, yearB, rArea || 'd:' + (areas[0]?.name ?? '')))
    return () => { map.current?.off('move', sync); m.remove(); map2.current = null }
  }, [cmp, cmpYear])

  useEffect(() => {
    if (!play) return
    const t = setInterval(() => setYear(y => { if (y >= 2025) { setPlay(false); return 2017 } return y + 1 }), 900)
    return () => clearInterval(t)
  }, [play])

  useEffect(() => {
    markers.current.forEach(x => x.remove()); markers.current = []
    if (!scen || !map.current) return
    scen.recommendations.forEach((r: Any, i: number) => { const el = document.createElement('div'); el.className = 'pin'; el.textContent = String(i + 1); markers.current.push(new maplibregl.Marker({ element: el }).setLngLat(r.centroid).addTo(map.current!)) })
  }, [scen])
  useEffect(() => {
    const m = map.current; if (!m || !mapReady || !m.getStyle()) return
    ;['plant-fill', 'plant-line'].forEach(i => m.getLayer(i) && m.removeLayer(i)); if (m.getSource('plant')) m.removeSource('plant')
    if (!scen?.sites) return
    m.addSource('plant', { type: 'geojson', data: scen.sites })
    m.addLayer({ id: 'plant-fill', type: 'circle', source: 'plant', paint: { 'circle-color': ['match', ['get', 'pri'], 3, '#065f46', 2, '#22c55e', '#bbf7d0'], 'circle-radius': ['interpolate', ['linear'], ['zoom'], 11, 5, 15, 11, 18, 20], 'circle-stroke-color': '#ffffff', 'circle-stroke-width': 2.5, 'circle-opacity': 0.95 } })
  }, [scen, mapReady, tick])

  const refreshRegions = () => j('/api/regions').then(setRegions).catch(() => {})
  useEffect(() => { refreshRegions() }, [])
  useEffect(() => { if (tab === 'Bölgeler' && !ist.length) j('/api/istanbul/districts').then(setIst).catch(() => flash('İlçe listesi alınamadı (Overpass)')) }, [tab])
  useEffect(() => { if (!regions.some(r => r.state === 'running' || r.state === 'queued')) return; const t = setInterval(refreshRegions, 4000); return () => clearInterval(t) }, [regions])
  const openRegion = (r: Any | null) => {
    const slug = r ? r.slug : ''
    setRegion(slug); setReg(slug); setDistrict(''); setNbSel(0); setPt(null); setScen(null); setSum(null); setBnd(null); setNb(null)
    if (!r) j('/api/status').then(setSt)
    const bb = r ? r.bbox : st?.bbox
    if (bb && map.current) map.current.fitBounds([[bb[0], bb[1]], [bb[2], bb[3]]], { padding: pad(), duration: 900 })
    setTab('Genel')
  }
  const startAuto = async (d: Any, force = false) => {
    setConfirmD(null)
    try {
      const m = await j('/api/regions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: d.id, demo: false, force }) })
      setJob(m.slug); refreshRegions(); setTab('Genel')
    } catch (e: any) {
      if (String(e.message).includes('409')) setConfirmD(d)
      else flash('Bu ilçe şu an analiz edilemiyor (çok büyük olabilir)')
    }
  }
  const selectIst = (p: Any) => {
    const here = bnd?.districts.features.some((f: Any) => f.properties.name === p.name)
    if (here) { pickDistrict(p.name); return }
    const fit = () => map.current?.fitBounds([[p.bbox[0], p.bbox[1]], [p.bbox[2], p.bbox[3]]], { padding: pad(), duration: 800 })
    const ready = regions.find(r => r.id === +p.id && !r.demo && r.state === 'ready')
    if (ready) { setPending(p.name); openRegion(ready); return }
    if (region && pilotNames.includes(p.name)) { setPending(p.name); openRegion(null); return }
    const run = regions.find(r => r.id === +p.id && !r.demo && (r.state === 'running' || r.state === 'queued'))
    fit()
    if (run) { setJob(run.slug); setTab('Genel'); return }
    if (Math.max(p.w_km, p.h_km) > 25) { flash(p.name + ' tek seferde analiz için çok büyük (>25 km)'); return }
    startAuto(p)
  }
  istRef.current = selectIst
  useEffect(() => { const r = regions.find(x => x.slug === jobSlug); if (r?.state === 'ready') { setPending(r.name); setJob(''); openRegion(r) } }, [regions, jobSlug])
  useEffect(() => { if (pending && bnd?.districts.features.some((f: Any) => f.properties.name === pending)) { const n = pending; setPending(''); pickDistrict(n) } }, [pending, bnd])
  const cancelJob = (slug: string) => j(`/api/regions/${slug}/cancel`, { method: 'POST' }).then(() => { setJob(''); refreshRegions() }).catch(() => {})
  const startRegion = async (d: Any, demo: boolean) => {
    setConfirmD(null)
    try { await j('/api/regions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: d.id, demo }) }); refreshRegions() }
    catch (e: any) { flash(e.message ?? 'Analiz başlatılamadı') }
  }
  const yt = (y: number) => st?.years?.find((a: Any) => a.year === y)?.type ?? ''
  const tchip = (t: string) => <span className={'badge ' + (t === 'Gözlem' ? 'good' : t === 'ML tahmin' ? 'bad' : 'gray')}>{t}</span>
  const m = (k: string) => st?.metrics?.[k]?.metrics
  const mt2 = m('M2_lst'); const mt5 = m('M5_forecast_backtest'); const bt24 = mt5?.['2024']
  const nbName = (id: number) => areas.flatMap((d: Any) => d.neighborhoods).find((x: Any) => x.id === id)?.name ?? ''
  const flyTo = (c: number[]) => map.current?.flyTo({ center: c as [number, number], zoom: 14.6 })
  const back = () => { if (nbSel) { setNbSel(0); setPt(null) } else if (district) { setDistrict(''); map.current?.flyTo({ center: [28.85, 41.03], zoom: 11.6 }) } }
  const pickDistrict = (d: string) => { setDistrict(d); setNbSel(0); const f = bnd?.districts.features.find((x: Any) => x.properties.name === d); if (f) map.current?.fitBounds(bounds(f.geometry), { padding: pad(), duration: 800 }) }

  const runScenario = async () => {
    setScenBusy(true)
    try {
      const r = await j('/api/scenario', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ area, budget: budget * 1e6, mode, assumptions: ass }) })
      setScen(r); setTab('Senaryo'); setActs(null)
      j('/api/actions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ area, budget: budget * 1e6 }) }).then(x => setActs(x.actions)).catch(() => setActs([]))
      if (r.sites?.features?.length) { const bb = new maplibregl.LngLatBounds(); r.sites.features.forEach((f: Any) => bounds(f.geometry).forEach(p => bb.extend(p as [number, number]))); map.current?.fitBounds(bb, { padding: pad(), duration: 900, maxZoom: 15.5 }) }
    } catch { flash('Senaryo hesaplanamadı, tekrar deneyin') }
    setScenBusy(false)
  }

  if (!st) return <div className="app"><div className="panel" style={{ left: 40, width: 300, padding: 20 }}><div className="skel" /><div className="skel" /></div></div>
  const legend = cat.flatMap(g => g.items).find((i: Any) => i.id === layer)?.legend
  const title = nbSel ? nbName(nbSel) : district || 'İstanbul'

  return (
    <div className="app">
      <div ref={mapEl} className="map" />
      {cmp && <div ref={map2El} className="map2" style={{ clipPath: `inset(0 ${100 - split}% 0 0)` }} />}
      {cmp && <div className="divider" style={{ left: `calc(100% * ${split / 100} - 2px)` }} onMouseDown={e => {
        const move = (ev: MouseEvent) => { setSplit(Math.max(5, Math.min(95, ev.clientX / window.innerWidth * 100))) }
        const up = () => { window.removeEventListener('mousemove', move); window.removeEventListener('mouseup', up) }
        window.addEventListener('mousemove', move); window.addEventListener('mouseup', up); e.preventDefault()
      }} />}

      <div className="topnav">
        <div className="brand">SerinKent</div>
        <div className="pillnav">{NAV.map(([t]) => <button key={t} className={tab === t ? 'on' : ''} onClick={() => setTab(t)}>{t}{t === 'Senaryo' && scen ? <em>{scen.recommendations.length}</em> : null}</button>)}</div>
        <div className="sp" />
        <div className="sel"><span>Katman</span><select value={layer} onChange={e => setLayer(e.target.value)}>{cat.map(g => <optgroup key={g.group} label={g.group}>{g.items.map((i: Any) => <option key={i.id} value={i.id}>{i.label}</option>)}</optgroup>)}</select></div>
        <div className="sel"><span>Karşılaştır</span><div style={{ display: 'flex', gap: 6 }}><button className={'chip' + (cmp ? ' on' : '')} style={{ padding: '1px 10px' }} onClick={() => setCmp(!cmp)}>{cmp ? 'Açık' : 'Kapalı'}</button>
          {cmp && <select value={cmpYear} onChange={e => setCmpYear(+e.target.value)}>{st.years.map((y: Any) => <option key={y.year}>{y.year}</option>)}</select>}</div></div>
        <div className="who"><span className={'badge ' + (st.mode === 'DEMO' ? 'bad' : 'good')}>{st.mode === 'DEMO' ? 'DEMO' : 'CANLI'}</span><small>{st.quota_left.toLocaleString('tr-TR')} istek</small></div>
      </div>
      <div className="ibs">
        <button className="ib" onClick={() => map.current?.zoomIn()}>+</button><button className="ib" onClick={() => map.current?.zoomOut()}>−</button>
        <button className="ib" title="Uydu / açık altlık" onClick={() => setSatellite(!satellite)}>🌐</button>
        <button className="ib" title="Opaklık" onClick={() => setOpacity(o => o > 0.5 ? 0.4 : 0.85)}>◐</button>
      </div>
      {err && <div className="toast">{err}</div>}

      <div className="panel">
        <div className="head">{(district || nbSel) ? <button onClick={back}>←</button> : null}<h1>{title}</h1>
          {sum && sum.change != null && <span className={'badge ' + (sum.change > 0 ? 'bad' : 'good')}>{sum.change > 0 ? '+' : ''}{fmt(sum.change)} °C</span>}</div>
        <div className="crumb"><b style={{ cursor: 'pointer' }} onClick={() => { setDistrict(''); setNbSel(0) }}>İstanbul</b>{district && <> › <b style={{ cursor: 'pointer' }} onClick={() => setNbSel(0)}>{district}</b></>}{nbSel ? <> › {nbName(nbSel)}</> : null} · {year} yaz ortalaması{region ? ' · ' + (regions.find(r => r.slug === region)?.name ?? '') : ''}</div>
        <div className="pills">{VIEWS.map(v => <button key={v} className={view === v ? 'on' : ''} onClick={() => setView(v)}>{v === 'Kapalı' ? 'Hepsi' : v}</button>)}</div>
        <div className="body">
          {confirmD && <div className="card confirm">
            <div className="ctitle">{confirmD.name}: büyük analiz</div>
            <div className="lbl" style={{ marginBottom: 10 }}>{confirmD.w_km} × {confirmD.h_km} km. Gerçek uydu verisi ~{confirmD.est_pu.toLocaleString('tr-TR')} PU kota harcar (aylık ücretsiz hak 10.000 PU). Devam edilsin mi?</div>
            <div className="why"><b>Neden zaman alıyor?</b><span>Seçtiğin ilçenin uydu görüntüleri şimdi Copernicus'tan indirilip modelle işleniyor. Proje yaklaşık 300 dakikada ayağa kaldırıldığı için İstanbul'un 39 ilçesinin tamamı önceden analiz edilmedi; her yeni ilçe ilk açılışta hesaplanır, sonra hazır gelir.</span></div>
            <div className="chips"><button className="chip on" onClick={() => startAuto(confirmD, true)}>Başlat</button><button className="chip" onClick={() => setConfirmD(null)}>Vazgeç</button></div></div>}
          {(() => { const jr = regions.find(r => r.slug === jobSlug); if (!jr) return null; const run = jr.state === 'running' || jr.state === 'queued'
            return <div className="card jobcard"><div className="ctitle">{jr.name} {run ? 'analiz ediliyor' : jr.state === 'error' ? 'analizi başarısız' : 'iptal edildi'}{run && <b>%{Math.round((jr.progress ?? 0) * 100)}</b>}</div>
              {run && <div className="bar big"><i style={{ width: Math.max(3, (jr.progress ?? 0) * 100) + '%', background: 'var(--black)' }} /></div>}
              {run && <div className="why"><b>Neden zaman alıyor?</b><span>Seçtiğin ilçenin uydu görüntüleri şimdi Copernicus'tan indirilip modelle işleniyor. Proje yaklaşık 300 dakikada ayağa kaldırıldığı için İstanbul'un 39 ilçesinin tamamı önceden analiz edilmedi; her yeni ilçe ilk açılışta hesaplanır, sonra hazır gelir.</span></div>}
              <div className="lbl" style={{ margin: '8px 0' }}>{jr.step}{run && !jr.demo ? ` · kota ~${jr.est_pu.toLocaleString('tr-TR')} PU` : ''}</div>
              <div className="chips">{run ? <button className="chip" onClick={() => cancelJob(jr.slug)}>İptal</button> : <><button className="chip on" onClick={() => startAuto({ id: jr.id, w_km: 0, h_km: 0, est_pu: jr.est_pu, name: jr.name })}>Tekrar dene</button><button className="chip" onClick={() => setJob('')}>Kapat</button></>}</div></div> })()}
          <div className="actrow">
            <button className="act green" disabled={scenBusy} onClick={runScenario}>{scenBusy ? 'Analiz ediliyor…' : '🌳 Ağaç dikim analizi'}</button>
            <button className="act" onClick={() => setExporting(true)}>🖨 Harita çıktısı</button></div>
          {!district && tab === 'Genel' && <div className="lbl" style={{ marginBottom: 10 }}>Haritadan istediğin ilçeye tıkla. Analiz edilmemişse otomatik başlar, hazır olunca açılır.</div>}
          {tab !== 'Bölgeler' && <div className="chips" style={{ marginBottom: 12 }}>
            <select className="chip" value={district} onChange={e => { const n = e.target.value; if (!n) { setDistrict(''); setNbSel(0); return } const f = ibnd?.features.find((x: Any) => x.properties.name === n); if (bnd?.districts.features.some((x: Any) => x.properties.name === n) || !f) pickDistrict(n); else selectIst({ ...f.properties, bbox: f.properties.bbox }) }}><option value="">İlçe seç</option>
              <optgroup label="Analiz edildi">{areas.map((d: Any) => <option key={d.name}>{d.name}</option>)}</optgroup>
              <optgroup label="Otomatik analiz edilir">{(ibnd?.features ?? []).filter((f: Any) => !areas.some((d: Any) => d.name === f.properties.name)).map((f: Any) => <option key={f.properties.id}>{f.properties.name}</option>)}</optgroup></select>
            {district && <select className="chip" value={nbSel} onChange={e => { const id = +e.target.value; setNbSel(id); const n = areas.flatMap((d: Any) => d.neighborhoods).find((x: Any) => x.id === id); if (n) flyTo(n.centroid) }}><option value={0}>Mahalle seç</option>{areas.find((d: Any) => d.name === district)?.neighborhoods.map((n: Any) => <option key={n.id} value={n.id}>{n.name}</option>)}</select>}
          </div>}
          {tab === 'Bölgeler' ? <div>
            {false && <div className="card confirm">
              <div className="ctitle">{confirmD.name}: büyük analiz</div>
              <div className="lbl" style={{ marginBottom: 10 }}>{confirmD.w_km} × {confirmD.h_km} km · gerçek Sentinel-2 / Landsat 2017–2025 indirilir, modeller eğitilir (yaklaşık {Math.max(5, Math.round(confirmD.est_pu / 120))}–{Math.max(10, Math.round(confirmD.est_pu / 60))} dk). Tahmini kota: <b style={{ color: 'var(--ink)' }}>~{confirmD.est_pu.toLocaleString('tr-TR')} PU</b> (aylık ücretsiz hakkın 10.000 PU'su).</div>
              <div className="chips"><button className="chip on" onClick={() => startAuto(confirmD, true)}>Gerçek veriyle başlat</button><button className="chip" onClick={() => startRegion(confirmD, true)}>Örnek veriyle dene</button><button className="chip" onClick={() => setConfirmD(null)}>Vazgeç</button></div></div>}
            <div className="ctitle">Bölgelerim</div>
            <div className={'reg' + (!region ? ' act' : '')}><div><b>Pilot alan</b><div className="lbl">Bağcılar · Esenler · Güngören · Bahçelievler</div></div>{!region ? <span className="badge good">Açık</span> : <button className="chip sm" onClick={() => openRegion(null)}>Aç</button>}</div>
            {regions.map(r => <div key={r.slug} className={'reg' + (region === r.slug ? ' act' : '')}><div style={{ flex: 1, minWidth: 0 }}><b>{r.name}{r.demo ? ' (örnek veri)' : ''}</b>
              <div className="lbl">{r.state === 'ready' ? 'Hazır' : r.state === 'error' ? r.step : r.step + '…'}</div>
              {(r.state === 'running' || r.state === 'queued') && <div className="bar" style={{ marginTop: 6 }}><i className="indet" style={{ width: '40%', background: 'var(--accent)' }} /></div>}</div>
              {r.state === 'ready' ? (region === r.slug ? <span className="badge good">Açık</span> : <button className="chip sm" onClick={() => openRegion(r)}>Aç</button>) : r.state === 'error' ? <span className="badge bad">Hata</span> : <span className="badge gray">Sürüyor</span>}</div>)}
            <div className="ctitle" style={{ marginTop: 16 }}>İstanbul ilçeleri <span className="lbl">{ist.length || ''}</span></div>
            <input className="search" placeholder="İlçe ara…" value={rq} onChange={e => setRq(e.target.value)} />
            {!ist.length && <><div className="skel" /><div className="skel" /></>}
            {ist.filter(d => d.name.toLocaleLowerCase('tr').includes(rq.toLocaleLowerCase('tr'))).map(d => { const big = Math.max(d.w_km, d.h_km) > 25; const have = regions.find(r => r.id === d.id && !r.demo)
              return <div className="reg" key={d.id}><div style={{ flex: 1 }}><b>{d.name}</b><div className="lbl">{d.w_km} × {d.h_km} km · ~{d.est_pu.toLocaleString('tr-TR')} PU</div></div>
                {have ? <span className="badge good">{have.state === 'ready' ? 'Hazır' : 'Sürüyor'}</span> : big ? <span className="badge gray">Çok büyük</span> : <button className="chip sm" onClick={() => selectIst(d)}>Analiz et</button>}</div> })}
          </div> : !sum ? <><div className="skel" /><div className="skel" /><div className="skel" /></> : <>
            {tab === 'Genel' && <>
              <div className="kpis">
                <Kpi cls="k1" label="Yüzey sıcaklığı" val={fmt(sum.lst)} unit="°C" delta={sum.change} sub="2017'ye göre" />
                <Kpi cls="k2" label="Son termal görüntü" val={now ? fmt(now.mean, 1) : '–'} unit="°C" sub={now ? `${fmtDay(now.date)} · alanın %${fmt(now.hot_pct, 0)}'i sıcak çeyrekte` : rArea ? 'alınıyor…' : 'ilçe seç'} />
                <Kpi cls="k3" label="Ağaç örtüsü" val={fmt(sum.tree_frac * 100)} unit="%" sub="10 m segmentasyon" />
                <Kpi cls="k3" label="Yapılaşma" val={fmt(sum.built_frac * 100, 0)} unit="%" sub="arazi örtüsü modeli" />
              </div>
              <div className="card">
                <div className="ctitle">Isı sınıfı dağılımı</div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <div style={{ width: 130, height: 130, flex: 'none', position: 'relative' }}><ResponsiveContainer><PieChart><Pie data={sum.classes} dataKey="pct" innerRadius={40} outerRadius={60} paddingAngle={2} stroke="none" cornerRadius={4}>{sum.classes.map((c: Any) => <Cell key={c.cls} fill={HEAT[c.cls]} />)}</Pie></PieChart></ResponsiveContainer>
                    <div className="donut"><b>%{fmt(sum.classes.filter((c: Any) => c.cls >= 3).reduce((a: number, c: Any) => a + c.pct, 0), 0)}</b><span>sıcak alan</span></div></div>
                  <div style={{ flex: 1 }}>{sum.classes.map((c: Any) => <div className="row" key={c.cls} style={{ padding: '3px 0', fontSize: 14 }}><i className="dot" style={{ background: HEAT[c.cls] }} /><span style={{ flex: 1 }}>{HEAT_NAMES[c.cls]}<small className="lbl" style={{ display: 'block', lineHeight: 1.1 }}>{c.lo == null ? `<${c.hi}` : c.hi == null ? `>${c.lo}` : `${c.lo}–${c.hi}`}°</small></span><b>%{fmt(c.pct, 0)}</b></div>)}</div></div><div className="lbl" style={{ marginTop: 6 }}>2025 yaz ortalaması, piksel payları</div></div>
              <div className="card">
                <div className="ctitle">Yaz sıcaklığı 2017–2025 <span className="lbl">°C</span></div>
                <div style={{ height: 150 }}><ResponsiveContainer><BarChart data={Object.entries(sum.series ?? {}).map(([y, v]) => ({ y, v, f: 0 }))} margin={{ top: 8, right: 4, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(0,0,0,.08)" /><XAxis dataKey="y" fontSize={11} tickLine={false} axisLine={false} stroke="#6b7280" /><YAxis domain={['dataMin - 1', 'dataMax + 0.5']} width={34} fontSize={11} tickLine={false} axisLine={false} stroke="#6b7280" tickFormatter={(v: number) => v.toFixed(0)} />
                  <RTip cursor={{ fill: 'rgba(0,0,0,.04)' }} formatter={(v: Any) => fmt(v) + ' °C'} />
                  <Bar dataKey="v" radius={[8, 8, 8, 8]}>{Object.keys(sum.series ?? {}).map(y => <Cell key={y} fill={+y === year ? '#111827' : '#c9d3cc'} />)}</Bar></BarChart></ResponsiveContainer></div></div>
              <div className="card">
                <div className="ctitle">Mahalle ısı takvimi <span className="lbl">en sıcak 8 · °C</span></div>
                {(() => { const rows = (nb?.features ?? []).filter((f: Any) => !district || f.properties.district === district).sort((a: Any, b: Any) => a.properties.rank - b.properties.rank).slice(0, 8); const yrs = Object.keys(rows[0]?.properties.series ?? {}); const all = rows.flatMap((f: Any) => Object.values(f.properties.series ?? {}) as number[]); const lo = Math.min(...all), hi = Math.max(...all)
                  return <div className="hgrid" style={{ gridTemplateColumns: `92px repeat(${yrs.length}, 1fr)` }}>{rows.map((f: Any) => [<span key={f.properties.id + 'n'} className="hn" onClick={() => { setNbSel(f.properties.id) }}>{f.properties.name}</span>, ...yrs.map(y => { const v = f.properties.series[y]; const t = (v - lo) / (hi - lo + 1e-6); return <i key={f.properties.id + y} title={`${y}: ${fmt(v)} °C`} style={{ background: `hsl(${95 - t * 80} ${60 + t * 20}% ${86 - t * 38}%)` }}>{Math.round(v)}</i> })])}
                    <span />{yrs.map(y => <small key={y}>{y.slice(2)}</small>)}</div> })()}<div className="lbl" style={{ marginTop: 6 }}>Sütunlar: 2017–2025 yaz ortalaması. Koyu turuncu daha sıcak.</div></div>
              <div className="lbl" style={{ margin: '4px 2px 6px' }}>Segmentler (seçili alanda)</div>
              <div className="chips">{VECS.map(([k, l, c]) => <button key={k} className={'chip' + (vec.includes(k) ? ' on' : '')} style={vec.includes(k) ? { background: c, color: '#fff' } : {}} onClick={() => setVec(vec.includes(k) ? vec.filter(x => x !== k) : [...vec, k])}>{l}</button>)}</div>
              {te && <div className="card" style={{ marginTop: 12 }}>
                <div className="ctitle">Ağacın etkisi <b style={{ fontSize: 22 }}>−{fmt(Math.abs(te.cooling_inside_vs_outside ?? 0), 1)} °C</b></div>
                <div style={{ height: 90 }}><ResponsiveContainer><ComposedChart data={te.profile}><XAxis dataKey="label" fontSize={11} interval={0} tickLine={false} axisLine={false} stroke="#6b7280" /><YAxis hide domain={['auto', 'auto']} /><RTip formatter={(v: Any) => fmt(v) + ' °C'} />
                  <Line dataKey="lst" stroke="#16a34a" strokeWidth={2.5} dot /></ComposedChart></ResponsiveContainer></div>
                <div className="lbl">Ağaca yakın alanlar daha serin</div></div>}
              {mt2?.cv?.blend && <div className="foot">Model hatası ±{fmt(mt2.cv.blend.mae?.[0] ?? mt2.cv.blend.mae, 1)} °C</div>}</>}
            {tab === 'Değişim' && <>
              <div className="chips"><select className="chip" value={yearB} onChange={e => setYearB(+e.target.value)}>{st.years.filter((y: Any) => y.year < 2026).map((y: Any) => <option key={y.year}>{y.year}</option>)}</select><span style={{ alignSelf: 'center' }}>→</span>
                <select className="chip" value={year} onChange={e => setYear(+e.target.value)}>{st.years.map((y: Any) => <option key={y.year}>{y.year}</option>)}</select></div>
              <div className="lbl" style={{ margin: '14px 0 6px' }}>Isınmanın nedenleri (°C)</div>
              {Object.entries(sum.attribution ?? {}).map(([k, v]: Any) => <div className="row" key={k}><span style={{ width: 96 }}>{({ yesil_kaybi: 'Yeşil kaybı', yapilasma: 'Yapılaşma', iklim: 'İklim', diger: 'Diğer' } as Any)[k] ?? k}</span>
                <div className="bar"><i style={{ width: Math.min(100, Math.abs(v) * 40) + '%', background: v > 0 ? '#f87171' : '#4ade80' }} /></div><b style={{ width: 56, textAlign: 'right' }}>{v > 0 ? '+' : ''}{fmt(v, 2)}</b></div>)}</>}
            {tab === 'Tahmin' && <>
              <div className="tiles">
                <div className="tile"><div className="lbl">2030 (BAU)</div><div className="big">{fmt(sum.forecast?.['2030']?.[1])}<small> °C</small></div><div className="lbl">{fmt(sum.forecast?.['2030']?.[0])}–{fmt(sum.forecast?.['2030']?.[2])}</div></div>
                <div className="tile"><div className="lbl">Sıcak alan</div><div className="big">%{fmt(sum.hot_pct_2030, 0)}</div></div></div>
              {bt24 && <div className="tile"><div className="lbl">Backtest 2024</div><div style={{ fontSize: 15 }}>Model <b>{fmt(bt24.mae_m5, 2)} °C</b> · kalıcılık {fmt(bt24.mae_persistence, 2)} °C · kapsama %{fmt(bt24.cover_cqr * 100, 0)}</div></div>}</>}
            {tab === 'Senaryo' && <>
              <div className="lbl">Bütçe</div><input type="range" min={1} max={100} value={budget} onChange={e => setBudget(+e.target.value)} style={{ width: '100%' }} />
              <div className="kpi"><b>{budget} milyon ₺</b><span className="lbl">≈ {Math.round(budget * 1e6 / (ass.tree_cost_try ?? st.assumptions.tree_cost_try)).toLocaleString('tr-TR')} ağaç</span></div>
              <div className="chips" style={{ margin: '4px 0 10px' }}>{[['tree', 'Ağaç'], ['roof', 'Serin çatı'], ['both', 'İkisi']].map(([k, l]) => <button key={k} className={'chip' + (mode === k ? ' on' : '')} onClick={() => setMode(k)}>{l}</button>)}</div>
              <details><summary>Varsayımlar</summary>{[['tree_cost_try', 'Ağaç maliyeti (₺)'], ['tree_water_l_year', 'Su (L/ağaç/yıl)'], ['crown_area_m2', 'Taç alanı (m²)'], ['elderly_weight', '65+ ağırlığı']].map(([k, l]) =>
                <div className="field" key={k}><span>{l}</span><input type="number" value={ass[k] ?? st.assumptions[k]} onChange={e => setAss({ ...ass, [k]: +e.target.value })} /></div>)}</details>
              <button className="btn" disabled={scenBusy} onClick={runScenario}>{scenBusy ? 'Hesaplanıyor…' : (area ? 'Seçili alan için hesapla' : 'Tüm alan için hesapla')}</button>
              {scen && <div style={{ marginTop: 14 }}>
                <div className="ctitle">Öncelikli uygulamalar</div>
                {acts === null ? <><div className="skel" /><div className="skel" /></> : acts.map((a: Any) => <div className="card act" key={a.kind + a.id} onClick={() => flyTo(a.centroid)}>
                  <div className="ah"><span className="an">{a.rank}</span><div style={{ flex: 1 }}><b>{a.kind === 'tree' ? 'Ağaç dikimi' : 'Serin çatı'}</b><div className="lbl">{a.name} · {a.district}</div></div><span className={'badge ' + (a.kind === 'tree' ? 'good' : 'gray')}>{a.kind === 'tree' ? a.qty.toLocaleString('tr-TR') + ' ağaç' : Math.round(a.qty / 1000).toLocaleString('tr-TR') + ' bin m²'}</span></div>
                  <div className="am"><span>Serinleme <b>{fmt(a.dT, 1)} °C</b></span><span>Maliyet <b>{fmt(a.cost_try / 1e6, 1)} M₺</b></span><span>Mahalle nüfusu <b>{a.pop.toLocaleString('tr-TR')}</b></span></div>
                  <div className="aw">{a.kind === 'tree'
                    ? <><div><b>Yüzey sıcaklığı:</b> gölge ve yaprak buharlaşması piksel sıcaklığını düşürür.</div><div><b>İnsan konforu:</b> yaya yolu ve çevre binalar serinler, {a.pop65.toLocaleString('tr-TR')} kişilik 65+ grubu en çok faydalanır.</div><div><b>Diğer:</b> karbon tutar, yağmur suyunu emer, yılda ~{Math.round(a.water_m3_year).toLocaleString('tr-TR')} m³ sulama suyu ister.</div></>
                    : <><div><b>Yüzey sıcaklığı:</b> yansıtma (albedo) artar, çatı güneş ısısını az depolar.</div><div><b>Bina içi:</b> üst kat iç sıcaklığı ve klima enerjisi düşer.</div><div><b>Uygunluk:</b> ağaç dikecek yer olmayan yoğun yapılaşmış mahallede tek seçenek.</div></>}</div></div>)}</div>}
              {scen && <div style={{ marginTop: 12 }}>
                <div className="tiles">
                  <div className="tile"><div className="lbl">Ağaç</div><div className="big">{scen.kpi.trees.toLocaleString('tr-TR')}</div></div>
                  <div className="tile"><div className="lbl">Serinleme</div><div className="big">{fmt(scen.kpi.mean_dT, 1)}<small> °C</small></div></div>
                  <div className="tile"><div className="lbl">Faydalanan</div><div className="big">{scen.kpi.people_cooled.toLocaleString('tr-TR')}</div></div>
                  <div className="tile"><div className="lbl">Maliyet</div><div className="big">{fmt(scen.kpi.cost_try / 1e6, 1)}<small> M₺</small></div></div></div>
                <div className="lbl" style={{ margin: '6px 0' }}>Nerelere dikilmeli (kişi·°C kazancına göre)</div>
                {scen.recommendations.map((r: Any, i: number) => <div className="rec" key={r.id} onClick={() => flyTo(r.centroid)}><div className="n">{i + 1}</div><div style={{ flex: 1 }}><b>{r.name}</b> <span className="lbl">{r.district}</span>
                  <div className="lbl">{r.trees.toLocaleString('tr-TR')} ağaç · {fmt(r.dT, 1)} °C · {r.pop.toLocaleString('tr-TR')} kişi</div>
                  <div className="why"><span>+{fmt(r.excess, 1)} °C sıcak</span><span>%{fmt(r.tree_pct, 0)} ağaç</span><span>{r.pop65.toLocaleString('tr-TR')} yaşlı</span></div></div></div>)}
                <details><summary>Tüm göstergeler</summary>{[['Su', Math.round(scen.kpi.water_m3_year).toLocaleString('tr-TR') + ' m³/yıl'], ['Kişi·°C', Math.round(scen.kpi.person_degC).toLocaleString('tr-TR')], ['65+ ağırlıklı', Math.round(scen.kpi.person_degC_65w).toLocaleString('tr-TR')],
                  ['Kişi·°C / 1M ₺', Math.round(scen.kpi.person_degC_per_1M_try).toLocaleString('tr-TR')]].map(([a, b]) => <div className="kpi" key={a}><span>{a}</span><b>{b}</b></div>)}</details></div>}</>}
            {tab === 'Mahalleler' && <div>
              {(nb?.features ?? []).filter((f: Any) => !district || f.properties.district === district).sort((a: Any, b: Any) => a.properties.rank - b.properties.rank).slice(0, 80).map((f: Any) => {
                const p = f.properties; const s = Object.values(p.series ?? {}) as number[]; const lo = Math.min(...s), hi = Math.max(...s)
                return <div className="row" key={p.id} style={{ cursor: 'pointer' }} onClick={() => { setDistrict(p.district); setNbSel(p.id); flyTo(f.geometry.type === 'Polygon' ? f.geometry.coordinates[0][0] : f.geometry.coordinates[0][0][0]) }}>
                  <b className="lbl" style={{ width: 24 }}>{p.rank}</b><span style={{ flex: 1, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{p.name}</span>
                  <svg width="54" height="18"><polyline fill="none" stroke="#f87171" strokeWidth="1.8" points={s.map((v, i) => `${i * 54 / Math.max(1, s.length - 1)},${17 - (v - lo) / (hi - lo + 1e-6) * 16}`).join(' ')} /></svg></div>
              })}</div>}
            {tab === 'Rapor' && <div style={{ display: 'grid', gap: 10 }}>
              <button className="btn ghost" onClick={() => { location.href = '/api/report/csv' }}>CSV indir</button>
              <button className="btn ghost" onClick={() => { location.href = '/api/report/geojson' }}>GeoJSON indir</button>
              <button className="btn ghost" onClick={() => { location.href = '/api/report/pdf' + (nbSel ? '?id=' + nbSel : '') }}>PDF mahalle karnesi</button></div>}
          </>}
        </div>
      </div>

      {exporting && map.current && (() => {
        const lbl = tmode === 'day' ? ({ d_truecolor: 'Gerçek renk', d_ndvi: 'NDVI', d_thermal: 'Yüzey sıcaklığı (°C)' } as Any)[dayLayer] : cat.flatMap(g => g.items).find((i: Any) => i.id === layer)?.label ?? ''
        const place = nbSel ? nbName(nbSel) + ' Mah. / ' + district : district ? district + ' İlçesi' : 'İstanbul'
        const f = bnd?.districts.features.find((x: Any) => x.properties.name === district)
        const bb = f ? bounds(f.geometry) : null
        const pal = tmode === 'day' ? (dayLayer === 'd_ndvi' ? ['#a50026', '#f46d43', '#fee08b', '#d9ef8b', '#66bd63', '#1a9850', '#006837'] : dayLayer === 'd_thermal' ? ['#5e4fa2', '#3288bd', '#66c2a5', '#e6f598', '#fee08b', '#fdae61', '#f46d43', '#9e0142'] : null) : legend?.palette
        const lg = pal ? { palette: pal, min: tmode === 'day' ? (dayLayer === 'd_ndvi' ? '-0,1' : dinfo?.lo ?? '') : legend.min, max: tmode === 'day' ? (dayLayer === 'd_ndvi' ? '0,8' : dinfo?.hi ?? '') : legend.max, label: lbl } : null
        const when = tmode === 'day' ? `${fmtDay(day)} tarihli uydu görüntüsü` : `${year} yaz ortalaması`
        const info = ['Konu: ' + lbl, 'Zaman: ' + when, 'Kaynak: Sentinel-2 L2A, Landsat 8/9 (Copernicus CDSE)', 'Çözünürlük: 10 m görsel, 30 m analiz', 'Koordinat sistemi: WGS 84, Web Mercator (EPSG:3857)', 'Altlık: © OpenStreetMap, © CARTO'].join('\n')
        const actTxt = acts?.length ? 'Öncelikli uygulamalar: ' + acts.map((a: Any) => `${a.rank}) ${a.name}: ${a.kind === 'tree' ? a.qty + ' ağaç' : Math.round(a.qty / 1000) + ' bin m² serin çatı'} (${fmt(a.dT, 1)} °C)`).join('; ') + '. ' : ''
        const notes = scen?.sites ? actTxt + `Ağaç dikim analizi: ${scen.kpi.trees.toLocaleString('tr-TR')} ağaç, ortalama serinleme ${fmt(scen.kpi.mean_dT, 1)} °C, tahmini maliyet ${fmt(scen.kpi.cost_try / 1e6, 1)} M₺. Yalnızca boş (çıplak, çim, çalılık) alanlar değerlendirilmiştir; yapılaşmış, su, mevcut ağaçlı ve tarım alanları ile 2030'a kadar yapılaşma baskısı olan hücreler dışlanmıştır. Öncelik; ısı fazlası, nüfus ve 65+ yoğunluğuna göre belirlenmiştir.` : 'Isı değerleri uydu yüzey sıcaklığıdır, hava sıcaklığı değildir. Tahmin ve senaryo sonuçları belirsizlik içerir.'
        return <MapExport map={map.current} onClose={() => setExporting(false)} ctx={{ title: place + ': ' + lbl, subtitle: when + ' · Kentsel ısı analizi', info, notes, legend: lg, legendOn: !!lg, focus: f ? f.geometry : null, fit: bb ? [bb[0][0], bb[0][1], bb[1][0], bb[1][1]] : null, district, hasSites: !!scen?.sites, vecs: VECS.filter(([k]) => vec.includes(k)).map(([, l, c]) => [l, c]) }} />
      })()}
      {tmode === 'year' && legend?.palette && rArea && <div className="lg"><div className="lbl">{cat.flatMap(g => g.items).find((i: Any) => i.id === layer)?.label}</div>
        <div className="legend">{legend.palette.map((c: string) => <i key={c} style={{ background: c }} />)}</div>
        <div className="lbl" style={{ display: 'flex', justifyContent: 'space-between' }}><span>{legend.min}</span><span>{legend.max}</span></div></div>}

      {tmode === 'day' && rArea && dayLayer !== 'd_truecolor' && dayLayer !== 'hires' && <div className="lg"><div className="lbl">{dayLayer === 'd_ndvi' ? 'NDVI' : 'Yüzey sıcaklığı (°C)'}</div>
        <div className="legend">{(dayLayer === 'd_ndvi' ? ['#a50026', '#f46d43', '#fee08b', '#d9ef8b', '#66bd63', '#1a9850', '#006837'] : ['#5e4fa2', '#3288bd', '#66c2a5', '#e6f598', '#fee08b', '#fdae61', '#f46d43', '#9e0142']).map(c => <i key={c} style={{ background: c }} />)}</div>
        <div className="lbl" style={{ display: 'flex', justifyContent: 'space-between' }}><span>{dayLayer === 'd_ndvi' ? '-0,1' : fmt(dinfo?.lo, 0)}</span><span>{dayLayer === 'd_ndvi' ? '0,8' : fmt(dinfo?.hi, 0)}</span></div></div>}
      <div className="time">
        {tmode === 'year' ? <>
          <div className="top"><button className="chip" onClick={() => setPlay(!play)}>{play ? '■' : '▶'}</button><span className="yr">{year}</span>{tchip(yt(year))}<div className="seg"><button className={(tmode as string) === 'year' ? 'on' : ''} onClick={() => setTmode('year')}>Yıllık</button><button className={(tmode as string) === 'day' ? 'on' : ''} onClick={() => setTmode('day')}>Günlük</button></div></div>
          <input type="range" min={2017} max={2025} value={year} onChange={e => setYear(+e.target.value)} />
          <div className="ticks"><span>2017</span><span>2021</span><span>2025</span></div></> : <>
          <div className="top">
            <button className="datebtn" onClick={() => setCalOpen(!calOpen)}>📅 {fmtDay(day)}</button>
            <button className="chip" onClick={() => { const l = dayLayer === 'd_thermal' ? dates?.latest?.l8 : dates?.latest?.s2; if (l) setDay(l) }}>Son veri</button>
            <button className="chip" onClick={() => setDay(new Date().toISOString().slice(0, 10))}>Bugün</button><div className="seg"><button className={(tmode as string) === 'year' ? 'on' : ''} onClick={() => setTmode('year')}>Yıllık</button><button className={(tmode as string) === 'day' ? 'on' : ''} onClick={() => setTmode('day')}>Günlük</button></div></div>
          <div className="chips" style={{ gap: 5 }}>{[['d_thermal', 'Termal'], ['d_ndvi', 'NDVI'], ['d_truecolor', 'Gerçek renk'], ['hires', 'Yüksek çöz.']].map(([k, l]) => <button key={k} className={'chip sm' + (dayLayer === k ? ' on' : '')} onClick={() => { setDayLayer(k); picked.current = false; if (k === 'hires') setSatellite(true) }}>{l}</button>)}
            <span className="lbl" style={{ marginLeft: 'auto', alignSelf: 'center' }}>{dayLayer === 'hires' ? 'Esri World Imagery (yüksek çözünürlük)' : !rArea ? 'Bir ilçe seç' : dinfo?.loading ? 'Görüntü alınıyor…' : dinfo ? `${fmtDay(dinfo.date)} · ${dinfo.sensor}${dinfo.age_days ? ` · ${dinfo.age_days} gün önce` : ''}` : ''}</span></div>
          {calOpen && <DatePicker value={day} dates={dates} max={new Date().toISOString().slice(0, 10)} onPick={(d: string) => { picked.current = true; setDay(d); setCalOpen(false) }} />}</>}
      </div>
      <div className="powered"><span>powered by</span><img src="/vflai_logo.png" alt="VFLAI" /></div>

      {tip && <div className="tip" style={{ left: tip.x, top: tip.y }}>{tip.dist && tip.p.lst === undefined
        ? `${tip.p.name}\n${tip.p.w_km} × ${tip.p.h_km} km\nTıkla: otomatik analiz`
        : tip.dist
        ? [['İlçe', tip.p.name], ['Yüzey Sıc.', `${fmt(tip.p.lst)} °C`], ['Mahalle', tip.p.n], ['Nüfus', Math.round(tip.p.pop).toLocaleString('tr-TR')]].map(([a, b]) => `${String(a).padEnd(12, '.')} ${b}`).join('\n')
        : (() => { const p = tip.p; return [['Mahalle', p.name], ['Yüzey Sıc.', `${fmt(p.lst)} °C`], ['Ağaç', `%${fmt(p.tree_frac * 100)}`], ['Sıra', `${p.rank} / ${p.n}`]].map(([a, b]) => `${String(a).padEnd(12, '.')} ${b}`).join('\n') })()}</div>}

      {pt && <div className="pop">
        <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 700, fontSize: 18 }}><span>{pt.nb?.name ?? 'Nokta'}</span><button className="chip" onClick={() => setPt(null)}>×</button></div>
        {pt.loading ? <><div className="skel" /><div className="skel" /></> : <>
          <div className="lbl" style={{ margin: '4px 0 2px' }}>Yaz yüzey sıcaklığı (°C)</div>
          <div style={{ height: 170 }}><ResponsiveContainer><ComposedChart data={pt.series.filter((s: Any) => s.year <= 2025 && s.type !== 'fc').map((s: Any) => ({ year: s.year, obs: s.type === 'obs' ? s.lst : null, ml: s.type === 'ml' ? s.lst : null, all: s.lst, scenario: s.scenario }))} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(0,0,0,.1)" /><XAxis dataKey="year" fontSize={11.5} tickLine={false} axisLine={false} stroke="#6b7280" /><YAxis domain={['dataMin - 1', 'dataMax + 1']} fontSize={11.5} width={34} tickLine={false} axisLine={false} stroke="#6b7280" tickFormatter={(v: number) => v.toFixed(0)} />
            <RTip contentStyle={{ background: '#fff', border: '1px solid rgba(0,0,0,.08)', borderRadius: 12 }} formatter={(v: Any) => fmt(v) + ' °C'} />
            <Line dataKey="all" stroke="#f97316" strokeWidth={2.5} dot={false} name="Sıcaklık" connectNulls />
            <Line dataKey="obs" stroke="none" dot={{ r: 4.5, fill: '#111827', stroke: '#fff', strokeWidth: 2 }} name="Uydu gözlemi" isAnimationActive={false} />
            <Line dataKey="ml" stroke="none" dot={{ r: 4, fill: '#fff', stroke: '#6b7280', strokeWidth: 2 }} name="Model ile tamamlanan" isAnimationActive={false} />
            {pt.series.some((s: Any) => s.scenario != null) && <Line dataKey="scenario" stroke="#16a34a" strokeDasharray="6 4" dot={false} name="Ağaçlandırma" />}</ComposedChart></ResponsiveContainer></div>
          <div className="lbl" style={{ display: 'flex', gap: 14 }}><span>● uydu gözlemi</span><span>○ model ile tamamlanan</span></div>
          <div className="lbl" style={{ margin: '8px 0 2px' }}>Bu nokta neden sıcak?</div>
          {pt.shap?.slice(0, 6).map((s: Any) => <div className="row" key={s.feature} style={{ padding: '3px 0' }}><span style={{ width: 132, fontSize: 14 }}>{FEAT[s.feature] ?? s.feature}</span>
            <div className="bar"><i style={{ width: Math.min(100, Math.abs(s.contrib) * 25) + '%', background: s.contrib > 0 ? '#f87171' : '#4ade80' }} /></div><b style={{ width: 50, textAlign: 'right', fontSize: 14 }}>{s.contrib > 0 ? '+' : ''}{fmt(s.contrib, 1)}</b></div>)}</>}
      </div>}

      {tour && <div className="tour"><div className="pop"><div style={{ fontWeight: 700, fontSize: 19 }}>SerinKent ({tourStep + 1}/3)</div>
        <p style={{ color: '#3b4540' }}>{['Haritada istediğin ilçeye tıkla. Analiz edilmemişse otomatik başlar.', 'Soldan sıcaklık, ısı sınıfları ve ağacın etkisini gör; alttan günlük uydu görüntüsünü seç.', '"Ağaç dikim analizi" ile öncelikli dikim ve serin çatı önerilerini al, "Harita çıktısı" ile PDF hazırla.'][tourStep]}</p>
        <button className="btn" onClick={() => { if (tourStep < 2) setTourStep(tourStep + 1); else { setTour(false); localStorage.setItem('sk_tour', '1') } }}>{tourStep < 2 ? 'Devam' : 'Başla'}</button></div></div>}
    </div>
  )
}
