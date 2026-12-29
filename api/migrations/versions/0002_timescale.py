"""turn hourly tables into TimescaleDB hypertables when the extension is available"""
from alembic import op
import sqlalchemy as sa
revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None
HYPER = ("solar_wind_measurements", "geomagnetic_hourly", "kp_intervals")
def upgrade():
    c = op.get_bind()
    if not c.execute(sa.text("select 1 from pg_available_extensions where name='timescaledb'")).scalar(): return   # plain PostgreSQL works too
    c.execute(sa.text("create extension if not exists timescaledb"))
    for t in HYPER: c.execute(sa.text(f"select create_hypertable('{t}','time',chunk_time_interval=>interval '2 years',migrate_data=>true,if_not_exists=>true)"))
def downgrade(): pass
