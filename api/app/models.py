"""Database schema. Raw source files and raw event lines are kept apart from processed values."""
import datetime as dt
from sqlalchemy import (String, Text, Integer, BigInteger, SmallInteger, Float, Boolean, Date, DateTime, ForeignKey, Index, UniqueConstraint, CheckConstraint)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped as M, mapped_column as C
from .db import Base
TS = DateTime(timezone=True)
def now(): return dt.datetime.now(dt.timezone.utc)

class DataSource(Base):
    __tablename__ = "data_sources"
    id: M[str] = C(String(40), primary_key=True)
    name: M[str] = C(Text); provider: M[str] = C(Text); url: M[str] = C(Text)
    variables: M[str] = C(Text); coverage_note: M[str] = C(Text); citation: M[str] = C(Text); licence: M[str] = C(Text)
    cadence: M[str] = C(String(60)); kind: M[str] = C(String(20))   # observation | forecast | calculation | text
class RawFile(Base):
    """Every downloaded file, by SHA-256. The file itself is archived unchanged."""
    __tablename__ = "raw_files"
    id: M[int] = C(primary_key=True); source_id: M[str] = C(ForeignKey("data_sources.id"), index=True)
    url: M[str] = C(Text); filename: M[str] = C(Text); sha256: M[str] = C(String(64)); bytes: M[int] = C(BigInteger)
    retrieved_at: M[dt.datetime] = C(TS, default=now)
    __table_args__ = (UniqueConstraint("filename", "sha256"),)
class IngestionRun(Base):
    __tablename__ = "ingestion_runs"
    id: M[int] = C(primary_key=True); job: M[str] = C(String(60), index=True); source_id: M[str | None] = C(ForeignKey("data_sources.id"))
    started_at: M[dt.datetime] = C(TS, default=now); finished_at: M[dt.datetime | None] = C(TS)
    status: M[str] = C(String(12), default="running"); rows: M[int] = C(Integer, default=0); message: M[str | None] = C(Text)
    engine_version: M[str] = C(String(20))
class SunspotRecord(Base):
    __tablename__ = "sunspot_records"
    series: M[str] = C(String(10), primary_key=True)  # daily | monthly | smoothed | yearly
    date: M[dt.date] = C(Date, primary_key=True)
    value: M[float | None] = C(Float); std: M[float | None] = C(Float); n_obs: M[int | None] = C(Integer)
    provisional: M[bool] = C(Boolean, default=False); source_id: M[str] = C(ForeignKey("data_sources.id"))
class SolarObservation(Base):
    """Processed daily solar table. NULL always means not observed, never zero."""
    __tablename__ = "solar_observations"
    date: M[dt.date] = C(Date, primary_key=True)
    ssn: M[float | None] = C(Float); ssn_smoothed: M[float | None] = C(Float)
    f107_obs: M[float | None] = C(Float); f107_adj: M[float | None] = C(Float)
    flares_c: M[int | None] = C(Integer); flares_m: M[int | None] = C(Integer); flares_x: M[int | None] = C(Integer)
    flares_m_h: M[int | None] = C(Integer); flares_x_h: M[int | None] = C(Integer)  # harmonised to the pre-GOES-16 flux scale
    cme_count: M[int | None] = C(Integer); cme_fast: M[int | None] = C(Integer)
    cycle: M[int | None] = C(SmallInteger, index=True); cycle_phase: M[float | None] = C(Float)
    provisional: M[bool] = C(Boolean, default=False)
class SolarFlareEvent(Base):
    __tablename__ = "solar_flare_events"
    id: M[int] = C(primary_key=True); peak_time: M[dt.datetime] = C(TS, index=True)
    start_time: M[dt.datetime | None] = C(TS); end_time: M[dt.datetime | None] = C(TS)
    goes_class: M[str] = C(String(8)); letter: M[str] = C(String(1), index=True); flux: M[float] = C(Float)
    flux_h: M[float] = C(Float); letter_h: M[str] = C(String(1))
    region: M[int | None] = C(Integer); location: M[str | None] = C(String(12)); satellite: M[str | None] = C(String(12))
    source_id: M[str] = C(ForeignKey("data_sources.id")); raw: M[str] = C(Text)
    __table_args__ = (Index("ix_flare_letter_time", "letter", "peak_time"),)
