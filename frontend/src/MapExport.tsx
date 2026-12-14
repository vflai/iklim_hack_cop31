import { useEffect, useRef, useState } from 'react'
import maplibregl from 'maplibre-gl'

type Any = any
const DPI = 200
const PX = DPI / 25.4                                   // mm -> piksel
const SCALES = [1000, 2000, 2500, 5000, 10000, 15000, 20000, 25000, 30000, 40000, 50000, 100000, 250000]
const PAPERS: Record<string, [number, number]> = { A4: [210, 297], A3: [297, 420] }
const STEPS = [10, 20, 30, 60, 120, 300, 600, 1200, 1800, 3600].map(s => s / 3600)       // derece

const dms = (v: number, lon: boolean) => {
  const h = lon ? (v >= 0 ? 'D' : 'B') : (v >= 0 ? 'K' : 'G'); v = Math.abs(v)
  let d = Math.floor(v + 1e-9), m = Math.floor((v - d) * 60 + 1e-7), s = Math.round(((v - d) * 60 - m) * 60)
  if (s === 60) { s = 0; m++ } if (m === 60) { m = 0; d++ }
  return `${d}°${String(m).padStart(2, '0')}′${String(s).padStart(2, '0')}″${h}`
}
const nice = (n: number) => n.toLocaleString('tr-TR')

function wrap(ctx: CanvasRenderingContext2D, text: string, maxW: number) {
  const out: string[] = []
  text.split('\n').forEach(par => {
    let line = ''
    par.split(' ').forEach(w => { const t = line ? line + ' ' + w : w; if (ctx.measureText(t).width > maxW && line) { out.push(line); line = w } else line = t })
    out.push(line)
  })
  return out
}

function pdfFromJpeg(jpeg: Uint8Array, wpx: number, hpx: number, wmm: number, hmm: number, title: string) {
  const enc = new TextEncoder(); const parts: Uint8Array[] = []; const off: number[] = []; let len = 0
  const push = (b: Uint8Array | string) => { const u = typeof b === 'string' ? enc.encode(b) : b; parts.push(u); len += u.length }
  const obj = (n: number, body: string, stream?: Uint8Array) => {
    off[n] = len; push(`${n} 0 obj\n${body}`)
    if (stream) { push('\nstream\n'); push(stream); push('\nendstream') }
    push('\nendobj\n')
  }
  const W = (wmm * 72 / 25.4).toFixed(2), H = (hmm * 72 / 25.4).toFixed(2)
  push('%PDF-1.4\n')
  obj(1, '<< /Type /Catalog /Pages 2 0 R >>')
  obj(2, '<< /Type /Pages /Kids [3 0 R] /Count 1 >>')
  obj(3, `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${W} ${H}] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>`)
  obj(4, `<< /Type /XObject /Subtype /Image /Width ${wpx} /Height ${hpx} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpeg.length} >>`, jpeg)
  const c = `q ${W} 0 0 ${H} 0 0 cm /Im0 Do Q`
  obj(5, `<< /Length ${c.length} >>`, enc.encode(c))
  const ascii = title.replace(/[^\x20-\x7e]/g, '')
  obj(6, `<< /Title (${ascii}) /Producer (SerinKent) >>`)
  const xr = len
  push(`xref\n0 7\n0000000000 65535 f \n` + [1, 2, 3, 4, 5, 6].map(n => String(off[n]).padStart(10, '0') + ' 00000 n \n').join(''))
  push(`trailer\n<< /Size 7 /Root 1 0 R /Info 6 0 R >>\nstartxref\n${xr}\n%%EOF`)
  const all = new Uint8Array(len); let p = 0; parts.forEach(u => { all.set(u, p); p += u.length })
  return all
}

const load = (src: string) => new Promise<HTMLImageElement>(res => { const i = new Image(); i.onload = () => res(i); i.onerror = () => res(i); i.src = src })

