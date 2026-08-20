import csv, random, os
random.seed(11)

OUT = os.path.dirname(os.path.abspath(__file__))
os.makedirs(OUT, exist_ok=True)

# ---------- dimensions ----------
clients = [
    ("CL-01", "City of Brentwood",            "Municipal"),
    ("CL-02", "Contra Costa Flood Control",   "Special District"),
    ("CL-03", "City of Livermore",            "Municipal"),
    ("CL-04", "Zone 7 Water Agency",          "Special District"),
    ("CL-05", "City of San Ramon",            "Municipal"),
    ("CL-06", "Alameda County Public Works",  "County"),
]

practices = ["Stormwater", "Water Resources", "Civil Infrastructure"]
ctypes    = ["T&M", "T&M", "T&M", "Fixed Fee", "Cost Plus"]

projects = []
pnames = [
    "Stormwater Master Plan Update", "Trash Capture Device Program", "MS4 Permit Compliance Support",
    "Creek Channel Hydraulic Study", "Green Infrastructure Design", "Storm Drain Condition Assessment",
    "Watershed Modeling Services", "Pump Station Rehabilitation", "Flood Mitigation Feasibility",
    "Detention Basin Retrofit", "Culvert Replacement Design", "Water Quality Monitoring Program",
]
for i, nm in enumerate(pnames, start=1):
    cl = clients[i % len(clients)]
    ct = ctypes[i % len(ctypes)]
    nte = random.choice([85000, 120000, 150000, 180000, 240000, 320000])
    projects.append({
        "project_id": f"P-2026-{100+i}",
        "project_name": nm,
        "client_id": cl[0],
        "client_name": cl[1],
        "client_type": cl[2],
        "practice_area": practices[i % 3] if i % 4 else "Stormwater",
        "contract_type": ct,
        "nte_amount": nte,
        "project_manager": random.choice(["A. Reyes","J. Whitfield","M. Okafor","S. Nakamura","D. Alvarez"]),
    })

labor_cats = [
    ("Principal",            255),
    ("Senior Engineer",      195),
    ("Project Engineer",     165),
    ("Staff Engineer",       135),
    ("Analyst",              115),
    ("CADD Technician",      105),
    ("Admin",                 85),
]

staff = []
for i in range(1, 27):
    lc = random.choice(labor_cats)
    staff.append({"employee_id": f"E-{200+i}", "employee": f"Employee {i:02d}", "labor_category": lc[0]})

tasks = ["100 Project Management","200 Data Collection","300 Analysis & Modeling",
         "400 Design","500 Reporting","600 Meetings & Coordination"]

periods = [(2026, m) for m in range(1, 9)]  # Jan-Aug 2026

# ---------- rate table (contract rates can differ from standard) ----------
rate_rows = []
rate_lookup = {}
for p in projects:
    for cat, std in labor_cats:
        # some contracts negotiated slightly different rates
        rate = std if random.random() > 0.3 else std + random.choice([-10, -5, 5, 10])
        rate_lookup[(p["project_id"], cat)] = rate
        rate_rows.append({"project_id": p["project_id"], "labor_category": cat,
                          "contract_rate": rate, "effective_date": "2026-01-01"})

# ---------- time entries ----------
time_rows = []
tid = 0
for p in projects:
    team = random.sample(staff, random.randint(5, 9))
    for (yy, mm) in periods:
        for s in team:
            n_entries = random.randint(2, 6)
            for _ in range(n_entries):
                day = random.randint(1, 28)
                hrs = round(random.choice([1,2,3,4,4,6,8]) * random.choice([0.5,1,1,1]), 1)
                if hrs == 0: continue
                tid += 1
                time_rows.append({
                    "entry_id": f"T-{tid:06d}",
                    "project_id": p["project_id"],
                    "employee_id": s["employee_id"],
                    "employee": s["employee"],
                    "labor_category": s["labor_category"],
                    "task_code": random.choice(tasks),
                    "work_date": f"{yy}-{mm:02d}-{day:02d}",
                    "period": f"{yy}-{mm:02d}",
                    "hours": hrs,
                    "billable": "Y" if random.random() > 0.08 else "N",
                })

# ---------- build invoice lines from time, then INJECT exceptions ----------
from collections import defaultdict
agg = defaultdict(float)
for t in time_rows:
    if t["billable"] == "Y":
        agg[(t["project_id"], t["period"], t["labor_category"])] += t["hours"]

