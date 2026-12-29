from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from .config import settings
engine = create_engine(settings.database_url, pool_pre_ping=True, connect_args={"options": "-c timezone=utc"}, pool_size=8, max_overflow=8)
Session = sessionmaker(engine, expire_on_commit=False)
class Base(DeclarativeBase): pass
def get_db():
    with Session() as s: yield s
