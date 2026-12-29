import datetime as dt, hashlib, secrets, time, threading
from collections import defaultdict, deque
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select, func, text
from .config import settings
from .db import get_db, Session
from . import models as m
ph = PasswordHasher(); COOKIE = "vso_session"; _DUMMY = ph.hash("not a password")
RANK = {"viewer": 1, "analyst": 2, "researcher": 3, "principal": 4, "admin": 5}
PERMS = {"analysis.save": 2, "report.create": 2, "hypothesis.create": 3, "classical.create": 3, "classical.verify": 4, "report.publish": 4, "users.view": 4, "users.manage": 5, "data.import": 5, "audit.view": 5}
def sha(t): return hashlib.sha256(t.encode()).hexdigest()
def client_ip(req: Request):
    f = req.headers.get("x-forwarded-for") if settings.trusted_proxy else None
    return (f.split(",")[-1].strip() if f else (req.client.host if req.client else "?"))[:64]   # last hop is the one our own proxy added
def audit(db, action, user=None, target=None, detail=None, ip=None, email=None): db.add(m.AuditLog(action=action, user_id=user.id if user else None, email=user.email if user else email, target=target, detail=detail, ip=ip))
def create_user(email, name, role, password, must_change=False):
    check_password(password)
    with Session() as db: db.add(m.ResearchUser(email=email.strip().lower(), name=name.strip(), role=role, password_hash=ph.hash(password), must_change_password=must_change)); audit(db, "user.create", target=email, detail=dict(role=role), email="command line"); db.commit()
def check_password(p):
    if len(p) < 12: raise ValueError("Use at least 12 characters")
    if len(p) > 200: raise ValueError("Password is too long")
def login(db, email, password, ip):
    email = email.strip().lower()[:200]; since = m.now() - dt.timedelta(minutes=15); L = m.AuditLog
    n = db.scalar(select(func.count()).where(L.action == "login.failed", L.at > since, (L.email == email) | (L.ip == ip)))
    if n >= settings.login_limit_per_15min: raise HTTPException(429, "Too many sign-in attempts. Try again in 15 minutes.")
    u = db.scalar(select(m.ResearchUser).where(m.ResearchUser.email == email)); ok = False
    try: ok = ph.verify(u.password_hash if u and u.password_hash else _DUMMY, password)
    except (VerifyMismatchError, InvalidHashError): pass
    if not (ok and u and u.active and u.password_hash): audit(db, "login.failed", email=email, ip=ip); db.commit(); raise HTTPException(401, "Email or password is not correct.")
    if ph.check_needs_rehash(u.password_hash): u.password_hash = ph.hash(password)
    return start_session(db, u, ip)
def start_session(db, u, ip, via="password"):
    t = secrets.token_urlsafe(32); db.execute(text("delete from user_sessions where expires_at < now()")); db.add(m.UserSession(token_hash=sha(t), user_id=u.id, expires_at=m.now() + dt.timedelta(hours=settings.session_hours))); u.last_login = m.now(); audit(db, "login", u, ip=ip, detail=dict(via=via)); db.commit(); return u, t
def current_user(req: Request, db=Depends(get_db)):
    t = req.cookies.get(COOKIE)
    if not t: return None
    s = db.get(m.UserSession, sha(t))
    if not s or s.expires_at < m.now(): return None
    u = db.get(m.ResearchUser, s.user_id); return u if u and u.active else None
def can(u, perm): return bool(u) and RANK[u.role] >= PERMS[perm]
def need(perm):
    def dep(u=Depends(current_user)):
        if not u: raise HTTPException(401, "Please sign in to do this.")
        if u.must_change_password: raise HTTPException(403, "Change your temporary password first.")
        if not can(u, perm): raise HTTPException(403, "Your role does not allow this.")
        return u
    return dep
def reader(u=Depends(current_user)):
    if not settings.public_read and not u: raise HTTPException(401, "Please sign in.")
    return u
class Limiter:
    def __init__(s): s.h = defaultdict(deque); s.l = threading.Lock(); s.n = 0
    def hit(s, key, limit, span=60):
        t = time.monotonic()
        with s.l:
            s.n += 1
            if s.n % 5000 == 0: s.h = defaultdict(deque, {k: v for k, v in s.h.items() if v and v[-1] > t - 900})
            q = s.h[key]
            while q and q[0] < t - span: q.popleft()
            if len(q) >= limit: return False
            q.append(t); return True
limiter = Limiter(); _busy = threading.BoundedSemaphore(3)
def heavy(req: Request):
    if not limiter.hit("h:" + client_ip(req), settings.heavy_limit_per_minute): raise HTTPException(429, "Too many analyses in one minute. Please wait a little.")
    if not _busy.acquire(timeout=30): raise HTTPException(503, "The laboratory is busy. Please try again.")
    try: yield
    finally: _busy.release()
