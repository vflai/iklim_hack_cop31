import { useEffect, useMemo, useRef, useState } from 'react'
import maplibregl from 'maplibre-gl'
import { Area, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip as RTip, XAxis, YAxis } from 'recharts'
import { CENTER, HEAT, HEAT_NAMES, fmt, j } from './api'

type Any = any
const SESSION = Date.now()
const TABS = ['Genel', 'Değişim', 'Tahmin', 'Senaryo', 'Mahalleler', 'Rapor']
const VIEWS = ['Isı sınıfı', 'Kırılganlık', '3-30-300', 'Değişim', 'Senaryo ΔT', 'Kapalı']
const PERIODS = ['Yaz Ortalaması', 'Haziran', 'Temmuz', 'Ağustos']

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
  const [sum, setSum] = useState<Any>(null)
  const [nb, setNb] = useState<Any>(null)
  const [opacity, setOpacity] = useState(0.85)
  const [base, setBase] = useState(0)
  const [cmp, setCmp] = useState(false)
  const [cmpLayer, setCmpLayer] = useState('truecolor')
  const [cmpYear, setCmpYear] = useState(2017)
  const [split, setSplit] = useState(50)
  const [pt, setPt] = useState<Any>(null)
  const [ptLoad, setPtLoad] = useState(false)
  const [err, setErr] = useState('')
  const [tour, setTour] = useState(() => !localStorage.getItem('sk_tour'))
  const [tourStep, setTourStep] = useState(0)
  const [scen, setScen] = useState<Any>(null)
  const [scenBusy, setScenBusy] = useState(false)
  const [budget, setBudget] = useState(10)
  const [mode, setMode] = useState('tree')
  const [ass, setAss] = useState<Any>({})
  const [ale, setAle] = useState<Any[]>([])
  const [te, setTe] = useState<Any>(null)
  const [play, setPlay] = useState(false)
  const [tip, setTip] = useState<Any>(null)
  const [zoom, setZoom] = useState(12)
  const [period, setPeriod] = useState(PERIODS[0])
  const mapEl = useRef<HTMLDivElement>(null)
  const map2El = useRef<HTMLDivElement>(null)
  const map = useRef<maplibregl.Map | null>(null)
  const map2 = useRef<maplibregl.Map | null>(null)
  const markers = useRef<maplibregl.Marker[]>([])

  const flash = (m: string) => { setErr(m); setTimeout(() => setErr(''), 4000) }

  useEffect(() => {
    j('/api/status').then(setSt).catch(() => flash('Sunucuya ulaşılamadı'))
    j('/api/layers').then(setCat).catch(() => {})
    j('/api/areas').then(d => setAreas(d.districts)).catch(() => {})
    j('/api/ale').then(setAle).catch(() => {})
    j('/api/tree_effect').then(setTe).catch(() => {})
  }, [])
  const area = nbSel ? `n:${nbSel}` : district ? `d:${district}` : ''
  useEffect(() => { setSum(null); j(`/api/summary?district=${encodeURIComponent(district)}&nb=${nbSel}`).then(setSum).catch(() => flash('Özet yüklenemedi')) }, [district, nbSel])
  useEffect(() => { j('/api/neighborhoods?year=' + year).then(setNb).catch(() => flash('Mahalleler yüklenemedi')) }, [year, scen])

  const baseStyle = useMemo(() => {
    const mt = st?.maptiler
    const sources: Any = mt
      ? { base: { type: 'raster', tiles: [`https://api.maptiler.com/maps/hybrid/256/{z}/{x}/{y}.jpg?key=${mt}`], tileSize: 256, attribution: '© MapTiler © OpenStreetMap' } }
      : { base: { type: 'raster', tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'], tileSize: 256, attribution: 'Esri World Imagery' } }
    sources.street = { type: 'raster', tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'], tileSize: 256, attribution: '© OpenStreetMap' }
    return { version: 8 as const, sources, layers: [{ id: 'street', type: 'raster', source: 'street', layout: { visibility: 'none' } }, { id: 'base', type: 'raster', source: 'base' }] }
  }, [st?.maptiler])

  // harita kurulumu
  useEffect(() => {
    if (!st || !mapEl.current || map.current) return
    const m = new maplibregl.Map({ container: mapEl.current, style: baseStyle as Any, center: CENTER, zoom: 12.6, minZoom: 10, maxZoom: 18, attributionControl: { compact: true } })
    map.current = m
    m.on('zoom', () => setZoom(m.getZoom()))
    m.on('click', async (e) => {
      const f = m.queryRenderedFeatures(e.point, { layers: ['nb-fill'] })
      setPtLoad(true); setPt({ loading: true })
      try { setPt(await j(`/api/point?lon=${e.lngLat.lng}&lat=${e.lngLat.lat}&year=${Math.min(year, 2025)}`)); if (f[0]) { setPt((p: Any) => ({ ...p, nb: f[0].properties })); setDistrict(f[0].properties.district); setNbSel(+f[0].properties.id) } }
      catch { setPt(null); flash('Bu nokta analiz alanının dışında') }
      setPtLoad(false)
    })
    m.on('mousemove', 'nb-fill', (e) => {
      const p = e.features?.[0]?.properties
      if (p) setTip({ x: e.point.x, y: e.point.y, p })
    })
    m.on('mouseleave', 'nb-fill', () => setTip(null))
    return () => { m.remove(); map.current = null }
  }, [st])

  // ikinci harita (karşılaştırma)
  useEffect(() => {
    if (!cmp || !map2El.current || !st) { map2.current?.remove(); map2.current = null; return }
    const m = new maplibregl.Map({ container: map2El.current, style: baseStyle as Any, center: map.current!.getCenter(), zoom: map.current!.getZoom(), interactive: false, attributionControl: false })
    map2.current = m
    const sync = () => m.jumpTo({ center: map.current!.getCenter(), zoom: map.current!.getZoom() })
    map.current!.on('move', sync)
    return () => { map.current?.off('move', sync); m.remove(); map2.current = null }
  }, [cmp, st])

  const setRaster = (m: maplibregl.Map | null, lyr: string, y: number, b: number) => {
    if (!m) return
    const go = () => {
      if (m.getLayer('lyr')) m.removeLayer('lyr')
      if (m.getSource('lyr')) m.removeSource('lyr')
      m.addSource('lyr', { type: 'raster', tiles: [`${location.origin}/tiles/${lyr}/${y}/{z}/{x}/{y}.png?b=${b}&opacity=1&v=${SESSION}&area=${encodeURIComponent(area)}`], tileSize: 256 })
      m.addLayer({ id: 'lyr', type: 'raster', source: 'lyr', paint: { 'raster-opacity': opacity, 'raster-fade-duration': 150 } }, m.getLayer('nb-fill') ? 'nb-fill' : undefined)
    }
    if (m.isStyleLoaded()) go(); else m.once('load', go)
  }
  useEffect(() => { setRaster(map.current, layer, year, yearB) }, [layer, year, yearB, st, scen, area])
  useEffect(() => { if (cmp) setRaster(map2.current, cmpLayer, cmpYear, yearB) }, [cmp, cmpLayer, cmpYear, st, area])
  useEffect(() => { if (map.current?.getLayer('lyr')) map.current.setPaintProperty('lyr', 'raster-opacity', opacity) }, [opacity])
  useEffect(() => { const m = map.current; if (m?.getLayer('street')) { m.setLayoutProperty('street', 'visibility', base ? 'visible' : 'none'); m.setLayoutProperty('base', 'visibility', base ? 'none' : 'visible') } }, [base])

  // mahalle poligonları
  const fillColor = (p: Any) => {
    if (view === 'Isı sınıfı') return HEAT[p.heat_class] ?? '#cbd5e1'
    if (view === 'Kırılganlık') { const t = Math.min(1, p.vulnerability * 2.2); return HEAT[Math.min(4, Math.floor(t * 5))] }
    if (view === '3-30-300') return ['#f87171', '#fb923c', '#a3e635', '#5eead4'][p.score_3_30_300] ?? '#cbd5e1'
    if (view === 'Değişim') return p.lst_change > 3 ? '#f87171' : p.lst_change > 2 ? '#fb923c' : p.lst_change > 1 ? '#facc15' : '#a3e635'
    if (view === 'Senaryo ΔT') return '#93c5fd'
    return '#cbd5e1'
  }
  useEffect(() => {
    const m = map.current; if (!m || !nb) return
    const go = () => {
      const data = { ...nb, features: nb.features.map((f: Any) => ({ ...f, properties: { ...f.properties, series: undefined, forecast: undefined, attribution: undefined, col: fillColor(f.properties), sparse: JSON.stringify(f.properties.series), fc: JSON.stringify(f.properties.forecast) } })) }
      if (m.getSource('nb')) (m.getSource('nb') as maplibregl.GeoJSONSource).setData(data)
      else {
        m.addSource('nb', { type: 'geojson', data })
        m.addLayer({ id: 'nb-fill', type: 'fill', source: 'nb', paint: { 'fill-color': ['get', 'col'], 'fill-opacity': 0.85 } })
        m.addLayer({ id: 'nb-line', type: 'line', source: 'nb', paint: { 'line-color': '#ffffff', 'line-width': 1.5 } })
      }
      m.setLayoutProperty('nb-fill', 'visibility', view === 'Kapalı' || layer === 'lst' && false ? 'none' : 'visible')
      m.setLayoutProperty('nb-line', 'visibility', 'visible'); m.setPaintProperty('nb-line', 'line-opacity', view === 'Kapalı' ? 0.45 : 1); m.setPaintProperty('nb-line', 'line-width', view === 'Kapalı' ? 0.8 : 1.5)
    }
    if (m.isStyleLoaded()) go(); else m.once('load', go)
  }, [nb, view, st])
  useEffect(() => { const m = map.current; if (m?.getLayer('nb-line')) { m.setPaintProperty('nb-line', 'line-color', ['case', ['==', ['get', 'id'], nbSel], '#0f6cbd', '#ffffff']); m.setPaintProperty('nb-line', 'line-width', ['case', ['==', ['get', 'id'], nbSel], 3, view === 'Kapalı' ? 0.8 : 1.5]) } }, [nbSel, nb, view])
  useEffect(() => { const m = map.current; if (m?.getLayer('nb-fill')) m.setPaintProperty('nb-fill', 'fill-opacity', view !== 'Kapalı' ? Math.min(0.85, layer === 'truecolor' ? 0.85 : 0.35) : 0) }, [layer, view, nb])

  // oynat
  useEffect(() => {
    if (!play) return
    const t = setInterval(() => setYear(y => { if (y >= 2030) { setPlay(false); return 2017 } return y + 1 }), 900)
    return () => clearInterval(t)
  }, [play])

  useEffect(() => {
    markers.current.forEach(x => x.remove()); markers.current = []
    if (!scen || !map.current) return
    scen.recommendations.forEach((r: Any, i: number) => { const el = document.createElement('div'); el.className = 'pin'; el.textContent = String(i + 1); markers.current.push(new maplibregl.Marker({ element: el }).setLngLat(r.centroid).addTo(map.current!)) })
  }, [scen])

  const yt = (y: number) => st?.years?.find((a: Any) => a.year === y)?.type ?? ''
  const tchip = (t: string) => <span className={'badge ' + (t === 'Gözlem' ? 'good' : t === 'ML tahmin' ? 'bad' : 'gray')}>{t}</span>
  const m = (k: string) => st?.metrics?.[k]?.metrics
  const flyTo = (c: number[]) => map.current?.flyTo({ center: c as [number, number], zoom: 14.2 })

  const runScenario = async () => {
    setScenBusy(true)
    try {
      const r = await j('/api/scenario', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ area, budget: budget * 1e6, mode, assumptions: ass }) })
      setScen(r); setLayer('scenario'); setView('Senaryo ΔT')
    } catch { flash('Senaryo hesaplanamadı, tekrar deneyin') }
    setScenBusy(false)
  }
  const download = (u: string) => { window.location.href = u }

  if (!st) return <div className="frame"><div className="card" style={{ margin: 40, width: 280 }}><div className="skel" /><div className="skel" /><div className="skel" /></div></div>
  const regionName = district ? `İstanbul · ${district}` : 'İstanbul · Pilot alan'
  const legend = cat.flatMap(g => g.items).find((i: Any) => i.id === layer)?.legend
  const mt2 = m('M2_lst'); const mt5 = m('M5_forecast_backtest'); const mt1 = m('M1_landcover')
  const bt24 = mt5?.['2024']

  return (
    <div className="frame">
      <div ref={mapEl} className="map" />
      {cmp && <div ref={map2El} className="map2" style={{ clipPath: `inset(0 ${100 - split}% 0 0)` }} />}
      {cmp && <div className="divider" style={{ left: `calc(${split}% - 2px)` }} onMouseDown={e => {
        const move = (ev: MouseEvent) => { const r = (e.target as HTMLElement).parentElement!.getBoundingClientRect(); setSplit(Math.max(5, Math.min(95, (ev.clientX - r.left) / r.width * 100))) }
        const up = () => { window.removeEventListener('mousemove', move); window.removeEventListener('mouseup', up) }
        window.addEventListener('mousemove', move); window.addEventListener('mouseup', up)
      }} />}

      <div className="top">
        <div className="card"><div className="lbl">İlçe</div>
          <select className="sel" value={district} onChange={e => { const d = e.target.value; setDistrict(d); setNbSel(0); const a = areas.find((x: Any) => x.name === d); if (a) { const cs = a.neighborhoods.map((n: Any) => n.centroid); const lon = cs.reduce((t: number, c: number[]) => t + c[0], 0) / cs.length, lat = cs.reduce((t: number, c: number[]) => t + c[1], 0) / cs.length; map.current?.flyTo({ center: [lon, lat], zoom: 13.4 }) } else map.current?.flyTo({ center: CENTER, zoom: 12.6 }) }}>
            <option value="">Tüm ilçeler</option>
            {areas.map((d: Any) => <option key={d.name} value={d.name}>{d.name}</option>)}
          </select></div>
        <div className="card"><div className="lbl">Mahalle</div>
          <select className="sel" value={nbSel} onChange={e => { const id = +e.target.value; setNbSel(id); const n = areas.flatMap((d: Any) => d.neighborhoods).find((x: Any) => x.id === id); if (n) flyTo(n.centroid) }}>
            <option value={0}>Tüm mahalleler</option>
            {areas.filter((d: Any) => !district || d.name === district).flatMap((d: Any) => d.neighborhoods).map((n: Any) => <option key={n.id} value={n.id}>{n.name}</option>)}
          </select></div>
        <div className="card"><div className="lbl">Harita Katmanı</div>
          <select className="sel" value={layer} onChange={e => setLayer(e.target.value)}>
            {cat.map(g => <optgroup key={g.group} label={g.group}>{g.items.map((i: Any) => <option key={i.id} value={i.id}>{i.label}</option>)}</optgroup>)}
          </select></div>
        <div className="card"><div className="lbl">Görünüm</div>
          <select className="sel" value={view} onChange={e => setView(e.target.value)}>{VIEWS.map(v => <option key={v}>{v}</option>)}</select></div>
        <div className="card"><div className="lbl">Yıl</div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            <select className="sel" value={year} onChange={e => setYear(+e.target.value)}>{st.years.map((y: Any) => <option key={y.year}>{y.year}</option>)}</select>{tchip(yt(year))}</div></div>
        <div className="sp" />
        <div className="card"><div className="lbl">Dönem</div>
          <select className="sel" value={period} onChange={e => setPeriod(e.target.value)}>{PERIODS.map(p => <option key={p}>{p}</option>)}</select></div>
        <div className="card" style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          <span className={'badge ' + (st.mode === 'DEMO' ? 'bad' : 'good')}>{st.mode === 'DEMO' ? 'DEMO VERİ' : 'CANLI'}</span>
          <span className="lbl">CDSE: {st.quota_left.toLocaleString('tr-TR')} istek kaldı</span></div>
      </div>
      {err && <div className="toast">{err}</div>}

      <div className="left">
        <div className="card">
          <div className="title"><span>{nbSel ? (areas.flatMap((d: Any) => d.neighborhoods).find((x: Any) => x.id === nbSel)?.name ?? '') : district || 'Tüm bölge'}</span><span className="lbl" style={{ fontSize: 13 }}>{sum ? fmt(sum.area_km2) : '…'} km²</span></div>
          <div className="sub"><span>Isı sırası: <b>{nb ? nb.features.filter((f: Any) => !district || f.properties.district === district).length : '…'}</b> mahalle</span>
            {sum && <span className={'badge ' + (sum.change > 0 ? 'bad' : 'good')}>{sum.change > 0 ? '+' : ''}{fmt(sum.change)} °C (2017→2025)</span>}</div>
        </div>
        <div className="seg">{TABS.map(t => <button key={t} className={tab === t ? 'on' : ''} onClick={() => setTab(t)}>{t}</button>)}</div>
        <div className="card body">
          {!sum ? <><div className="skel" /><div className="skel" /><div className="skel" /></> : <>
            {tab === 'Genel' && <>
              <div className="tiles">
                <div className="tile"><div className="lbl">Yüzey sıcaklığı</div><div className="big">{fmt(sum.lst)}<small> °C</small></div></div>
                <div className="tile"><div className="lbl">2030 tahmini</div><div className="big">{fmt(sum.forecast['2030'][1])}<small> °C</small></div></div>
                <div className="tile"><div className="lbl">Ağaç örtüsü</div><div className="big">%{fmt(sum.tree_frac * 100)}</div></div>
                <div className="tile"><div className="lbl">Yapılaşma</div><div className="big">%{fmt(sum.built_frac * 100, 0)}</div></div>
              </div>
              {sum.classes.map((c: Any) => <div className="row" key={c.cls}><i className="dot" style={{ background: HEAT[c.cls] }} />
                <span style={{ width: 76 }}>{HEAT_NAMES[c.cls]}</span>
                <div className="bar"><i style={{ width: c.pct + '%', background: HEAT[c.cls] }} /></div><b style={{ width: 44, textAlign: 'right' }}>%{fmt(c.pct, 0)}</b></div>)}
              {te && <div style={{ marginTop: 12, background: 'rgba(22,163,74,.09)', borderRadius: 14, padding: 12 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div><div className="lbl">Ağacın etkisi</div><div style={{ fontSize: 22, fontWeight: 700 }}>−{fmt(te.cooling_inside_vs_outside, 1)} °C</div></div>
                  <button className="chip" onClick={() => setLayer('trees')}>Haritada göster</button></div>
                <div style={{ height: 90 }}><ResponsiveContainer><ComposedChart data={te.profile}>
                  <XAxis dataKey="label" fontSize={11} interval={0} tickLine={false} /><YAxis hide domain={['auto', 'auto']} /><RTip formatter={(v: Any) => fmt(v) + ' °C'} />
                  <Line dataKey="lst" stroke="#15803d" strokeWidth={2.5} dot name="LST" /></ComposedChart></ResponsiveContainer></div>
                <div className="lbl">Ağaca yakın alanlar uzaktakilerden daha serin · {te.segments.toLocaleString('tr-TR')} ağaç parçası</div></div>}
              {mt2 && <div className="foot">Model hatası ±{fmt(mt2.cv.blend.mae[0], 1)} °C · {m('adversarial_validation')?.warning ? 'veri kayması var' : 'veri kayması yok'}</div>}</>}
            {tab === 'Değişim' && <>
              <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                <select className="chip" value={yearB} onChange={e => setYearB(+e.target.value)}>{st.years.filter((y: Any) => y.year < 2026).map((y: Any) => <option key={y.year}>{y.year}</option>)}</select>↔
                <select className="chip" value={year} onChange={e => setYear(+e.target.value)}>{st.years.map((y: Any) => <option key={y.year}>{y.year}</option>)}</select>
                <button className="chip on" onClick={() => setPlay(!play)}>{play ? '■ Dur' : '▶ Oynat'}</button></div>
              <div className="row"><span>Ortalama LST değişimi</span><b style={{ marginLeft: 'auto' }}>{fmt(sum.series[Math.min(year, 2025)] - sum.series[yearB])} °C</b></div>
              <div className="row"><span>Ağaç oranı</span><b style={{ marginLeft: 'auto' }}>%{fmt(sum.tree_frac * 100)}</b></div>
              <div className="row"><span>Yapılaşmış alan</span><b style={{ marginLeft: 'auto' }}>%{fmt(sum.built_frac * 100, 0)}</b></div>
              <div className="lbl" style={{ margin: '12px 0 4px' }}>Isınmanın nedenleri (SHAP, 2017→2025)</div>
              {Object.entries(sum.attribution).map(([k, v]: Any) => <div className="row" key={k}><span style={{ width: 90 }}>{({ yesil_kaybi: 'Yeşil kaybı', yapilasma: 'Yapılaşma', iklim: 'İklim', diger: 'Diğer' } as Any)[k]}</span>
                <div className="bar"><i style={{ width: Math.min(100, Math.abs(v) * 40) + '%', background: v > 0 ? '#dc2626' : '#16a34a' }} /></div><b style={{ width: 54, textAlign: 'right' }}>{v > 0 ? '+' : ''}{fmt(v, 2)}</b></div>)}
              <div className="foot">Toplam model farkı: <b>{fmt(sum.attribution_total, 2)} °C</b> (bileşenlerin toplamına eşit).</div></>}
            {tab === 'Tahmin' && <>
              <div className="lbl">BAU (hiçbir şey yapılmazsa) 2030</div>
              <div className="kpi"><span>Ortalama LST</span><b>{fmt(sum.forecast['2030'][1])} °C [{fmt(sum.forecast['2030'][0])}–{fmt(sum.forecast['2030'][2])}]</b></div>
              <div className="kpi"><span>Sıcak alan (&gt;43 °C)</span><b>%{fmt(sum.hot_pct_2030, 0)}</b></div>
              <div className="kpi"><span>Maruz kalan 65+ nüfus</span><b>{Math.round(sum.pop65_exposed_2030).toLocaleString('tr-TR')}</b></div>
              <div style={{ marginTop: 10, background: '#f9fafb', borderRadius: 10, padding: 10, fontSize: 12 }}>
                <div className="lbl">Backtest kartı</div>
                {bt24 ? <>2024 backtest MAE: <b>{fmt(bt24.mae_m5, 2)} °C</b> · kalıcılık: {fmt(bt24.mae_persistence, 2)} °C · trend: {fmt(bt24.mae_trend, 2)} °C<br />Kapsama: <b>%{fmt(bt24.cover_cqr * 100, 0)}</b> (ham %{fmt(bt24.cover_raw * 100, 0)})</> : 'Backtest hesaplanıyor…'}</div></>}
            {tab === 'Senaryo' && <>
              <div className="lbl">Bütçe ⇄ ağaç sayısı</div>
              <input type="range" min={1} max={100} value={budget} onChange={e => setBudget(+e.target.value)} />
              <div className="sub"><b>{budget} milyon ₺</b><span>≈ {Math.round(budget * 1e6 / (ass.tree_cost_try ?? st.assumptions.tree_cost_try)).toLocaleString('tr-TR')} ağaç</span></div>
              <div className="chips" style={{ margin: '8px 0' }}>{[['tree', 'Ağaç'], ['roof', 'Serin çatı'], ['both', 'İkisi']].map(([k, l]) => <button key={k} className={'chip' + (mode === k ? ' on' : '')} onClick={() => setMode(k)}>{l}</button>)}</div>
              <details><summary>Varsayımlar <span className="tag">VARSAYIM</span></summary>
                {[['tree_cost_try', 'Ağaç maliyeti (₺)'], ['tree_water_l_year', 'Su (L/ağaç/yıl)'], ['crown_area_m2', 'Taç alanı (m²)'], ['elderly_weight', '65+ ağırlığı']].map(([k, l]) =>
                  <div className="field" key={k}><span>{l}</span><input type="number" value={ass[k] ?? st.assumptions[k]} onChange={e => setAss({ ...ass, [k]: +e.target.value })} /></div>)}</details>
              <button className="btn" disabled={scenBusy} onClick={runScenario}>{scenBusy ? 'Hesaplanıyor…' : 'Hesapla'}</button>
              {scenBusy && <><div className="skel" /><div className="skel" /></>}
              {scen && <div style={{ marginTop: 12 }}>
                <div className="tiles">
                  <div className="tile"><div className="lbl">Ağaç</div><div className="big">{scen.kpi.trees.toLocaleString('tr-TR')}</div></div>
                  <div className="tile"><div className="lbl">Serinleme</div><div className="big">{fmt(scen.kpi.mean_dT, 1)}<small> °C</small></div></div>
                  <div className="tile"><div className="lbl">Faydalanan</div><div className="big">{scen.kpi.people_cooled.toLocaleString('tr-TR')}<small> kişi</small></div></div>
                  <div className="tile"><div className="lbl">Maliyet · Su</div><div className="big">{fmt(scen.kpi.cost_try / 1e6, 1)}<small> M₺ · {Math.round(scen.kpi.water_m3_year / 1000)} bin m³</small></div></div>
                </div>
                {scen.kpi.delta_vs_bau2030 != null && <div className="kpi" style={{ background: 'rgba(22,163,74,.12)', borderRadius: 10, padding: '8px 10px' }}><span>2030'da BAU'ya göre (alan ort.)</span><b>{fmt(scen.kpi.delta_vs_bau2030, 2)} °C</b></div>}
                <div className="lbl" style={{ margin: '12px 0 6px' }}>Nerelere dikilmeli (kişi·°C kazancına göre)</div>
                {scen.recommendations.map((r: Any, i: number) => <div className="rec" key={r.id} onClick={() => flyTo(r.centroid)}>
                  <div className="n">{i + 1}</div><div style={{ flex: 1 }}><b>{r.name}</b> <span className="lbl">{r.district}</span>
                    <div className="lbl">{r.trees.toLocaleString('tr-TR')} ağaç · {fmt(r.dT, 1)} °C · {r.pop.toLocaleString('tr-TR')} kişi</div>
                    <div className="why"><span>+{fmt(r.excess, 1)} °C sıcak</span><span>%{fmt(r.tree_pct, 0)} ağaç</span><span>{r.pop65.toLocaleString('tr-TR')} yaşlı</span></div></div></div>)}
                <details><summary>Tüm göstergeler</summary>
                  {[['En yüksek ΔT', fmt(scen.kpi.max_dT, 2) + ' °C'], ['Kişi·°C', Math.round(scen.kpi.person_degC).toLocaleString('tr-TR')], ['65+ ağırlıklı kişi·°C', Math.round(scen.kpi.person_degC_65w).toLocaleString('tr-TR')],
                    ['Kişi·°C / 1M ₺', Math.round(scen.kpi.person_degC_per_1M_try).toLocaleString('tr-TR')], ['Kişi·°C / 1000 m³', Math.round(scen.kpi.person_degC_per_1000m3).toLocaleString('tr-TR')]]
                    .map(([a, b]) => <div className="kpi" key={a}><span>{a}</span><b>{b}</b></div>)}</details>
                {scen.kpi.extrapolation && <span className="badge bad">Ekstrapolasyon</span>}
              </div>}
              {ale.length > 0 && <details><summary>Ağaç oranı → sıcaklık eğrisi</summary>
                <div style={{ height: 120 }}><ResponsiveContainer><ComposedChart data={ale.map(a => ({ x: Math.round(a.tree * 100), lst: a.lst, band: [a.lo, a.hi] }))}>
                  <XAxis dataKey="x" unit="%" fontSize={10} /><YAxis domain={['auto', 'auto']} fontSize={10} width={30} /><Area dataKey="band" fill="#e5e7eb" stroke="none" /><Line dataKey="lst" stroke="#111" dot={false} /></ComposedChart></ResponsiveContainer></div></details>}</>}
            {tab === 'Mahalleler' && <div>
              {(nb?.features ?? []).filter((f: Any) => !district || f.properties.district === district).sort((a: Any, b: Any) => a.properties.rank - b.properties.rank).slice(0, 80).map((f: Any) => {
                const p = f.properties; const s = JSON.parse(f.properties.sparse || '{}')
                const pts = Object.keys(s).map(k => s[k]); const lo = Math.min(...pts), hi = Math.max(...pts)
                return <div className="row" key={p.id} style={{ cursor: 'pointer' }} onClick={() => { const c = f.geometry.coordinates[0]; const cc = Array.isArray(c[0][0]) ? c[0] : c; flyTo(cc[Math.floor(cc.length / 2)]) }}>
                  <b className="lbl" style={{ width: 20 }}>{p.rank}</b><span style={{ flex: 1, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{p.name}</span>
                  <svg width="54" height="18"><polyline fill="none" stroke="#dc2626" strokeWidth="1.5" points={pts.map((v, i) => `${i * 54 / Math.max(1, pts.length - 1)},${17 - (v - lo) / (hi - lo + 1e-6) * 16}`).join(' ')} /></svg>
                  <span className={'badge ' + (p.lst_change > 0 ? 'bad' : 'good')}>{p.lst_change > 0 ? '+' : ''}{fmt(p.lst_change)}</span></div>
              })}</div>}
            {tab === 'Rapor' && <div style={{ display: 'grid', gap: 8 }}>
              <button className="btn ghost" onClick={() => download('/api/report/csv')}>CSV indir</button>
              <button className="btn ghost" onClick={() => download('/api/report/geojson')}>GeoJSON indir</button>
              <button className="btn ghost" onClick={() => download('/api/report/pdf' + (pt?.nb ? '?id=' + pt.nb.id : ''))}>PDF mahalle karnesi{pt?.nb ? ` (${pt.nb.name})` : ' (en kırılgan)'}</button></div>}
          </>}
          <div className="foot">Copernicus Sentinel-2 · Landsat 8/9 · ERA5-Land · yüzey sıcaklığı, 2017–2025 gözlem, 2026–2030 tahmin</div>
        </div>
      </div>

      {legend?.palette && <div className="card" style={{ position: 'absolute', left: 368, bottom: 78, zIndex: 5, width: 190, padding: 10 }}>
        <div className="lbl">{cat.flatMap(g => g.items).find((i: Any) => i.id === layer)?.label}</div>
        <div className="legend">{legend.palette.map((c: string) => <i key={c} style={{ background: c }} />)}</div>
        <div className="lbl" style={{ display: 'flex', justifyContent: 'space-between' }}><span>{legend.min}</span><span>{legend.max}</span></div></div>}
      {legend?.classes && <div className="card" style={{ position: 'absolute', left: 368, bottom: 78, zIndex: 5, padding: 10 }}>
        {legend.classes.map(([n, c]: string[]) => <div key={n} className="lbl"><i className="dot" style={{ background: c, display: 'inline-block', marginRight: 6 }} />{n}</div>)}</div>}

      <div className="right">
        <button className="ib" title="Alan çiz (yakında)" onClick={() => flash('Alan çizme bu sürümde pilot alanla sınırlı')}>▭</button>
        <button className="ib" onClick={() => map.current?.zoomIn()}>+</button><button className="ib" onClick={() => map.current?.zoomOut()}>−</button>
        <button className="ib" title="Altlık" onClick={() => setBase(base ? 0 : 1)}>🌐</button></div>

      <div className="card bottom">
        <div><div className="lbl">Opaklık</div><input type="range" min={0.1} max={1} step={0.05} value={opacity} onChange={e => setOpacity(+e.target.value)} style={{ width: 90 }} /></div>
        <div><div className="lbl">Zoom</div><div className="val">1:{Math.round(591657550 / Math.pow(2, zoom) * 0.75 / 1000) * 1000 > 0 ? Math.round(591657550 / Math.pow(2, zoom) / 100) * 100 : ''}</div></div>
        <div><div className="lbl">Karşılaştır</div>
          <div style={{ display: 'flex', gap: 6 }}><button className={'chip' + (cmp ? ' on' : '')} onClick={() => setCmp(!cmp)}>{cmp ? 'Açık' : 'Kapalı'}</button>
            {cmp && <><select className="chip" value={cmpLayer} onChange={e => setCmpLayer(e.target.value)}>{cat.flatMap(g => g.items).filter((i: Any) => !['scenario', 'dlst', 'dndvi', 'greenloss', 'newbuilt'].includes(i.id)).map((i: Any) => <option key={i.id} value={i.id}>{i.label.slice(0, 22)}</option>)}</select>
              <select className="chip" value={cmpYear} onChange={e => setCmpYear(+e.target.value)}>{st.years.map((y: Any) => <option key={y.year}>{y.year}</option>)}</select></>}</div></div>
        <div><div className="lbl">Grid</div><div className="val">Kapalı</div></div>
      </div>

      {tip && <div className="tip" style={{ left: tip.x, top: tip.y }}>{
        (() => { const p = tip.p; const fc = JSON.parse(p.fc || '{}')['2030'] ?? []; return [
          ['Mahalle', p.name], ['Yüzey Sıc.', `${fmt(p.lst)} °C  (2025)`], ['2017→2025', `${p.lst_change > 0 ? '+' : ''}${fmt(p.lst_change)} °C`],
          ['2030 Tahmin', `${fmt(fc[1])} °C  [${fmt(fc[0])}–${fmt(fc[2])}]`], ['Ağaç Örtüsü', `%${fmt(p.tree_frac * 100)}`],
          ['65+ Nüfus', Math.round(p.pop65).toLocaleString('tr-TR')], ['Öncelik Sırası', `${p.rank} / ${p.n}`]].map(([a, b]) => `${String(a).padEnd(15, '.')} ${b}`).join('\n') })()}</div>}

      {pt && <div className="card pop">
        <div className="title"><span>{pt.nb?.name ?? 'Seçilen nokta'}</span><button className="chip" onClick={() => setPt(null)}>×</button></div>
        {pt.loading ? <><div className="skel" /><div className="skel" /><div className="skel" /></> : <>
          <div className="lbl">Yüzey sıcaklığı 2017–2030</div>
          <div style={{ height: 170 }}><ResponsiveContainer><ComposedChart data={pt.series.map((s: Any) => ({ ...s, obs: s.type === 'obs' ? s.lst : null, ml: s.type === 'ml' ? s.lst : null, fc: s.type === 'fc' || s.year === 2025 ? s.lst : null, band: s.type === 'fc' ? [s.lo, s.hi] : null }))}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="year" fontSize={10} /><YAxis domain={['auto', 'auto']} fontSize={10} width={28} /><RTip />
            <Area dataKey="band" stroke="none" fill="#9ca3af" fillOpacity={0.35} name="P10–P90" />
            <Line dataKey="obs" stroke="#111827" strokeWidth={2} dot name="Gözlem" connectNulls /><Line dataKey="ml" stroke="#6b7280" strokeDasharray="2 3" dot name="ML yeniden oluşturma" />
            <Line dataKey="fc" stroke="#dc2626" strokeDasharray="6 4" dot={false} name="Tahmin (BAU)" />
            {pt.series.some((s: Any) => s.scenario != null) && <Line dataKey="scenario" stroke="#16a34a" strokeDasharray="6 4" dot={false} name="Ağaçlandırma" />}
          </ComposedChart></ResponsiveContainer></div>
          <div className="lbl" style={{ margin: '8px 0 2px' }}>Bu nokta neden sıcak? (SHAP, taban {fmt(pt.shap_base)} → {fmt(pt.pred)} °C)</div>
          {pt.shap.map((s: Any) => <div className="row" key={s.feature} style={{ padding: '3px 0' }}><span style={{ width: 80, fontSize: 12 }}>{s.feature}</span>
            <div className="bar" style={{ position: 'relative' }}><i style={{ position: 'absolute', left: s.contrib > 0 ? '50%' : `${50 - Math.min(50, Math.abs(s.contrib) * 12)}%`, width: Math.min(50, Math.abs(s.contrib) * 12) + '%', background: s.contrib > 0 ? '#dc2626' : '#16a34a' }} /></div>
            <b style={{ width: 46, textAlign: 'right', fontSize: 12 }}>{s.contrib > 0 ? '+' : ''}{fmt(s.contrib, 2)}</b></div>)}
          <div className="lbl" style={{ margin: '8px 0 2px' }}>Bantlar</div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 4, fontSize: 12 }}>{['ndvi', 'ndbi', 'ndwi', 'albedo', 'b4', 'b8'].map(k => <div key={k}><span className="lbl">{k.toUpperCase()}</span> <b>{fmt(pt.bands[k], 2)}</b></div>)}</div></>}
      </div>}

      {tour && <div className="tour"><div className="card"><div className="title">SerinKent'e hoş geldin ({tourStep + 1}/3)</div>
        <p style={{ fontSize: 13, color: '#374151' }}>{['Üstteki kartlardan bölge, katman, yıl ve görünümü seç. Uydu bantları, indeksler, termal ve ML katmanları burada.', 'Soldaki panelden değişimi, 2030 tahminini, ağaç senaryosunu ve mahalle sıralamasını incele.', 'Haritaya tıkla: o noktanın 2017–2030 sıcaklık grafiği ve "neden sıcak" açıklaması açılır.'][tourStep]}</p>
        <button className="btn" onClick={() => { if (tourStep < 2) setTourStep(tourStep + 1); else { setTour(false); localStorage.setItem('sk_tour', '1') } }}>{tourStep < 2 ? 'Devam' : 'Başla'}</button></div></div>}
    </div>
  )
}
