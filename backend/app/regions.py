"""Istanbul'un herhangi bir ilcesi icin analiz isi + her bolge icin ayri sunucu."""
import json, os, re, socket, subprocess, sys, threading, time, atexit
from pathlib import Path
import requests, httpx
from . import config as C

AREAS = C.ROOT / "data" / "areas"
AREAS.mkdir(parents=True, exist_ok=True)
OVERPASS = ("https://overpass.openstreetmap.fr/api/interpreter", "https://overpass-api.de/api/interpreter")
MAX_KM = 25.0
PU_PER_KM2 = 50.0          # pilot: ~75 km2 -> ~3800 PU (9 yil Sentinel-2 + Landsat)
_children = {}
_lock = threading.Lock()


def _op(q, timeout=150):
    last = None
    for u in OVERPASS:
        try:
            r = requests.post(u, data={"data": q}, timeout=timeout, headers={"User-Agent": "serinkent/0.1"})
            r.raise_for_status(); return r.json()
        except Exception as e:
            last = e
    raise RuntimeError(f"Overpass ulaşılamadı: {str(last)[:80]}")


def slug(name):
    t = name.lower().translate(str.maketrans("çğıöşüâî", "cgiosuai"))
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def districts():
    f = C.CACHE / "ist_districts.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    els = _op('[out:json][timeout:90];area["ISO3166-2"="TR-34"]->.a;rel(area.a)["boundary"="administrative"]["admin_level"="6"];out tags bb;')["elements"]
    out = []
    for e in els:
        b = e.get("bounds")
        if not b or not e["tags"].get("name"):
            continue
        w = (b["maxlon"] - b["minlon"]) * 111.32 * 0.755; h = (b["maxlat"] - b["minlat"]) * 110.95
        out.append({"id": e["id"], "name": e["tags"]["name"], "bbox": [b["minlon"], b["minlat"], b["maxlon"], b["maxlat"]],
                    "w_km": round(w, 1), "h_km": round(h, 1), "est_pu": int(w * h * PU_PER_KM2)})
    out.sort(key=lambda d: d["name"])
    f.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def boundaries():
    """39 ilcenin sadelestirilmis siniri (haritada tum Istanbul icin)."""
    f = C.CACHE / "ist_boundaries.geojson"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    from .open_data import _rel_to_geojson
    from shapely.geometry import shape, mapping
    ds = {d["id"]: d for d in districts()}
    els = _op('[out:json][timeout:170];area["ISO3166-2"="TR-34"]->.a;rel(area.a)["boundary"="administrative"]["admin_level"="6"];out geom;', timeout=200)["elements"]
    feats = []
    for ft in _rel_to_geojson(els)["features"]:
        rid = ft["properties"].get("id") or ft["properties"].get("rel")
        g = shape(ft["geometry"]).simplify(0.0004)
        nm = ft["properties"].get("name", "")
        d = next((x for x in ds.values() if x["name"] == nm), None)
        if d:
            feats.append({"type": "Feature", "geometry": mapping(g), "properties": {**{k: d[k] for k in ("id", "name", "w_km", "h_km", "est_pu")}, "bbox": d["bbox"]}})
    gj = {"type": "FeatureCollection", "features": feats}
    f.write_text(json.dumps(gj), encoding="utf-8")
    return gj


def _meta_path(s):
    return AREAS / s / "meta.json"


def _save(s, m):
    _meta_path(s).parent.mkdir(parents=True, exist_ok=True)
    _meta_path(s).write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")


def get(s):
    p = _meta_path(s)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def listing():
    out = []
    for p in sorted(AREAS.glob("*/meta.json")):
        m = json.loads(p.read_text(encoding="utf-8"))
        if m.get("state") in ("running", "queued") and not _alive(m["slug"]):
            m["state"] = "error"; m["step"] = "Yarım kaldı (sunucu yeniden başladı)"; _save(m["slug"], m)
        m["progress"] = progress(m)
        out.append(m)
    return out


_jobs = {}
_procs = {}
AUTO_PU = 5000          # bunun ustu ilceler onay ister


def _alive(s):
    t = _jobs.get(s)
    return bool(t and t.is_alive())


def start(did, demo=False, force=False):
    d = next((x for x in districts() if x["id"] == did), None)
    if not d:
        raise KeyError("İlçe bulunamadı")
    if max(d["w_km"], d["h_km"]) > MAX_KM:
        raise ValueError(f"{d['name']} {max(d['w_km'], d['h_km']):.0f} km; bir seferde en fazla {MAX_KM:.0f} km analiz edilir")
    if not demo and d["est_pu"] > AUTO_PU and not force:
        raise ValueError(f"CONFIRM:{d['est_pu']}")
    s = slug(d["name"]) + ("-demo" if demo else "")
    m = get(s)
    if m and m["state"] in ("ready",) or _alive(s):
        return m
    b = d["bbox"]; pad = 0.002
    bbox = [round(b[0] - pad, 4), round(b[1] - pad, 4), round(b[2] + pad, 4), round(b[3] + pad, 4)]
    m = {"slug": s, "name": d["name"], "id": did, "bbox": bbox, "demo": demo, "state": "queued", "step": "Sırada",
         "est_pu": 0 if demo else d["est_pu"], "t0": time.time(), "port": None}
    _save(s, m)
    t = threading.Thread(target=_job, args=(s,), daemon=True); _jobs[s] = t; t.start()
    return m


