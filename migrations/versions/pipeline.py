"""Keep one solver lease. Also permit one speed-mesh prep and one report."""
from alembic import op

revision='006'
down_revision='005'

def upgrade():
    op.get_bind().exec_driver_sql("""
    SET LOCAL search_path TO aero,public;
    CREATE UNIQUE INDEX job_stage_capacity ON job ((CASE
      WHEN payload ? 'speed_key' AND stage IN ('checking','assembling','meshing','clone_mesh','mesh_check') THEN 'prep'
      WHEN payload ? 'speed_key' AND stage IN ('postprocessing','verifying') THEN 'report'
      ELSE 'solver' END))
      WHERE kind IN ('mesh','solve') AND state IN ('leased','running');
    DROP INDEX one_solver;
    ALTER INDEX job_stage_capacity RENAME TO one_solver;
    """)

def downgrade():
    op.get_bind().exec_driver_sql("""
    SET LOCAL search_path TO aero,public;
    CREATE UNIQUE INDEX job_single_capacity ON job((1)) WHERE kind IN ('mesh','solve') AND state IN ('leased','running');
    DROP INDEX one_solver;
    ALTER INDEX job_single_capacity RENAME TO one_solver;
    """)
