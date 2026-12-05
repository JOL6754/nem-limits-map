"""Generation near the lines: unit output, local prices and curtailment for the second page.

Live, every 5 minutes:
  - each unit's measured output (Dispatch_SCADA files),
  - each unit's local price adjustment (the LOCAL_PRICE table in the DispatchIS file),
  - each region's semi-scheduled wind and solar: what AEMO's forecasts say they could produce
    (UIGF) and what dispatch let them produce (REGIONSUM in the DispatchIS file).
Next day: each wind and solar unit's possible and dispatched energy for the previous day
(Next_Day_Dispatch), with the regional prices (Public_Prices) to split it by whether the
price was negative.
"""
import csv
import datetime as dt
import io
import json
import os
import re
import time
import urllib.parse
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
GEN_SCHEMA = 1
SCADA_FOLDER = "/Reports/Current/Dispatch_SCADA/"
SCADA_RE = re.compile(r'href="([^"]*?PUBLIC_DISPATCHSCADA_(\d{12})_(\d+)\.zip)"', re.I)
NEXT_DAY_FOLDER = "/Reports/Current/Next_Day_Dispatch/"
NEXT_DAY_RE = re.compile(r'href="([^"]*?PUBLIC_NEXT_DAY_DISPATCH_(\d{8})_(\d+)\.zip)"', re.I)
PRICES_FOLDER = "/Reports/Current/Public_Prices/"
PRICES_RE = re.compile(r'href="([^"]*?PUBLIC_PRICES_(\d{8})0000_(\d+)\.zip)"', re.I)
REGIONS = ("SA1", "VIC1", "NSW1", "TAS1")


def load_units():
    """{duid: unit} from units.csv."""
    out = {}
    with open(os.path.join(HERE, "units.csv"), newline="") as fh:
        for r in csv.DictReader(fh):
            out[r["duid"]] = {"duid": r["duid"], "name": r["name"], "region": r["region"], "tech": r["tech"],
                              "cap": int(float(r["cap"] or 0)), "lat": float(r["lat"]), "lon": float(r["lon"]),
                              "located": r["located"]}
    return out


def listing(get, source, folder, pattern):
    """{key: url} for the newest file of each key (interval or date) in a NEMweb folder."""
    url = source.rstrip("/") + folder
    html = get(url).decode("utf-8", "replace")
    best = {}
    for m in pattern.finditer(html):
        href, key, seq = m.group(1), m.group(2), int(m.group(3))
        if key not in best or seq > best[key][0]:
            best[key] = (seq, urllib.parse.urljoin(url, href))
    return {k: u for k, (_, u) in best.items()}


def read_scada(text):
    """{duid: MW} from a Dispatch_SCADA file."""
    out, head = {}, None
    for r in csv.reader(io.StringIO(text)):
        if r[:3] == ["I", "DISPATCH", "UNIT_SCADA"]:
            head = {c: i for i, c in enumerate(r)}
        elif head and r[:3] == ["D", "DISPATCH", "UNIT_SCADA"]:
            try:
                out[r[head["DUID"]]] = float(r[head["SCADAVALUE"]])
            except (ValueError, IndexError):
                pass
    return out


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def interval_rows(iv, tables, scada, units):
    """The second page's rows for one interval.

    units_live: one row per interval, u = {duid: [MW or None, local price adjustment]} for the
    units on the map that produced something or had a local price adjustment.
    regions_live: one row per region with wind and solar possible and dispatched MW.
    """
    adj = {}
    for r in tables.get(("DISPATCH", "LOCAL_PRICE"), []):
        a = _num(r.get("LOCAL_PRICE_ADJUSTMENT"))
        if a is not None and r.get("DUID") in units:
            adj[r["DUID"]] = int(round(a))
    u = {}
    for duid in units:
        mw = scada.get(duid) if scada is not None else None
        a = adj.get(duid, 0)
        if (mw is not None and abs(mw) >= 0.5) or a:
            u[duid] = [None if mw is None else int(round(mw)), a]
    regions = []
    for r in tables.get(("DISPATCH", "REGIONSUM"), []):
        if r.get("INTERVENTION") != "0" or r.get("REGIONID") not in REGIONS:
            continue
        regions.append({"iv": iv, "region": r["REGIONID"],
                        "windPossible": round(_num(r.get("SS_WIND_UIGF")) or 0),
                        "windDispatched": round(_num(r.get("SS_WIND_CLEAREDMW")) or 0),
                        "solarPossible": round(_num(r.get("SS_SOLAR_UIGF")) or 0),
                        "solarDispatched": round(_num(r.get("SS_SOLAR_CLEAREDMW")) or 0)})
    return {"interval": {"iv": iv, "scada": scada is not None}, "units": {"iv": iv, "u": u}, "regions": regions}