export default function MapExport({ map, ctx, onClose }: { map: maplibregl.Map; ctx: Any; onClose: () => void }) {
  const saved = (() => { try { return JSON.parse(localStorage.getItem('sk_export') || '{}') } catch { return {} } })()
  const [paper, setPaper] = useState('A4'); const [orient, setOrient] = useState<'landscape' | 'portrait'>('landscape')
  const [scaleSel, setScaleSel] = useState<string>('auto'); const [custom, setCustom] = useState(10000)
  const [base, setBase] = useState<'light' | 'sat'>('light')
  const [focus, setFocus] = useState(!!ctx.focus); const [fills, setFills] = useState(!ctx.focus); const [sites, setSites] = useState(true); const [vecs, setVecs] = useState(true)
  const [show, setShow] = useState({ logos: true, grid: true, north: true, bar: true, legend: true, info: true, notes: true })
  const [title, setTitle] = useState(ctx.title); const [subtitle, setSubtitle] = useState(ctx.subtitle)
  const [infoTxt, setInfoTxt] = useState(ctx.info); const [notes, setNotes] = useState(ctx.notes)
  const [producer, setProducer] = useState(saved.producer ?? 'SerinKent · VFLAI')
  const [date, setDate] = useState(new Date().toLocaleDateString('tr-TR'))
  const [legendTitle, setLegendTitle] = useState(ctx.legend?.label ?? '')
  const [logo2, setLogo2] = useState<HTMLImageElement | null>(null)
  const [center, setCenter] = useState<[number, number]>(() => { const c = map.getCenter(); return [c.lng, c.lat] })
  const [busy, setBusy] = useState(true); const [rendered, setRendered] = useState(0)
  const mapRes = useRef<Any>(null); const prev = useRef<HTMLCanvasElement>(null); const page = useRef<HTMLCanvasElement | null>(null)
  const touched = useRef<Set<string>>(new Set())
  const [pw, ph] = PAPERS[paper]; const W = orient === 'landscape' ? ph : pw, H = orient === 'landscape' ? pw : ph
  const M = 8, HEAD = 17, FOOT = 7
  const panelW = 62
  const L = orient === 'landscape'
    ? { frame: { x: M, y: M + HEAD + 3, w: W - 2 * M - panelW - 3, h: H - 2 * M - HEAD - 3 - FOOT - 2 } }
    : { frame: { x: M, y: M + HEAD + 3, w: W - 2 * M, h: H - 2 * M - HEAD - 3 - FOOT - 2 - 78 } }
  const FR = L.frame, IN = 7
  const mapMm = { x: FR.x + IN, y: FR.y + IN, w: FR.w - 2 * IN, h: FR.h - 2 * IN }

  // oto ölçek
  const autoScale = () => {
    const b = ctx.fit as [number, number, number, number] | null
    if (!b) return 10000
    const lat = (b[1] + b[3]) / 2
    const ew = (b[2] - b[0]) * 111320 * Math.cos(lat * Math.PI / 180), eh = (b[3] - b[1]) * 110950
    const need = Math.max(ew / (mapMm.w / 1000), eh / (mapMm.h / 1000)) * 1.06
    const st = need > 10000 ? 1000 : need > 3000 ? 500 : 100
    return Math.min(250000, Math.ceil(need / st) * st)
  }
  const N = scaleSel === 'auto' ? autoScale() : scaleSel === 'custom' ? Math.max(500, custom) : +scaleSel

  useEffect(() => { if (ctx.fit && scaleSel === 'auto') setCenter([(ctx.fit[0] + ctx.fit[2]) / 2, (ctx.fit[1] + ctx.fit[3]) / 2]) }, [paper, orient])

  // harita görüntüsü (ekran dışı, hedef ölçekte)
  useEffect(() => {
    let dead = false; setBusy(true)
    const t = setTimeout(async () => { try {
      const cssW = Math.round(mapMm.w / 25.4 * 96), cssH = Math.round(mapMm.h / 25.4 * 96)
      const host = document.createElement('div'); host.style.cssText = `position:fixed;left:-99999px;top:0;width:${cssW}px;height:${cssH}px`
      document.body.appendChild(host)
      const style = JSON.parse(JSON.stringify(map.getStyle()))
      style.layers.forEach((l: Any) => {
        const hide = l.id === 'ist-fill' || l.id === 'ist-line' || (l.id.endsWith('-fill') && !fills) || (l.id === 'plant-fill' && !sites) || (l.id === 'plant-line' && !sites) || (l.id.startsWith('v-') && !vecs)
        l.layout = { ...(l.layout || {}), visibility: hide ? 'none' : (l.id === 'dark' ? (base === 'light' ? 'visible' : 'none') : l.id === 'sat' ? (base === 'sat' ? 'visible' : 'none') : (l.layout?.visibility ?? 'visible')) }
      })
      if (focus && ctx.focus) {
        const g = ctx.focus; const polys = g.type === 'Polygon' ? [g.coordinates] : g.coordinates
        const world = [[-180, -85], [180, -85], [180, 85], [-180, 85], [-180, -85]]
        style.sources.focus = { type: 'geojson', data: { type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [world, ...polys.map((p: Any) => p[0])] } } }
        const at = style.layers.findIndex((l: Any) => l.id === 'lyr')
        const idx = at >= 0 ? at + 1 : style.layers.findIndex((l: Any) => l.id === 'dist-fill')
        style.layers.splice(idx < 0 ? 2 : idx, 0, { id: 'focus-mask', type: 'fill', source: 'focus', paint: { 'fill-color': '#ffffff', 'fill-opacity': 1 } })
        style.layers.forEach((l: Any) => { if (l.id === 'city-line') l.layout.visibility = 'none'; if (l.id === 'dist-line' && ctx.district) l.filter = ['==', ['get', 'name'], ctx.district] })
      }
      const mpp = N * 0.0254 / 96
      const zoom = Math.log2(78271.517 * Math.cos(center[1] * Math.PI / 180) / mpp)
      const m2 = new maplibregl.Map({ container: host, style, center, zoom, interactive: false, attributionControl: false, preserveDrawingBuffer: true, pixelRatio: DPI / 96, maxZoom: 24, minZoom: 0, fadeDuration: 0 } as Any)
      const sleep = (ms: number) => new Promise(r => setTimeout(r, ms))
      await new Promise<void>(res => { const to = setTimeout(res, 20000); m2.once('load', () => { clearTimeout(to); res() }) })
      let done = false
      for (let i = 0; i < 100 && !dead; i++) { await sleep(300); if (m2.isStyleLoaded() && m2.areTilesLoaded() && i > 3) { done = true; break } }
      await new Promise<void>(res => { m2.once('render', () => res()); m2.triggerRepaint(); setTimeout(res, 1500) })
      if (dead) { m2.remove(); host.remove(); return }
      const b = m2.getBounds(); const span = Math.max(b.getEast() - b.getWest(), 1e-9)
      const step = STEPS.find(s => span / s <= 7) ?? 1
      const lons: Any[] = [], lats: Any[] = []
      for (let v = Math.ceil(b.getWest() / step) * step; v <= b.getEast(); v += step) lons.push({ v, x: m2.project([v, center[1]]).x * DPI / 96 })
      for (let v = Math.ceil(b.getSouth() / step) * step; v <= b.getNorth(); v += step) lats.push({ v, y: m2.project([center[0], v]).y * DPI / 96 })
      const cv = document.createElement('canvas'); const src = m2.getCanvas(); cv.width = src.width; cv.height = src.height
      cv.getContext('2d')!.drawImage(src, 0, 0)
      m2.remove(); host.remove()
      mapRes.current = { cv, lons, lats, ok: done }; setRendered(x => x + 1); setBusy(false)
    } catch (e) { console.error('export', e); setBusy(false) } }, 450)
    return () => { dead = true; clearTimeout(t) }
  }, [paper, orient, N, center, base, fills, sites, vecs, focus])

  // sayfa kompozisyonu
  useEffect(() => {
    const R = mapRes.current; if (!R) return
    let dead = false
    ;(async () => {
      await Promise.all([document.fonts.load('800 20px Sora'), document.fonts.load('700 20px "Plus Jakarta Sans"'), document.fonts.load('500 20px "Plus Jakarta Sans"')]).catch(() => {})
      const logo = await load('/vflai_logo.png'); if (dead) return
      const cv = document.createElement('canvas'); cv.width = Math.round(W * PX); cv.height = Math.round(H * PX)
      const c = cv.getContext('2d')!; const mm = (v: number) => v * PX
      const F = '"Plus Jakarta Sans","Segoe UI",sans-serif'
      const font = (w: number, sz: number, fam = F) => { c.font = `${w} ${mm(sz)}px ${fam}` }
      c.fillStyle = '#fff'; c.fillRect(0, 0, cv.width, cv.height)
      c.strokeStyle = '#000'; c.fillStyle = '#000'
      // sayfa çerçevesi
      c.lineWidth = mm(0.5); c.strokeRect(mm(M - 3), mm(M - 3), mm(W - 2 * (M - 3)), mm(H - 2 * (M - 3)))
      c.lineWidth = mm(0.15); c.strokeRect(mm(M - 2), mm(M - 2), mm(W - 2 * (M - 2)), mm(H - 2 * (M - 2)))
      // başlık
      const hx = M, hy = M
      let bx = hx + 1
      font(800, 7.2, 'Sora,"Plus Jakarta Sans",sans-serif'); c.textBaseline = 'middle'; c.textAlign = 'left'
      const g = c.createLinearGradient(mm(bx), 0, mm(bx + 40), 0); g.addColorStop(0, '#0b0f0d'); g.addColorStop(1, '#16a34a')
      c.fillStyle = g; c.fillText('SerinKent', mm(bx), mm(hy + HEAD / 2 - 0.5)); const bw = c.measureText('SerinKent').width / PX
      c.fillStyle = '#000'
      let rx = W - M - 1
      if (show.logos) {
        const lh = 10; const lw = logo.naturalWidth ? lh * logo.naturalWidth / logo.naturalHeight : 30
        c.drawImage(logo, mm(rx - lw), mm(hy + (HEAD - lh) / 2), mm(lw), mm(lh)); rx -= lw + 3
        if (logo2) { const w2 = lh * logo2.naturalWidth / logo2.naturalHeight; c.drawImage(logo2, mm(rx - w2), mm(hy + (HEAD - lh) / 2), mm(w2), mm(lh)); rx -= w2 + 3 }
      }
      const tx0 = bx + bw + 6, tx1 = rx - 4, tw = tx1 - tx0
      let fs = 6; font(800, fs); while (c.measureText(title).width / PX > tw && fs > 3) { fs -= 0.2; font(800, fs) }
      c.textAlign = 'center'; c.fillText(title, mm((tx0 + tx1) / 2), mm(hy + HEAD / 2 - 2.3))
      let fs2 = 3.6; font(500, fs2); while (c.measureText(subtitle).width / PX > tw && fs2 > 2) { fs2 -= 0.2; font(500, fs2) }
      c.fillStyle = '#374151'; c.fillText(subtitle, mm((tx0 + tx1) / 2), mm(hy + HEAD / 2 + 3.2)); c.fillStyle = '#000'
      c.lineWidth = mm(0.3); c.beginPath(); c.moveTo(mm(M), mm(M + HEAD + 0.8)); c.lineTo(mm(W - M), mm(M + HEAD + 0.8)); c.stroke()
      // harita çerçevesi ve görüntü
      c.lineWidth = mm(0.5); c.strokeRect(mm(FR.x), mm(FR.y), mm(FR.w), mm(FR.h))
      c.drawImage(R.cv, mm(mapMm.x), mm(mapMm.y), mm(mapMm.w), mm(mapMm.h))
      c.lineWidth = mm(0.3); c.strokeRect(mm(mapMm.x), mm(mapMm.y), mm(mapMm.w), mm(mapMm.h))
      if (show.grid) {
        c.strokeStyle = '#000'; c.lineWidth = mm(0.2)
        const tk = (x1: number, y1: number, x2: number, y2: number) => { c.beginPath(); c.moveTo(mm(x1), mm(y1)); c.lineTo(mm(x2), mm(y2)); c.stroke() }
        R.lons.forEach((o: Any) => { const x = mapMm.x + o.x / PX; tk(x, mapMm.y, x, mapMm.y + 1.8); tk(x, mapMm.y + mapMm.h, x, mapMm.y + mapMm.h - 1.8) })
        R.lats.forEach((o: Any) => { const y = mapMm.y + o.y / PX; tk(mapMm.x, y, mapMm.x + 1.8, y); tk(mapMm.x + mapMm.w, y, mapMm.x + mapMm.w - 1.8, y) })
        c.fillStyle = '#000'; font(500, 2.3)
        R.lons.forEach((o: Any) => { const x = mm(mapMm.x) + o.x; c.textAlign = 'center'; c.textBaseline = 'bottom'; c.fillText(dms(o.v, true), x, mm(mapMm.y - 1)); c.textBaseline = 'top'; c.fillText(dms(o.v, true), x, mm(mapMm.y + mapMm.h + 1)) })
        R.lats.forEach((o: Any) => { const y = mm(mapMm.y) + o.y
          c.save(); c.translate(mm(mapMm.x - 1), y); c.rotate(-Math.PI / 2); c.textAlign = 'center'; c.textBaseline = 'bottom'; c.fillText(dms(o.v, false), 0, 0); c.restore()
          c.save(); c.translate(mm(mapMm.x + mapMm.w + 1), y); c.rotate(Math.PI / 2); c.textAlign = 'center'; c.textBaseline = 'bottom'; c.fillText(dms(o.v, false), 0, 0); c.restore() })
      }
      // paneller
      const box = (x: number, y: number, w: number, h: number, name: string) => {
        c.strokeStyle = '#000'; c.lineWidth = mm(0.3); c.strokeRect(mm(x), mm(y), mm(w), mm(h))
        c.fillStyle = '#111827'; c.fillRect(mm(x), mm(y), mm(w), mm(5)); c.fillStyle = '#fff'; font(700, 2.7); c.textAlign = 'left'; c.textBaseline = 'middle'; c.fillText(name.toUpperCase(), mm(x + 1.8), mm(y + 2.6)); c.fillStyle = '#000'
      }
      const drawScale = (x: number, y: number, w: number) => {
        font(700, 3.4); c.textAlign = 'left'; c.textBaseline = 'top'; c.fillText(`Ölçek 1:${nice(N)}`, mm(x), mm(y))
        const lens = [50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000, 25000, 50000]
        const perMm = N / 1000; const L2 = [...lens].reverse().find(v => v / perMm <= Math.min(w, 48)) ?? 100
        const bw2 = L2 / perMm; const by = y + 7
        for (let i = 0; i < 4; i++) { c.fillStyle = i % 2 ? '#fff' : '#000'; c.fillRect(mm(x + i * bw2 / 4), mm(by), mm(bw2 / 4), mm(1.6)); c.strokeStyle = '#000'; c.lineWidth = mm(0.15); c.strokeRect(mm(x + i * bw2 / 4), mm(by), mm(bw2 / 4), mm(1.6)) }
        c.fillStyle = '#000'; font(500, 2.4); c.textAlign = 'center'; c.textBaseline = 'top'
        const lab = (v: number) => v >= 1000 ? `${v / 1000} km` : `${v} m`
        ;[0, 0.5, 1].forEach(f => c.fillText(f === 0 ? '0' : lab(L2 * f), mm(x + bw2 * f), mm(by + 2.3)))
      }
      const drawNorth = (cx: number, cy: number, r: number) => {
        c.fillStyle = '#000'; c.strokeStyle = '#000'; c.lineWidth = mm(0.2)
        c.beginPath(); c.arc(mm(cx), mm(cy), mm(r), 0, 7); c.stroke()
        c.beginPath(); c.moveTo(mm(cx), mm(cy - r + 0.6)); c.lineTo(mm(cx + r * 0.42), mm(cy + r * 0.7)); c.lineTo(mm(cx), mm(cy + r * 0.3)); c.closePath(); c.fill()
        c.beginPath(); c.moveTo(mm(cx), mm(cy - r + 0.6)); c.lineTo(mm(cx - r * 0.42), mm(cy + r * 0.7)); c.lineTo(mm(cx), mm(cy + r * 0.3)); c.closePath(); c.stroke()
        font(800, 3.4); c.textAlign = 'center'; c.textBaseline = 'bottom'; c.fillText('K', mm(cx), mm(cy - r - 0.4))
      }
      const drawLegend = (x: number, y: number, w: number) => {
        let yy = y; font(700, 2.8); c.textAlign = 'left'; c.textBaseline = 'top'; c.fillStyle = '#000'
        if (ctx.legend?.palette && ctx.legendOn) {
          c.fillText(legendTitle, mm(x), mm(yy)); yy += 4.4
          const n = ctx.legend.palette.length
          ctx.legend.palette.forEach((col: string, i: number) => { c.fillStyle = col; c.fillRect(mm(x + i * (w - 1) / n), mm(yy), mm((w - 1) / n + 0.05), mm(3.2)) })
          c.strokeStyle = '#000'; c.lineWidth = mm(0.15); c.strokeRect(mm(x), mm(yy), mm(w - 1), mm(3.2))
          c.fillStyle = '#000'; font(500, 2.4); c.textBaseline = 'top'; c.textAlign = 'left'; c.fillText(String(ctx.legend.min), mm(x), mm(yy + 3.7)); c.textAlign = 'right'; c.fillText(String(ctx.legend.max), mm(x + w - 1), mm(yy + 3.7)); yy += 8.6
        }
        const item = (draw: () => void, label: string) => { draw(); c.fillStyle = '#000'; font(500, 2.5); c.textAlign = 'left'; c.textBaseline = 'middle'; c.fillText(label, mm(x + 7.5), mm(yy + 1.6)); yy += 4.4 }
        item(() => { c.strokeStyle = '#0b0f0d'; c.lineWidth = mm(0.6); c.beginPath(); c.moveTo(mm(x), mm(yy + 1.6)); c.lineTo(mm(x + 6), mm(yy + 1.6)); c.stroke() }, 'İlçe sınırı')
        item(() => { c.strokeStyle = '#0b0f0d'; c.lineWidth = mm(0.15); c.beginPath(); c.moveTo(mm(x), mm(yy + 1.6)); c.lineTo(mm(x + 6), mm(yy + 1.6)); c.stroke() }, 'Mahalle sınırı')
        if (ctx.hasSites && sites) [['#065f46', 'Önerilen dikim noktası: yüksek öncelik'], ['#16a34a', 'Önerilen dikim noktası: orta'], ['#86efac', 'Önerilen dikim noktası: düşük']].forEach(([col, lab]) => item(() => { c.fillStyle = col; c.strokeStyle = '#fff'; c.lineWidth = mm(0.3); c.beginPath(); c.arc(mm(x + 3), mm(yy + 1.6), mm(1.7), 0, 7); c.fill(); c.stroke() }, lab))
        if (vecs) (ctx.vecs as [string, string][]).forEach(([lab, col]) => item(() => { c.fillStyle = col; c.globalAlpha = .7; c.fillRect(mm(x), mm(yy), mm(6), mm(3.2)); c.globalAlpha = 1 }, lab))
      }
      const text = (x: number, y: number, w: number, h: number, t: string, sz = 2.6) => {
        font(500, sz); c.fillStyle = '#000'; c.textAlign = 'left'; c.textBaseline = 'top'
        wrap(c, t, mm(w)).slice(0, Math.floor(h / (sz * 1.35))).forEach((ln, i) => c.fillText(ln, mm(x), mm(y + i * sz * 1.35)))
      }
      const kv = (x: number, y: number, w: number, h: number, t: string) => {
        let yy = y; font(500, 2.5)
        t.split('\n').forEach(ln => {
          if (yy > y + h - 3) return
          const i = ln.indexOf(':'); const k = i > 0 ? ln.slice(0, i + 1) : ''; const v = i > 0 ? ln.slice(i + 1).trim() : ln
          c.textAlign = 'left'; c.textBaseline = 'top'; font(700, 2.5); c.fillStyle = '#000'; c.fillText(k, mm(x), mm(yy)); const kw = c.measureText(k).width / PX + 1.2
          font(500, 2.5); const lines = wrap(c, v, mm(w - kw)); lines.forEach((l2, j) => c.fillText(l2, mm(x + kw), mm(yy + j * 3.5))); yy += Math.max(1, lines.length) * 3.5 + 0.8
        })
      }
      if (orient === 'landscape') {
        const px = FR.x + FR.w + 3; let py = FR.y; const bottom = FR.y + FR.h
        if (show.north || show.bar) { box(px, py, panelW, 38, 'Ölçek ve yön'); if (show.north) drawNorth(px + panelW - 11, py + 17, 6); if (show.bar) drawScale(px + 3, py + 8, panelW - 24); py += 40 }
        if (show.legend) { const h = 52; box(px, py, panelW, h, 'Açıklama'); drawLegend(px + 3, py + 8, panelW - 6); py += h + 2 }
        if (show.info) { const h = show.notes ? 52 : bottom - py; box(px, py, panelW, h, 'Harita bilgileri'); kv(px + 2.5, py + 7, panelW - 5, h - 8, infoTxt); py += h + 2 }
        if (show.notes && bottom - py > 14) { box(px, py, panelW, bottom - py, 'Notlar'); text(px + 2.5, py + 7, panelW - 5, bottom - py - 8, notes) }
      } else {
        const y0 = FR.y + FR.h + 3, bh = 38, tw2 = (W - 2 * M - 4) / 3
        if (show.north || show.bar) { box(M, y0, tw2, bh, 'Ölçek ve yön'); if (show.north) drawNorth(M + tw2 - 10, y0 + 17, 6); if (show.bar) drawScale(M + 3, y0 + 8, tw2 - 22) }
        if (show.legend) { box(M + tw2 + 2, y0, tw2, bh, 'Açıklama'); drawLegend(M + tw2 + 5, y0 + 8, tw2 - 6) }
        if (show.info) { box(M + 2 * (tw2 + 2), y0, tw2, bh, 'Harita bilgileri'); kv(M + 2 * (tw2 + 2) + 2.5, y0 + 7, tw2 - 5, bh - 8, infoTxt) }
        if (show.notes) { const ny = y0 + bh + 2, nh = H - M - FOOT - 2 - ny; box(M, ny, W - 2 * M, nh, 'Notlar'); text(M + 2.5, ny + 7, W - 2 * M - 5, nh - 8, notes) }
      }
      // alt bilgi
      c.fillStyle = '#374151'; font(500, 2.5); c.textBaseline = 'middle'; c.textAlign = 'left'
      c.fillText(`${producer}  ·  ${date}`, mm(M), mm(H - M - 1))
      c.textAlign = 'right'; const lh = 4.2, lw = lh * (logo.naturalWidth || 3) / (logo.naturalHeight || 1)
      if (show.logos) c.drawImage(logo, mm(W - M - lw), mm(H - M - 1 - lh / 2), mm(lw), mm(lh))
      c.fillText('powered by', mm(W - M - (show.logos ? lw + 1.5 : 0)), mm(H - M - 1))
      page.current = cv
      const pv = prev.current; if (pv) { pv.width = Math.round(cv.width / 3); pv.height = Math.round(cv.height / 3); pv.getContext('2d')!.drawImage(cv, 0, 0, pv.width, pv.height) }
    })()
    return () => { dead = true }
  }, [rendered, paper, orient, N, title, subtitle, infoTxt, notes, producer, date, legendTitle, show, logo2, sites, vecs])

  useEffect(() => { localStorage.setItem('sk_export', JSON.stringify({ producer })) }, [producer])
  const set = (k: string, f: (v: string) => void) => (e: Any) => { touched.current.add(k); f(e.target.value) }
  const stamp = `serinkent_${(ctx.district || 'istanbul').toLowerCase().replace(/[^a-z0-9]+/g, '-')}_${paper}_1-${N}`
  const save = (blob: Blob, name: string) => { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000) }
  const pdf = () => page.current?.toBlob(async b => {
    if (!b) return
    const u = new Uint8Array(await b.arrayBuffer()); const p = page.current!
    save(new Blob([pdfFromJpeg(u, p.width, p.height, W, H, title)], { type: 'application/pdf' }), stamp + '.pdf')
  }, 'image/jpeg', 0.93)
  const png = () => page.current?.toBlob(b => b && save(b, stamp + '.png'), 'image/png')
  const tog = (k: keyof typeof show, l: string) => <label className="ck" key={k}><input type="checkbox" checked={show[k]} onChange={e => setShow({ ...show, [k]: e.target.checked })} />{l}</label>

  return <div className="exp-ov" onMouseDown={e => { if (e.target === e.currentTarget) onClose() }}>
    <div className="exp">
      <div className="exp-side">
        <div className="exp-h"><b>Harita çıktısı</b><button className="chip sm" onClick={onClose}>Kapat</button></div>
        <div className="lbl">Kâğıt ve yön</div>
        <div className="chips">{Object.keys(PAPERS).map(p => <button key={p} className={'chip' + (paper === p ? ' on' : '')} onClick={() => setPaper(p)}>{p}</button>)}
          <button className={'chip' + (orient === 'landscape' ? ' on' : '')} onClick={() => setOrient('landscape')}>Yatay</button>
          <button className={'chip' + (orient === 'portrait' ? ' on' : '')} onClick={() => setOrient('portrait')}>Dikey</button></div>
        <div className="lbl">Ölçek</div>
        <div className="chips"><select className="chip" value={scaleSel} onChange={e => setScaleSel(e.target.value)}><option value="auto">Otomatik (1:{nice(autoScale())})</option>{SCALES.map(s => <option key={s} value={s}>1:{nice(s)}</option>)}<option value="custom">Özel…</option></select>
          {scaleSel === 'custom' && <input className="in" type="number" value={custom} min={500} step={500} onChange={e => setCustom(+e.target.value)} />}
          <button className="chip" onClick={() => { const c = map.getCenter(); setCenter([c.lng, c.lat]) }}>Ekrandaki konumu kullan</button></div>
        <div className="lbl">Altlık ve katmanlar</div>
        <div className="chips"><button className={'chip' + (base === 'light' ? ' on' : '')} onClick={() => setBase('light')}>Açık harita</button><button className={'chip' + (base === 'sat' ? ' on' : '')} onClick={() => setBase('sat')}>Uydu</button></div>
        <div className="cks">{ctx.focus && <label className="ck"><input type="checkbox" checked={focus} onChange={e => setFocus(e.target.checked)} />Yalnız odak alanı</label>}
          <label className="ck"><input type="checkbox" checked={fills} onChange={e => setFills(e.target.checked)} />Sınıf dolguları</label>
          <label className="ck"><input type="checkbox" checked={vecs} onChange={e => setVecs(e.target.checked)} />Segmentler</label>
          {ctx.hasSites && <label className="ck"><input type="checkbox" checked={sites} onChange={e => setSites(e.target.checked)} />Dikim öncelikleri</label>}</div>
        <div className="lbl">Başlık</div>
        <input className="in w" value={title} onChange={set('title', setTitle)} />
        <input className="in w" value={subtitle} onChange={set('subtitle', setSubtitle)} />
        <div className="lbl">Açıklama başlığı</div><input className="in w" value={legendTitle} onChange={e => setLegendTitle(e.target.value)} />
        <div className="lbl">Harita bilgileri (satır satır, “Ad: değer”)</div>
        <textarea className="in w" rows={6} value={infoTxt} onChange={set('info', setInfoTxt)} />
        <div className="lbl">Notlar</div>
        <textarea className="in w" rows={4} value={notes} onChange={set('notes', setNotes)} />
        <div className="lbl">Hazırlayan ve tarih</div>
        <div className="chips"><input className="in" style={{ flex: 1 }} value={producer} onChange={e => setProducer(e.target.value)} /><input className="in" style={{ width: 110 }} value={date} onChange={e => setDate(e.target.value)} /></div>
        <div className="lbl">Öğeler</div>
        <div className="cks">{tog('logos', 'Logolar')}{tog('grid', 'Koordinat ağı')}{tog('north', 'Kuzey oku')}{tog('bar', 'Ölçek çubuğu')}{tog('legend', 'Açıklama')}{tog('info', 'Bilgi kutusu')}{tog('notes', 'Notlar')}</div>
        <label className="chip sm" style={{ cursor: 'pointer', display: 'inline-block', marginTop: 6 }}>Kurum logosu ekle<input type="file" accept="image/*" hidden onChange={e => { const f = e.target.files?.[0]; if (f) { const r = new FileReader(); r.onload = () => load(String(r.result)).then(setLogo2); r.readAsDataURL(f) } }} /></label>
        <div style={{ height: 12 }} />
        <div className="chips"><button className="btn" style={{ flex: 1 }} disabled={busy} onClick={pdf}>PDF indir</button><button className="btn ghost" style={{ flex: 1 }} disabled={busy} onClick={png}>PNG indir</button></div>
      </div>
      <div className="exp-prev">{busy && <div className="exp-busy">Harita hazırlanıyor…</div>}<canvas ref={prev} /></div>
    </div></div>
}