class CMEEvent(Base):
    __tablename__ = "cme_events"
    id: M[int] = C(primary_key=True); time: M[dt.datetime] = C(TS, index=True); catalogue: M[str] = C(String(10), index=True)  # CDAW | DONKI
    speed: M[float | None] = C(Float); width: M[float | None] = C(Float); central_pa: M[str | None] = C(String(8)); halo: M[bool] = C(Boolean, default=False)
    accel: M[float | None] = C(Float); mass_g: M[float | None] = C(Float); energy_erg: M[float | None] = C(Float)
    source_location: M[str | None] = C(String(12)); region: M[int | None] = C(Integer); longitude: M[float | None] = C(Float); half_angle: M[float | None] = C(Float)
    earth_directed: M[bool | None] = C(Boolean); linked: M[list | None] = C(JSONB); remarks: M[str | None] = C(Text)
    source_id: M[str] = C(ForeignKey("data_sources.id")); raw: M[str] = C(Text)
class SolarWindMeasurement(Base):
    __tablename__ = "solar_wind_measurements"
    time: M[dt.datetime] = C(TS, primary_key=True)
    speed: M[float | None] = C(Float); density: M[float | None] = C(Float); temperature: M[float | None] = C(Float); pressure: M[float | None] = C(Float)
    bt: M[float | None] = C(Float); bx: M[float | None] = C(Float); by_gsm: M[float | None] = C(Float); bz_gsm: M[float | None] = C(Float)
class GeomagneticHourly(Base):
    __tablename__ = "geomagnetic_hourly"
    time: M[dt.datetime] = C(TS, primary_key=True); dst: M[float | None] = C(Float); ae: M[float | None] = C(Float)
class KpInterval(Base):
    __tablename__ = "kp_intervals"
    time: M[dt.datetime] = C(TS, primary_key=True); kp: M[float | None] = C(Float); ap: M[int | None] = C(Integer); definitive: M[bool] = C(Boolean, default=False)
class GeomagneticIndex(Base):
    __tablename__ = "geomagnetic_indices"
    date: M[dt.date] = C(Date, primary_key=True)
    kp_mean: M[float | None] = C(Float); kp_max: M[float | None] = C(Float); ap: M[float | None] = C(Float)
    dst_mean: M[float | None] = C(Float); dst_min: M[float | None] = C(Float); ae_mean: M[float | None] = C(Float); ae_max: M[float | None] = C(Float)
    sw_speed: M[float | None] = C(Float); sw_density: M[float | None] = C(Float); bz_mean: M[float | None] = C(Float); bz_min: M[float | None] = C(Float); by_mean: M[float | None] = C(Float); bt_mean: M[float | None] = C(Float)
    sw_hours: M[int] = C(SmallInteger, default=0)   # hours of solar wind data behind the daily value
    g_level: M[int | None] = C(SmallInteger)
class GeomagneticStorm(Base):
    __tablename__ = "geomagnetic_storms"
    id: M[int] = C(primary_key=True); start: M[dt.datetime] = C(TS, index=True); end: M[dt.datetime] = C(TS); peak_time: M[dt.datetime] = C(TS)
    kp_max: M[float] = C(Float); ap_max: M[int | None] = C(Integer); g_level: M[int] = C(SmallInteger, index=True); dst_min: M[float | None] = C(Float)
    ae_max: M[float | None] = C(Float); speed_max: M[float | None] = C(Float); bz_min: M[float | None] = C(Float); cycle: M[int | None] = C(SmallInteger)
class PlanetaryPosition(Base):
    __tablename__ = "planetary_positions"
    date: M[dt.date] = C(Date, primary_key=True); body: M[str] = C(String(10), primary_key=True)
    lon: M[float] = C(Float); lat: M[float] = C(Float); dist: M[float | None] = C(Float); speed: M[float] = C(Float); ra: M[float] = C(Float); dec: M[float] = C(Float)
    helio_lon: M[float | None] = C(Float); helio_lat: M[float | None] = C(Float); helio_dist: M[float | None] = C(Float)
    ayanamsa: M[float] = C(Float)
class PlanetaryConfiguration(Base):
    __tablename__ = "planetary_configurations"
    id: M[int] = C(primary_key=True); key: M[str] = C(String(60), index=True); label: M[str] = C(Text); kind: M[str] = C(String(20), index=True)
    start: M[dt.datetime] = C(TS, index=True); end: M[dt.datetime] = C(TS); peak: M[dt.datetime] = C(TS, index=True)
    orb: M[float | None] = C(Float); separation: M[float | None] = C(Float); detail: M[dict | None] = C(JSONB)
class HistoricalEvent(Base):
    """Unified timeline: one row per notable event of any type."""
    __tablename__ = "historical_events"
    id: M[int] = C(primary_key=True); time: M[dt.datetime] = C(TS, index=True); type: M[str] = C(String(24), index=True)
    title: M[str] = C(Text); magnitude: M[float | None] = C(Float); detail: M[dict | None] = C(JSONB); source_id: M[str | None] = C(ForeignKey("data_sources.id"))
