"""Institutional research reports. The text states what was measured and what was not; it never turns an association into a cause."""
import csv, datetime as dt, html, io, json, zipfile
import numpy as np, pandas as pd
from sqlalchemy import select, func, extract
from . import models as m, frame, hypotheses as HY, history as HI, configs as C, stats as S
from .config import PROJECT, ENGINE_VERSION
def num(x, d=2):
    if x is None: return "—"
    if isinstance(x, (int, np.integer)): return f"{x:,}"
    return f"{x:,.{d}f}" if abs(x) >= 10 ** -d or x == 0 else (f"{x:.1g}" if abs(x) >= 1e-4 else f"{x:.0e}")
def pv(p): return "—" if p is None else ("< 0.001" if p < .001 else f"{p:.3f}")
VERD = dict(supported="Association found", suggestive="Suggestive only", not_supported="Not supported", insufficient="Too few cases", pending="Not tested")
def P(t): return dict(type="p", text=t)
def T(cols, rows, caption=None): return dict(type="table", columns=cols, rows=rows, caption=caption)
def build(db, title, objective, start: dt.date, end: dt.date, config=None, conclusions="", user=None):
    df = frame.get(); w = df.loc[str(start):str(end)]
    if len(w) < 28: raise ValueError("Choose a period of at least 28 days inside the observation record (1964 to today).")
    a, b = w.index[0].date(), w.index[-1].date(); cy = HI.cycles(); H = HY.table(db); mx = HY.matrix(db); sec = []
    span = f"{a:%-d %B %Y} to {b:%-d %B %Y}"
    src = list(db.scalars(select(m.DataSource).order_by(m.DataSource.name)))
    sec.append(dict(title="Research objective", blocks=[P(objective or "To examine whether planetary configurations coincide with measurable changes in solar and geomagnetic activity, using observed data, validated astronomy and tests that allow for the solar cycle.")]))
    sec.append(dict(title="Data sources", blocks=[P("All values come from the archives below. Forecasts are kept apart from observations, and missing observations are left missing."), T(["Source", "Provider", "Coverage and limits"], [[s.name, s.provider, s.coverage_note] for s in src if s.kind in ("observation", "calculation") and s.id not in ("swpc", "sdo")])]))
    sec.append(dict(title="Methodology", blocks=[
        P("Planetary positions are apparent geocentric longitudes from the Swiss Ephemeris, checked against NASA JPL Horizons. Sidereal values use the Lahiri ayanāṃśa. Heliocentric calculations are kept separate. A configuration lasts from the moment the bodies come within the stated orb until they leave it."),
        P("Solar activity rises and falls over about eleven years, so each daily value is compared with a baseline drawn through the averages of each tenth of the same solar cycle. Significance is then measured by moving the configuration dates by random amounts inside each half cycle, 5,000 times. This keeps the natural persistence of solar data, which an ordinary t-test ignores. Confidence intervals come from a block bootstrap with 81-day blocks. The Benjamini–Hochberg correction covers every registered hypothesis, and each effect is tested again on cycles 24–25 alone."),
        P("Flare classes measured from GOES-16 onward (December 2019) are multiplied by 0.7 before comparison with earlier cycles, because earlier satellites reported on a scale that was lower by that factor.")]))
    g = lambda v, f="mean": getattr(w[v].dropna(), f)() if w[v].notna().any() else None; fl = [int(w[c].sum()) if w[c].notna().any() else None for c in ("f_c", "f_m", "f_x")]
    top = list(db.scalars(select(m.SolarFlareEvent).where(m.SolarFlareEvent.peak_time >= a, m.SolarFlareEvent.peak_time < b + dt.timedelta(days=1)).order_by(m.SolarFlareEvent.flux.desc()).limit(10)))
    mon = w[["ssn", "f107_adj", "kp"]].resample("MS").mean() if len(w) < 9000 else w[["ssn", "f107_adj", "kp"]].resample("QS").mean()
    cov = lambda v: f"{100 * w[v].notna().mean():.0f}%"
    sec.append(dict(title="Solar activity findings", blocks=[
        P(f"From {span} the mean sunspot number was {num(g('ssn'), 1)}, with a daily maximum of {num(g('ssn', 'max'), 0)}. " + (f"The GOES record for this period lists {num(fl[0])} C-class, {num(fl[1])} M-class and {num(fl[2])} X-class flares as reported at the time. " if fl[0] is not None else "No GOES flare record exists for this period. ") + (f"The CDAW catalogue lists {num(int(g('cme', 'sum')))} coronal mass ejections, {num(int(g('cme_fast', 'sum')))} of them at 1,000 km/s or faster." if g("cme") is not None else "The CDAW catalogue of coronal mass ejections does not cover this period.")),
        dict(type="chart", title="Sunspot number", unit="", series=[dict(name="Sunspot number", x=[str(i.date()) for i in mon.index], y=[S.r(v) for v in mon.ssn])]),
        T(["Peak (UTC)", "Class", "Region", "Location"], [[f"{f.peak_time:%Y-%m-%d %H:%M}", f.goes_class, str(f.region or "—"), f.location or "—"] for f in top], "Ten strongest flares, classes as reported") if top else P("No flares are recorded in this period.")]))
    st = list(db.scalars(select(m.GeomagneticStorm).where(m.GeomagneticStorm.start >= a, m.GeomagneticStorm.start < b + dt.timedelta(days=1)).order_by(m.GeomagneticStorm.kp_max.desc(), m.GeomagneticStorm.dst_min))); gc = {k: sum(1 for s in st if s.g_level == k) for k in range(1, 6)}
    sec.append(dict(title="Geomagnetic findings", blocks=[
        P(f"The mean Kp was {num(g('kp'))}. {len(st)} geomagnetic storms reached G1 or above: " + ", ".join(f"{v} at G{k}" for k, v in gc.items()) + (f". The lowest hourly Dst was {num(g('dst_min', 'min'), 0)} nT." if g("dst_min") is not None else ".") + f" Solar wind speed is available for {cov('speed')} of the days."),
        dict(type="chart", title="Kp index", unit="", series=[dict(name="Mean Kp", x=[str(i.date()) for i in mon.index], y=[S.r(v) for v in mon.kp])]),
        T(["Storm start (UTC)", "Scale", "Max Kp", "Min Dst (nT)", "Max wind (km/s)"], [[f"{s.start:%Y-%m-%d %H:%M}", f"G{s.g_level}", num(s.kp_max), num(s.dst_min, 0), num(s.speed_max, 0)] for s in st[:10]], "Ten strongest storms") if st else P("No storm reached G1 in this period.")]))
    cf = list(db.scalars(select(m.PlanetaryConfiguration).where(m.PlanetaryConfiguration.peak >= a, m.PlanetaryConfiguration.peak < b + dt.timedelta(days=1)))); cnt = {}
    for x in cf: cnt[x.label] = cnt.get(x.label, 0) + 1
    sec.append(dict(title="Planetary configuration analysis", blocks=[P(f"{len(cf)} standard configurations reached their peak in this period."), T(["Configuration", "Occurrences"], [[k, str(v)] for k, v in sorted(cnt.items(), key=lambda x: -x[1])])]))
    cl = [x for x in db.scalars(select(m.ClassicalIndicator).order_by(m.ClassicalIndicator.id)) if x.testability == "direct"]
    sec.append(dict(title="Classical Vedic indicator analysis", blocks=[
        P("The Bṛhat Saṃhitā describes dark spots on the solar disc, the tāmasa-kīlaka ketus (3.7 and 11.22), and ties them to events on Earth. It also says that the appearance of ketus cannot be known by calculation (11.2). None of the passages held in the repository states that a planetary conjunction causes solar disturbance. The planetary hypotheses in this report are therefore modern research proposals and should not be cited as classical statements."),
        T(["Reference", "Topic", "Measurable variable"], [[f"{x.text} {x.chapter}.{x.verse}", x.topic, x.proposed_variable or "—"] for x in cl], "Indicators that can be stated as direct tests")]))
    rs = [h for h in H if h["role"] == "research"]; ctl = [h for h in H if h["role"] != "research"]; k = lambda v: sum(1 for h in rs if h["verdict"] == v); s = mx["summary"]
    def hr(h): r = h["result"] or {}; ci = r.get("ci") or [None, None]; return [h["code"], h["title"], str(r.get("episodes", "—")), num(r.get("effect")), f"{num(ci[0])} to {num(ci[1])}", num(r.get("cohens_d")), pv(r.get("p")), pv(h["p_adjusted"]), VERD[h["verdict"]]]
    sec.append(dict(title="Statistical results", blocks=[
        P(f"{len(rs)} registered hypotheses were tested on the full record from {mx['period'][0]} to {mx['period'][1]}. {k('supported') or 'None'} passed every check, {k('suggestive')} gave a weak signal that did not pass every check, {k('not_supported')} showed no difference beyond chance, and {k('insufficient')} had too few occurrences to judge."),
        T(["Code", "Hypothesis", "Cases", "Effect", "95% interval", "Cohen's d", "p", "Adjusted p", "Outcome"], [hr(h) for h in rs + ctl], "Effect is the difference in the outcome after removing the solar-cycle level"),
        P(f"The full matrix ran {s['tests']:,} tests. {s['raw_below_05']} fell below p = 0.05 before correction, where about {s['expected_by_chance']:.0f} would be expected by chance if the tests were independent. {s['after_correction'] or 'None'} remained after correction." + (" The control hypothesis, a known physical effect of the equinoxes on Kp, was detected clearly. This shows that the method can find an effect of that size when one exists." if ctl and ctl[0]["verdict"] == "supported" else ""))]))
    if config:
        x = HI.compare(C.validate(config)); ms = [z for z in x["matches"]][:40]
        sec.append(dict(title="Historical comparison", blocks=[P(f"{x['label']} has occurred {len(x['matches'])} times since January 1964. " + x["note"]), T(["Peak", "Cycle", "Sunspot no.", "Usual", "Kp", "Usual", "M/X flares per day", "Storms"], [[z["peak"][:10], str(z["cycle"] or "—"), num(z["values"]["ssn"], 0), num(z["usual"]["ssn"], 0), num(z["values"]["kp"]), num(z["usual"]["kp"]), num(z["values"]["flares_mx"]), str(z["storms"])] for z in ms])]))
    else: sec.append(dict(title="Historical comparison", blocks=[P("Solar Cycles 20 to 25 compared on the same measures. Blank cells mean the record did not exist."), T(["Cycle", "Start", "Peak (smoothed)", "Peak month", "X flares, common scale", "G4–G5 storms", "Lowest Dst (nT)"], [[str(c["cycle"]), c["start"][:7], num(c["smoothed_max"], 1), c["smoothed_max_date"][:7], num(c["flares_x_h"]) if c["coverage"]["flares"] > .9 else "—", str(c["storms"]["G4"] + c["storms"]["G5"]), num(c["min_dst"], 0)] for c in cy], "Cycle 25 is still in progress")]))
    sec.append(dict(title="Limitations", blocks=[P("The record holds only six solar cycles, so anything that repeats slowly, such as the Jupiter–Saturn conjunction, cannot be judged statistically. Flares were not catalogued before September 1975 or CMEs before 1996, and solar wind data have long gaps between 1982 and 1994. Recent sunspot, Kp and Dst values are provisional and will change. The CME catalogue depends on human operators and its detection rate has varied. The most recent months of the smoothed sunspot number do not exist yet."), P("A statistical association is not evidence of cause. An absent association means only that no effect larger than the detectable limit was found.")]))
    auto = f"On the evidence to {mx['period'][1]}, " + ("no registered planetary hypothesis shows an association with solar or geomagnetic activity that survives correction and repeats in the held-out cycles." if k("supported") == 0 else f"{k('supported')} of {len(rs)} registered planetary hypotheses show an association that survives correction and repeats in the held-out cycles. These need independent replication before any interpretation.") + (f" {k('suggestive')} of the {len(rs)} gave a weak signal that deserves to be watched in future data without being treated as a finding." if k("suggestive") else "")
    sec.append(dict(title="Conclusions", blocks=[P(auto)] + ([P("Researcher's remarks: " + conclusions.strip())] if conclusions.strip() else [])))
    sec.append(dict(title="References", blocks=[dict(type="list", items=[x.citation for x in src] + ["Benjamini, Y. & Hochberg, Y. (1995), J. R. Stat. Soc. B, 57, 289.", "Russell, C. T. & McPherron, R. L. (1973), Semiannual variation of geomagnetic activity, J. Geophys. Res., 78, 92.", "Iyer, N. Chidambaram (1884), The Brihat Samhita of Varaha Mihira, Madura."])]))
    return dict(meta=dict(title=title, project_id=PROJECT["id"], project=PROJECT["title"], researcher=PROJECT["researcher"], role=PROJECT["role"], institution=PROJECT["institution"], website=PROJECT["website"], period=[str(a), str(b)], generated_at=m.now().isoformat(timespec="seconds"), generated_by=user.name if user else None, engine_version=ENGINE_VERSION, data_signature=frame.signature()), sections=sec)
