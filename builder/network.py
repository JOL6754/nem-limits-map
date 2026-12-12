"""Real line routes from Geoscience Australia, matched to the drawn network.

Geoscience Australia's Electricity Infrastructure data (power lines and
substations; (c) Commonwealth of Australia (Geoscience Australia), released
under CC BY 4.0) is fetched from its public ArcGIS service at most once a
fortnight and carried between runs in the site's data/network.json. Every run
then works out which Geoscience Australia segments make up each line in
tables.ELEMENTS, so a limit on, say, Brinkworth - Templers West can colour the
real route rather than a straight sketch.

Matching, for each pair of neighbouring stations on a drawn line:
  1. each station is pinned to the Geoscience Australia substation with the same
     name nearby (Adelaide, Melbourne and Sydney are hubs and stay as drawn);
  2. the shortest route between the two along Geoscience Australia lines of the
     drawn line's voltage is taken, if it is no more than about 1.6 times the
     straight distance (then any voltage is tried, more strictly);
  3. failing that, same-voltage lines lying mostly inside a corridor between
     the two stations are taken;
  4. failing that, the page draws the sketch from tables.py.

Only the Python standard library is used.
"""
import calendar
import hashlib
import heapq
import json
import math
import os
import re
import time
import urllib.parse

import tables

NET_SCHEMA = 2  # 2: attributes read by alias as well as name (version 1 copies had none)
MATCH_VERSION = 4  # bump when the matching rules change, to redo matches
REFRESH_DAYS = 14
PAGE = 1000
MIN_KV = 110
SIMPLIFY_DEG = 0.00025  # about 25 m: invisible on the map, keeps the file small
SERVICES = [
    # (label, MapServer url, line layer, substation layer, voltage field)
    ("Electricity Infrastructure",
     "https://services.ga.gov.au/gis/rest/services/Electricity_Infrastructure/MapServer", 2, 0, "CAPACITY_KV"),
    ("National Electricity Infrastructure",
     "https://services.ga.gov.au/gis/rest/services/National_Electricity_Infrastructure/MapServer", 2, 0, "CAPACITYKV"),
]
if os.environ.get("GA_SERVICE_URL"):  # for testing against a local copy of the service
    SERVICES = [("test service", os.environ["GA_SERVICE_URL"].rstrip("/"), 2, 0, "CAPACITY_KV")]
# attribute keys are compared lower-case with punctuation removed, because the service's GeoJSON may key them
# by field name (CAPACITY_KV) or by alias (Capacity_kV, Feature Name)
NAME_FIELDS = ("featurename", "name", "transmissionlinename")
KV_FIELDS = ("capacitykv", "voltagekv", "voltage")
STATUS_FIELDS = ("status", "operationalstatus")
STATE_FIELDS = ("state",)
DROP_STATUS = ("decommission", "proposed", "planned", "abandon", "dismantl", "removed", "approved")
# lines not yet (or no longer) carrying power: kept for matching, drawn only where they carry a tracked line
QUIET_STATUS = ("construct", "commission", "non-oper", "non oper", "not oper", "inactive", "disused", "mothball")
LEFT_OUT = re.compile(r"hume\s*link", re.I)  # not shown on this site
STATES = {"south australia": "SA", "sa": "SA", "victoria": "VIC", "vic": "VIC",
          "new south wales": "NSW", "nsw": "NSW", "australian capital territory": "ACT", "act": "ACT",
          "tasmania": "TAS", "tas": "TAS", "queensland": "QLD", "qld": "QLD",
          "western australia": "WA", "wa": "WA", "northern territory": "NT", "nt": "NT"}
NEM = {"SA", "VIC", "NSW", "ACT", "TAS", "QLD"}
HUBS = {"ADL", "MEL", "SYD"}
PIN = {"HOB": "Chapel Street"}  # stations whose main substation has another name
# lines Geoscience Australia records at another voltage: EnergyConnect's Dinawan - Wagga section is built for
# 500 kV but run at 330 kV, and Murraylink's cable is listed at 220 kV
MATCH_KV = {"PEC_DW": 500, "MLINK": 220}  # drawn as one node for a whole city
NAME_STOP = {"substation", "terminal", "station", "switching", "switchyard", "zone", "power", "transmission",
             "ts", "ss", "zs", "sub", "kv", "the", "and", "yard", "bulk", "supply", "point", "connection",
             "converter", "ps", "no"}
