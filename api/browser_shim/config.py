"""Browser stand-in for app/config.py: the same names without the server settings."""
from types import SimpleNamespace
settings = SimpleNamespace(ephe_path="/sweph")
ENGINE_VERSION = "@ENGINE@"