invoice_rows = []
iid = 0
exceptions_planted = []

keys = sorted(agg.keys())
for k in keys:
    pid, per, cat = k
    hours = round(agg[k], 1)
    rate = rate_lookup[(pid, cat)]
    roll = random.random()

    # --- exception injection ---
    if roll < 0.045:
        # E-A: hours worked but never billed (revenue leakage)
        exceptions_planted.append((pid, per, cat, "Unbilled hours", hours * rate))
        continue
    if roll < 0.075:
        # E-B: billed at the wrong labor-category rate
        wrong = random.choice([c for c, _ in labor_cats if c != cat])
        billed_rate = rate_lookup[(pid, wrong)]
        iid += 1
        invoice_rows.append({"invoice_line_id": f"IL-{iid:06d}","invoice_id": f"INV-{per.replace('-','')}-{pid[-3:]}",
            "project_id": pid,"period": per,"labor_category": cat,"hours_billed": hours,
            "rate_billed": billed_rate,"amount_billed": round(hours*billed_rate,2),"line_type":"Labor"})
        exceptions_planted.append((pid, per, cat, "Rate mismatch", round(hours*(billed_rate-rate),2)))
        continue
    if roll < 0.095:
        # E-C: duplicate billing of the same line
        for _ in range(2):
            iid += 1
            invoice_rows.append({"invoice_line_id": f"IL-{iid:06d}","invoice_id": f"INV-{per.replace('-','')}-{pid[-3:]}",
                "project_id": pid,"period": per,"labor_category": cat,"hours_billed": hours,
                "rate_billed": rate,"amount_billed": round(hours*rate,2),"line_type":"Labor"})
        exceptions_planted.append((pid, per, cat, "Duplicate line", round(hours*rate,2)))
        continue
    if roll < 0.115:
        # E-D: billed more hours than were logged
        infl = round(hours * random.uniform(1.15, 1.4), 1)
        iid += 1
        invoice_rows.append({"invoice_line_id": f"IL-{iid:06d}","invoice_id": f"INV-{per.replace('-','')}-{pid[-3:]}",
            "project_id": pid,"period": per,"labor_category": cat,"hours_billed": infl,
            "rate_billed": rate,"amount_billed": round(infl*rate,2),"line_type":"Labor"})
        exceptions_planted.append((pid, per, cat, "Hours over-billed", round((infl-hours)*rate,2)))
        continue

    iid += 1
    invoice_rows.append({"invoice_line_id": f"IL-{iid:06d}","invoice_id": f"INV-{per.replace('-','')}-{pid[-3:]}",
        "project_id": pid,"period": per,"labor_category": cat,"hours_billed": hours,
        "rate_billed": rate,"amount_billed": round(hours*rate,2),"line_type":"Labor"})

# ---------- subconsultant invoices (with a duplicate or two) ----------
sub_rows = []
sid = 0
subs = ["GeoTech Partners","Aquatic Sciences LLC","SurveyWorks Inc","EnviroLab Services"]
for p in random.sample(projects, 8):
    for (yy, mm) in random.sample(periods, random.randint(2,5)):
        sid += 1
        amt = round(random.uniform(1800, 14000), 2)
        row = {"sub_invoice_id": f"S-{sid:05d}","project_id": p["project_id"],
               "period": f"{yy}-{mm:02d}","subconsultant": random.choice(subs),
               "amount": amt,"markup_pct": 10 if p["contract_type"]!="Fixed Fee" else 0}
        sub_rows.append(row)
        if random.random() < 0.12:   # duplicate submission
            sid += 1
            dup = dict(row); dup["sub_invoice_id"] = f"S-{sid:05d}"
            sub_rows.append(dup)

# ---------- write source files ----------
def write(fn, rows, fields):
    with open(os.path.join(OUT, fn), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)

write("projects.csv", projects, list(projects[0].keys()))
write("rate_table.csv", rate_rows, list(rate_rows[0].keys()))
write("time_entries.csv", time_rows, list(time_rows[0].keys()))
write("invoice_lines.csv", invoice_rows, list(invoice_rows[0].keys()))
write("subconsultant_invoices.csv", sub_rows, list(sub_rows[0].keys()))

print("projects", len(projects), "| rates", len(rate_rows), "| time", len(time_rows),
      "| invoice lines", len(invoice_rows), "| sub invoices", len(sub_rows))
print("planted exceptions:", len(exceptions_planted))
