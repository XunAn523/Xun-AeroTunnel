from pathlib import Path
from alembic import op
revision='001'
down_revision=None
def upgrade():
    op.get_bind().exec_driver_sql(Path(__file__).with_name('001.sql').read_text(encoding='utf-8'))
def downgrade():
    raise RuntimeError('Restore a verified backup into a new volume')