def previous(get, site_url, log):
    """The site's current gen.json, or None."""
    if not site_url:
        return None
    try:
        d = json.loads(get(site_url.rstrip("/") + "/data/gen.json?nocache=" + str(int(time.time())), tries=2, timeout=20))
    except Exception as e:  # first run of this page, or the site isn't up
        log(f"No previous generation data ({e}).")
        return None
    if d.get("meta", {}).get("schema") != GEN_SCHEMA:
        log("Previous generation data uses another format; starting fresh.")
        return None
    return d


def _csv_members(blob):
    """Yield the text of each CSV in a zip, following nested zips."""
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for n in z.namelist():
            raw = z.read(n)
            if n.lower().endswith(".zip"):
                yield from _csv_members(raw)
            elif n.lower().endswith(".csv"):
                yield raw.decode("latin-1")


def curtailment(get, source, day, units, log):
    """Yesterday's wind and solar curtailment per unit, or None if AEMO hasn't published it.

    For each 5-minute interval where AEMO capped a semi-scheduled unit's target below its
    unconstrained forecast (SEMIDISPATCHCAP = 1), the shortfall counts as curtailed. It's
    split by whether the unit's regional price was below zero at the time.
    """
    key = day.strftime("%Y%m%d")
    nd = listing(get, source, NEXT_DAY_FOLDER, NEXT_DAY_RE)
    pr = listing(get, source, PRICES_FOLDER, PRICES_RE)
    if key not in nd or key not in pr:
        log(f"Curtailment for {day} isn't published yet.")
        return None
    rrp = {}
    for text in _csv_members(get(pr[key], timeout=120)):
        head = None
        for r in csv.reader(io.StringIO(text)):
            if r[:3] == ["I", "DREGION", ""]:
                head = {c: i for i, c in enumerate(r)}
            elif head and r[:3] == ["D", "DREGION", ""] and r[head["INTERVENTION"]] == "0":
                rrp[(r[head["SETTLEMENTDATE"]], r[head["REGIONID"]])] = float(r[head["RRP"]])
    per = {}
    for text in _csv_members(get(nd[key], timeout=180)):
        head = None
        for r in csv.reader(io.StringIO(text)):
            if r[:3] == ["I", "DISPATCH", "UNIT_SOLUTION"]:
                head = {c: i for i, c in enumerate(r)}
                continue
            if not head or r[:3] != ["D", "DISPATCH", "UNIT_SOLUTION"] or r[head["INTERVENTION"]] != "0":
                continue
            unit = units.get(r[head["DUID"]])
            if not unit or unit["tech"] not in ("wind", "solar"):
                continue
            uigf, cleared = _num(r[head["UIGF"]]), _num(r[head["TOTALCLEARED"]])
            if uigf is None or cleared is None:
                continue
            capped = (_num(r[head["SEMIDISPATCHCAP"]]) or 0) >= 1
            short = max(0.0, uigf - cleared) if capped else 0.0
            p = per.setdefault(unit["duid"], [0.0, 0.0, 0.0])
            p[0] += uigf / 12           # MWh it could have produced
            p[1] += short / 12          # MWh held back
            price = rrp.get((r[head["SETTLEMENTDATE"]], unit["region"] + "1"))
            if price is not None and price < 0:
                p[2] += short / 12      # of which while the regional price was negative
    if not per:
        log(f"No wind or solar units found in the {day} file.")
        return None
    log(f"Curtailment for {day}: {sum(v[1] for v in per.values()):.0f} MWh across {len(per)} units.")
    return {"date": day.isoformat(),
            "units": {d: [round(v[0]), round(v[1]), round(v[2])] for d, v in sorted(per.items())}}


def unit_rows(units):
    return [dict(u) for u in units.values()]
