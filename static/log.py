"""Adds a line for a registered hypothesis when its verdict changes, and once a month, so the history of the research stays public and dated."""
import csv, json, pathlib, sys
m = json.load(open(sys.argv[1])); p = pathlib.Path(sys.argv[2]); p.parent.mkdir(exist_ok=True); H = ["date", "code", "verdict", "p", "p_adjusted", "matrix_after_correction", "data_signature", "engine"]
old = list(csv.DictReader(p.open())) if p.exists() else []; last = {r["code"]: r for r in old}; new = []
for c, h in m["hypotheses"].items():
    r = dict(date=m["generated_at"][:10], code=c, verdict=h["verdict"], p=h["p"], p_adjusted=h["p_adjusted"], matrix_after_correction=m["matrix"]["after_correction"], data_signature=m["data_signature"][:16], engine=m["engine"])
    if c not in last or last[c]["verdict"] != r["verdict"] or last[c]["date"][:7] != r["date"][:7]: new.append(r)
if new:
    with p.open("a", newline="") as f:
        w = csv.DictWriter(f, H)
        if not old: w.writeheader()
        w.writerows(new)
print(len(new), "lines added")
