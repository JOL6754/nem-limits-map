#!/usr/bin/env python3
"""Fetch AEMO's latest 5-minute dispatch files and build the live map's site.

Usage:
  python3 builder/update.py --out _site [--site-url URL] [--every MINUTES] [--hours HOURS] [--force]

In GitHub Actions the settings come from the environment: UPDATE_MINUTES,
HISTORY_HOURS, SITE_URL (else the repository's github.io address) and FORCE.

Each run:
  1. reads the data the site already has (live.json at --site-url), so files
     already processed aren't downloaded again;
  2. stops early, publishing nothing, if the last update is more recent than
     --every minutes or AEMO has posted nothing new (unless --force);
  3. lists NEMweb's DispatchIS folder, downloads the files it doesn't have for
     the last --hours hours and reads them;
  4. writes the site to --out: the page from site/, data/static.json (map
     outline, substations, lines, generator areas), data/live.json (prices,
     flows, binding constraints, local prices), data/gen.json and units.json
     (generation page), data/network.json (Geoscience Australia line routes,
     refreshed every fortnight, matched to the drawn lines) and
     data/version.json.

Writes "publish=true|false" to $GITHUB_OUTPUT when run in GitHub Actions.
Only the Python standard library is used.
"""
import argparse
import csv
import datetime as dt
import io
import json
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen  # noqa: E402
import generators_table  # noqa: E402
import geo_table  # noqa: E402
import network  # noqa: E402
import tables  # noqa: E402

SCHEMA = 3
NEMWEB = "https://nemweb.com.au"
FOLDER = "/Reports/Current/DispatchIS_Reports/"
NEM_TZ = dt.timezone(dt.timedelta(hours=10))  # NEM time is AEST all year
ADELAIDE = ZoneInfo("Australia/Adelaide")
USER_AGENT = "nem-limits-map/1.0 (personal map of NEM network limits; runs on GitHub Actions)"
FILE_RE = re.compile(r'href="([^"]*?PUBLIC_DISPATCHIS_(\d{12})_(\d+)\.zip)"', re.I)
MAX_DOWNLOADS = 80  # per run, newest first
REGION_SHORT = {"NSW1": "NSW", "VIC1": "VIC", "SA1": "SA", "QLD1": "QLD", "TAS1": "TAS"}
# The links between SA, Victoria, Tasmania and NSW, in the order the page lists them.
LINKS = ["V-SA", "V-S-MNSP1", "NSW1-SA1", "VIC1-NSW1", "T-V-MNSP1"]
IC_NAMES = {k: v[0] for k, v in geo_table.INTERCONNECTORS.items() if k in LINKS}
IC_ENDS = {k: (v[1], v[2]) for k, v in geo_table.INTERCONNECTORS.items()}
# Limits on drawn lines that aren't binding but are within this many units of their right-hand
# side are kept, so the page can shade lines that are close to a limit. The units are each
# constraint equation's own (roughly MW of the terms on its left-hand side).
NEAR_MAX = 100
_LINES_WATCHED = {}


def lines_watched(cid):
    """The drawn lines and transformers (not interconnectors) a constraint monitors."""
    if cid not in _LINES_WATCHED:
        mon = tables.limit_row(cid)["monitored"].split()
        _LINES_WATCHED[cid] = [e for e in mon if e in tables.ELEMENTS and not tables.ELEMENTS[e][5]]
    return _LINES_WATCHED[cid]


def log(*a):
    print(*a, flush=True)


def get(url, tries=3, timeout=40):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise
            last = e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = e
        time.sleep(2 * (i + 1))
    raise RuntimeError(f"Couldn't fetch {url}: {last}")


def list_files(source):
    """{interval 'YYYYMMDDHHMM': url} for every DispatchIS file in NEMweb's current folder."""
    url = source.rstrip("/") + FOLDER
    html = get(url).decode("utf-8", "replace")
    best = {}
    for m in FILE_RE.finditer(html):
        href, iv, seq = m.group(1), m.group(2), int(m.group(3))
        if iv not in best or seq > best[iv][0]:
            best[iv] = (seq, urllib.parse.urljoin(url, href))
    return {iv: u for iv, (_, u) in best.items()}


def read_zip(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".csv")]
        if not names:
            raise ValueError("no CSV in zip")
        return z.read(names[0]).decode("utf-8", "replace")


