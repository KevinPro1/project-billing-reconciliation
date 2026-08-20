"""
Three-way reconciliation: time entries x rate table x invoice lines.
Reads only the source files. Does not know where exceptions were planted.
"""
import csv, os
from collections import defaultdict

SRC = os.path.dirname(os.path.abspath(__file__))

def load(fn):
    with open(os.path.join(SRC, fn)) as f:
        return list(csv.DictReader(f))

projects = {p["project_id"]: p for p in load("projects.csv")}
rates    = {(r["project_id"], r["labor_category"]): float(r["contract_rate"]) for r in load("rate_table.csv")}
time     = load("time_entries.csv")
inv      = load("invoice_lines.csv")
subs     = load("subconsultant_invoices.csv")

TOL_HOURS = 0.05     # tolerance: ignore rounding noise
TOL_DOLLARS = 1.00

# ---- side A: hours logged, by project/period/category
logged = defaultdict(float)
for t in time:
    if t["billable"] == "Y":
        logged[(t["project_id"], t["period"], t["labor_category"])] += float(t["hours"])

# ---- side B: hours billed + duplicate detection
billed = defaultdict(float)
line_count = defaultdict(list)
for l in inv:
    k = (l["project_id"], l["period"], l["labor_category"])
    billed[k] += float(l["hours_billed"])
    line_count[k].append(l)

findings = []
def flag(pid, period, cat, etype, impact, detail):
    findings.append({
        "project_id": pid,
        "project_name": projects[pid]["project_name"],
        "client_name": projects[pid]["client_name"],
        "practice_area": projects[pid]["practice_area"],
        "project_manager": projects[pid]["project_manager"],
        "contract_type": projects[pid]["contract_type"],
        "period": period,
        "labor_category": cat,
        "exception_type": etype,
        "dollar_impact": round(impact, 2),
        "direction": "Under-billed" if impact > 0 else "Over-billed",
        "detail": detail,
    })

# ---- 1. duplicate invoice lines
for k, lines in line_count.items():
    if len(lines) > 1:
        seen = {}
        for l in lines:
            sig = (l["hours_billed"], l["rate_billed"])
            if sig in seen:
                flag(k[0], k[1], k[2], "Duplicate invoice line", -float(l["amount_billed"]),
                     f"Line {l['invoice_line_id']} repeats {seen[sig]} ({l['hours_billed']} hrs @ ${l['rate_billed']})")
            else:
                seen[sig] = l["invoice_line_id"]

# ---- 2. hours logged but never billed  |  3. hours billed above hours logged
for k in set(list(logged.keys()) + list(billed.keys())):
    pid, period, cat = k
    lh, bh = logged.get(k, 0.0), billed.get(k, 0.0)
    rate = rates.get((pid, cat), 0.0)
    if bh == 0 and lh > TOL_HOURS:
        flag(pid, period, cat, "Unbilled hours", lh * rate,
             f"{lh:.1f} billable hrs logged, no invoice line issued")
    elif lh - bh > TOL_HOURS and bh > 0:
        flag(pid, period, cat, "Partially unbilled", (lh - bh) * rate,
             f"Logged {lh:.1f} hrs, billed {bh:.1f} hrs")
    elif bh - lh > TOL_HOURS:
        # ignore the duplicate case already caught above
        dup = any(f["exception_type"] == "Duplicate invoice line"
                  and f["project_id"] == pid and f["period"] == period and f["labor_category"] == cat
                  for f in findings)
        if not dup:
            flag(pid, period, cat, "Hours billed exceed hours logged", -(bh - lh) * rate,
                 f"Billed {bh:.1f} hrs against {lh:.1f} hrs logged")

# ---- 4. rate mismatch vs contract rate table
for l in inv:
    pid, cat = l["project_id"], l["labor_category"]
    contract = rates.get((pid, cat))
    billed_rate = float(l["rate_billed"])
    if contract and abs(billed_rate - contract) > 0.01:
        impact = (contract - billed_rate) * float(l["hours_billed"])
        if abs(impact) > TOL_DOLLARS:
            flag(pid, l["period"], cat, "Rate mismatch", impact,
                 f"Billed ${billed_rate:.0f}/hr, contract rate ${contract:.0f}/hr")

