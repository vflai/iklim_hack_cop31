"""CDSE: token, kota sayaci, onbellek, Process ve Catalog API."""
import hashlib, json, time, threading
import requests
from . import config as C

QUOTA_FILE = C.CACHE / "quota.json"
_lock = threading.Lock()
_tok = {"v": None, "exp": 0.0}


class QuotaExceeded(RuntimeError):
    pass


def _load():
    if QUOTA_FILE.exists():
        return json.loads(QUOTA_FILE.read_text())
    return {"requests": 0, "pu": 0.0, "run": 0, "monthly_limit": 10000}


def quota():
    return _load()


def new_run():
    q = _load(); q["run"] = 0
    QUOTA_FILE.write_text(json.dumps(q))


def count(pu=0.0, limit=None):
    """Bir istegi say. Limit asilirsa QuotaExceeded."""
    limit = C.MAX_REQUESTS_PER_RUN if limit is None else limit
    with _lock:
        q = _load()
        if q["run"] >= limit:
            raise QuotaExceeded(f"Calistirma limiti doldu ({limit} istek)")
        q["requests"] += 1; q["run"] += 1; q["pu"] += float(pu)
        QUOTA_FILE.write_text(json.dumps(q))
        return q


def remaining():
    q = _load()
    return max(0, q["monthly_limit"] - q["requests"])


def token():
    if _tok["v"] and time.time() < _tok["exp"] - 30:
        return _tok["v"]
    r = requests.post(C.CDSE_TOKEN_URL, data={
        "grant_type": "client_credentials",
        "client_id": C.CDSE_CLIENT_ID, "client_secret": C.CDSE_CLIENT_SECRET}, timeout=30)
    r.raise_for_status()
    j = r.json()
    _tok["v"] = j["access_token"]; _tok["exp"] = time.time() + j.get("expires_in", 600)
    return _tok["v"]


def has_keys():
    return bool(C.CDSE_CLIENT_ID and C.CDSE_CLIENT_SECRET) and not C.FORCE_DEMO


def _key(*parts):
    return hashlib.sha1(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:16]


def catalog(collection, bbox, t0, t1, limit=100, cloud=None):
    key = _key("cat", collection, bbox, t0, t1, limit, cloud)
    f = C.CACHE / f"cat_{key}.json"
    if f.exists():
        return json.loads(f.read_text())
    body = {"collections": [collection], "datetime": f"{t0}T00:00:00Z/{t1}T23:59:59Z",
            "bbox": list(bbox), "limit": limit}
    if cloud is not None:
        body["filter"] = f"eo:cloud_cover < {cloud}"; body["filter-lang"] = "cql2-text"
    count()
    r = requests.post(C.CATALOG_URL, json=body, headers={"Authorization": f"Bearer {token()}"}, timeout=60)
    r.raise_for_status()
    j = r.json(); f.write_text(json.dumps(j))
    return j


def process(evalscript, data, bbox, size, fmt="image/tiff", cache_tag=""):
    """Process API; sonucu diske onbellekler, bayt dondurur."""
    key = _key("proc", evalscript, data, bbox, size, fmt, cache_tag)
    f = C.CACHE / f"proc_{key}.bin"
    if f.exists():
        return f.read_bytes()
    body = {"input": {"bounds": {"bbox": list(bbox), "properties": {"crs": "http://www.opengis.net/def/crs/EPSG/0/4326"}},
                      "data": data},
            "output": {"width": size[0], "height": size[1], "responses": [{"identifier": "default", "format": {"type": fmt}}]},
            "evalscript": evalscript}
    for attempt in range(3):
        count()
        r = requests.post(C.PROCESS_URL, json=body, headers={"Authorization": f"Bearer {token()}"}, timeout=300)
        if r.status_code == 429:
            time.sleep(5 * (attempt + 1)); continue
        break
    if not r.ok:
        raise RuntimeError(f"Process API {r.status_code}: {r.text[:300]}")
    pu = float(r.headers.get("x-processingunits-spent", 0) or 0)
    q = _load(); q["pu"] += pu; QUOTA_FILE.write_text(json.dumps(q))
    f.write_bytes(r.content)
    return r.content