LICENCE = "© Commonwealth of Australia (Geoscience Australia), CC BY 4.0"


# ---------------------------------------------------------------------------
# Geometry helpers

def km(a, b):
    """Great-circle-ish distance in km between (lon, lat) points (equirectangular, fine at this scale)."""
    lat0 = math.radians((a[1] + b[1]) / 2)
    dx = math.radians(b[0] - a[0]) * math.cos(lat0)
    dy = math.radians(b[1] - a[1])
    return 6371.0 * math.hypot(dx, dy)


def _seg_km(p, a, b):
    """Distance in km from point p to segment ab, all (lon, lat)."""
    lat0 = math.radians(p[1])
    sx = 111.32 * math.cos(lat0)
    px, py = p[0] * sx, p[1] * 110.57
    ax, ay = a[0] * sx, a[1] * 110.57
    bx, by = b[0] * sx, b[1] * 110.57
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def simplify(pts, tol):
    """Douglas-Peucker on (lon, lat) points, tolerance in degrees of latitude."""
    if len(pts) < 3:
        return list(pts)
    c = math.cos(math.radians(sum(p[1] for p in pts) / len(pts)))
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        ax, ay = pts[i][0] * c, pts[i][1]
        bx, by = pts[j][0] * c, pts[j][1]
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        best, bi = -1.0, -1
        for k in range(i + 1, j):
            px, py = pts[k][0] * c, pts[k][1]
            if L2 == 0:
                d = math.hypot(px - ax, py - ay)
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
                d = math.hypot(px - ax - t * dx, py - ay - t * dy)
            if d > best:
                best, bi = d, k
        if best > tol:
            keep[bi] = True
            stack += [(i, bi), (bi, j)]
    return [p for p, k in zip(pts, keep) if k]


def _enc_num(v):
    v = ~(v << 1) if v < 0 else (v << 1)
    out = []
    while v >= 0x20:
        out.append(chr((0x20 | (v & 0x1F)) + 63))
        v >>= 5
    out.append(chr(v + 63))
    return "".join(out)


def encode(pts):
    """Google encoded polyline (precision 5) of (lon, lat) points."""
    out, plat, plon = [], 0, 0
    for lon, lat in pts:
        ilat, ilon = round(lat * 1e5), round(lon * 1e5)
        out.append(_enc_num(ilat - plat))
        out.append(_enc_num(ilon - plon))
        plat, plon = ilat, ilon
    return "".join(out)


def decode(s):
    pts, i, lat, lon = [], 0, 0, 0
    while i < len(s):
        vals = []
        for _ in range(2):
            shift = result = 0
            while True:
                b = ord(s[i]) - 63
                i += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            vals.append(~(result >> 1) if result & 1 else result >> 1)
        lat += vals[0]
        lon += vals[1]
        pts.append((lon / 1e5, lat / 1e5))
    return pts


# ---------------------------------------------------------------------------
# Fetching

def _props(feature):
    raw = feature.get("properties") or feature.get("attributes") or {}
    return {re.sub(r"[^a-z0-9]", "", str(k).lower().rsplit(".", 1)[-1]): v for k, v in raw.items()}


def _first(props, keys):
    for k in keys:
        v = props.get(k)
        if v not in (None, ""):
            return v
    return None


def _kv(v):
    try:
        n = int(round(float(v)))
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _state(v, pts):
    """'SA', 'NSW/VIC' for a line in two states, or by position when the field is empty:
    'NEM' east of 138 E or south of 26 S, else 'OTHER' (Western Australia, Northern Territory)."""
    s = str(v or "").strip().lower()
    found = {STATES[part] for part in re.split(r"\s*(?:/|,|;|&|\band\b)\s*", s) if part in STATES}
    if not found:
        found = {code for name, code in STATES.items() if len(name) > 3 and name in s}
    if found:
        return "/".join(sorted(found))
    lon, lat = pts[0]
    return "NEM" if lon >= 138 or (lon >= 129 and lat <= -26) else "OTHER"


