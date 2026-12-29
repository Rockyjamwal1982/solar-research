"""One daily analysis table, held in memory and rebuilt whenever an import finishes."""
import datetime as dt, hashlib, threading
import numpy as np, pandas as pd
_l = threading.Lock(); _c = {}
VARS = {  # key: (label, unit, type, sources)
 "ssn": ("Sunspot number", "", "continuous", ["silso"]), "f107": ("Solar flux F10.7 (observed at Earth)", "sfu", "continuous", ["gfz"]), "f107_adj": ("Solar flux F10.7 (adjusted to 1 AU)", "sfu", "continuous", ["gfz"]),
 "flares": ("Solar flares, C-class and above", "per day", "count", ["ncei_xrs", "hek_swpc"]), "flares_mx": ("M and X-class flares (harmonised scale)", "per day", "count", ["ncei_xrs", "hek_swpc"]), "flares_x": ("X-class flares (harmonised scale)", "per day", "count", ["ncei_xrs", "hek_swpc"]),
 "cme": ("CMEs (CDAW catalogue)", "per day", "count", ["cdaw"]), "cme_fast": ("Fast CMEs, 1000 km/s and above", "per day", "count", ["cdaw"]), "speed": ("Solar wind speed", "km/s", "continuous", ["omni"]), "density": ("Proton density", "per cm³", "continuous", ["omni"]),
 "bz": ("IMF Bz (GSM), daily mean", "nT", "continuous", ["omni"]), "by": ("IMF By (GSM), daily mean", "nT", "continuous", ["omni"]), "kp": ("Kp index, daily mean", "", "continuous", ["gfz"]), "ap": ("Ap index", "", "continuous", ["gfz"]),
 "dst": ("Dst index, daily mean", "nT", "continuous", ["omni", "kyoto"]), "dst_min": ("Dst index, daily minimum", "nT", "continuous", ["omni", "kyoto"]), "ae": ("AE index, daily mean", "nT", "continuous", ["omni", "kyoto"]), "storm": ("Geomagnetic storm days (Kp 5- or above)", "share of days", "binary", ["gfz"])}
MATRIX_VARS = ["ssn", "f107_adj", "flares", "flares_mx", "cme", "speed", "kp", "dst", "storm"]
def load(df, T, storms, sig):
    """Fill the tables from files instead of the database. The browser version uses this."""
    _c.update(sig=sig, df=df, T=T, eps={}, storms=storms, fixed=True)
def signature():
    if _c.get("fixed"): return _c["sig"]
    from sqlalchemy import text; from .db import engine
    with engine.connect() as c: r = c.execute(text("select coalesce(max(id),0), coalesce(max(finished_at)::text,'') from ingestion_runs where status='ok' and job in ('daily','planets','configurations')")).one()
    return hashlib.sha256(f"{r[0]}|{r[1]}".encode()).hexdigest()
def get():
    s = signature()
    with _l:
        if _c.get("sig") == s: return _c["df"]
        from sqlalchemy import text; from .db import engine
        with engine.connect() as c:
            st = pd.read_sql(text("select start,peak_time,kp_max,g_level,dst_min from geomagnetic_storms"), c)
            d = pd.read_sql(text("select o.*, g.kp_mean,g.kp_max,g.ap,g.dst_mean,g.dst_min,g.ae_mean,g.sw_speed,g.sw_density,g.bz_mean,g.by_mean,g.g_level from solar_observations o left join geomagnetic_indices g using(date) order by date"), c)
            from .ingest import position_table
            T = position_table(c)
        d["date"] = pd.to_datetime(d.date); d = d.set_index("date").asfreq("D"); num = d.drop(columns=["provisional"]).apply(pd.to_numeric, errors="coerce")
        o = pd.DataFrame(index=d.index); o["ssn"], o["f107"], o["f107_adj"] = num.ssn, num.f107_obs, num.f107_adj; o["flares"] = num.flares_c + num.flares_m + num.flares_x; o["flares_mx"] = num.flares_m_h + num.flares_x_h; o["flares_x"] = num.flares_x_h
        o["cme"], o["cme_fast"], o["speed"], o["density"], o["bz"], o["by"] = num.cme_count, num.cme_fast, num.sw_speed, num.sw_density, num.bz_mean, num.by_mean
        o["kp"], o["ap"], o["dst"], o["dst_min"], o["ae"] = num.kp_mean, num.ap, num.dst_mean, num.dst_min, num.ae_mean; o["storm"] = (num.kp_max >= 4.6).astype(float).where(num.kp_max.notna())
        o["cycle"], o["phase"], o["ssn_smoothed"] = num.cycle, num.cycle_phase, num.ssn_smoothed; o["f_c"], o["f_m"], o["f_x"] = num.flares_c, num.flares_m, num.flares_x
        # before 1975-09 the flare archive does not exist; the first months are kept as they are
        _c.update(sig=s, df=o, T=T, eps={}, storms=st); return o
def storms(): get(); return _c["storms"]
def positions(): get(); return _c["T"]
def cached_episodes(c):
    from . import configs
    get(); k = configs.key(c)
    if k not in _c["eps"]: T = _c["T"]; _c["eps"][k] = configs.episodes(c, T["dates"][0], T["dates"][-1], T)
    return _c["eps"][k]
