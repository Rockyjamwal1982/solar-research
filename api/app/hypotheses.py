import datetime as dt, logging
from sqlalchemy import select, func, delete
from .db import Session
from . import models as m, frame, configs as C, stats as S
from .config import ENGINE_VERSION
log = logging.getLogger("hypotheses")
def test(cfg, variable, window, control="cycle_phase", detail=True):
    df = frame.get(); D = [x.date() for x in df.index]; end = df.index[-1].date(); eps = [e for e in frame.cached_episodes(cfg) if e["start"].date() <= end]; return S.event_test(df, variable, C.mask(eps, D), window, control, detail=detail)
def evaluate(db, h, user=None):
    r = test(h.config, h.variable, h.window, h.control); x = m.StatisticalResult(hypothesis_id=h.id, kind="hypothesis", params=dict(config=h.config, variable=h.variable, window=h.window, control=h.control), result=r, data_signature=frame.signature(), engine_version=ENGINE_VERSION, created_by=user.id if user else None); db.add(x); h.status = "tested"; return x
def latest(db):
    sub = select(func.max(m.StatisticalResult.id)).where(m.StatisticalResult.hypothesis_id.is_not(None)).group_by(m.StatisticalResult.hypothesis_id); return {r.hypothesis_id: r for r in db.scalars(select(m.StatisticalResult).where(m.StatisticalResult.id.in_(sub)))}
def table(db):
    """All hypotheses with their latest result. The correction covers every registered research hypothesis, not only the good-looking ones."""
    H = list(db.scalars(select(m.ResearchHypothesis).order_by(m.ResearchHypothesis.id))); L = latest(db); rs = [h for h in H if h.role == "research"]; q = dict(zip([h.id for h in rs], S.adjust([(L[h.id].result.get("p") if h.id in L else None) for h in rs]))); holm = dict(zip([h.id for h in rs], S.adjust([(L[h.id].result.get("p") if h.id in L else None) for h in rs], "holm"))); out = []
    for h in H:
        r = L.get(h.id); res = dict(r.result) if r else None; pa = q.get(h.id) if h.role == "research" else (res or {}).get("p"); v = S.verdict(res, pa) if res else ("pending", "Not tested yet.")
        out.append(dict(id=h.id, code=h.code, title=h.title, statement=h.statement, null_statement=h.null_statement, config=h.config, config_label=C.label(h.config), variable=h.variable, variable_label=frame.VARS[h.variable][0], window=h.window, control=h.control, role=h.role, status=h.status, registered_at=h.registered_at.isoformat(), classical_id=h.classical_id, notes=h.notes, result=res, p_adjusted=S.r(pa), p_holm=S.r(holm.get(h.id)), verdict=v[0], verdict_text=v[1], tested_at=r.created_at.isoformat() if r else None, stale=bool(r and r.data_signature != frame.signature())))
    return out
def evaluate_all():
    with Session() as db:
        for h in db.scalars(select(m.ResearchHypothesis)): evaluate(db, h)
        db.commit(); matrix(db, force=True)
def matrix(db, control="cycle_phase", force=False):
    """The solar-planetary correlation matrix: every standard configuration x nine outcomes x seven windows."""
    sig = frame.signature(); q = select(m.StatisticalResult).where(m.StatisticalResult.kind == "matrix", m.StatisticalResult.data_signature == sig, m.StatisticalResult.engine_version == ENGINE_VERSION).order_by(m.StatisticalResult.id.desc())
    for r in db.scalars(q):
        if r.params.get("control") == control and not force: return r.result
    df = frame.get(); D = [x.date() for x in df.index]; cells = []
    for k, (lab, c) in C.STANDARD.items():
        mk = C.mask([e for e in frame.cached_episodes(c) if e["start"].date() <= D[-1]], D)
        for v in frame.MATRIX_VARS:
            for w in S.WINDOWS: t = S.event_test(df, v, mk, w, control, n_perm=4000, n_boot=600, detail=False); cells.append(dict(config=k, variable=v, window=w, **{x: t.get(x) for x in ("effect", "ci", "cohens_d", "relative", "p", "episodes", "status", "n_event_days", "min_detectable")}))
    idx = [i for i, x in enumerate(cells) if x["config"] != "equinox" and x["status"] == "ok"]
    for i, a, b in zip(idx, S.adjust([cells[i]["p"] for i in idx]), S.adjust([cells[i]["p"] for i in idx], "holm")): cells[i]["p_adjusted"], cells[i]["p_holm"] = S.r(a), S.r(b)
    T = frame.positions(); n = len(df); circ = []
    for b in ["Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune", "Rahu"]:
        for v in frame.MATRIX_VARS: circ.append(dict(body=b, **S.circular(df, v, T["lon"][b][:n], control)))
    ix = [i for i, x in enumerate(circ) if x["status"] == "ok"]
    for i, a in zip(ix, S.adjust([circ[i]["p"] for i in ix])): circ[i]["p_adjusted"] = S.r(a)
    obs = []; O = frame.MATRIX_VARS
    for i, a in enumerate(O):
        for b in O[i:]: x = S.correlation(df[a], df[b], n_boot=100) if a != b else None; obs.append(dict(a=a, b=b, r=1.0 if a == b else x["spearman"]["r"], n_effective=None if a == b else x["n_effective"], p=None if a == b else x["p_shift"]))
    tested = [cells[i] for i in idx]; res = dict(control=control, configs=[dict(key=k, label=l, config=c, control_row=k == "equinox") for k, (l, c) in C.STANDARD.items()], variables=[dict(key=v, label=frame.VARS[v][0], unit=frame.VARS[v][1]) for v in O], windows=[dict(key=w, label=S.WLABEL[w]) for w in S.WINDOWS], cells=cells, circular=circ, observed=obs, period=[str(D[0]), str(D[-1])],
        summary=dict(tests=len(tested), raw_below_05=sum(1 for x in tested if x["p"] < .05), expected_by_chance=round(.05 * len(tested), 1), after_correction=sum(1 for x in tested if (x.get("p_adjusted") or 1) < .05)))
    db.add(m.StatisticalResult(kind="matrix", params=dict(control=control), result=res, data_signature=sig, engine_version=ENGINE_VERSION)); db.commit(); return res