class ClassicalIndicator(Base):
    __tablename__ = "classical_indicators"
    id: M[int] = C(primary_key=True); code: M[str] = C(String(30), unique=True); text: M[str] = C(String(60), index=True); chapter: M[str] = C(String(20)); verse: M[str] = C(String(20))
    topic: M[str] = C(Text); sanskrit_iast: M[str | None] = C(Text); sanskrit_deva: M[str | None] = C(Text); translation: M[str | None] = C(Text); translation_source: M[str | None] = C(Text)
    interpretation: M[str] = C(Text); proposed_variable: M[str | None] = C(Text); testability: M[str] = C(String(20))  # direct | proxy | context | not_testable
    source_ref: M[str] = C(Text); verification: M[str] = C(String(20), default="unverified")  # source_checked | scholar_verified | unverified
    created_by: M[int | None] = C(ForeignKey("research_users.id")); created_at: M[dt.datetime] = C(TS, default=now)
class ResearchUser(Base):
    __tablename__ = "research_users"
    id: M[int] = C(primary_key=True); email: M[str] = C(String(200), unique=True); name: M[str] = C(String(120)); password_hash: M[str | None] = C(Text)
    role: M[str] = C(String(12)); active: M[bool] = C(Boolean, default=True); wp_sub: M[str | None] = C(String(80), unique=True)
    must_change_password: M[bool] = C(Boolean, default=False); created_at: M[dt.datetime] = C(TS, default=now); last_login: M[dt.datetime | None] = C(TS)
    __table_args__ = (CheckConstraint("role in ('admin','principal','researcher','analyst','viewer')", name="ck_role"),)
class UserSession(Base):
    __tablename__ = "user_sessions"
    token_hash: M[str] = C(String(64), primary_key=True); user_id: M[int] = C(ForeignKey("research_users.id", ondelete="CASCADE"), index=True)
    created_at: M[dt.datetime] = C(TS, default=now); expires_at: M[dt.datetime] = C(TS)
class ResearchHypothesis(Base):
    __tablename__ = "research_hypotheses"
    id: M[int] = C(primary_key=True); code: M[str] = C(String(20), unique=True); title: M[str] = C(Text); statement: M[str] = C(Text); null_statement: M[str] = C(Text)
    config: M[dict] = C(JSONB); variable: M[str] = C(String(30)); window: M[str] = C(String(6)); direction: M[str] = C(String(10), default="two-sided"); control: M[str] = C(String(12), default="cycle_phase")
    classical_id: M[int | None] = C(ForeignKey("classical_indicators.id")); role: M[str] = C(String(16), default="research")  # research | positive_control
    status: M[str] = C(String(20), default="registered"); registered_at: M[dt.datetime] = C(TS, default=now); locked: M[bool] = C(Boolean, default=True)
    created_by: M[int | None] = C(ForeignKey("research_users.id")); notes: M[str | None] = C(Text)
class StatisticalResult(Base):
    __tablename__ = "statistical_results"
    id: M[int] = C(primary_key=True); hypothesis_id: M[int | None] = C(ForeignKey("research_hypotheses.id", ondelete="CASCADE"), index=True)
    kind: M[str] = C(String(24), index=True); params: M[dict] = C(JSONB); result: M[dict] = C(JSONB); data_signature: M[str] = C(String(64)); engine_version: M[str] = C(String(20))
    created_by: M[int | None] = C(ForeignKey("research_users.id")); created_at: M[dt.datetime] = C(TS, default=now)
class ResearchReport(Base):
    __tablename__ = "research_reports"
    id: M[int] = C(primary_key=True); code: M[str] = C(String(24), unique=True); title: M[str] = C(Text); objective: M[str] = C(Text); params: M[dict] = C(JSONB); content: M[dict] = C(JSONB)
    created_by: M[int | None] = C(ForeignKey("research_users.id")); created_at: M[dt.datetime] = C(TS, default=now); published: M[bool] = C(Boolean, default=False)
class LiveSnapshot(Base):
    """Latest real-time feed values. Kept apart from the archival tables used in statistics."""
    __tablename__ = "live_snapshots"
    feed: M[str] = C(String(30), primary_key=True); fetched_at: M[dt.datetime] = C(TS); ok: M[bool] = C(Boolean); payload: M[dict | None] = C(JSONB); error: M[str | None] = C(Text)
class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: M[int] = C(BigInteger, primary_key=True); at: M[dt.datetime] = C(TS, default=now, index=True); user_id: M[int | None] = C(Integer); email: M[str | None] = C(String(200))
    action: M[str] = C(String(60), index=True); target: M[str | None] = C(Text); detail: M[dict | None] = C(JSONB); ip: M[str | None] = C(String(64))