def _in_nem(state):
    return state == "NEM" or any(s in NEM for s in state.split("/"))


def _query(get, url, params):
    blob = get(url + "?" + urllib.parse.urlencode(params))
    page = json.loads(blob.decode("utf-8", "replace"))
    if isinstance(page, dict) and page.get("error"):
        raise RuntimeError(f"{url}: {page['error']}")
    return page


def fetch_layer(get, url, where, line):
    feats, offset = [], 0
    while True:
        q = {"where": where, "outFields": "*", "returnGeometry": "true", "outSR": "4326", "f": "geojson",
             "orderByFields": "OBJECTID ASC", "resultOffset": str(offset), "resultRecordCount": str(PAGE)}
        if line:
            q.update({"maxAllowableOffset": "0.0001", "geometryPrecision": "5"})
        page = _query(get, url, q)
        got = page.get("features") or []
        feats += got
        more = page.get("exceededTransferLimit") or (page.get("properties") or {}).get("exceededTransferLimit")
        if not got or (len(got) < PAGE and not more):
            break
        offset += len(got)
        if offset >= 60000:
            break
        time.sleep(0.5)  # be gentle with the public service
    return feats


def fetch(get, log):
    """{'service', 'fetched', 'lines': [[name, kv, state, [[(lon, lat), ...], ...]]], 'subs': [[name, kv, lon, lat]]}."""
    last = None
    for label, base, line_layer, sub_layer, kv_field in SERVICES:
        try:
            raw_lines = fetch_layer(get, f"{base}/{line_layer}/query",
                                    f"{kv_field} >= {MIN_KV} OR {kv_field} IS NULL", True)
            raw_subs = fetch_layer(get, f"{base}/{sub_layer}/query", "1=1", False)
        except Exception as e:  # noqa: BLE001 - try the next service
            log(f"warning: Geoscience Australia service {label} failed: {e}")
            last = e
            continue
        lines, quiet, dropped, statuses = [], [], 0, {}
        for f in raw_lines:
            p = _props(f)
            g = f.get("geometry") or {}
            kind = g.get("type")
            parts = [g.get("coordinates")] if kind == "LineString" else g.get("coordinates") if kind == "MultiLineString" else []
            parts = [[(round(c[0], 5), round(c[1], 5)) for c in part] for part in parts or [] if part and len(part) >= 2]
            if not parts:
                continue
            status = str(_first(p, STATUS_FIELDS) or "").strip()
            statuses[status] = statuses.get(status, 0) + 1
            kv = _kv(_first(p, KV_FIELDS))
            state = _state(_first(p, STATE_FIELDS), parts[0])
            name = str(_first(p, NAME_FIELDS) or "").strip()
            if (any(w in status.lower() for w in DROP_STATUS) or (kv is not None and kv < MIN_KV)
                    or not _in_nem(state) or LEFT_OUT.search(name)):
                dropped += 1
                continue
            parts = [simplify(part, SIMPLIFY_DEG) for part in parts]
            if any(w in status.lower() for w in QUIET_STATUS):
                quiet.append(len(lines))
            lines.append([name, kv, state, parts])
        subs = []
        for f in raw_subs:
            p = _props(f)
            g = f.get("geometry") or {}
            c = g.get("coordinates") if g.get("type") == "Point" else None
            if not c:
                continue
            state = _state(_first(p, STATE_FIELDS), [(c[0], c[1])])
            status = str(_first(p, STATUS_FIELDS) or "").lower()
            kv = _kv(_first(p, KV_FIELDS))
            name = str(_first(p, NAME_FIELDS) or "").strip()
            if not _in_nem(state) or any(w in status for w in DROP_STATUS) or (kv is not None and kv < 66) or LEFT_OUT.search(name):
                continue
            subs.append([name, kv, round(c[0], 5), round(c[1], 5)])
        if not lines:
            log(f"warning: Geoscience Australia service {label} returned no usable lines "
                f"({len(raw_lines)} features, statuses {statuses})")
            continue
        log(f"Geoscience Australia ({label}): {len(raw_lines)} line features read, {len(lines)} kept "
            f"({dropped} dropped: other states, below {MIN_KV} kV, or not in service; {len(quiet)} under construction "
            f"or out of service, drawn only where they carry a tracked line; "
            f"{sum(1 for l in lines if l[1] is None)} with no voltage); "
            f"{len(raw_subs)} substations read, {len(subs)} kept. Statuses: {statuses}. "
            f"Line attributes: {', '.join(sorted((raw_lines[0].get('properties') or raw_lines[0].get('attributes') or {}).keys()))}.")
        return {"service": label, "url": base, "fetched": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "lines": lines, "subs": subs, "quiet": quiet}
    raise RuntimeError(f"no Geoscience Australia service answered: {last}")


