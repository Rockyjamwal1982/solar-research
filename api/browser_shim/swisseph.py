"""Browser stand-in for the pyswisseph module: passes each call to the same Swiss Ephemeris C code compiled to WebAssembly."""
from vso_swe import swe as _s
SUN, MOON, MERCURY, VENUS, MARS, JUPITER, SATURN, URANUS, NEPTUNE, PLUTO, TRUE_NODE, EARTH = 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 14
FLG_SWIEPH, FLG_HELCTR, FLG_SPEED, FLG_EQUATORIAL, SIDM_LAHIRI = 2, 8, 256, 2048, 1
ECL_TOTAL, ECL_ANNULAR, ECL_PARTIAL, ECL_ANNULAR_TOTAL, ECL_PENUMBRAL = 4, 8, 16, 32, 64
def set_ephe_path(p): pass      # the files are built into the module
def set_sid_mode(m, t0=0, a=0): _s.set_sid_mode(m, t0, a)
def julday(y, m, d, h=12.0): return _s.julday(y, m, d, h)
def calc_ut(j, body, flags): r = _s.calc_ut(float(j), int(body), int(flags)); return tuple(r.to_py() if hasattr(r, "to_py") else r), flags
def get_ayanamsa_ex_ut(j, flags): return flags, _s.get_ayanamsa_ex_ut(float(j), flags)
def _e(r): return r.retFlag, tuple(r.tret.to_py())
def sol_eclipse_when_glob(j, flags, kind=0): return _e(_s.sol_eclipse_when_glob(float(j), flags, kind, 0))
def lun_eclipse_when(j, flags, kind=0): return _e(_s.lun_eclipse_when(float(j), flags, kind, 0))
