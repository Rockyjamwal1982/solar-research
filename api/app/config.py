from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict
ROOT = Path(__file__).resolve().parents[1]
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="VSO_", extra="ignore")
    database_url: str = "postgresql+psycopg://vso:vso@localhost:5433/vso"
    data_dir: Path = ROOT.parent / "data"
    ephe_path: Path = ROOT / "ephe"
    public_read: bool = True          # guests may read; saving always needs a login
    session_hours: int = 12
    cookie_secure: bool = True        # set false only for local http testing
    allowed_origins: str = "https://research.vedicsiddhanta.in"
    rate_limit_per_minute: int = 240
    heavy_limit_per_minute: int = 20
    login_limit_per_15min: int = 10
    trusted_proxy: bool = True        # read the client address from X-Forwarded-For set by Caddy
    wp_sso_secret: str = ""           # empty = WordPress sign-on is switched off
    wp_sso_issuer: str = "https://vedicsiddhanta.in"
    metrics_token: str = ""
settings = Settings()
PROJECT = dict(id="VS-PR-2026-002", title="Solar Cycle & Geomagnetic Research", researcher="Rakesh Singh Jamwal",
    role="Founder & Research Director", institution="The Vedic Siddhanta — Centre for Scientific Research on Vedic Science", website="https://vedicsiddhanta.in")
ENGINE_VERSION = "1.1.0"
