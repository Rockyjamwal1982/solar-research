import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from alembic import context
from sqlalchemy import create_engine
from app.config import settings
from app.db import Base
import app.models
e = create_engine(settings.database_url)
with e.connect() as c:
    context.configure(connection=c, target_metadata=Base.metadata)
    with context.begin_transaction(): context.run_migrations()