def parse_csv(text):
    """AEMO's multi-table CSV: I rows give headers, D rows give data."""
    headers, out = {}, {}
    for row in csv.reader(io.StringIO(text)):
        if not row:
            continue
        if row[0] == "I" and len(row) > 4:
            headers[(row[1], row[2])] = row[4:]
        elif row[0] == "D" and len(row) > 4:
            key = (row[1], row[2])
            if key in headers:
                out.setdefault(key, []).append(dict(zip(headers[key], row[4:])))
    return out


def fl(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def read_interval(t, gens):
    """One dispatch interval's rows for each live dataset."""
    sd = t[("DISPATCH", "CASE_SOLUTION")][0]["SETTLEMENTDATE"].strip('"')
    end = dt.datetime.strptime(sd, "%Y/%m/%d %H:%M:%S")
    iv = end.strftime("%Y-%m-%dT%H:%M")
    adl = end.replace(tzinfo=NEM_TZ).astimezone(ADELAIDE)
    price = {}
    for r in t.get(("DISPATCH", "PRICE"), []):
        if r.get("INTERVENTION", "0") == "0" and fl(r.get("RRP")) is not None:
            price[r["REGIONID"]] = round(fl(r["RRP"]), 2)
    viol, binding, near = [], [], []
    for r in t.get(("DISPATCH", "CONSTRAINT"), []):
        if r.get("INTERVENTION", "0") != "0":
            continue
        cid = r["CONSTRAINTID"]
        v = fl(r.get("VIOLATIONDEGREE")) or 0.0
        mv = fl(r.get("MARGINALVALUE")) or 0.0
        if v >= 5 and abs(mv) >= 10000:
            viol.append(f"{cid} by {v:.0f} MW")
        if int(round(mv)) != 0 and not cid.startswith("F_"):
            since = ""
            eff = (r.get("GENCONID_EFFECTIVEDATE") or "").strip('"')[:10]
            if eff:
                try:
                    since = dt.datetime.strptime(eff, "%Y/%m/%d").strftime("%-d %b %Y")
                except ValueError:
                    pass
            binding.append({"iv": iv, "id": cid, "mv": int(round(mv)), "since": since})
        elif lines_watched(cid):
            rhs, lhs = fl(r.get("RHS")), fl(r.get("LHS"))
            if rhs is not None and lhs is not None and abs(rhs - lhs) < NEAR_MAX:
                near.append({"iv": iv, "id": cid, "gap": round(abs(rhs - lhs), 1)})
    interval = {
        "iv": iv,
        "day": end.strftime("%a %-d %b"),
        "nem": end.strftime("%H:%M"),
        "adl": adl.strftime("%-I:%M %p").lower(),
        "violated": "; ".join(viol),
    }
    for reg in ("SA1", "VIC1", "NSW1", "QLD1", "TAS1"):
        interval[reg] = price.get(reg)
    flows = []
    for r in t.get(("DISPATCH", "INTERCONNECTORRES"), []):
        icid = r.get("INTERCONNECTORID")
        if r.get("INTERVENTION", "0") != "0" or icid not in IC_NAMES:
            continue
        f, e, i = fl(r.get("MWFLOW")), fl(r.get("EXPORTLIMIT")), fl(r.get("IMPORTLIMIT"))
        if f is None:
            continue
        at_e = e is not None and abs(f - e) < 0.5
        at_i = i is not None and abs(f - i) < 0.5
        fr, to = IC_ENDS[icid]
        if f < 0:
            fr, to = to, fr
        e_by, i_by = r.get("EXPORTGENCONID", ""), r.get("IMPORTGENCONID", "")
        # Each direction's limit, and the constraint setting it, whether or not it binds.
        # EXPORTLIMIT caps flow in the link's positive direction and IMPORTLIMIT the other
        # way (it's usually negative). A cap below zero is a floor: the link must carry at
        # least that much the opposite way.
        pos = (e, e_by)
        neg = (None if i is None else -i, i_by)
        this_way, other_way = (pos, neg) if f >= 0 else (neg, pos)
        at_cap, at_floor = (at_e, at_i) if f >= 0 else (at_i, at_e)
        state = "held" if (at_cap and at_floor) else "at limit" if at_cap else "at minimum" if at_floor else "free"
        if at_cap and at_floor:
            held = f"{this_way[1]} (both ways)" if this_way[1] == other_way[1] else f"{this_way[1]} and {other_way[1]}"
        else:
            held = this_way[1] if at_cap else (other_way[1] if at_floor else "")
        flows.append({"iv": iv, "ic": icid, "name": IC_NAMES[icid],
                      "dir": f"{REGION_SHORT[fr]} → {REGION_SHORT[to]}",
                      "back": f"{REGION_SHORT[to]} → {REGION_SHORT[fr]}",
                      "mw": int(round(abs(f))), "flow": round(f, 1), "state": state, "heldBy": held,
                      "limit": None if this_way[0] is None else int(round(this_way[0])), "limitBy": this_way[1],
                      "backLimit": None if other_way[0] is None else int(round(other_way[0])), "backBy": other_way[1]})
    lps = []
    for r in t.get(("DISPATCH", "LOCAL_PRICE"), []):
        adj = fl(r.get("LOCAL_PRICE_ADJUSTMENT"))
        g = gens.get(r.get("DUID"))
        if adj is None or not g or price.get(g["region"]) is None:
            continue
        lps.append({"iv": iv, "duid": r["DUID"], "adj": int(round(adj)),
                    "local": int(round(price[g["region"]] + adj))})
    return {"interval": interval, "flows": flows, "binding": binding, "localprices": lps, "near": near}


def previous(site_url):
    """The site's current live.json, or None."""
    if not site_url:
        return None
    url = site_url.rstrip("/") + "/data/live.json?nocache=" + str(int(time.time()))
    try:
        d = json.loads(get(url, tries=2, timeout=20))
    except Exception as e:  # first run, or the site isn't up yet
        log(f"No previous data at {site_url} ({e}); starting fresh.")
        return None
    if d.get("meta", {}).get("schema") != SCHEMA:
        log("Previous data uses another format; starting fresh.")
        return None
    return d


def default_site_url():
    """The GitHub Pages address of this repository, from GITHUB_REPOSITORY (owner/name)."""
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" not in repo:
        return ""
    owner, name = repo.split("/", 1)
    if name.lower() == f"{owner.lower()}.github.io":
        return f"https://{owner.lower()}.github.io"
    return f"https://{owner.lower()}.github.io/{name}"


def write_output(**kw):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a") as f:
            for k, v in kw.items():
                f.write(f"{k}={v}\n")
    log("outputs:", kw)


def static_data(gens):
    geo = [{"kind": r["kind"], "name": r["name"], "label": "", "coords": r["coords"]}
           for r in geo_table.table() if r["kind"] in ("land", "border")]
    for reg, label, lon, lat in (("SA1", "SA", 138.55, -32.75), ("VIC1", "VIC", 143.05, -36.95),
                                 ("NSW1", "NSW", 144.6, -33.25), ("TAS1", "TAS", 146.00, -42.75)):
        geo.append({"kind": "region", "name": reg, "label": label, "coords": f"{lon:.2f},{lat:.2f}"})
    return {
        "stations": tables.station_rows(),
        "elements": tables.element_rows(),
        "geo": geo,
        "generators": [{"duid": g["duid"], "name": g["name"], "area": g["area"],
                        "region": REGION_SHORT[g["region"]]} for g in gens.values()],
    }


def dump(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--site-url", default=os.environ.get("SITE_URL", "") or default_site_url())
    ap.add_argument("--source", default=os.environ.get("NEMWEB_URL", NEMWEB))
    ap.add_argument("--every", default=os.environ.get("UPDATE_MINUTES", ""))
    ap.add_argument("--hours", default=os.environ.get("HISTORY_HOURS", ""))
    ap.add_argument("--force", action="store_true", default=os.environ.get("FORCE", "").lower() == "true")
    ap.add_argument("--now", default="", help="pretend it's this UTC time (testing)")
    args = ap.parse_args()

    def num(text, default, lo, hi):
        try:
            v = float(text)
        except (TypeError, ValueError):
            return default
        return min(hi, max(lo, v))

    every = int(num(args.every, 5, 5, 1440))
    hours = num(args.hours, 3, 1, 24)
    now = (dt.datetime.fromisoformat(args.now.replace("Z", "+00:00")) if args.now
           else dt.datetime.now(dt.timezone.utc))
    log(f"Every {every} min, keeping {hours:g} h, force={args.force}")

    prev = previous(args.site_url)
    if prev and not args.force:
        last = dt.datetime.fromisoformat(prev["meta"]["updated"].replace("Z", "+00:00"))
        age = (now - last).total_seconds() / 60
        # GitHub's timer runs every 5 minutes and is often late, so allow 2 minutes' slack.
        if age < every - 2:
            log(f"Updated {age:.1f} min ago; next update due after {every} min. Nothing to do.")
            write_output(publish="false")
            return

    try:
        files = list_files(args.source)
    except Exception as e:
        if not prev:
            raise
        # A passing NEMweb hiccup: keep the current page and try again next run, without
        # failing the job (a failed scheduled job emails the repository owner).
        log(f"::warning::NEMweb didn't answer ({e}); keeping the current page until the next run.")
        write_output(publish="false")
        return
    if not files:
        raise SystemExit("NEMweb listed no DispatchIS files.")
    latest = max(files)
    latest_iv = f"{latest[:4]}-{latest[4:6]}-{latest[6:8]}T{latest[8:10]}:{latest[10:12]}"
    if prev and not args.force and prev["meta"].get("latest") == latest_iv:
        log(f"Nothing new since {latest_iv}.")
        write_output(publish="false")
        return

    latest_dt = dt.datetime.strptime(latest, "%Y%m%d%H%M")
    start = latest_dt - dt.timedelta(hours=hours)
    wanted = sorted(k for k in files if dt.datetime.strptime(k, "%Y%m%d%H%M") > start)
    wanted_iv = {f"{k[:4]}-{k[4:6]}-{k[6:8]}T{k[8:10]}:{k[10:12]}": k for k in wanted}

    gens = {g["duid"]: g for g in generators_table.table()}
    units = gen.load_units()
    keep = {}
    if prev:
        for r in prev["intervals"]:
            if r["iv"] in wanted_iv:
                keep[r["iv"]] = {"interval": r, "flows": [], "binding": [], "localprices": [], "near": []}
        for name in ("flows", "binding", "localprices", "near"):
            for r in prev.get(name, []):
                if r["iv"] in keep:
                    keep[r["iv"]][name].append(r)
    missing = [iv for iv in sorted(wanted_iv, reverse=True) if iv not in keep][:MAX_DOWNLOADS]
    log(f"{len(wanted_iv)} intervals wanted, {len(keep)} kept, {len(missing)} to download.")

    # The generation page's rows: kept from the site's gen.json where they have unit output,
    # otherwise rebuilt from the interval's DispatchIS and Dispatch_SCADA files.
    gen_prev = gen.previous(get, args.site_url, log) if prev else None
    keep_gen = {}
    if gen_prev:
        done = {r["iv"] for r in gen_prev.get("gintervals", []) if r.get("scada")}
        for r in gen_prev.get("units_live", []):
            if r["iv"] in wanted_iv and r["iv"] in done:
                keep_gen[r["iv"]] = {"interval": {"iv": r["iv"], "scada": True}, "units": r, "regions": []}
        for r in gen_prev.get("regions_live", []):
            if r["iv"] in keep_gen:
                keep_gen[r["iv"]]["regions"].append(r)
    need_gen = [iv for iv in sorted(wanted_iv, reverse=True) if iv not in keep_gen][:MAX_DOWNLOADS]
    scada_files = {}
    if need_gen:
        try:
            scada_files = gen.listing(get, args.source, gen.SCADA_FOLDER, gen.SCADA_RE)
        except Exception as e:
            log(f"::warning::Couldn't list the unit output files ({e}); the generation page waits for the next run.")
    failed = 0
    for iv in sorted(set(missing) | set(need_gen), reverse=True):
        url = files[wanted_iv[iv]]
        try:
            t = parse_csv(read_zip(get(url)))
            if iv in missing:
                rec = read_interval(t, gens)
                keep[rec["interval"]["iv"]] = rec
        except Exception as e:
            failed += iv in missing
            log(f"  skipped {url}: {e}")
            continue
        if iv in need_gen:
            scada = None
            surl = scada_files.get(wanted_iv[iv])
            if surl:
                try:
                    scada = gen.read_scada(read_zip(get(surl)))
                except Exception as e:
                    log(f"  no unit output for {iv}: {e}")
            keep_gen[iv] = gen.interval_rows(iv, t, scada, units)
    if not keep:
        raise SystemExit("No dispatch data could be read.")
    if missing and failed == len(missing) and prev:
        log("::warning::None of the new files could be read; keeping the current page until the next run.")
        write_output(publish="false")
        return

    ivs = sorted(keep)
    live = {"intervals": [keep[iv]["interval"] for iv in ivs]}
    for name in ("flows", "binding", "localprices", "near"):
        live[name] = [r for iv in ivs for r in keep[iv][name]]
    seen = sorted({r["id"] for r in live["binding"]} | {r["id"] for r in live["near"]} |
                  {c for r in live["flows"] for c in (r.get("limitBy"), r.get("backBy")) if c})
    live["limits"] = [tables.limit_row(c) for c in seen]
    live["meta"] = {
        "schema": SCHEMA,
        "updated": now.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "latest": ivs[-1],
        "earliest": ivs[0],
        "every": every,
        "hours": hours,
        "intervals": len(ivs),
        "downloaded": len(missing) - failed,
        "failed": failed,
        "source": args.source.rstrip("/") + FOLDER,
        # where the page's Update now button starts this workflow
        "repo": os.environ.get("GITHUB_REPOSITORY", ""),
        "workflow": os.environ.get("GITHUB_WORKFLOW_REF", "").split("@")[0].rsplit("/", 1)[-1] or "update.yml",
        "ref": os.environ.get("GITHUB_REF_NAME", "") or "main",
    }

    # Yesterday's curtailment, worked out once a day after AEMO publishes the next-day files.
    curtail = (gen_prev or {}).get("curtail") or {}
    yesterday = (now.astimezone(NEM_TZ) - dt.timedelta(days=1)).date()
    if curtail.get("date") != yesterday.isoformat():
        try:
            fresh = gen.curtailment(get, args.source, yesterday, units, log)
            if fresh:
                curtail = fresh
        except Exception as e:
            log(f"::warning::Couldn't work out yesterday's curtailment ({e}); trying again next run.")
    gen_ivs = [iv for iv in ivs if iv in keep_gen]
    genmeta = {"schema": gen.GEN_SCHEMA, "updated": live["meta"]["updated"],
               "latestScada": max((iv for iv in gen_ivs if keep_gen[iv]["interval"]["scada"]), default=None)}
    gen_out = {
        "gintervals": [keep_gen[iv]["interval"] for iv in gen_ivs],
        "units_live": [keep_gen[iv]["units"] for iv in gen_ivs],
        "regions_live": [r for iv in gen_ivs for r in keep_gen[iv]["regions"]],
        "curtail": curtail,
        "genmeta": genmeta,
        "meta": genmeta,  # what the next run reads back
    }

    out = args.out
    if os.path.exists(out):
        shutil.rmtree(out)
    shutil.copytree(os.path.join(HERE, "..", "site"), out)
    os.makedirs(os.path.join(out, "data"), exist_ok=True)
    dump(os.path.join(out, "data", "static.json"), static_data(gens))
    dump(os.path.join(out, "data", "live.json"), live)
    dump(os.path.join(out, "data", "gen.json"), gen_out)
    dump(os.path.join(out, "data", "units.json"), {"units": gen.unit_rows(units)})
    # real line routes from Geoscience Australia, refreshed every fortnight, matched to the drawn lines
    try:
        net_prev = network.previous(get, args.site_url, log) if args.site_url else None
        net = network.build(get, net_prev, log, refresh=os.environ.get("NETWORK_REFRESH", "") in ("1", "true"))
    except Exception as e:  # noqa: BLE001 - the other pages don't need it
        log(f"warning: network data not built: {e}")
        net = network.empty()
    dump(os.path.join(out, "data", "network.json"), net)
    dump(os.path.join(out, "data", "version.json"), {"latest": live["meta"]["latest"], "updated": live["meta"]["updated"]})
    log(f"Built {len(ivs)} intervals, {live['meta']['earliest']} to {live['meta']['latest']} NEM time; "
        f"{len(live['binding'])} binding rows, {len(seen)} constraints.")
    write_output(publish="true")


if __name__ == "__main__":
    main()