NW = " style='white-space:nowrap'"; PRE = ("VS-H-", "VS-C-", "< ")
def _svg(c):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    f, ax = plt.subplots(figsize=(7.2, 2.2))
    for s in c["series"]: ax.plot(pd.to_datetime(s["x"]), [np.nan if v is None else v for v in s["y"]], color="#0B2545", lw=1.1)
    ax.set_title(c["title"], fontsize=9, loc="left", color="#071A33"); ax.tick_params(labelsize=7); ax.spines[["top", "right"]].set_visible(False); ax.grid(axis="y", lw=.3); o = io.StringIO(); f.savefig(o, format="svg", bbox_inches="tight"); plt.close(f); s = o.getvalue(); return s[s.index("<svg"):]
CSS = """@page{size:A4;margin:22mm 18mm 20mm;@bottom-left{content:"VS-PR-2026-002 · The Vedic Siddhanta";font:8pt 'Noto Sans',sans-serif;color:#5b6677}@bottom-right{content:"Page " counter(page) " of " counter(pages);font:8pt 'Noto Sans',sans-serif;color:#5b6677}}@page:first{margin:0;@bottom-left{content:none}@bottom-right{content:none}}
body{font:10.5pt/1.5 'Noto Serif','DejaVu Serif',serif;color:#1b2430}.cover{background:#071A33;color:#F5F0E6;height:297mm;padding:52mm 24mm 0;box-sizing:border-box;page-break-after:always;position:relative}.cover .i{color:#C5A15B;font-size:12pt}.cover h1{font-size:27pt;line-height:1.2;color:#fff;margin:14mm 0 6mm}.cover .p{border-top:1.2pt solid #C5A15B;margin-top:16mm;padding-top:6mm;font-size:11pt;line-height:1.7}.cover .b{position:absolute;bottom:22mm;font-size:9pt;color:#c9d0da}
h2{color:#0B2545;font-size:15pt;margin:9mm 0 2.5mm;border-bottom:.8pt solid #C5A15B;padding-bottom:1.5mm;page-break-after:avoid}p{margin:0 0 3mm}table{border-collapse:collapse;width:100%;font:8.3pt/1.35 'Noto Sans','DejaVu Sans',sans-serif;margin:2mm 0 5mm}caption{text-align:left;font-weight:600;padding-bottom:1.5mm;color:#0B2545}th{background:#0B2545;color:#fff;text-align:left;padding:1.6mm 1.8mm}td{padding:1.4mm 1.8mm;border-bottom:.4pt solid #cdd3dc;vertical-align:top}tr{page-break-inside:avoid}thead{display:table-header-group}svg{width:100%;height:auto;margin:1mm 0 4mm}li{margin-bottom:1.5mm;font-size:9.5pt}"""
def to_html(c):
    e = html.escape; M = c["meta"]; o = [f"<!doctype html><html lang=en><meta charset=utf-8><title>{e(M['title'])}</title><style>{CSS}</style><div class=cover><div class=i>{e(M['institution'])}</div><h1>{e(M['title'])}</h1><div>{e(M['project'])}</div><div class=p>Project ID: {e(M['project_id'])}<br>Principal researcher: {e(M['researcher'])}, {e(M['role'])}<br>Period: {M['period'][0]} to {M['period'][1]}</div><div class=b>Generated {M['generated_at'][:16].replace('T', ' ')} UTC · Engine {M['engine_version']} · Data signature {M['data_signature'][:12]}<br>{e(M['website'])}</div></div>"]
    for i, s in enumerate(c["sections"], 1):
        o.append(f"<h2>{i}. {e(s['title'])}</h2>")
        for b in s["blocks"]:
            if b["type"] == "p": o.append(f"<p>{e(b['text'])}</p>")
            elif b["type"] == "list": o.append("<ul>" + "".join(f"<li>{e(x)}</li>" for x in b["items"]) + "</ul>")
            elif b["type"] == "chart": o.append(_svg(b))
            else: o.append("<table>" + (f"<caption>{e(b['caption'])}</caption>" if b.get("caption") else "") + "<thead><tr>" + "".join(f"<th>{e(x)}</th>" for x in b["columns"]) + "</tr></thead>" + "".join("<tr>" + "".join(f"<td{NW if str(x).startswith(PRE) else str()}>{e(str(x))}</td>" for x in r) + "</tr>" for r in b["rows"]) + "</table>")
    return "".join(o)