def _set(s, **kw):
    m = get(s); m.update(kw); _save(s, m); return m


def _job(s):
    m = get(s); data = AREAS / s
    env = {**os.environ, "SERINKENT_DATA": str(data), "SERINKENT_BBOX": ",".join(map(str, m["bbox"])), "SERINKENT_DISTRICT": m["name"]}
    if m["demo"]:
        env["SERINKENT_DEMO"] = "1"
    log = open(data / "job.log", "w", encoding="utf-8")
    try:
        _set(s, state="running", step="İlçe sınırı alınıyor")
        j = _op(f"[out:json][timeout:90];rel({m['id']});out geom;")
        from .open_data import _rel_to_geojson
        (data / "district.geojson").write_text(json.dumps(_rel_to_geojson(j["elements"])), encoding="utf-8")
        steps = [("Uydu verisi indiriliyor" if not m["demo"] else "Örnek veri üretiliyor", ["-m", "app.prefetch"] + (["--demo"] if m["demo"] else [])),
                 ("Modeller eğitiliyor", ["-m", "app.train"])]
        for label, a in steps:
            _set(s, step=label)
            pr = subprocess.Popen([sys.executable, *a], env=env, cwd=C.ROOT / "backend", stdout=log, stderr=subprocess.STDOUT)
            _procs[s] = pr; _set(s, step_t0=time.time())
            pr.wait()
            if (get(s) or {}).get("state") == "cancelled":
                return
            if pr.returncode:
                raise RuntimeError(f"{label} başarısız (log: job.log)")
        _set(s, step="Sunucu hazırlanıyor"); ensure_child(s)
        _set(s, state="ready", step="Hazır", t1=time.time())
    except Exception as e:
        _set(s, state="error", step=str(e)[:160])


def cancel(s):
    m = get(s)
    if not m or m["state"] not in ("running", "queued"):
        return m
    _set(s, state="cancelled", step="İptal edildi")
    pr = _procs.get(s)
    if pr and pr.poll() is None:
        pr.terminate()
    return get(s)


def progress(m):
    if m["state"] == "ready":
        return 1.0
    if m["state"] not in ("running", "queued"):
        return 0.0
    step = m.get("step", "")
    if "indiriliyor" in step or "üretiliyor" in step:
        n = len(list((AREAS / m["slug"] / "raw").glob("*.tif"))) if (AREAS / m["slug"] / "raw").exists() else 0
        return min(0.55, 0.05 + n / 20 * 0.5)
    if "eğitiliyor" in step:
        return min(0.95, 0.6 + (time.time() - m.get("step_t0", time.time())) / 150 * 0.35)
    return 0.03 if "sınırı" in step else 0.97


def _free_port():
    with socket.socket() as k:
        k.bind(("127.0.0.1", 0)); return k.getsockname()[1]


def ensure_child(s):
    with _lock:
        c = _children.get(s)
        if c and c[0].poll() is None:
            return c[1]
        m = get(s)
        if not m or m["state"] not in ("ready", "running"):
            raise KeyError("Bölge hazır değil")
        port = _free_port(); data = AREAS / s
        env = {**os.environ, "SERINKENT_DATA": str(data), "SERINKENT_BBOX": ",".join(map(str, m["bbox"])), "SERINKENT_DISTRICT": m["name"]}
        if m["demo"]:
            env["SERINKENT_DEMO"] = "1"
        flags = 0x08000000 if os.name == "nt" else 0
        p = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port), "--host", "127.0.0.1"], env=env,
                             cwd=C.ROOT / "backend", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
        _children[s] = (p, port)
    for _ in range(90):
        try:
            if httpx.get(f"http://127.0.0.1:{port}/api/status", timeout=3).status_code == 200:
                return port
        except Exception:
            time.sleep(1)
    raise RuntimeError("Bölge sunucusu başlamadı")


def forward(slug_, method, path, query, body, ctype):
    port = ensure_child(slug_)
    r = httpx.request(method, f"http://127.0.0.1:{port}{path}", params=query, content=body or None,
                      headers={"content-type": ctype} if ctype else None, timeout=300)
    return r.content, r.status_code, r.headers.get("content-type", "application/json"), r.headers.get("cache-control")


def _bye():
    for p, _ in _children.values():
        try:
            p.terminate()
        except Exception:
            pass


atexit.register(_bye)
