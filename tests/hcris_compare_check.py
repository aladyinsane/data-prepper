"""Compare two copies of an HCRIS zip (for chunk 025: daita's FY2023 copy and the CMS download).

Member sizes, then reports added, removed or changed, then nmrc and alpha rows per report, then
whether the new reports are the same provider and fiscal year as the removed ones. Reads only.
Use: py -I tests/hcris_compare_check.py <old zip> <new zip>
"""
import csv
import hashlib
import io
import sys
import zipfile
from collections import Counter

old_zip, new_zip = sys.argv[1], sys.argv[2]


def members(p):
    with zipfile.ZipFile(p) as z:
        return {i.filename: (i.file_size, i.CRC) for i in z.infolist()}


mo, mn = members(old_zip), members(new_zip)
print("members only in old:", sorted(set(mo) - set(mn)))
print("members only in new:", sorted(set(mn) - set(mo)))
for n in sorted(set(mo) & set(mn)):
    print(f"  {n}: old {mo[n][0]:,} bytes, new {mn[n][0]:,} bytes, {'same' if mo[n] == mn[n] else 'CHANGED'}")


def read(p, suffix):
    with zipfile.ZipFile(p) as z:
        name = [n for n in z.namelist() if n.lower().endswith(suffix)][0]
        with z.open(name) as f:
            yield from csv.reader(io.TextIOWrapper(f, encoding="utf-8", newline=""), quoting=csv.QUOTE_NONE)


# rpt: one row per report. Which reports were added, removed or changed?
ro = {r[0]: r for r in read(old_zip, "_rpt.csv")}
rn = {r[0]: r for r in read(new_zip, "_rpt.csv")}
added, removed = sorted(set(rn) - set(ro)), sorted(set(ro) - set(rn))
changed = sorted(k for k in set(ro) & set(rn) if ro[k] != rn[k])
print(f"rpt: old {len(ro):,}, new {len(rn):,}; added {len(added)}, removed {len(removed)}, changed {len(changed)}")
cols = Counter()
for k in changed:
    for i, (a, b) in enumerate(zip(ro[k], rn[k])):
        if a != b:
            cols[i] += 1
names = ["RPT_REC_NUM", "PRVDR_CTRL_TYPE_CD", "PRVDR_NUM", "NPI", "RPT_STUS_CD", "FY_BGN_DT", "FY_END_DT", "PROC_DT",
         "INITL_RPT_SW", "LAST_RPT_SW", "TRNSMTL_NUM", "FI_NUM", "ADR_VNDR_CD", "FI_CREAT_DT", "UTIL_CD", "NPR_DT",
         "SPEC_IND", "FI_RCPT_DT"]
print("  rpt columns changed (column: reports):", {names[i]: n for i, n in sorted(cols.items())})
status = Counter((ro[k][4], rn[k][4]) for k in changed if ro[k][4] != rn[k][4])
print("  RPT_STUS_CD old->new:", dict(status))

# nmrc and alpha: rows per report, and a hash of each report's rows in sorted order (row order does not count).
for suffix in ("_nmrc.csv", "_alpha.csv"):
    def per(p):
        cnt, rows = Counter(), {}
        for r in read(p, suffix):
            cnt[r[0]] += 1
            rows.setdefault(r[0], []).append("|".join(r))
        return cnt, {k: hashlib.sha256("\n".join(sorted(v)).encode()).hexdigest() for k, v in rows.items()}
    co, ho = per(old_zip)
    cn, hn = per(new_zip)
    diff = sorted(k for k in set(co) | set(cn) if ho.get(k) != hn.get(k))
    more = sum(cn[k] - co[k] for k in diff)
    print(f"{suffix[1:-4]}: old {sum(co.values()):,}, new {sum(cn.values()):,} rows (+{sum(cn.values()) - sum(co.values()):,}); "
          f"reports with different rows {len(diff)}: only in new {sum(1 for k in diff if k not in co)}, "
          f"only in old {sum(1 for k in diff if k not in cn)}; net rows in those {more:+,}")
    print(f"  rows in added reports {sum(cn[k] for k in added):,}; in removed reports {sum(co[k] for k in removed):,}; "
          f"reports in both files with different rows {sum(1 for k in diff if k in co and k in cn)}")


# Are the new reports the same provider and fiscal year as the removed ones?
def rpt(p):
    with zipfile.ZipFile(p) as z:
        name = [n for n in z.namelist() if n.lower().endswith("_rpt.csv")][0]
        with z.open(name) as f:
            return {r[0]: r for r in csv.reader(io.TextIOWrapper(f, encoding="utf-8", newline=""), quoting=csv.QUOTE_NONE)}


ro, rn = rpt(old_zip), rpt(new_zip)
added = [rn[k] for k in set(rn) - set(ro)]
removed = [ro[k] for k in set(ro) - set(rn)]
key = lambda r: (r[2], r[5], r[6])  # PRVDR_NUM, FY_BGN_DT, FY_END_DT
ka, kr = Counter(map(key, added)), Counter(map(key, removed))
print("added keyed by provider + fiscal year:", len(ka), "removed:", len(kr), "same set:", ka == kr)
print("RPT_STUS_CD removed:", dict(Counter(r[4] for r in removed)), "added:", dict(Counter(r[4] for r in added)))
num = lambda rs: (min(int(r[0]) for r in rs), max(int(r[0]) for r in rs))
print("RPT_REC_NUM range removed:", num(removed), "added:", num(added))
# Same columns apart from the report number?
by = {key(r): r for r in removed}
same_rest = sum(1 for r in added if key(r) in by and by[key(r)][1:] == r[1:])
print("added reports identical to a removed one apart from RPT_REC_NUM:", same_rest)
diffcols = Counter()
for r in added:
    o = by.get(key(r))
    if o:
        for i in range(1, len(r)):
            if r[i] != o[i]:
                diffcols[i] += 1
print("columns that differ (index: count):", dict(sorted(diffcols.items())))
