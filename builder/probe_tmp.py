"""Temporary probe 2: daily prices file layout, connection points of unknown units, curtailment check."""
import collections
import csv
import io
import re
import time
import urllib.request
import zipfile

BASE = "https://nemweb.com.au"
UNKNOWN = {"BLUEGB1", "CABESSA1", "HREPSF1", "LCWF1", "MVSES1", "WEBESS1", "WINNSF1", "UWF1", "GPWFWST2", "PLBESS1"}


def get(url):
    for i in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "nem-limits-map probe (personal, low volume)"})
            return urllib.request.urlopen(req, timeout=120).read()
        except Exception as e:  # noqa: BLE001
            print("retry", url, e)
            time.sleep(5 * (i + 1))
    raise SystemExit("failed " + url)


def listing(folder, pattern):
    html = get(BASE + folder).decode("latin-1")
    return re.findall(r'href="([^"]*?' + pattern + r')"', html, re.I)


def members(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    for n in z.namelist():
        raw = z.read(n)
        if n.lower().endswith(".zip"):
            yield from members(raw)
        else:
            yield n, raw.decode("latin-1")


print("=== Public_Prices")
pf = listing("/Reports/Current/Public_Prices/", r"PUBLIC_PRICES_\d{12}_\d+\.zip")
data = get(BASE + pf[-1])
print(pf[-1], len(data), "bytes")
for n, text in members(data):
    print(" member", n, len(text))
    heads, counts, first = {}, collections.Counter(), {}
    for r in csv.reader(io.StringIO(text)):
        if r and r[0] == "I":
            heads[(r[1], r[2])] = r
        elif r and r[0] == "D":
            counts[(r[1], r[2])] += 1
            first.setdefault((r[1], r[2]), r)
    for k, h in heads.items():
        print(f"  table {k} rows {counts[k]} cols {','.join(h[4:20])}")
        print("   first", first.get(k, [])[:14])

print("=== Next_Day_Dispatch")
files = listing("/Reports/Current/Next_Day_Dispatch/", r"PUBLIC_NEXT_DAY_DISPATCH_\d{8}_\d+\.zip")
data = get(BASE + files[-1])
tni = {}
region_of = {}
uigf_units = collections.Counter()
by_region = collections.defaultdict(lambda: collections.Counter())
for n, text in members(data):
    h = None
    for r in csv.reader(io.StringIO(text)):
        if r[:3] == ["I", "DISPATCH", "UNIT_SOLUTION"]:
            h = {c: i for i, c in enumerate(r)}
        elif h and r[:3] == ["D", "DISPATCH", "UNIT_SOLUTION"] and r[h["INTERVENTION"]] == "0":
            duid, cp = r[h["DUID"]], r[h["CONNECTIONPOINTID"]]
            tni[duid] = cp
            u = r[h["UIGF"]]
            if u not in ("",):
                uigf = float(u)
                if uigf > 0:
                    uigf_units[duid] += 1
                if r[h["SETTLEMENTDATE"]].endswith("12:00:00") and uigf > 0:
                    cleared = float(r[h["TOTALCLEARED"]])
                    cap = r[h["SEMIDISPATCHCAP"]] in ("1", "1.0")
                    reg = cp[:1]
                    by_region[reg]["uigf"] += uigf
                    by_region[reg]["cleared"] += cleared
                    by_region[reg]["curtailed_capped"] += max(0.0, uigf - cleared) if cap else 0.0
                    by_region[reg]["units"] += 1
print("connection points of unknown units:", {d: tni.get(d) for d in sorted(UNKNOWN)})
print("units with UIGF > 0 at some point:", len(uigf_units))
print("12:00 semi-scheduled by region letter:", {k: {a: round(b) for a, b in v.items()} for k, v in by_region.items()})
print("TNI sample:", list(tni.items())[:12])