# ---------------------------------------------------------------------------
# Matching

def _norm(name):
    s = name.lower().replace("&", " and ")
    s = re.sub(r"\bmt\b\.?", "mount", s)
    s = re.sub(r"\d+(\.\d+)?\s*(kv|/)", " ", s)
    return [t for t in re.findall(r"[a-z]+", s) if t not in NAME_STOP]


def name_score(ours, theirs):
    a, b = _norm(ours), _norm(theirs)
    if not a or not b:
        return 0
    if a == b:
        return 3
    if b[:len(a)] == a or a[:len(b)] == b:
        return 2
    return 1 if set(a) & set(b) else 0


def _line_ends(lines):
    """{grid cell: [(lon, lat, kv)]} for the ends of every GA line part."""
    grid = {}
    for _n, kv, _st, parts in lines:
        for part in parts:
            for x, y in (part[0], part[-1]):
                grid.setdefault((int(x // 0.05), int(y // 0.05)), []).append((x, y, kv))
    return grid


def _ends_near(grid, p, r):
    cx, cy = int(p[0] // 0.05), int(p[1] // 0.05)
    return {kv for dx in (-1, 0, 1) for dy in (-1, 0, 1)
            for x, y, kv in grid.get((cx + dx, cy + dy), ()) if km(p, (x, y)) <= r}


def snap_stations(subs, lines=()):
    """{station id: (lon, lat, GA name, how)} for drawn stations pinned to a GA substation. Among
    substations with equally good names (a town's terminal station and its zone substation look alike
    once 'terminal' and 'zone' are dropped), the one where a line of the station's own voltage ends wins."""
    need = {}
    for _name, _num, kv, _kind, path, _ic, _ in tables.ELEMENTS.values():
        for s in path:
            if isinstance(s, str) and kv:
                need[s] = max(need.get(s, 0), kv)
    ends = _line_ends(lines)
    out = {}
    for sid, (name, lon, lat, _region, _pri) in tables.STATIONS.items():
        if sid in HUBS:
            continue
        if sid in PIN:
            want = _norm(PIN[sid])
            named = sorted((km((lon, lat), (glon, glat)), glon, glat, gname) for gname, _gkv, glon, glat in subs
                           if _norm(gname) == want)
            if named and named[0][0] <= 30:
                out[sid] = (named[0][1], named[0][2], named[0][3], "name")
                continue
        best = None
        for gname, gkv, glon, glat in subs:
            d = km((lon, lat), (glon, glat))
            if d > 60:
                continue
            s = name_score(name, gname)
            ok = s >= 2 or (s == 1 and d <= 15) or d <= 4
            if not ok:
                continue
            kv = need.get(sid)
            fits = 1 if kv and kv in _ends_near(ends, (glon, glat), 1.5) else 0
            big = 1 if kv and gkv and gkv >= kv else 0
            key = (-s, -fits, -big, d)
            if best is None or key < best[0]:
                best = (key, glon, glat, gname, s)
        if best:
            out[sid] = (best[1], best[2], best[3], "name" if best[4] >= 2 else "near")
    return out


class Graph:
    """Every vertex of every GA line, with vertices within ~150 m merged and line ends that
    stop on another line's span joined to it (tee connections)."""

    CELL = 0.0015

    def __init__(self, lines):
        self.lines = lines
        self.xy = []
        self.grid = {}
        self.adj = []
        for li, (_n, _kv, _st, parts) in enumerate(lines):
            for part in parts:
                prev = None
                for p in part:
                    n = self.node(p)
                    if prev is not None and n != prev:
                        self.edge(prev, n, km(self.xy[prev], self.xy[n]), li)
                    prev = n
        self._join_tees()
        self.nodegrid = {}
        for i, (x, y) in enumerate(self.xy):
            self.nodegrid.setdefault((int(x // 0.05), int(y // 0.05)), []).append(i)

    def node(self, p):
        cx, cy = int(p[0] // self.CELL), int(p[1] // self.CELL)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for n in self.grid.get((cx + dx, cy + dy), ()):
                    q = self.xy[n]
                    if abs(q[0] - p[0]) < self.CELL and abs(q[1] - p[1]) < self.CELL:
                        return n
        self.xy.append(p)
        self.adj.append([])
        self.grid.setdefault((cx, cy), []).append(len(self.xy) - 1)
        return len(self.xy) - 1

    def edge(self, a, b, d, li):
        self.adj[a].append((b, d, li))
        self.adj[b].append((a, d, li))

    def _join_tees(self):
        segs = {}
        for a, nbrs in enumerate(self.adj):
            for b, _d, li in nbrs:
                if a < b:
                    pa, pb = self.xy[a], self.xy[b]
                    for cx in range(int(min(pa[0], pb[0]) // 0.02), int(max(pa[0], pb[0]) // 0.02) + 1):
                        for cy in range(int(min(pa[1], pb[1]) // 0.02), int(max(pa[1], pb[1]) // 0.02) + 1):
                            segs.setdefault((cx, cy), []).append((a, b, li))
        for n, nbrs in enumerate(self.adj):
            if len(nbrs) != 1:
                continue
            own = nbrs[0][2]
            p = self.xy[n]
            best = None
            for s in segs.get((int(p[0] // 0.02), int(p[1] // 0.02)), ()):
                a, b, li = s
                if li == own or n in (a, b):
                    continue
                d = _seg_km(p, self.xy[a], self.xy[b])
                if d < 0.3 and (best is None or d < best[0]):
                    best = (d, a, b, li)
            if best:
                _d, a, b, li = best
                self.edge(n, a, km(p, self.xy[a]), li)
                self.edge(n, b, km(p, self.xy[b]), li)

    def near(self, p, radius):
        """{node: km} within radius km of p."""
        out = {}
        r = radius / 111.0 / max(0.3, math.cos(math.radians(p[1])))
        for cx in range(int((p[0] - r) // 0.05), int((p[0] + r) // 0.05) + 1):
            for cy in range(int((p[1] - radius / 111.0) // 0.05), int((p[1] + radius / 111.0) // 0.05) + 1):
                for n in self.nodegrid.get((cx, cy), ()):
                    d = km(p, self.xy[n])
                    if d <= radius:
                        out[n] = d
        return out

    def route(self, sources, targets, kv, max_km, strict_kv=True):
        """(km, [line indices]) of the shortest route from any source to any target, or None."""
        dist, prev, heap = {}, {}, []
        for n, d0 in sources.items():
            dist[n] = d0
            heapq.heappush(heap, (d0, n))
        while heap:
            d, n = heapq.heappop(heap)
            if d > dist.get(n, math.inf):
                continue
            if d > max_km:
                return None
            if n in targets:
                used, along, m = [], {}, n
                while m in prev:
                    k = m
                    m, li = prev[m]
                    along[li] = along.get(li, 0.0) + km(self.xy[m], self.xy[k])
                    if not used or used[-1] != li:
                        used.append(li)
                return d, used, along
            for m, w, li in self.adj[n]:
                lkv = self.lines[li][1]
                if lkv is None:
                    w *= 1.4
                elif lkv != kv:
                    if strict_kv or (kv and lkv < 0.6 * kv):  # never a 500 kV line over 132 kV ones
                        continue
                    w *= 1.3
                nd = d + w
                if nd < dist.get(m, math.inf):
                    dist[m] = nd
                    prev[m] = (n, li)
                    heapq.heappush(heap, (nd, m))
        return None


def _length(parts):
    return sum(km(a, b) for part in parts for a, b in zip(part, part[1:]))


def _bbox(parts):
    xs = [p[0] for part in parts for p in part]
    ys = [p[1] for part in parts for p in part]
    return min(xs), min(ys), max(xs), max(ys)


def corridor(lines, a, b, kv, boxes):
    """Same-voltage lines lying mostly within a corridor from a to b."""
    d_ab = km(a, b)
    width = 6 + 0.08 * d_ab
    pad = width / 80.0
    lo = (min(a[0], b[0]) - pad, min(a[1], b[1]) - pad)
    hi = (max(a[0], b[0]) + pad, max(a[1], b[1]) + pad)
    picked = []
    for li, (_n, lkv, _st, parts) in enumerate(lines):
        if lkv != kv:
            continue
        x0, y0, x1, y1 = boxes[li]
        if x1 < lo[0] or x0 > hi[0] or y1 < lo[1] or y0 > hi[1]:
            continue
        total = inside = 0.0
        for part in parts:
            for p, q in zip(part, part[1:]):
                L = km(p, q)
                total += L
                mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
                if _seg_km(mid, a, b) <= width:
                    inside += L
        if total and inside / total >= 0.7 and total <= 1.5 * d_ab + 30:
            t0, t1 = _span(parts, a, b)
            if (t1 - t0) * d_ab >= min(15.0, 0.3 * d_ab):  # runs along the leg, not across one end of it
                picked.append((li, t0, t1))
    # together the lines must cover most of the leg, or it's a sketch
    covered, reach = 0.0, 0.0
    for _li, t0, t1 in sorted(picked, key=lambda x: x[1]):
        if t1 > reach:
            covered += t1 - max(t0, reach)
            reach = t1
    return [li for li, _t0, _t1 in picked] if covered >= 0.6 else []


def _span(parts, a, b):
    """The stretch of the leg a-b (0 to 1) that a line's vertices project onto."""
    k = math.cos(math.radians((a[1] + b[1]) / 2))
    bx, by = (b[0] - a[0]) * k, b[1] - a[1]
    L2 = bx * bx + by * by or 1e-12
    ts = [max(0.0, min(1.0, ((q[0] - a[0]) * k * bx + (q[1] - a[1]) * by) / L2)) for part in parts for q in part]
    return min(ts), max(ts)


def _ends(path):
    """The points a drawn line runs between: its stations, plus a plain point at either end."""
    out = []
    for i, p in enumerate(path):
        if isinstance(p, str):
            out.append(("s", p))
        elif i in (0, len(path) - 1):
            out.append(("p", tuple(p)))
    return out


def match(lines, subs, log):
    """({element id: {'f': [line indices], 'how': ...}}, {station id: (lon, lat, GA name, how)})."""
    snaps = snap_stations(subs, lines)
    graph = Graph(lines)
    boxes = [_bbox(parts) for _n, _kv, _st, parts in lines]
    lens = [_length(parts) for _n, _kv, _st, parts in lines]
    found, why = {}, {}
    for eid, (name, _num, kv, kind, path, _ic, _) in tables.ELEMENTS.items():
        if kind == "tx":
            continue
        kv = MATCH_KV.get(eid, kv)
        if kind == "dc":
            key = re.sub(r"[^a-z]", "", re.sub(r"\(.*?\)", "", name).lower())
            hits = [li for li, l in enumerate(lines) if key and key in re.sub(r"[^a-z]", "", l[0].lower())]
            hits = [li for li in hits if lines[li][1] == kv] or hits
            if hits:
                found[eid] = {"f": hits, "how": "name"}
                continue
            # not named as ours (Murraylink is 'Monash to Red Cliffs Terminal'): route it like any other line
        ends = _ends(path)
        used, hows, ratios = [], [], []
        for (ka, va), (kb, vb) in zip(ends, ends[1:]):
            pa, ra = (snaps[va][:2], 3.0) if ka == "s" and va in snaps else (
                (tables.STATIONS[va][1], tables.STATIONS[va][2]) if ka == "s" else va, 15.0)
            pb, rb = (snaps[vb][:2], 3.0) if kb == "s" and vb in snaps else (
                (tables.STATIONS[vb][1], tables.STATIONS[vb][2]) if kb == "s" else vb, 15.0)
            d_ab = km(pa, pb)
            src, dst = graph.near(pa, ra), graph.near(pb, rb)
            dst = {n: d for n, d in dst.items() if n not in src}
            got = None
            if src and dst:
                got = graph.route(src, dst, kv, 1.6 * d_ab + 25)
                how = "route"
                if not got:
                    got = graph.route(src, dst, kv, 1.3 * (1.4 * d_ab + 15), strict_kv=False)
                    how = "route, any voltage"
            if got and got[1]:
                # a line the route only touches (a hop across a substation on a long line) isn't coloured with it
                leg = sum(got[2].values())
                kept = [li for li in got[1] if got[2].get(li, 0) >= min(15.0, 0.5 * leg) or got[2].get(li, 0) >= 0.5 * lens[li]]
                used += kept or got[1]
                hows.append(how)
                ratios.append(got[0] / max(d_ab, 1.0))
                continue
            picked = corridor(lines, pa, pb, kv, boxes)
            if picked:
                used += picked
                hows.append("corridor")
                continue
            used = None
            why[eid] = "no route between " + (va if ka == "s" else "its end") + " and " + (vb if kb == "s" else "its end")
            break
        if used:
            found[eid] = {"f": sorted(set(used)), "how": " + ".join(sorted(set(hows))),
                          "ratio": round(max(ratios), 2) if ratios else None}
    log(f"Matched {len(found)} of {sum(1 for v in tables.ELEMENTS.values() if v[3] != 'tx')} drawn lines "
        f"to Geoscience Australia routes ({sum(1 for v in found.values() if v['how'] == 'route')} by same-voltage route); "
        f"{len(snaps)} of {len(tables.STATIONS) - len(HUBS)} stations pinned "
        f"({sum(1 for v in snaps.values() if v[3] == 'name')} by name).")
    if why:
        log("Not matched (sketch drawn instead): " + "; ".join(f"{k}: {v}" for k, v in sorted(why.items())))

    def nearby(p, r=5.0):
        got = []
        for li, (n, lkv, _st, parts) in enumerate(lines):
            x0, y0, x1, y1 = boxes[li]
            if p[0] < x0 - 0.06 or p[0] > x1 + 0.06 or p[1] < y0 - 0.06 or p[1] > y1 + 0.06:
                continue
            d = min(km(p, q) for part in parts for q in part)
            if d <= r:
                got.append((d, n or "unnamed", lkv))
        return ", ".join(f"{n} {kv or '?'} kV {d:.1f} km" for d, n, kv in sorted(got)[:3]) or "nothing within 5 km"

    for eid in sorted(why):
        e = tables.ELEMENTS[eid]
        ends = [s for s in e[4] if isinstance(s, str)]
        pts = [(s, snaps[s][:2] if s in snaps else tables.STATIONS[s][1:3]) for s in (ends[0], ends[-1])] if ends else []
        log(f"  near {eid} ({e[2]} kV): " + " | ".join(f"{s}: {nearby(pt)}" for s, pt in pts))
    odd = sorted((k, v["how"], v.get("ratio")) for k, v in found.items() if v["how"] != "route" or (v.get("ratio") or 0) > 1.35)
    if odd:
        log("Check these matches: " + "; ".join(f"{k} ({h}{', ' + str(r) + 'x' if r else ''})" for k, h, r in odd))
        for k, h, _r in odd:
            used = found[k]["f"]
            log(f"  {k} ({tables.ELEMENTS[k][2]} kV, {h}) uses: "
                + ", ".join(f"{lines[i][0] or 'unnamed'} {lines[i][1] or '?'} kV" for i in used[:5])
                + (f" and {len(used) - 5} more" if len(used) > 5 else ""))
    unpinned = sorted(k for k in tables.STATIONS if k not in HUBS and k not in snaps)
    if unpinned:
        log("Stations not pinned to a Geoscience Australia substation: " + " ".join(unpinned))
    return found, snaps


# ---------------------------------------------------------------------------
# Carrying data between runs and writing network.json

def _match_key(ga_fetched):
    h = hashlib.sha1()
    h.update(json.dumps([MATCH_VERSION, ga_fetched, tables.ELEMENTS, tables.STATIONS], sort_keys=True, default=str).encode())
    return h.hexdigest()[:16]


def previous(get, site_url, log):
    """The site's last network.json, or None."""
    try:
        prev = json.loads(get(site_url.rstrip("/") + "/data/network.json", tries=2).decode("utf-8"))
    except Exception as e:  # noqa: BLE001 - first run, or the site is down
        log(f"No previous network data ({e}).")
        return None
    meta = (prev.get("netmeta") or [{}])
    meta = meta[0] if isinstance(meta, list) else meta
    if meta.get("schema") != NET_SCHEMA:
        return None
    return prev


def _ga_from_prev(prev):
    meta = prev["netmeta"][0] if isinstance(prev["netmeta"], list) else prev["netmeta"]
    galines = prev.get("galines") or []
    lines = [[l["n"], l["kv"], l.get("st", ""), [decode(p) for p in l["p"]]] for l in galines]
    subs = [[s["n"], s["kv"], s["lon"], s["lat"]] for s in prev.get("gasubs") or []]
    return {"service": meta.get("service", ""), "url": meta.get("url", ""), "fetched": meta.get("fetched", ""),
            "lines": lines, "subs": subs, "quiet": [i for i, l in enumerate(galines) if l.get("u")]}


def empty():
    meta = {"schema": NET_SCHEMA, "service": "", "url": "", "fetched": "", "licence": LICENCE,
            "lines": 0, "matched": 0, "matchKey": ""}
    return {"netmeta": meta, "galines": [], "gasubs": [], "matches": [], "snaps": []}


def build(get, prev, log, refresh=False):
    """The contents of data/network.json."""
    ga = None
    age_days = None
    if prev and prev.get("galines"):
        ga = _ga_from_prev(prev)
        try:
            t = calendar.timegm(time.strptime(ga["fetched"], "%Y-%m-%dT%H:%M:%SZ"))
            age_days = (time.time() - t) / 86400
        except (ValueError, OverflowError):
            age_days = None
    if refresh or ga is None or age_days is None or age_days > REFRESH_DAYS:
        try:
            ga = fetch(get, log)
        except Exception as e:  # noqa: BLE001 - keep what we had
            log(f"warning: couldn't fetch Geoscience Australia lines: {e}" + ("; keeping the copy from "
                + ga["fetched"] if ga else "; the map will draw sketched routes"))
    else:
        log(f"Geoscience Australia lines reused from {ga['fetched']} ({len(ga['lines'])} lines).")
    meta = empty()["netmeta"]
    if not ga:
        return empty()
    key = _match_key(ga["fetched"])
    pmeta = (prev or {}).get("netmeta") or [{}]
    pmeta = pmeta[0] if isinstance(pmeta, list) else pmeta
    if prev and pmeta.get("matchKey") == key and prev.get("matches") is not None:
        matches = {m["id"]: {"f": m["f"], "how": m["how"], "ratio": m.get("ratio")} for m in prev["matches"]}
        snaps = {s["id"]: (s["lon"], s["lat"], s["ga"], s["how"]) for s in prev.get("snaps") or []}
        log(f"Line matches reused ({len(matches)} lines).")
    else:
        t0 = time.time()
        matches, snaps = match(ga["lines"], ga["subs"], log)
        log(f"Matching took {time.time() - t0:.1f} s.")
    quiet = set(ga.get("quiet") or [])
    meta.update({"service": ga["service"], "url": ga["url"], "fetched": ga["fetched"], "lines": len(ga["lines"]),
                 "matched": len(matches), "matchKey": key})
    return {
        "netmeta": meta,
        "galines": [dict({"n": n, "kv": kv, "st": st, "p": [encode(p) for p in parts]}, **({"u": 1} if i in quiet else {}))
                    for i, (n, kv, st, parts) in enumerate(ga["lines"])],
        "gasubs": [{"n": n, "kv": kv, "lon": lon, "lat": lat} for n, kv, lon, lat in ga["subs"]],
        "matches": [{"id": k, "f": v["f"], "how": v["how"], "ratio": v.get("ratio")} for k, v in sorted(matches.items())],
        "snaps": [{"id": k, "lon": v[0], "lat": v[1], "ga": v[2], "how": v[3]} for k, v in sorted(snaps.items())],
    }