# ---- 5. duplicate subconsultant invoices
seen_sub = {}
for s in subs:
    sig = (s["project_id"], s["period"], s["subconsultant"], s["amount"])
    if sig in seen_sub:
        flag(s["project_id"], s["period"], "Subconsultant", "Duplicate subconsultant invoice",
             -float(s["amount"]), f"{s['sub_invoice_id']} repeats {seen_sub[sig]} (${float(s['amount']):,.0f})")
    else:
        seen_sub[sig] = s["sub_invoice_id"]

# ---- 6. contract ceiling burn
proj_billed = defaultdict(float)
for l in inv:
    proj_billed[l["project_id"]] += float(l["amount_billed"])
for s in subs:
    proj_billed[s["project_id"]] += float(s["amount"]) * (1 + float(s["markup_pct"])/100)

burn_rows = []
for pid, p in projects.items():
    nte = float(p["nte_amount"]); b = proj_billed.get(pid, 0.0)
    pct = b / nte * 100
    burn_rows.append({
        "project_id": pid, "project_name": p["project_name"], "client_name": p["client_name"],
        "practice_area": p["practice_area"], "contract_type": p["contract_type"],
        "project_manager": p["project_manager"],
        "nte_amount": nte, "billed_to_date": round(b, 2),
        "remaining": round(nte - b, 2), "pct_consumed": round(pct, 1),
        "ceiling_status": "Over ceiling" if pct > 100 else ("Watch (>85%)" if pct > 85 else "OK"),
    })
    if pct > 100:
        flag(pid, "\u2014", "\u2014", "Contract ceiling exceeded", -(b - nte),
             f"Billed ${b:,.0f} against ${nte:,.0f} not-to-exceed ({pct:.0f}%)")

# ---- write outputs ----
def write(fn, rows, fields):
    with open(os.path.join(SRC, fn), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)

findings.sort(key=lambda r: -abs(r["dollar_impact"]))
write("reconciliation_exceptions.csv", findings, list(findings[0].keys()))
write("contract_ceiling_status.csv", burn_rows, list(burn_rows[0].keys()))

# monthly summary for the dashboard header
summ = defaultdict(lambda: {"under": 0.0, "over": 0.0, "count": 0})
for f_ in findings:
    if f_["period"] == "\u2014": continue
    s = summ[f_["period"]]
    s["count"] += 1
    if f_["dollar_impact"] > 0: s["under"] += f_["dollar_impact"]
    else: s["over"] += -f_["dollar_impact"]
srows = [{"period": k, "exceptions": v["count"],
          "under_billed_usd": round(v["under"],2), "over_billed_usd": round(v["over"],2),
          "net_exposure_usd": round(v["under"]+v["over"],2)} for k, v in sorted(summ.items())]
write("monthly_summary.csv", srows, list(srows[0].keys()))

tot_u = sum(f["dollar_impact"] for f in findings if f["dollar_impact"] > 0)
tot_o = -sum(f["dollar_impact"] for f in findings if f["dollar_impact"] < 0)
print(f"exceptions found : {len(findings)}")
print(f"under-billed     : ${tot_u:,.0f}   (revenue not invoiced)")
print(f"over-billed      : ${tot_o:,.0f}   (client refund / dispute risk)")
print(f"total exposure   : ${tot_u+tot_o:,.0f}")
print("\nby type:")
bt = defaultdict(lambda: [0,0.0])
for f_ in findings:
    bt[f_["exception_type"]][0] += 1
    bt[f_["exception_type"]][1] += abs(f_["dollar_impact"])
for k,(c,v) in sorted(bt.items(), key=lambda x: -x[1][1]):
    print(f"  {k:38s} {c:3d}   ${v:>12,.0f}")
