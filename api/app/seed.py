"""Classical references and registered hypotheses, both read from files in app/data. A new entry is added under a new code; entries already in the database are never changed."""
import datetime as dt, json, pathlib
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from .db import Session
from . import models as m, configs as C, frame, stats as S
D = pathlib.Path(__file__).parent / "data"
def check(H, codes):
    """Stops the update when an entry has a mistake, so that a wrong test never runs quietly."""
    seen = set()
    for h in H:
        c = h.get("configuration"); e = f"hypotheses.json, {h.get('code')}: "
        if not h.get("code") or h["code"] in seen: raise ValueError(e + "every entry needs its own code")
        seen.add(h["code"])
        if isinstance(c, str) and c not in C.STANDARD: raise ValueError(e + f"unknown configuration {c}")
        if not isinstance(c, str): C.validate(c or {})
        if h["variable"] not in frame.VARS: raise ValueError(e + f"unknown measurement {h['variable']}")
        if h["window"] not in S.WINDOWS: raise ValueError(e + f"unknown window {h['window']}")
        if h.get("control", "cycle_phase") not in ("cycle_phase", "local"): raise ValueError(e + "unknown control")
        if h["role"] not in ("research", "positive_control"): raise ValueError(e + "unknown role")
        if h.get("classical") and h["classical"] not in codes: raise ValueError(e + f"unknown classical reference {h['classical']}")
        dt.date.fromisoformat(h["registered_at"])
def seed():
    refs, H = json.loads((D / "classical.json").read_text()), json.loads((D / "hypotheses.json").read_text()); check(H, {x["code"] for x in refs})
    with Session() as db:
        for x in refs: db.execute(insert(m.ClassicalIndicator).values(**x).on_conflict_do_nothing(index_elements=["code"]))
        db.flush(); ids = dict(db.execute(select(m.ClassicalIndicator.code, m.ClassicalIndicator.id)).all()); have = set(db.scalars(select(m.ResearchHypothesis.code)))
        for h in H:
            if h["code"] in have: continue
            c = h["configuration"]; db.add(m.ResearchHypothesis(code=h["code"], role=h["role"], title=h["title"], statement=h["statement"], null_statement=h["null_statement"], config=C.STANDARD[c][1] if isinstance(c, str) else C.validate(c), variable=h["variable"], window=h["window"], control=h.get("control", "cycle_phase"), classical_id=ids.get(h.get("classical")), notes=h.get("notes"), registered_at=dt.datetime.combine(dt.date.fromisoformat(h["registered_at"]), dt.time(12), dt.timezone.utc)))
        db.commit()
