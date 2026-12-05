"""Temporary probe: print the structure of AEMO's unit SCADA and next-day dispatch files."""
import collections
import csv
import io
import re
import time
import urllib.request
import zipfile

BASE = "https://nemweb.com.au"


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


def csv_texts(data):
    """Yield CSV texts in a zip, following nested zips."""
    z = zipfile.ZipFile(io.BytesIO(data))
    for n in z.namelist():
        raw = z.read(n)
        if n.lower().endswith(".zip"):
            yield from csv_texts(raw)
        else:
            print(f"  member {n}: {len(raw):,} bytes")
            yield raw.decode("latin-1")


def summarise(text, keep):
    heads, counts, samples = {}, collections.Counter(), collections.defaultdict(list)
    for r in csv.reader(io.StringIO(text)):
        if not r:
            continue
        if r[0] == "I":
            heads[(r[1], r[2])] = r
        elif r[0] == "D":
            key = (r[1], r[2])
            counts[key] += 1
            if keep(key, r, heads.get(key)):
                samples[key].append(r)
    return heads, counts, samples


print("=== Dispatch_SCADA")
files = listing("/Reports/Current/Dispatch_SCADA/", r"PUBLIC_DISPATCHSCADA_\d{12}_\d+\.zip")
print(len(files), "files; newest", files[-1])
heads, counts, samples = summarise(next(csv_texts(get(BASE + files[-1]))), lambda k, r, h: True)
for k, h in heads.items():
    print("  header", ",".join(h[:12]), "| rows", counts[k])
rows = samples[("DISPATCH", "UNIT_SCADA")]
h = heads[("DISPATCH", "UNIT_SCADA")]
iduid, ival = h.index("DUID"), h.index("SCADAVALUE")
print("  sample", rows[:3])
print("  DUIDS " + " ".join(f"{r[iduid]}={float(r[ival]):.0f}" for r in sorted(rows, key=lambda r: r[iduid])))

print("=== Public_Prices")
pf = listing("/Reports/Current/Public_Prices/", r"PUBLIC_PRICES_\d{12}_\d+\.zip")
print(len(pf), "files; newest", pf[-1:] if pf else None)

print("=== Next_Day_Dispatch")
files = listing("/Reports/Current/Next_Day_Dispatch/", r"PUBLIC_NEXT_DAY_DISPATCH_\d{8}_\d+\.zip")
print(len(files), "files; newest", files[-1])
data = get(BASE + files[-1])
print("  zip bytes", len(data))
WANT = {"DARLSF1", "BANGOWF1", "STOCKYD1", "AVLSF1", "SNOWNTH1", "LKBONNY2", "MUSSELR1"}


def keep(key, r, h):
    if not h:
        return False
    if key[1] in ("UNIT_SOLUTION",) and "DUID" in h:
        t = r[h.index("SETTLEMENTDATE")]
        return r[h.index("DUID")] in WANT and (t.endswith("12:00:00") or t.endswith("12:05:00"))
    return len([1]) and len(r) > 0 and key[1] not in ("UNIT_SOLUTION",) and r[h.index("SETTLEMENTDATE")].endswith("12:00:00") if "SETTLEMENTDATE" in h else False


for text in csv_texts(data):
    heads, counts, samples = summarise(text, keep)
    for k, h in heads.items():
        print(f"  table {k[0]},{k[1]} v{h[3]} rows {counts[k]:,}")
        print("    cols", ",".join(h[4:]))
        for r in samples[k][:6]:
            d = dict(zip(h, r))
            show = {c: d[c] for c in ("SETTLEMENTDATE", "DUID", "REGIONID", "INTERVENTION", "TOTALCLEARED", "AVAILABILITY", "UIGF",
                                     "SEMIDISPATCHCAP", "INITIALMW", "RRP", "LOCAL_PRICE_ADJUSTMENT", "DISPATCHMODE") if c in d}
            print("    row", show)
    # semi-scheduled curtailment at 12:00 across all units, by region prefix of nothing (just totals)
    if ("DISPATCH", "UNIT_SOLUTION") in heads:
        h = heads[("DISPATCH", "UNIT_SOLUTION")]
        tot = collections.Counter()
        for r in csv.reader(io.StringIO(text)):
            if r[:3] == ["D", "DISPATCH", "UNIT_SOLUTION"] and r[h.index("SETTLEMENTDATE")].endswith("12:00:00") and r[h.index("INTERVENTION")] == "0":
                u = r[h.index("UIGF")] if "UIGF" in h else ""
                if u not in ("", None):
                    tot["uigf"] += float(u)
                    tot["cleared"] += float(r[h.index("TOTALCLEARED")])
                    tot["capped"] += int(float(r[h.index("SEMIDISPATCHCAP")] or 0))
                    tot["units"] += 1
        print("  12:00 semi-scheduled totals (NEM):", dict(tot))