def to_pdf(c): from weasyprint import HTML; return HTML(string=to_html(c)).write_pdf()
def _safe(v): v = "—" if v is None else str(v); return "'" + v if v[:1] in "=+@\t\r" or (v[:1] == "-" and not v[1:2].isdigit()) else v   # no formulas from data
def to_xlsx(c):
    from openpyxl import Workbook; from openpyxl.styles import Font, PatternFill, Alignment
    wb = Workbook(); ws = wb.active; ws.title = "Report"; ws.column_dimensions["A"].width = 26; ws.column_dimensions["B"].width = 110
    for k in ("title", "project_id", "project", "researcher", "role", "institution", "generated_at", "engine_version", "data_signature"): ws.append([k.replace("_", " ").capitalize(), _safe(c["meta"][k])])
    ws.append(["Period", " to ".join(c["meta"]["period"])]); ws.append([])
    for s in c["sections"]:
        for b in s["blocks"]:
            if b["type"] == "p": ws.append([s["title"], _safe(b["text"])])
            if b["type"] == "list": [ws.append([s["title"], _safe(x)]) for x in b["items"]]
    for r in ws.iter_rows(): r[0].font = Font(bold=True); r[-1].alignment = Alignment(wrap_text=True, vertical="top")
    used = set()
    for s in c["sections"]:
        for b in s["blocks"]:
            if b["type"] not in ("table", "chart"): continue
            n = s["title"][:26]; k = 2
            while n in used: n = f"{s['title'][:26]} {k}"; k += 1
            used.add(n); w = wb.create_sheet(n); cols, rows = (b["columns"], b["rows"]) if b["type"] == "table" else (["Date", b["title"]], list(zip(b["series"][0]["x"], b["series"][0]["y"]))); w.append(cols)
            for r in rows:
                o = []
                for v in r:
                    if isinstance(v, (int, float)) or v is None: o.append(v); continue
                    t = v.replace(",", "")
                    try: o.append(float(t) if t.replace(".", "", 1).lstrip("-").isdigit() else _safe(v))
                    except ValueError: o.append(_safe(v))
                w.append(o)
            for x in w[1]: x.font = Font(bold=True, color="FFFFFF"); x.fill = PatternFill("solid", fgColor="0B2545")
            w.freeze_panes = "A2"
            for i, col in enumerate(cols): w.column_dimensions[w.cell(1, i + 1).column_letter].width = min(60, max(len(str(col)) + 3, *(len(str(r[i])) + 2 for r in rows[:200])) if rows else 14)
    o = io.BytesIO(); wb.save(o); return o.getvalue()
def to_csv(c):
    o = io.StringIO(); w = csv.writer(o)
    for k in ("title", "project_id", "researcher", "institution", "generated_at", "data_signature"): w.writerow([k, _safe(c["meta"][k])])
    for s in c["sections"]:
        w.writerow([]); w.writerow([s["title"]])
        for b in s["blocks"]:
            if b["type"] == "p": w.writerow([_safe(b["text"])])
            elif b["type"] == "list": [w.writerow([_safe(x)]) for x in b["items"]]
            elif b["type"] == "table": w.writerow(b["columns"]); [w.writerow([_safe(x) for x in r]) for r in b["rows"]]
            else: w.writerow(["date", b["title"]]); w.writerows(zip(b["series"][0]["x"], b["series"][0]["y"]))
    return ("\ufeff" + o.getvalue()).encode()
def to_json(c): return json.dumps(c, ensure_ascii=False, indent=2).encode()
