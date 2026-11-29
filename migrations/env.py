from alembic import context
from sqlalchemy import create_engine
import psycopg
from app.infra import conninfo
engine=create_engine("postgresql+psycopg://",creator=lambda:psycopg.connect(conninfo('admin')))
with engine.connect() as connection:
    context.configure(connection=connection,version_table_schema="public")
    with context.begin_transaction():context.run_migrations()